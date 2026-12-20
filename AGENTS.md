<!-- santiagos-factory:start -->
## Santiago's Factory

Read .factory/guide.md before work. Select the current workflow with `python3 .factory/run.py plan --help`. Preserve project constraints and verify the actual user outcome.
<!-- santiagos-factory:end -->

## Senchess Rules boundary

The Rust library is a chess referee. It validates positions, lists legal moves, applies caller-supplied moves and determines checks, results and clocks. Preserve this behavior for every caller. Never couple the library to identities, opponent type, rankings, search, move selection, models or AWS. The test board and transport adapters can exercise the library. They must never choose a move or start an opponent service. Treat named opponents in benchmarks and planning documents as references only.
