const $ = (id) => document.getElementById(id);
const parts = {
  p: "M17 32 Q18 27 21 26 L21 22 A8 8 0 1 1 29 22 L29 26 Q32 27 33 32 L38 39 V42 H12 V39Z",
  r: "M8 7H15V12H21V7H29V12H35V7H42V18L36 22V32L40 37V42H10V37L14 32V22L8 18Z M14 22H36M14 32H36",
  k: "M23 4H27V9H32V13H27V19Q45 8 43 24L36 32L40 41H10L14 32L7 24Q5 8 23 19V13H18V9H23Z M14 32H36",
  b: "M9 42V38L20 32Q5 23 25 5Q45 23 30 32L41 38V42Z M30 11L23 21M17 32H33",
  q: "M7 10L18 23L25 6L32 23L43 10L36 33L40 41H10L14 33Z M14 33H36",
  n: "M7 41Q8 32 21 25L24 18L9 27L4 21L16 7L16 2L23 7L29 2L29 7Q40 10 41 29L45 41Z M13 36H43M17 13L19 12L17 15Z",
};
const names = {
  p: "pawn",
  r: "rook",
  k: "king",
  q: "queen",
  b: "bishop",
  n: "knight",
};
let game,
  start,
  moves = [],
  timings = [],
  selected = "",
  flipped = false,
  pending = "",
  busy = false,
  retry;
const board = $("board");
const titles = {
  checkmate: "Checkmate",
  stalemate: "Stalemate",
  insufficient: "Draw",
  fivefold: "Draw",
  seventyFive: "Draw",
};
const reasons = {
  stalemate: "No legal moves remain.",
  insufficient: "Insufficient material.",
  fivefold: "Fivefold repetition.",
  seventyFive: "Seventy-five moves without a capture or pawn move.",
};
const files = "abcdefgh";
const color = (c) => (c === c.toUpperCase() ? "white" : "black");
const fmt = (n) =>
  n < 1000000
    ? (n / 1000).toFixed(2) + " µs"
    : (n / 1000000).toFixed(2) + " ms";

function paint(node, ch) {
  const white = color(ch) === "white";
  const fill = white ? "#fff8e3" : "#182642",
    stroke = white ? "#463222" : "#080f22";
  const path = parts[ch.toLowerCase()];
  // Only static paths from the supplied Senchess artwork.
  node.innerHTML =
    '<svg aria-hidden="true" viewBox="0 0 50 50" stroke-linejoin="round"><path d="' +
    path +
    '" stroke="#ffefcf" stroke-width="3"/><path d="' +
    path +
    '" fill="' +
    fill +
    '" stroke="' +
    stroke +
    '" stroke-width="1.6"/><path d="M15 38.7H35" stroke="' +
    (white ? "#a3773e" : "#edc17e") +
    '" stroke-width="1.5"/></svg>';
}
// Visual projection of a UCI move from the last server-supplied legal list.
// Never write game, history or engine timings until AWS confirms the move.
function preview(squares, uci) {
  const from = uci.slice(0, 2),
    to = uci.slice(2, 4);
  const piece = squares[from],
    kind = piece.toLowerCase();
  if (kind === "p" && from[0] !== to[0] && !squares[to]) {
    delete squares[to[0] + from[1]];
  }
  if (
    kind === "k" &&
    Math.abs(files.indexOf(from[0]) - files.indexOf(to[0])) === 2
  ) {
    const short = to[0] === "g";
    const rook = (short ? "h" : "a") + from[1];
    squares[(short ? "f" : "d") + from[1]] = squares[rook];
    delete squares[rook];
  }
  delete squares[from];
  squares[to] = uci[4]
    ? color(piece) === "white"
      ? uci[4].toUpperCase()
      : uci[4]
    : piece;
}
function draw() {
  if (!game) return;
  const focused = board.contains(document.activeElement)
    ? document.activeElement.dataset.s
    : null;
  const squares = {};
  game.fen
    .split(" ")[0]
    .split("/")
    .forEach((row, i) => {
      let f = 0;
      for (const c of row) {
        if (+c) f += +c;
        else squares[files[f++] + (8 - i)] = c;
      }
    });
  if (pending) preview(squares, pending);
  const turn = game.sideToMove === "white" ? "White" : "Black";
  $("turn").textContent = titles[game.status] || turn + " to move";
  const options =
    !pending && selected
      ? game.legal.filter((m) => m.startsWith(selected))
      : [];
  const info =
    game.status === "checkmate"
      ? (turn === "White" ? "Black" : "White") + " wins."
      : reasons[game.status];
  $("hint").textContent =
    info ||
    (game.claimable.length ? "Draw available. " : "") +
      (game.check ? "Check. " : "") +
      (selected
        ? selected +
          " → " +
          [...new Set(options.map((m) => m.slice(2, 4)))].join(", ")
        : "Select a piece to see its legal moves.");
  $("legal").textContent = pending ? "—" : game.legal.length;
  if (pending) {
    $("turn").textContent = "Confirming move…";
    $("hint").textContent = pending.slice(0, 2) + " → " + pending.slice(2);
    $("time").textContent = $("rtt").textContent = "—";
  }
  board.replaceChildren();
  for (let n = 0; n < 64; n++) {
    const i = flipped ? 63 - n : n,
      s = files[i % 8] + (8 - (i >> 3)),
      ch = squares[s];
    const node = document.createElement("button");
    node.type = "button";
    node.dataset.s = s;
    const target = options.some((m) => m.slice(2, 4) === s);
    node.className =
      "square" +
      (((i % 8) + (i >> 3)) % 2 ? " dark" : "") +
      ((pending || moves.at(-1))?.includes(s) ? " last" : "") +
      (!pending && selected === s ? " selected" : "") +
      (target ? (ch ? " target capture" : " target") : "") +
      (!pending &&
      game.check &&
      ch?.toLowerCase() === "k" &&
      color(ch) === game.sideToMove
        ? " danger"
        : "");
    node.setAttribute(
      "aria-label",
      s +
        (ch ? " " + color(ch) + " " + names[ch.toLowerCase()] : " empty") +
        (target ? " legal destination" : ""),
    );
    node.setAttribute("aria-pressed", String(!pending && s === selected));
    if (ch) paint(node, ch);
    if (n % 8 === 0)
      node.insertAdjacentHTML("beforeend", "<small>" + s[1] + "</small>");
    if (n >= 56)
      node.insertAdjacentHTML(
        "beforeend",
        '<small class="file">' + s[0] + "</small>",
      );
    node.onclick = () => select(s);
    node.tabIndex =
      s === (focused || selected || (flipped ? "e7" : "e2")) ? 0 : -1;
    board.append(node);
  }
  if (focused)
    board.querySelector('[tabindex="0"]').focus({ preventScroll: true });
}
board.onkeydown = (e) => {
  const delta = { ArrowLeft: -1, ArrowRight: 1, ArrowDown: 8, ArrowUp: -8 }[
    e.key
  ];
  if (e.key === "Escape") {
    selected = "";
    draw();
  }
  if (!delta) return;
  e.preventDefault();
  const nodes = [...board.children],
    next = nodes[nodes.indexOf(e.target) + delta];
  if (
    next &&
    (Math.abs(delta) === 8 || next.dataset.s[1] === e.target.dataset.s[1])
  ) {
    e.target.tabIndex = -1;
    next.tabIndex = 0;
    next.focus();
  }
};
function select(s) {
  if (busy || !game) return;
  const choices = selected
    ? game.legal.filter((m) => m.startsWith(selected + s))
    : [];
  if (choices.length === 1) return request(start, moves, choices[0]);
  if (choices.length > 1) {
    $("options").replaceChildren();
    for (const m of choices.reverse()) {
      const b = document.createElement("button");
      b.textContent = names[m[4]];
      b.onclick = () => {
        $("promote").close();
        request(start, moves, m);
      };
      $("options").append(b);
    }
    return $("promote").showModal();
  }
  selected = selected !== s && game.legal.some((m) => m.startsWith(s)) ? s : "";
  draw();
}
function historyView() {
  const list = $("moves");
  list.replaceChildren();
  const fields = start?.trim().split(/\s+/);
  const offset = fields?.[1] === "b" ? 1 : 0;
  const first = Number(fields?.[5] || 1);
  for (let i = -offset; i < game.san.length; i += 2) {
    if (!game.san.length) break;
    const row = document.createElement("div");
    row.className = "row";
    for (const value of [
      first + (i + offset) / 2,
      game.san[i] || "…",
      game.san[i + 1] || "",
    ]) {
      const span = document.createElement("span");
      span.textContent = value;
      const index = i + row.children.length - 1;
      if (row.children.length && timings[index]) {
        const time = document.createElement("em");
        time.textContent = fmt(timings[index].ns);
        span.append(time);
      }
      row.append(span);
    }
    list.append(row);
  }
  list.scrollTop = list.scrollHeight;
  const last = timings.at(-1);
  $("time").textContent = last ? fmt(last.ns) : "—";
  $("rtt").textContent = last ? last.ms.toFixed(0) + " ms" : "—";
}
async function request(fen, prefix, uci) {
  if (busy || (uci && !game?.legal.includes(uci))) return;
  busy = true;
  board.setAttribute("aria-busy", "true");
  $("failure").hidden = true;
  $("problem").textContent = "";
  const then = performance.now();
  try {
    const response = fetch("/v1/play", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ protocol: 1, fen, moves: prefix, uci }),
      signal: AbortSignal.timeout(8000),
    });
    if (uci) {
      pending = uci;
      draw();
    }
    const res = await response;
    const data = await res.json();
    const ms = performance.now() - then;
    if (data.code === "INVALID_FEN") {
      $("problem").textContent =
        "Invalid FEN. Check kings, turn, rights and counters.";
      return;
    }
    if (!res.ok) throw Error(data.code);
    $("fen").close();
    pending = "";
    game = data;
    start = fen;
    moves = uci ? [...prefix, uci] : [...prefix];
    timings = timings.slice(0, prefix.length);
    if (uci) timings.push({ ns: data.engineNs, ms });
    selected = "";
    $("connection").textContent = "Engine online";
    $("connection").className = "live";
    draw();
    historyView();
  } catch (e) {
    if (pending) {
      pending = "";
      draw();
      historyView();
    }
    retry = () => request(fen, prefix, uci);
    if ($("fen").open) {
      $("problem").textContent = "Could not load. Try again.";
      return;
    }
    $("connection").textContent = "Request failed";
    $("connection").className = "";
    $("failure").hidden = false;
    $("failure").firstElementChild.textContent =
      e.message === "LIMIT"
        ? "512 plies reached. Load this FEN to continue."
        : "Request failed. Board and times show the last accepted position.";
  } finally {
    busy = false;
    board.setAttribute("aria-busy", "false");
    $("undo").disabled = !moves.length;
  }
}
$("retry").onclick = () => retry();
$("undo").onclick = () => request(start, moves.slice(0, -1));
$("flip").onclick = () => {
  flipped = !flipped;
  draw();
};
$("position").onclick = () => {
  if (busy || !game) return;
  $("input").value = game.fen;
  $("problem").textContent = "";
  $("fen").showModal();
  $("input").select();
};
$("load").onsubmit = (e) => {
  e.preventDefault();
  request($("input").value.trim(), []);
};
$("new").onclick = () => {
  if (!busy) {
    if (moves.length || start) $("reset").showModal();
    else request(undefined, []);
  }
};
$("confirm").onclick = () => {
  $("reset").close();
  request(undefined, []);
};
document
  .querySelectorAll(".cancel")
  .forEach((b) => (b.onclick = () => b.closest("dialog").close()));
request(undefined, []);
