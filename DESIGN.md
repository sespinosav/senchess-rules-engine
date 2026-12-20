# Sanchess Rules Engine · Test board · 0.1

Play both sides and inspect the legal replies and processing time of any move. A board must be playable before the player reads a description.

## Choice

On 20 December 2026 we rendered the same e2 selection at 1366×850 and 390×844 in three compositions. A fresh reviewer chose L, with a full board on the left, turn and timing on the right. R separated the turn from the timing with an empty scoresheet. V put metrics first and clipped the starting ranks on desktop. L leaves a large empty scoresheet before the first move. Revisit if first-time players miss the move prompt or small laptops require scrolling to reach the pieces.

## Visual language

Use the supplied Senchess tower, king, piece paths, Cinzel wordmark, Spectral headings and DM Sans controls. Font licenses accompany the files. Preserve the project's private asset scope. See [tokens and layout](web/style.css). Navy surrounds the ivory and slate board. Gold marks selection and the latest move. Dots mark empty destinations and rings mark captures. The text above the board on mobile repeats the squares. Only the board changes orientation.

## Interaction

Use click, tap or arrow keys and Enter. Escape clears selection. Use a modal for promotion, FEN and reset. Keep feedback still. The last valid state survives a failed request. Retry the same branch. An independent Chromium review at 320×640 found ambiguity about stale timing during failure. The error now identifies the last accepted position and each accepted ply carries its own time. Test again with a physical phone and screen reader before accessibility certification. English only.

## 0.2 · Pending moves

Only preview a UCI move from the most recent legal list. The provisional board can be flipped. Show “Confirming move…” and blank timing fields during validation. Keep the last accepted history and disable further moves until the result arrives. Restore the last confirmed board on failure. At 320 px wide the interrupted castling, black en passant and underpromotion paths each recovered with one accepted move on retry.

## 0.3 · Live room and position editor

| Player task | Interaction and evidence of success | Recovery |
|---|---|---|
| Start | Open an untimed solo board on first visit. New game offers a mode, position editor and clock. A successful start replaces the previous session. | Cancel leaves the previous room unchanged. Switching after a successful start closes free play, aborts a waiting invitation or resigns an active match. |
| Set up | Select a piece, then a square. Eraser removes it. Clear empties the board, Standard restores the opening. The board has one tab stop and arrow navigation. Choose turn and castling rights. The FEN field tracks changes. | Edits reset en passant and move counters. Paste a complete FEN last to preserve those fields. Invalid input keeps the editor open. Clear stale warnings on edits. |
| Configure time | Show seconds for base, increments, periods and delays. Correspondence uses days. Advanced multistage settings accept JSON in ms. Black inherits White unless overridden. Highlight the active side and show both labels and balances. | Clock values derive from the server snapshot and a monotonic local timer. Sync at zero. Only the server declares a result. |
| Play online | Copy the private invitation from the waiting room. Black opens it in another session. Show waiting, whose turn, check, a pending draw and result explicitly. | Rebind the socket and fetch current state. Credentials stay in session storage for this tab. Losing those credentials can make a guest room inaccessible. |
| Inspect | API displays the last non-background command and response. Mask token and invite. The history separates Rust duration from round trip. | On rejection restore confirmed pieces and show the error. Reconcile stale ply and timeout with sync.request. |
| Finish | Keep the last position visible. Disable new moves. Show outcome and reason. Undo is restricted to untimed solo play. | Start a new session explicitly or reload to return to the opening once the previous room has ended. |

The desktop editor separates placement from settings. On narrow viewports actions remain reachable while scrolling. A fresh reviewer observed stale invalid-position warnings and a 64-stop editor in the first build. The revised build passed [editor regression tests](tests/editor.py) at widths 320, 390 and 1366, including arrows, Tab, invalid kings, clock switching, masked JSON and refresh recovery. Chromium emulation cannot certify physical-device or screen-reader behavior.

## 0.4 · Clock, audio and confirmation

Keep Clock and Sound visible next to the turn status, before the board on narrow screens. Clock opens a new session configuration with time presets and a per-color override. Show both active balances, including the increment in the Fischer summary. Paste FEN jumps directly to the editable field.

Animate the piece from source to destination without delaying submission. While the server decides, leave a gray translucent silhouette at the origin and render a muted destination over a gold square. The temporary origin is not announced as a real piece. Confirmation removes the silhouette and restores the piece color. Rollback restores the last confirmed state. A checked king has a red square, an exclamation mark and an accessible check label. Respect reduced motion. The Sound toggle persists locally. Synthesize short cues after confirmation, with distinct move, capture, castling, check, ending and rejection sounds.

The draw dialog lists only server-confirmed current and prospective rights. An intended declaration does not animate a move. A correct claim leaves the board unchanged. Test all three viewport widths with the feedback regression script.

## 0.5 · Review, setup and API

The supplied Free play screenshot shows Qh8# alongside a turn prompt. A board
redraw must preserve Checkmate and Black wins through flip, Escape and reload.
Keep Undo next to New game. Separate Finalize with a confirmation that names
the permanent loss of Undo. A failed or stale operation restores the last
acknowledged position. Starting another board never silently locks the old one.

The supplied laptop screenshot cuts off Start game. Pair mode, three native
radio choices with piece silhouettes, and position on the left with time
presets and side-specific fields on the right. On phones stack the groups with
a reachable action bar. Free play uses color for orientation. In invitations it
assigns the creator's seat. Keep gold selection, native focus and 44px actions.

API opens /doc in the same tab. A real example of Qh8# connects a miniature
board to the wire fields. Keep the last redacted exchange separate from the
owner tutorial. Use the current typography, inline original symbols and a
short linked index. Verify keyboard, retry, narrow reflow and contrast at
390×844, 1366×700 and 1876×951 in the site's single English theme.
