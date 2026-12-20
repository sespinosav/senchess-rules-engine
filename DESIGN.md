# Senchess free play · 0.1

Play both sides and inspect the legal replies and processing time of any move. A board must be playable before the player reads a description.

## Choice

On 20 December 2026 we rendered the same e2 selection at 1366×850 and 390×844 in three compositions. A fresh reviewer chose L, with a full board on the left, turn and timing on the right. R separated the turn from the timing with an empty scoresheet. V put metrics first and clipped the starting ranks on desktop. L leaves a large empty scoresheet before the first move. Revisit if first-time players miss the move prompt or small laptops require scrolling to reach the pieces.

## Visual language

Use the supplied Senchess tower, king, piece paths, Cinzel wordmark, Spectral headings and DM Sans controls. Font licenses accompany the files. Preserve the project's private asset scope. See [tokens and layout](web/style.css). Navy surrounds the ivory and slate board. Gold marks selection and the latest move. Dots mark empty destinations and rings mark captures. The text above the board on mobile repeats the squares. Only the board changes orientation.

## Interaction

Use click, tap or arrow keys and Enter. Escape clears selection. Use a modal for promotion, FEN and reset. Keep feedback still. The last valid state survives a failed request. Retry the same branch. An independent Chromium review at 320×640 found ambiguity about stale timing during failure. The error now identifies the last accepted position and each accepted ply carries its own time. Test again with a physical phone and screen reader before accessibility certification. English only.

## 0.2 · Pending moves

Only preview a UCI move from the most recent legal list. The provisional board can be flipped. Show “Confirming move…” and blank timing fields during validation. Keep the last accepted history and disable further moves until the result arrives. Restore the last confirmed board on failure. At 320 px wide the interrupted castling, black en passant and underpromotion paths each recovered with one accepted move on retry.
