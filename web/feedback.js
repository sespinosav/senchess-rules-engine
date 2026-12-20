// Keep sound and animation independent of the authoritative board and clock.
const feedback = (() => {
  const toggle = document.getElementById("sound");
  const reduced = matchMedia("(prefers-reduced-motion: reduce)");
  let context;
  let enabled = localStorage.getItem("rules-sound") !== "off";
  function label() {
    toggle.setAttribute("aria-pressed", String(enabled));
    document.getElementById("soundLabel").textContent = enabled
      ? "Sound on"
      : "Sound off";
  }
  function unlock() {
    if (!enabled || !window.AudioContext) return;
    try {
      context ??= new AudioContext();
      if (context.state === "suspended") context.resume().catch(() => {});
    } catch {
      /* The board remains playable when audio is unavailable. */
    }
  }
  for (const event of ["pointerdown", "keydown"])
    document.addEventListener(event, unlock, { passive: true });
  function note(hz, at, duration, volume) {
    const osc = context.createOscillator(),
      gain = context.createGain();
    osc.type = "sine";
    osc.frequency.setValueAtTime(hz, at);
    osc.frequency.exponentialRampToValueAtTime(hz * 0.76, at + duration);
    gain.gain.setValueAtTime(0.0001, at);
    gain.gain.exponentialRampToValueAtTime(volume, at + 0.003);
    gain.gain.exponentialRampToValueAtTime(0.0001, at + duration);
    osc.connect(gain).connect(context.destination);
    osc.start(at);
    osc.stop(at + duration + 0.01);
  }
  function play(kind) {
    if (!enabled || !context) return;
    const t = context.currentTime;
    const tones = {
      move: [345],
      capture: [215, 320],
      castle: [325, 285],
      check: [620, 820],
      end: [495, 660, 990],
      error: [202, 144],
    };
    tones[kind].forEach((hz, i) => {
      const at = t + i * (kind === "end" ? 0.11 : 0.065);
      note(hz, at, kind === "move" ? 0.075 : 0.145, 0.135);
      note(hz * 2.67, at, 0.042, 0.037);
    });
  }
  toggle.onclick = () => {
    enabled = !enabled;
    localStorage.setItem("rules-sound", enabled ? "on" : "off");
    label();
    unlock();
    play("move");
  };
  label();
  function travel(uci, flipped) {
    if (reduced.matches) return;
    const node = document.querySelector(
      '#board [data-s="' + uci.slice(2, 4) + '"] svg',
    );
    if (!node) return;
    const dir = flipped ? -1 : 1;
    const dx = (uci.charCodeAt(0) - uci.charCodeAt(2)) * dir;
    const dy = (Number(uci[3]) - Number(uci[1])) * dir;
    node.animate(
      [
        {
          transform:
            "translate(" + dx * 112.36 + "%," + dy * 112.36 + "%) scale(1.015)",
        },
        { transform: "none" },
      ],
      { duration: 105, easing: "cubic-bezier(.22,.7,.4,1)" },
    );
  }
  function confirm(b, over) {
    const san = b.moves_san.at(-1) || "";
    play(
      over
        ? "end"
        : b.in_check
          ? "check"
          : san.includes("x")
            ? "capture"
            : san.startsWith("O-O")
              ? "castle"
              : "move",
    );
    if (reduced.matches) return;
    const target = b.moves_uci.at(-1)?.slice(2, 4);
    document.querySelector('#board [data-s="' + target + '"] svg')?.animate(
      [
        { opacity: 0.6, transform: "scale(1.075)" },
        { opacity: 1, transform: "scale(1)" },
      ],
      { duration: 145, easing: "ease-out" },
    );
  }
  return { play, travel, confirm };
})();
