const assert = require("node:assert/strict");
const fs = require("node:fs");
const engine = new WebAssembly.Instance(
  new WebAssembly.Module(fs.readFileSync("web/rules-1.wasm")),
).exports;
for (const [fen, uci, expected] of [
  ["2K5/7q/2k5/8/8/8/8/8 b - - 7 4", "h7h8", 1],
  ["2K5/7q/2k5/8/8/8/8/8 b - - 7 4", "h7b3", 0],
  ["7k/P7/8/8/8/8/8/7K w - - 0 1", "a7a8n", 1],
  ["k7/8/8/r4pPK/8/8/8/8 w - f6 0 1", "g5f6", 0],
  ["bad", "e2e4", -1],
]) {
  const input = Buffer.from(fen + "\n" + uci);
  new Uint8Array(engine.memory.buffer, engine.input(), input.length).set(input);
  assert.equal(engine.legal(input.length), expected);
}
assert.equal(engine.legal(135), -1);
