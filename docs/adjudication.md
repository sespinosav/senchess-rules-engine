# Standard chess adjudication

The [FIDE Laws of Chess](https://handbook.fide.com/chapter/e012023) define when play ends. The API separates automatic outcomes, claims by the side to move and decisions that need evidence outside a digital position.

| Article | Behavior in 1.0 | Evidence and boundary |
|---|---|---|
| 1–3 | Standard board, legal moves, checks, king safety, castling, promotion and en passant | [Perft](../tests/rules.rs) and [reference comparison](../tests/differential.py). FEN checks structure and local legality. Arbitrary history before a supplied FEN is unavailable. |
| 4 | Only submitted UCI moves are binding. Selecting a piece in the UI is a preview. | Physical touch, adjustment and release require observation. A digital click is not evidence of a physical touch. |
| 5.1, 5.2 | Checkmate, resignation, stalemate, dead positions and draw agreement | Mate ends immediately. An agreement requires at least one move by each side. Resignation uses per-side mate feasibility. See limits below. |
| 6 | Clock settlement, running side, time controls and flag fall | [Clock tests](../tests/clocks.rs). The non-flagging side needs a possible mating sequence. An arbiter must resolve physical clock defects or incorrect initial settings. |
| 7–8 | Reject illegal submissions without committing them. Record UCI, SAN, timestamps and FEN. | Physical irregularities, restoring misplaced pieces, clock-button violations, scoresheet signatures and event-specific sanctions require an arbiter. |
| 9.1 | Offers remain until declined, the recipient plays or the game ends | The sender's own move does not cancel an offer. Touching a physical piece cannot be observed. |
| 9.2–9.3 | Current and prospective claims for repetition and fifty moves | [Protocol fixtures](../tests/adjudication.rs) and [live regression tests](../tests/claims.py). Repetition begins at the supplied root. |
| 9.4–9.5 | Atomic claim checks, incorrect claim penalty, binding declared move | The server samples the authoritative time before validation. The online adapter cannot infer over-the-board touch or deliberate misconduct. |
| 9.6 | Automatic fivefold repetition and 75 moves | Mate takes precedence on the 150th reversible ply. |
| 10–12 and appendices | The engine reports a winner, draw or termination reason | Competition points, fair play, accessibility arrangements, conduct, retrospective disputes, arbiter discretion and tournament regulations are outside the board evaluator. |

## A claim is different from a move

The referee builds `claim_moves` only from legal candidates. A pawn move or capture resets the halfmove counter. A reversible move with a starting counter of 99 can qualify under Article 9.3.1. For repetition, the candidate is applied on a copy. Rust compares the full normalized successor against earlier positions with the same side to move. It retains castling rights and en passant only when the latter can legally be used. Loss of castling rights makes prior repetitions unavailable but does not reset the fifty-move counter.

For a successful declaration, the room stops the clock at the sampled time, keeps the previous position, and records the draw. The declared move never enters the history. An incorrect formal declaration of a legal move commits that move and adds an applicable time penalty. A malformed, illegal, stale or unauthorized command is rejected before those effects. See [wire examples](contract.md#formal-draw-claims).

## When can neither side mate?

A position can be dead even with movable pieces. Conversely, two knights against a lone king can produce checkmate with cooperation. An inability to force a win does not establish a dead position. A tablebase draw under optimal play is insufficient evidence.

The [Rust implementation](../src/rules/dead.rs) uses three kinds of proof.

1. **Material.** Common bare-king, lone minor and same-color bishop cases terminate immediately. For flags and resignations, consider mating possibilities separately for the potential winner.
2. **Closed regions.** For mutually blocked pawn structures, first exclude breaks, captures, actionable en passant and castling. Compute a superset of reachable squares for each mobile piece with other mobile blockers removed. Abandon this proof if the pawns could become mobile. For each possible checked king square and opposing king location, ask whether the remaining exits could all be occupied. By Hall's matching condition, any subset of exits with fewer potential blockers than squares guarantees an escape. A failed proof leaves the position unresolved. This method draws on [Ambrona's 2022 paper on chess unwinnability](https://drops.dagstuhl.de/entities/document/10.4230/LIPIcs.FUN.2022.2).
3. **Legal continuations.** Follow legal successors, deduplicating normalized positions by full equality. Stop at a checkmate witness, a proven impossibility or a budget limit. Counters are excluded because this check asks about the existence of a legal sequence to mate. Automatic move-count and repetition rules are applied separately during actual replay.

Try these positions with the stateless endpoint. The first pair differs by one bishop.

| FEN | Observation |
|---|---|
| `8/1p3k2/pPp3p1/P1Pp1pPp/2bP1P1P/4BK2/8/8 w - - 0 1` | Dead despite mobile bishops. Based on position 1 in the paper. |
| `8/1p3k2/pPp3p1/P1Pp1pPp/2bP1P1P/4BK2/8/2B5 w - - 0 1` | A second bishop can obstruct an escape. Play continues. |
| `8/8/8/8/8/1k6/8/Kr6 w - - 0 1` | White's only legal reply would leave two kings. The current position is already dead. |
| `7k/8/8/8/8/8/8/4KNN1 w - - 0 1` | Two knights can deliver a cooperative mate. Play continues. |

The synchronous service uses quick proofs and a maximum of 4,096 visited positions for joint analysis and 16,384 for single-side analysis. Narrow checks with up to six evasions get extended analysis. An unresolved single-side query with at most six legal moves receives a second, unrestricted branching pass with a 2,048-state budget. It exits early on open branching positions. Unresolved boards keep playing. An unresolved flag or resignation is treated as a possible win for the other side. A rare dead position can therefore be missed. The Rust library also exposes `Position::mate_reachability(winner, limit)` for deeper offline checks. Pass None as winner for either side, Some(false) for White or Some(true) for Black. It returns Possible, Impossible or Unknown. A finite budget can return Unknown. An unbounded search can exhaust time or memory. The public API does not offer unbounded requests.

The signed game and demo accept one move per write. Repetition checkpoints contain only earlier positions in the current reversible segment. The 75-move rule bounds that segment. A 600-ply regression covers play beyond the old prefix limit. The stateless calculator still accepts at most 8 KiB per request. FEN checks include the minimum promotions needed for same-color bishops, impossible simultaneous checks and the preceding placement implied by en passant.

On resignation or flag fall, read `game.mate_evidence`. Values are `possible` for a witnessed mate, `impossible` for a proof of impossibility, or `unknown` for a cutoff. An unknown verdict is provisional. Consumers that require proof should hold the game in REVIEW and investigate before finalization. A stored game does not resolve human disputes automatically.

 These operational bounds, incomplete retrograde legality and human-only adjudication prevent a claim of universal FIDE coverage.
