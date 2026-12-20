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
  retry,
  illegalTimer;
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
  clearTimeout(illegalTimer);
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
  const origin = pending.slice(0, 2),
    destination = pending.slice(2, 4);
  const shadow = squares[origin];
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
  if (room && !pending) outcome(room);
  // Keep focus and vector artwork on unchanged squares between frames.
  for (let n = 0; n < 64; n++) {
    const i = flipped ? 63 - n : n,
      s = files[i % 8] + (8 - (i >> 3)),
      ch = squares[s];
    const node = board.children[n] || document.createElement("button");
    const changed = node.dataset.s !== s;
    if (changed) {
      node.type = "button";
      node.dataset.s = s;
      node.onclick = () => select(s);
    }
    const target = options.some((m) => m.slice(2, 4) === s);
    node.className =
      "square" +
      (((i % 8) + (i >> 3)) % 2 ? " dark" : "") +
      ((pending || moves.at(-1))?.includes(s) ? " last" : "") +
      (pending && s === origin ? " departing" : "") +
      (pending && s === destination ? " arriving" : "") +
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
        (target ? " legal destination" : "") +
        (node.classList.contains("danger") ? " in check" : ""),
    );
    node.setAttribute("aria-pressed", String(!pending && s === selected));
    const artwork = (s === origin ? shadow : ch) || "";
    if (changed || node.dataset.art !== artwork) {
      node.replaceChildren();
      node.dataset.art = artwork;
      if (artwork) paint(node, artwork);
      if (n % 8 === 0)
        node.insertAdjacentHTML("beforeend", "<small>" + s[1] + "</small>");
      if (n >= 56)
        node.insertAdjacentHTML(
          "beforeend",
          '<small class="file">' + s[0] + "</small>",
        );
    }
    node.tabIndex =
      s === (focused || selected || (flipped ? "e7" : "e2")) ? 0 : -1;
    if (!node.parentNode) board.append(node);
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
  if (busy || !game || isOver(room) || !game.legal.length) return;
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
  const movable = game.legal.some((m) => m.startsWith(s));
  const target = board.querySelector('[data-s="' + s + '"]');
  if (selected !== s && !movable && (selected || target.querySelector("svg"))) {
    clearTimeout(illegalTimer);
    board.querySelector(".illegal")?.classList.remove("illegal");
    target.classList.add("illegal");
    feedback.play("error");
    $("hint").textContent = selected
      ? "Illegal move · " + selected + " → " + s + ". Try a marked square."
      : "You can’t move that piece. Select a different one.";
    illegalTimer = setTimeout(() => {
      if (target.isConnected) draw();
    }, 1100);
    return;
  }
  selected = selected !== s && movable ? s : "";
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
  $("rtt").textContent = last?.ms != null ? last.ms.toFixed(0) + " ms" : "—";
}
const standard = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";
const isOver = (g) => ["REVIEW", "FINISHED", "ABORTED"].includes(g?.status);
let room,
  seat = {},
  invite,
  custom,
  anchor = 0,
  socket,
  refreshTimer,
  lastSync = 0;
function snapshot(obj) {
  return JSON.stringify(
    obj,
    (k, v) => (["token", "invite"].includes(k) ? "[private]" : v),
    2,
  );
}

function payload(type, fields = {}) {
  return {
    protocol: 1,
    type,
    ...seat,
    game_id: room?.game_id,
    ...(type === "sync.request" ? {} : { revision: room.revision }),
    ...fields,
  };
}
async function post(q) {
  const res = await fetch("/v1/play", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(q),
    signal: AbortSignal.timeout(12500),
  });
  const data = await res.json();
  if (q.type !== "sync.request" || data.code) {
    try {
      sessionStorage.setItem(
        "example",
        snapshot({ request: q, response: data }),
      );
    } catch {
      /* Storage is optional for the inspector. */
    }
  }
  if (!res.ok || data.code) throw Error(data.code || "UNAVAILABLE");
  return data;
}
function controls() {
  const g = room,
    b = g.board,
    done = isOver(g),
    waiting = g.status === "WAITING_FOR_OPPONENT",
    pvp = g.mode !== "free_play";
  const mine = g.players.white.actor_id === seat.actor_id ? "w" : "b";
  const can = g.mode === "free_play" || mine === b.turn;
  if (done || waiting || !can) game.legal = [];
  $("modeLabel").textContent =
    {
      free_play: "Free play",
      pve: "External seat",
      pvp: "Online",
    }[g.mode] +
    " · " +
    (g.clock ? g.time_control.type.replaceAll("_", " ") : "Untimed");
  const tc = g.time_control;
  function clockText(config) {
    if (tc.type !== "fischer") return tc.type.replaceAll("_", " ");
    return (
      (config.initial_ms % 60000 === 0
        ? config.initial_ms / 60000
        : fmtClock(config.initial_ms)) +
      " + " +
      (config.increment_ms || 0) / 1000
    );
  }
  const left = clockText(tc.white_config),
    right = clockText(tc.black_config);
  $("clockLabel").textContent = g.clock
    ? left === right
      ? left
      : "Custom"
    : "Untimed";
  $("clockSetup").title = g.clock
    ? "White " + left + " · Black " + right
    : "Start with a clock";
  for (const c of ["white", "black"]) {
    const el = $(c + "Time");
    el.parentElement.title = c + " · " + clockText(tc[c + "_config"]);
  }
  $("share").hidden = !waiting || !invite;
  $("clocks").hidden = !g.clock;
  $("resign").hidden = done || waiting || g.mode === "free_play";
  $("offer").hidden = !pvp || done || waiting || !!g.draw_offer;
  $("accept").hidden = $("decline").hidden =
    !g.draw_offer || g.draw_offer.offered_by === mine;
  $("accept").disabled = b.ply < 2;
  $("claim").hidden =
    done ||
    waiting ||
    (!b.claimable.length && !Object.keys(b.claim_moves || {}).length) ||
    !can;
  $("undo").disabled = g.finalized || pvp || !moves.length;
  $("finalize").hidden =
    !!g.finalized ||
    (pvp ? !done || mine !== g.creator_color[0] : !done && !moves.length);
  draw();
  historyView();
  tick();
}
function outcome(g) {
  const mine = g.players.white.actor_id === seat.actor_id ? "w" : "b";
  const locked = g.finalized ? " · Finalized" : "";
  if (g.status === "WAITING_FOR_OPPONENT") {
    $("turn").textContent =
      "Waiting for " + (g.creator_color === "black" ? "White" : "Black");
    $("hint").textContent = "Copy the invitation and send it to your opponent.";
  } else if (isOver(g)) {
    const winner = g.result.winner,
      mate = g.result.reason === "checkmate";
    const win =
      winner && winner !== "draw"
        ? winner[0].toUpperCase() + winner.slice(1) + " wins"
        : "";
    $("turn").textContent = mate
      ? "Checkmate"
      : winner === "draw"
        ? "Draw"
        : win || "Game ended";
    $("hint").textContent =
      (mate ? win : g.result.reason.replaceAll("_", " ")) + locked;
  } else if (g.mode !== "free_play" && mine !== g.board.turn)
    $("hint").textContent = "Waiting for your opponent.";
  if (g.draw_offer)
    $("hint").textContent =
      g.draw_offer.offered_by === mine
        ? "Draw offered."
        : "Your opponent offers a draw.";
}
function apply(data, ms) {
  const previous = room;
  if ($("drawClaim").open && data.game.board.ply !== room?.board.ply)
    $("drawClaim").close();
  room = data.game;
  const b = room.board;
  anchor = data.server_time - performance.now();
  if (data.token) seat = { actor_id: data.actor_id, token: data.token };
  if (data.invite) invite = data.invite;
  if (previous?.game_id !== room.game_id)
    flipped =
      room.mode === "free_play"
        ? room.creator_color === "black"
        : room.players.black.actor_id === seat.actor_id;
  sessionStorage.setItem(
    "senchess",
    JSON.stringify({ ...seat, game_id: room.game_id, invite }),
  );
  game = {
    fen: b.fen,
    legal: [...b.legal_moves],
    san: b.moves_san,
    check: b.in_check,
    sideToMove: b.turn === "w" ? "white" : "black",
    claimable: b.claimable,
    status: b.status || room.result.reason || "playing",
  };
  start = room.initial_fen;
  moves = b.moves_uci;
  timings = room.move_telemetry.map((m, i) => ({
    ns: m.engine_ns,
    ms: i === b.ply - 1 && ms != null ? ms : timings[i]?.ms,
  }));
  pending = selected = "";
  $("connection").textContent = "Engine online";
  $("connection").className = "live";
  controls();
  if (previous?.game_id === room.game_id) {
    if (b.ply > previous.board.ply) feedback.confirm(b, isOver(room));
    else if (!isOver(previous) && isOver(room)) feedback.play("end");
  }
  if (data.claim_rejected)
    $("hint").textContent =
      "Claim rejected. Opponent received " +
      data.penalty_ms / 1000 +
      " seconds.";
}
const explanation = {
  INVALID_INITIAL_FEN:
    "Invalid FEN. Check kings, pawns, castling and en passant. A new game needs a playable position.",
  INVALID_TIME_CONTROL: "Check both clock configurations.",
  OUT_OF_TURN: "Wait for your turn.",
  CLOCK_EXPIRED: "Time expired.",
  STALE_REVISION: "This game changed. Refreshing the board.",
  GAME_IN_REVIEW: "Review the result or undo the last move.",
  RATE_LIMITED: "Too many requests. Wait a moment and retry.",
  STALE_PLY: "The board changed. Refreshing the position.",
  UNAUTHORIZED_ACTOR: "This seat or invitation is invalid.",
  ROOM_FULL: "Both seats are taken.",
  GAME_ALREADY_FINISHED: "Game already ended.",
  INVALID_ACTION: "That action is unavailable.",
  LIMIT: "Request too large. Send one move at a time.",
};
async function command(q) {
  if (busy) return;
  busy = true;
  board.setAttribute("aria-busy", "true");
  $("failure").hidden = true;
  $("problem").textContent = $("startError").textContent = "";
  const then = performance.now();
  try {
    const response = post(q);
    if (q.uci) {
      pending = q.uci;
      draw();
      feedback.travel(q.uci, flipped);
    }
    const data = await response;
    if (["game.create", "game.join"].includes(q.type)) {
      socket?.close();
      socket = null;
      timings = [];
      invite = null;
    }
    $("fen").close();
    $("reset").close();
    apply(data, q.uci ? performance.now() - then : null);
    if (["game.create", "game.join"].includes(q.type)) connect();
  } catch (err) {
    if (pending) feedback.play("error");
    pending = "";
    if (room) controls();
    const msg =
      explanation[err.message] ||
      "Request failed. Your last confirmed position is unchanged.";
    if ($("fen").open) {
      const w = cells.indexOf("K"),
        b = cells.indexOf("k");
      $("problem").textContent =
        err.message === "INVALID_INITIAL_FEN" &&
        w >= 0 &&
        b >= 0 &&
        Math.abs((w % 8) - (b % 8)) <= 1 &&
        Math.abs((w >> 3) - (b >> 3)) <= 1
          ? "Invalid FEN. Kings cannot be adjacent."
          : msg;
      return;
    }
    if ($("reset").open) {
      $("startError").textContent = msg;
      return;
    }
    $("failure").hidden = false;
    $("failure").firstElementChild.textContent = msg;
    retry = () => command(q);
    if (
      [
        "STALE_REVISION",
        "GAME_IN_REVIEW",
        "STALE_PLY",
        "CLOCK_EXPIRED",
        "GAME_ALREADY_FINISHED",
      ].includes(err.message)
    )
      setTimeout(sync, 20);
  } finally {
    busy = false;
    board.setAttribute("aria-busy", "false");
  }
}
// Verify the preview locally when WebAssembly is ready. AWS owns the revision.
let localRules;
Promise.resolve()
  .then(() => WebAssembly.instantiateStreaming(fetch("/rules-1.wasm")))
  .then(({ instance }) => {
    localRules = instance.exports;
    board.dataset.validator = "wasm";
  })
  .catch(() => {
    board.dataset.validator = "server";
  });
function localLegal(fen, uci) {
  if (!localRules) return true;
  try {
    const bytes = new TextEncoder().encode(fen + "\n" + uci);
    if (bytes.length > 134) return false;
    new Uint8Array(
      localRules.memory.buffer,
      localRules.input(),
      bytes.length,
    ).set(bytes);
    return localRules.legal(bytes.length) === 1;
  } catch {
    localRules = undefined;
    board.dataset.validator = "server";
    return true;
  }
}
function request(fen, prefix, uci) {
  if (game && !localLegal(game.fen, uci)) {
    feedback.play("error");
    $("failure").hidden = false;
    $("failure").firstElementChild.textContent =
      "Position changed. Refreshing the board.";
    return sync();
  }
  if (game?.legal.includes(uci))
    return command(
      payload("move.submit", {
        ply: moves.length,
        uci,
        client_sent_at: Date.now(),
      }),
    );
}
function action(name) {
  return command(payload("game.action", { action: name }));
}
function create(
  fen,
  mode = "free_play",
  time_control = { type: "unlimited" },
  creator_color = "white",
) {
  return command({
    protocol: 1,
    type: "game.create",
    mode,
    initial_fen: fen,
    creator_color,
    time_control,
  });
}
function connect() {
  if (!room || room.finalized || room.mode === "free_play") return;
  const ws = (socket = new WebSocket(
    "wss://4tfufg45ud.execute-api.us-east-1.amazonaws.com/live",
  ));
  ws.onopen = () => {
    if (socket === ws) ws.send(JSON.stringify(payload("sync.request")));
  };
  ws.onmessage = (e) => {
    if (socket !== ws) return;
    const d = JSON.parse(e.data);
    if (busy || d.telemetry_omitted) {
      setTimeout(sync, 400);
      return;
    }
    if (
      d.game?.game_id === room.game_id &&
      d.game.updated_at >= room.updated_at &&
      !room.finalized
    )
      apply(d);
  };
  ws.onclose = () => {
    if (ws === socket && !room.finalized)
      setTimeout(() => {
        if (ws === socket) connect();
      }, 3000);
  };
}
async function sync() {
  if (!room || busy || room.finalized) return;
  const current = room;
  lastSync = performance.now();
  try {
    const d = await post(payload("sync.request"));
    if (!busy && room === current && d.game.updated_at >= room.updated_at)
      apply(d);
  } catch {
    if (!navigator.onLine) $("connection").textContent = "Offline";
  }
}
function fmtClock(ms) {
  const sec = Math.max(0, Math.ceil(ms / 1000)),
    pad = (n) => String(n).padStart(2, "0");
  return (
    (sec >= 86400 ? Math.floor(sec / 86400) + "d " : "") +
    (sec >= 3600 ? pad(Math.floor(sec / 3600) % 24) + ":" : "") +
    pad(Math.floor(sec / 60) % 60) +
    ":" +
    pad(sec % 60)
  );
}
function tick() {
  if (!room?.clock) return;
  const t = room.clock;
  for (const c of ["white", "black"]) {
    const run = t.running_for === c[0];
    const elapsed = run
      ? Math.max(
          0,
          performance.now() +
            anchor -
            t.last_move_at -
            t.active_delay_remaining_ms,
        )
      : 0;
    const cfg = room.time_control[c + "_config"];
    let left = t[c + "_ms"] - elapsed,
      extra = "";
    if (room.time_control.type === "byoyomi" && left <= 0) {
      const n = t[c + "_byoyomi_periods"] - Math.floor(-left / cfg.period_ms);
      left = n > 0 ? cfg.period_ms - (-left % cfg.period_ms) : 0;
      extra = " ×" + Math.max(0, n);
    }
    const el = $(c + "Time");
    el.textContent = fmtClock(left) + extra;
    el.parentElement.className = run
      ? left < 10000
        ? "active urgent"
        : "active"
      : "";
    if (run && left <= 0 && performance.now() - lastSync > 1200) sync();
  }
}
setInterval(tick, 200);
setInterval(() => {
  if (
    room &&
    !room.finalized &&
    !document.hidden &&
    room.mode !== "free_play" &&
    socket?.readyState !== 1
  )
    sync();
}, 3500);
window.addEventListener("online", sync);
$("retry").onclick = () => retry?.();
paint($("whitePiece"), "K");
paint($("blackPiece"), "k");
$("mode").onchange = () => {
  const solo = $("mode").value === "free_play";
  $("sideTitle").textContent = solo ? "Board perspective" : "Play as";
  $("sideHelp").textContent = solo
    ? "Move both sides. Your color starts at the bottom."
    : "Your friend takes the other color. White moves first from the standard position.";
};
$("finalize").onclick = () => {
  if (busy) return;
  const q = payload("game.finalize");
  $("lockNow").onclick = () => {
    $("lock").close();
    command(q);
  };
  $("lock").showModal();
};
$("undo").onclick = () => action("takeback_request");
$("flip").onclick = () => {
  flipped = !flipped;
  if (!pending && room) controls();
  else draw();
};
$("share").onclick = async () => {
  const url = location.origin + "/#join=" + room.game_id + "." + invite;
  try {
    await navigator.clipboard.writeText(url);
    $("share").textContent = "Invitation copied";
  } catch {
    prompt("Invitation link", url);
  }
};
$("resign").onclick = () => {
  if (confirm("Resign this game?")) action("resign");
};
for (const [button, name] of Object.entries({
  offer: "offer_draw",
  accept: "accept_draw",
  decline: "decline_draw",
}))
  $(button).onclick = () => action(name);
$("claim").onclick = () => {
  if (busy) return;
  const b = room.board;
  const box = $("claimOptions");
  box.replaceChildren();
  for (const [uci, reasons] of [
    ["", b.claimable],
    ...Object.entries(b.claim_moves || {}),
  ]) {
    if (!reasons.length) continue;
    const btn = document.createElement("button");
    btn.textContent =
      (uci ? "Declare " + uci : "Current position") +
      " · " +
      reasons
        .map((r) => (r === "threefold" ? "Threefold repetition" : "50 moves"))
        .join(" / ");
    const q = payload("game.action", {
      action: "claim_draw",
      ply: b.ply,
      intended_uci: uci || undefined,
    });
    btn.onclick = () => {
      $("drawClaim").close();
      command(q);
    };
    box.append(btn);
  }
  $("drawClaim").showModal();
};
$("clockSetup").onclick = () => {
  if (busy) return;
  settings(
    room && !isOver(room) && (moves.length || room.is_custom_fen)
      ? game.fen
      : undefined,
  );
  $("clockType").focus();
};
function markPreset(seconds) {
  for (const btn of $("presets").children)
    btn.setAttribute(
      "aria-pressed",
      String(Number(btn.dataset.clock) === seconds),
    );
}
markPreset(0);
$("configs").oninput = () => markPreset(null);
for (const btn of $("presets").children)
  btn.onclick = () => {
    const seconds = Number(btn.dataset.clock);
    $("clockType").value =
      seconds === 0
        ? "unlimited"
        : seconds === 600
          ? "sudden_death"
          : "fischer";
    $("clockType").onchange();
    markPreset(seconds);
    if (seconds) $("winitial_ms").value = seconds;
    if ($("wincrement_ms")) $("wincrement_ms").value = seconds === 180 ? 2 : 3;
  };
$("new").onclick = () => settings();
function settings(fen) {
  custom = fen;
  $("origin").textContent = fen
    ? "Custom starting position"
    : "Standard starting position";
  $("startError").textContent = "";
  $("reset").showModal();
}
$("confirm").onclick = () => {
  try {
    const kind = $("clockType").value,
      tc = { type: kind };
    if (kind !== "unlimited") {
      tc.white_config = config("w");
      if ($("different").checked) tc.black_config = config("b");
    }
    create(
      custom,
      $("mode").value,
      tc,
      document.querySelector("input[name=color]:checked").value,
    );
  } catch {
    $("startError").textContent = "Check your clock values and stage JSON.";
  }
};
const fields = {
  sudden_death: ["initial_ms"],
  fischer: ["initial_ms", "increment_ms"],
  bronstein: ["initial_ms", "delay_ms"],
  simple_delay: ["initial_ms", "delay_ms"],
  byoyomi: ["initial_ms", "periods", "period_ms"],
  correspondence: ["days_per_move"],
  multistage: ["stages"],
};
const labels = {
  initial_ms: ["Base · seconds", 300],
  increment_ms: ["Bonus · seconds", 3],
  delay_ms: ["Delay · seconds", 5],
  periods: ["Periods", 3],
  period_ms: ["Period · seconds", 30],
  days_per_move: ["Days per move", 1],
};
function config(prefix) {
  const out = {};
  for (const k of fields[$("clockType").value]) {
    const v = $(prefix + k).value;
    if (v.trim() === "") throw Error();
    out[k] =
      k === "stages"
        ? JSON.parse(v)
        : Number(v) * (k.endsWith("_ms") ? 1000 : 1);
  }
  return out;
}
$("clockType").onchange = () => {
  const box = $("configs");
  box.replaceChildren();
  const keys = fields[$("clockType").value];
  markPreset(keys ? null : 0);
  $("untimedHelp").hidden = !!keys;
  if (!keys) return;
  for (const c of ["w", "b"]) {
    const f = document.createElement("fieldset");
    f.id = c + "Fields";
    f.innerHTML = "<legend>" + (c === "w" ? "White" : "Black") + "</legend>";
    for (const k of keys) {
      const l = document.createElement("label");
      if (k === "stages")
        l.innerHTML =
          'Stages · milliseconds<textarea rows="5" id="' +
          c +
          k +
          '">[{"moves":40,"initial_ms":5400000,"increment_ms":30000},{"moves":null,"initial_ms":1800000,"increment_ms":30000}]</textarea>';
      else
        l.innerHTML =
          labels[k][0] +
          '<input type="number" min="0" id="' +
          c +
          k +
          '" value="' +
          labels[k][1] +
          '">';
      f.append(l);
    }
    if (c === "b") f.hidden = true;
    box.append(f);
    if (c === "w")
      box.insertAdjacentHTML(
        "beforeend",
        '<label><input id="different" type="checkbox"> Different clock for Black</label>',
      );
  }
  $("different").onchange = () => {
    $("bFields").hidden = !$("different").checked;
  };
};
document
  .querySelectorAll(".cancel")
  .forEach((b) => (b.onclick = () => b.closest("dialog").close()));
let cells = [],
  tool = "P";
let editorFocus = 0;
function updateEditor() {
  $("editor").replaceChildren();
  for (let i = 0; i < 64; i++) {
    const c = cells[i],
      b = document.createElement("button");
    b.type = "button";
    b.className = "square" + (((i % 8) + (i >> 3)) % 2 ? " dark" : "");
    b.setAttribute(
      "aria-label",
      files[i % 8] +
        (8 - (i >> 3)) +
        " " +
        (c ? color(c) + " " + names[c.toLowerCase()] : "empty"),
    );
    if (c) paint(b, c);
    if (i % 8 === 0)
      b.insertAdjacentHTML(
        "beforeend",
        "<small>" + (8 - (i >> 3)) + "</small>",
      );
    if (i >= 56)
      b.insertAdjacentHTML(
        "beforeend",
        '<small class="file">' + files[i % 8] + "</small>",
      );
    b.tabIndex = i === editorFocus ? 0 : -1;
    b.onfocus = () => {
      $("editor").children[editorFocus].tabIndex = -1;
      editorFocus = i;
      b.tabIndex = 0;
    };
    b.onkeydown = (e) => {
      const offset = {
        ArrowUp: -8,
        ArrowDown: 8,
        ArrowLeft: -1,
        ArrowRight: 1,
      }[e.key];
      if (!offset) return;
      e.preventDefault();
      if ((offset === -1 && i % 8 === 0) || (offset === 1 && i % 8 === 7))
        return;
      $("editor").children[i + offset]?.focus();
    };
    b.onclick = () => {
      cells[i] = tool;
      for (const k of "KQkq")
        if (!castlePossible(k)) $("castle" + k).checked = false;
      writeFen();
      updateEditor();
      $("editor").children[i].focus();
    };
    $("editor").append(b);
  }
}
function castlePossible(k) {
  const home = k === k.toLowerCase() ? 0 : 56;
  return (
    cells[home + 4] === (home ? "K" : "k") &&
    cells[home + (k.toLowerCase() === "k" ? 7 : 0)] === (home ? "R" : "r")
  );
}
function writeFen() {
  $("problem").textContent = "";
  const ranks = [];
  for (let i = 0; i < 64; i += 8)
    ranks.push(
      cells
        .slice(i, i + 8)
        .map((c) => c || "1")
        .join("")
        .replace(/1+/g, (v) => String(v.length)),
    );
  const rights =
    [..."KQkq"].filter((k) => $("castle" + k).checked).join("") || "-";
  $("input").value =
    ranks.join("/") + " " + $("side").value + " " + rights + " - 0 1";
}
function readFen(fen) {
  $("problem").textContent = "";
  const [pos, turn, rights] = fen.trim().split(/\s+/);
  const rows = pos
    .split("/")
    .map((row) => row.replace(/[1-8]/g, (n) => ".".repeat(+n)));
  if (
    rows.length !== 8 ||
    rows.some((r) => r.length !== 8 || /[^prnbqk.]/i.test(r))
  )
    return;
  cells = [...rows.join("")].map((ch) => (ch === "." ? "" : ch));
  $("side").value = turn === "b" ? "b" : "w";
  for (const k of "KQkq") $("castle" + k).checked = !!rights?.includes(k);
  updateEditor();
}
for (const k of "KQkq") {
  const l = document.createElement("label");
  l.innerHTML = '<input type="checkbox" id="castle' + k + '"> ' + k;
  l.title =
    (k === k.toUpperCase() ? "White " : "Black ") +
    (k.toLowerCase() === "k" ? "kingside" : "queenside");
  $("rights").append(l);
  $("castle" + k).onchange = writeFen;
}
$("side").onchange = writeFen;
function chooseTool(c) {
  tool = c;
  for (const b of [...$("palette").children, $("erase")]) {
    const focus = (b.dataset.piece || "") === c;
    b.classList.toggle("selected", focus);
    b.setAttribute("aria-pressed", focus);
  }
}
for (const c of "KQRBNPkqrbnp") {
  const b = document.createElement("button");
  b.type = "button";
  b.dataset.piece = c;
  b.className = "square";
  b.setAttribute(
    "aria-label",
    "Place " + color(c) + " " + names[c.toLowerCase()],
  );
  paint(b, c);
  b.onclick = () => chooseTool(c);
  $("palette").append(b);
}
$("erase").onclick = () => chooseTool("");
$("clear").onclick = () => {
  cells = Array(64).fill("");
  for (const k of "KQkq") $("castle" + k).checked = false;
  writeFen();
  updateEditor();
};
$("standard").onclick = () => {
  readFen(standard);
  $("input").value = standard;
};
$("input").oninput = () => readFen($("input").value);
$("customize").onclick = () => {
  $("reset").close();
  $("position").click();
  if (custom) {
    $("input").value = custom;
    readFen(custom);
  } else $("standard").click();
  $("startAs").value = "settings";
};
$("pasteFen").onclick = () => {
  $("input").focus();
  $("input").select();
  $("input").scrollIntoView({ block: "center" });
};
$("position").onclick = () => {
  editorFocus = 0;
  $("leaving").textContent =
    room && room.mode !== "free_play" && !isOver(room)
      ? "Starting a new game leaves your current match."
      : "";
  if (busy) return;
  $("input").value = game?.fen || standard;
  $("problem").textContent = "";
  $("startAs").value = "free";
  readFen($("input").value);
  chooseTool("P");
  $("fen").showModal();
};
$("load").onsubmit = (e) => {
  e.preventDefault();
  const fen = $("input").value.trim();
  if ($("startAs").value === "settings") {
    $("fen").close();
    settings(fen);
  } else create(fen);
};
async function boot() {
  const join = new URLSearchParams(location.hash.slice(1)).get("join");
  if (join) {
    const [game_id, invite] = join.split(".");
    history.replaceState(null, "", location.pathname);
    await command({ protocol: 1, type: "game.join", game_id, invite });

    return;
  }
  const previous = JSON.parse(sessionStorage.getItem("senchess") || "null");
  if (previous) {
    const { game_id, actor_id, token } = previous;
    seat = { actor_id, token };
    invite = previous.invite;
    try {
      const d = await post({
        protocol: 1,
        type: "sync.request",
        game_id,
        ...seat,
      });
      apply(d);
      connect();
      return;
    } catch (err) {
      if (!["GAME_NOT_ACTIVE", "UNAUTHORIZED_ACTOR"].includes(err.message)) {
        $("failure").hidden = false;
        $("failure").firstElementChild.textContent =
          "Could not load your game. Retry to reconnect.";
        retry = () => location.reload();
        return;
      }
      sessionStorage.removeItem("senchess");
    }
  }
  await create();
}
boot();
