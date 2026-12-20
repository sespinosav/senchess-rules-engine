//! Article 5.2.2 is about the existence of *any* legal path to mate.
//! Both sides can cooperate. No evaluations, preferences or moves are returned.
use super::{MASK, Move, Position, bit, squares};
use std::collections::{HashSet, VecDeque};

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Reachability {
    Possible,
    Impossible,
    Unknown,
}

// Hall's condition on at most eight exits. If some subset has fewer
// potential blockers than exits, even cooperative play cannot seal it.
fn can_block(exits: u64, defenders: &[u64]) -> bool {
    let mut subset = exits;
    while subset != 0 {
        if defenders.iter().filter(|mask| **mask & subset != 0).count()
            < subset.count_ones() as usize
        {
            return false;
        }
        subset = (subset - 1) & exits;
    }
    true
}

impl Position {
    // Every pawn must be blocked by another stationary pawn. Relax the other
    // pieces' movement by ignoring all mobile blockers. This overestimates
    // reach, so a failed separation test never proves the position live.
    fn sealed(&self, legal: &[Move], winner: Option<bool>) -> bool {
        let b = &self.bb;
        let pawns = b[0] | b[6];
        if pawns == 0
            || self.rights != 0
            || (b[0] << 8 | b[6] >> 8) & !pawns != 0
            || self.key(legal).ep.is_some()
        {
            return false;
        }
        let attacks = [0, 1].map(|s| squares(b[6 * s]).fold(0, |a, i| a | MASK[i][6 + s]));
        if attacks[0] & b[6] != 0 || attacks[1] & b[0] != 0 {
            return false;
        }
        let mut kings = [0; 2];
        let mut mobile = [0; 2];
        let mut defenders = [Vec::new(), Vec::new()];
        for s in 0..2 {
            let enemy = b[6 * (1 - s)];
            for kind in 1..=5 {
                for origin in squares(b[6 * s + kind]) {
                    let mut reach = bit(origin);
                    let mut frontier = reach;
                    while frontier != 0 {
                        let mut targets = 0;
                        for i in squares(frontier) {
                            // Sliding paths are chains of adjacent steps along their
                            // permitted directions. Allowing turns is conservative.
                            let m = &MASK[i];
                            targets |= match kind {
                                1 => m[4],
                                2 => m[5] & (m[2] | m[3]),
                                3 => m[5] & (m[0] | m[1]),
                                _ => m[5],
                            };
                        }
                        if kind == 5 {
                            targets &= !attacks[1 - s];
                        }
                        if targets & enemy != 0 {
                            return false;
                        }
                        frontier = targets & !pawns & !reach;
                        reach |= frontier;
                    }
                    if kind == 5 {
                        kings[s] = reach;
                    } else {
                        if reach & attacks[1 - s] != 0 {
                            return false;
                        }
                        mobile[s] |= reach;
                        defenders[s].push(reach);
                    }
                }
            }
        }
        // A mate needs a check and no escape. Grant every mobile piece all
        // its reachable squares at once, including as possible blockers.
        // Even in this relaxation the other king must occupy a single square.
        for s in 0..2 {
            if winner.is_some_and(|w| usize::from(w) != s) {
                continue;
            }
            let danger = mobile[s] | attacks[s];
            for i in squares(kings[1 - s] & danger) {
                let exits = MASK[i][5] & !(pawns | danger);
                for k in squares(kings[s] & !(MASK[i][5] | bit(i))) {
                    if can_block(exits & !MASK[k][5], &defenders[1 - s]) {
                        return false;
                    }
                }
            }
        }
        true
    }

    fn lacks_material(&self, winner: Option<bool>) -> bool {
        match winner {
            Some(black) => !self.has_mating_material(black),
            None => !self.has_mating_material(false) && !self.has_mating_material(true),
        }
    }

    /// Exact cooperative reachability with an optional bound on visited states.
    /// None for the winner asks whether either side can mate. Only offline
    /// callers should omit the state bound. A budget miss never awards a draw.
    pub fn mate_reachability(&self, winner: Option<bool>, limit: Option<usize>) -> Reachability {
        self.explore_mates(winner, limit, false)
    }

    fn explore_mates(
        &self,
        winner: Option<bool>,
        limit: Option<usize>,
        quick: bool,
    ) -> Reachability {
        use Reachability::*;
        let mut seen = HashSet::new();
        let mut queue = VecDeque::from([*self]);
        let mut moves = Vec::with_capacity(48);
        while let Some(pos) = queue.pop_front() {
            pos.legal_into(&mut moves);
            if moves.is_empty() {
                if pos.in_check() && winner.is_none_or(|black| black != pos.black()) {
                    return Possible;
                }
                continue;
            }
            if pos.lacks_material(winner) || pos.sealed(&moves, winner) {
                continue;
            }
            // Explore all narrow check evasions, including captures, and closed
            // king walks. In open positions continue only for a single forced reply.
            if quick
                && moves.len() > 2
                && !(pos.in_check() && moves.len() <= 6)
                && moves.iter().any(|m| m.piece != 5 || pos.capture(*m))
            {
                return Unknown;
            }
            let key = pos.key(&moves);
            if !seen.insert(key) {
                continue;
            }
            if limit.is_some_and(|n| seen.len() > n) {
                return Unknown;
            }
            for &mv in &moves {
                queue.push_back(pos.next(mv));
            }
        }
        Impossible
    }

    pub(crate) fn proven_dead(&self, legal: &[Move]) -> bool {
        if legal.len() > 2
            && (legal.len() > 6 || !self.in_check())
            && legal.iter().any(|m| m.piece != 5)
        {
            return self.sealed(legal, None);
        }
        self.explore_mates(None, Some(4096), true) == Reachability::Impossible
    }

    /// Classify evidence separately from the service policy for unresolved flags.
    pub fn mating_evidence(&self, black: bool) -> Reachability {
        let result = self.explore_mates(Some(black), Some(16384), true);
        if result == Reachability::Unknown && self.legal().len() <= 6 {
            return self.explore_mates(Some(black), Some(2048), false);
        }
        result
    }
    pub fn cannot_mate(&self, black: bool) -> bool {
        self.mating_evidence(black) == Reachability::Impossible
    }
}
