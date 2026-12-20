#[path = "rules/sliders.rs"]
mod sliders;
use sliders::attacks;
#[path = "rules/dead.rs"]
mod dead;
pub use dead::Reachability;
use std::fmt::Write;
pub const START: &str = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";
const PIECES: &[u8] = b"PNBRQKpnbrqk";
const RIGHTS: &[u8] = b"KQkq";
const fn bit(i: usize) -> u64 {
    1 << i
}
fn squares(mut x: u64) -> impl Iterator<Item = usize> {
    std::iter::from_fn(move || {
        if x == 0 {
            return None;
        }
        let i = x.trailing_zeros();
        x &= x - 1;
        Some(i as usize)
    })
}
fn name(i: usize) -> String {
    format!("{}{}", (b'a' + (i % 8) as u8) as char, i / 8 + 1)
}
// Rank, file, both diagonals, knight, king and two pawn directions.
const fn masks() -> [[u64; 8]; 64] {
    let mut t = [[0; 8]; 64];
    let mut i = 0;
    while i < 64 {
        let mut j = 0;
        while j < 64 {
            let x = (j % 8) as i32 - (i % 8) as i32;
            let y = (j / 8) as i32 - (i / 8) as i32;
            let d = x * x + y * y;
            let tests = [
                y == 0,
                x == 0,
                x == y,
                x == -y,
                d == 5,
                d <= 2,
                x * x == 1 && y == 1,
                x * x == 1 && y == -1,
            ];
            let mut k = 0;
            while k < 8 {
                if tests[k] && i != j {
                    t[i][k] |= bit(j)
                }
                k += 1
            }
            j += 1
        }
        i += 1
    }
    t
}
const fn between() -> [[u64; 64]; 64] {
    let lines = masks();
    let mut out = [[0; 64]; 64];
    let mut i = 0;
    while i < 64 {
        let mut j = i + 1;
        while j < 64 {
            let mut k = 0;
            while k < 4 {
                if lines[i][k] & bit(j) != 0 {
                    let ray = lines[i][k] & (bit(j) - 1) & !(bit(i) | (bit(i) - 1));
                    out[i][j] = ray;
                    out[j][i] = ray;
                }
                k += 1
            }
            j += 1
        }
        i += 1
    }
    out
}
static BETWEEN: [[u64; 64]; 64] = between();
static MASK: [[u64; 8]; 64] = masks();
// Hyperbola Quintessence with source excluded from the line.
const fn line(occ: u64, i: usize, k: usize) -> u64 {
    let m = MASK[i][k];
    let o = occ & m;
    (o.wrapping_sub(bit(i)) ^ o.reverse_bits().wrapping_sub(bit(63 - i)).reverse_bits()) & m
}
#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash)]
pub struct Position {
    bb: [u64; 12],
    side: usize,
    rights: u8,
    ep: Option<usize>,
    half: u32,
    full: u32,
}
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub struct Move {
    from: usize,
    to: usize,
    piece: usize,
    promo: usize,
}
impl Move {
    pub fn uci(self) -> String {
        let mut s = String::with_capacity(5);
        for i in [self.from, self.to] {
            s.push((b'a' + (i % 8) as u8) as char);
            s.push((b'1' + (i / 8) as u8) as char);
        }
        if self.promo != 0 {
            s.push(PIECES[6 + self.promo] as char)
        }
        s
    }
}
impl Position {
    pub fn parse(fen: &str) -> Option<Self> {
        if fen.len() > 128 || !fen.is_ascii() {
            return None;
        }
        let parts: Vec<_> = fen.split_ascii_whitespace().collect();
        let [board, turn, castles, target, h, f] = parts.as_slice() else {
            return None;
        };
        let mut p = Self {
            bb: [0; 12],
            side: match *turn {
                "w" => 0,
                "b" => 1,
                _ => return None,
            },
            rights: 0,
            ep: None,
            half: h.parse().ok()?,
            full: f.parse().ok()?,
        };
        if !h.bytes().chain(f.bytes()).all(|d| d.is_ascii_digit())
            || p.full == 0
            || p.full > 1_000_000_000
            || p.half > 1_000_000_000
            || board.split('/').count() != 8
        {
            return None;
        }
        for (r, row) in board.split('/').rev().enumerate() {
            let mut file = 0;
            let mut digit = false;
            for c in row.bytes() {
                if file >= 8 {
                    return None;
                }
                if (b'1'..=b'8').contains(&c) && !digit {
                    file += (c - b'0') as usize;
                    digit = true
                } else {
                    p.bb[PIECES.iter().position(|x| *x == c)?] |= bit(8 * r + file);
                    file += 1;
                    digit = false
                }
            }
            if file != 8 {
                return None;
            }
        }
        for s in 0..2 {
            let a = 6 * s;
            if p.bb[a + 5].count_ones() != 1
                || p.bb[a].count_ones() > 8
                || p.bb[a] & 0xff000000000000ff != 0
                || p.team(s).count_ones() > 16
            {
                return None;
            }
            let missing = 8 - p.bb[a].count_ones();
            if (1..5)
                .map(|k| {
                    let pieces = p.bb[a + k];
                    if k == 2 {
                        let dark = 0xaa55aa55aa55aa55;
                        return [dark, !dark]
                            .into_iter()
                            .map(|mask| (pieces & mask).count_ones().saturating_sub(1))
                            .sum::<u32>();
                    }
                    pieces
                        .count_ones()
                        .saturating_sub(if k == 4 { 1 } else { 2 })
                })
                .sum::<u32>()
                > missing
            {
                return None;
            }
        }
        if *castles != "-" {
            for c in castles.bytes() {
                let k = RIGHTS.iter().position(|x| *x == c)?;
                let s = k / 2;
                if p.rights & (1 << k) != 0
                    || p.bb[s * 6 + 5] != bit(4 + 56 * s)
                    || p.bb[s * 6 + 3] & bit([7, 0, 63, 56][k]) == 0
                {
                    return None;
                }
                p.rights |= 1 << k
            }
        }
        if *target != "-" {
            let [a, b] = *target.as_bytes() else {
                return None;
            };
            if !(b'a'..=b'h').contains(&a) || b != b"63"[p.side] || p.half != 0 {
                return None;
            }
            let i = ((b - b'1') * 8 + a - b'a') as usize;
            if p.bb[6 * (1 - p.side)] & bit(i ^ 8) == 0
                || p.occ() & (bit(i) | bit(if p.side == 0 { i + 8 } else { i - 8 })) != 0
            {
                return None;
            }
            // The double push uniquely determines the preceding placement.
            let mut prior = p;
            prior.bb[6 * (1 - p.side)] ^= bit(i ^ 8) | bit(if p.side == 0 { i + 8 } else { i - 8 });
            if prior.check(p.side) {
                return None;
            }
            p.ep = Some(i)
        }
        let s = p.side;
        let king = p.bb[6 * s + 5].trailing_zeros() as usize;
        let enemy = &p.bb[6 * (1 - s)..];
        let leapers = (MASK[king][6 + s] & enemy[0]) | (MASK[king][4] & enemy[1]);
        let sliders = (attacks(p.occ(), king, 0) & (enemy[3] | enemy[4]))
            | (attacks(p.occ(), king, 2) & (enemy[2] | enemy[4]));
        if leapers.count_ones() > 1 || (sliders | leapers).count_ones() > 2 {
            return None;
        }
        (!p.check(1 - p.side)).then_some(p)
    }
    fn team(&self, s: usize) -> u64 {
        self.bb[6 * s..6 * s + 6].iter().fold(0, |a, b| a | b)
    }
    fn occ(&self) -> u64 {
        self.team(0) | self.team(1)
    }
    fn at(&self, i: usize) -> Option<usize> {
        self.bb.iter().position(|b| b & bit(i) != 0)
    }
    pub fn fen(&self) -> String {
        let mut s = String::new();
        for r in (0..8).rev() {
            let mut n = 0;
            for i in 8 * r..8 * r + 8 {
                if let Some(k) = self.at(i) {
                    if n > 0 {
                        write!(s, "{n}").unwrap();
                        n = 0
                    }
                    s.push(PIECES[k] as char)
                } else {
                    n += 1
                }
            }
            if n > 0 {
                write!(s, "{n}").unwrap()
            }
            if r > 0 {
                s.push('/')
            }
        }
        s.push_str(if self.side == 0 { " w " } else { " b " });
        if self.rights == 0 {
            s.push('-')
        }
        for (k, c) in RIGHTS.iter().enumerate() {
            if self.rights & (1 << k) != 0 {
                s.push(*c as char)
            }
        }
        format!(
            "{s} {} {} {}",
            self.ep.map_or_else(|| "-".into(), name),
            self.half,
            self.full
        )
    }
    fn attacked_with(&self, i: usize, s: usize, o: u64) -> bool {
        let a = 6 * (1 - s);
        let b = &self.bb;
        let m = &MASK[i];
        (m[6 + s] & b[a] | m[4] & b[a + 1] | m[5] & b[a + 5]) != 0
            || (attacks(o, i, 0)) & (b[a + 3] | b[a + 4]) != 0
            || (attacks(o, i, 2)) & (b[a + 2] | b[a + 4]) != 0
    }
    fn check(&self, s: usize) -> bool {
        self.attacked_with(self.bb[6 * s + 5].trailing_zeros() as usize, s, self.occ())
    }
    pub fn in_check(&self) -> bool {
        self.check(self.side)
    }
    pub fn black(&self) -> bool {
        self.side == 1
    }
    fn capture(&self, m: Move) -> bool {
        self.occ() & bit(m.to) != 0 || (m.piece == 0 && self.ep == Some(m.to))
    }
    #[inline(always)]
    pub(crate) fn next(self, m: Move) -> Self {
        if self.side == 0 {
            self.apply_move::<0, false>(m)
        } else {
            self.apply_move::<1, false>(m)
        }
    }
    // A last-ply mobility query never uses the halfmove or fullmove counters.
    #[inline(always)]
    fn apply_move<const S: usize, const LEAF: bool>(mut self, m: Move) -> Self {
        let s = S;
        let a = 6 * s;
        let t = bit(m.to);
        let z = bit(m.from);
        let capture = self.team(1 - s) & t != 0 || (m.piece == 0 && self.ep == Some(m.to));
        self.bb[a + m.piece] ^= z;
        self.bb[a + m.piece.max(m.promo)] |= t;
        if LEAF || capture {
            let victim = if m.piece == 0 && self.ep == Some(m.to) {
                bit(m.to ^ 8)
            } else {
                t
            };
            for b in &mut self.bb[6 - a..12 - a] {
                *b &= !victim
            }
        }
        if m.piece == 5 {
            self.rights &= !(3 << (2 * s));
            if m.from.abs_diff(m.to) == 2 {
                self.bb[a + 3] ^= if m.to > m.from {
                    (bit(7) | bit(5)) << (56 * s)
                } else {
                    (bit(0) | bit(3)) << (56 * s)
                }
            }
        }
        const CLEAR: [u8; 64] = {
            let mut a = [255; 64];
            a[7] = !1;
            a[0] = !2;
            a[63] = !4;
            a[56] = !8;
            a
        };
        self.rights &= CLEAR[m.from] & CLEAR[m.to];
        self.ep = (m.piece == 0 && m.from.abs_diff(m.to) == 16).then_some((m.from + m.to) / 2);
        if !LEAF {
            self.half = if capture || m.piece == 0 {
                0
            } else {
                self.half.saturating_add(1)
            };
            self.full = self.full.saturating_add(s as u32);
        }
        self.side = 1 - s;
        self
    }

    // Between endpoints on the same ray (exclusive). Walking from the king
    // would repeat the same work for every friendly candidate.
    #[inline(always)]
    fn constraints<const S: usize>(&self, king: usize, own: u64, occ: u64) -> (u64, u64) {
        let enemy = 6 * (1 - S);
        let m = &MASK[king];
        let b = &self.bb[enemy..];
        let leapers = (m[6 + S] & b[0]) | (m[4] & b[1]);
        let mut evasion = if leapers == 0 {
            u64::MAX
        } else if leapers & (leapers - 1) == 0 {
            leapers
        } else {
            0
        };
        let mut pinned = 0;
        let orthogonal = (m[0] | m[1]) & (b[3] | b[4]);
        let diagonal = (m[2] | m[3]) & (b[2] | b[4]);
        for attacker in squares(orthogonal | diagonal) {
            let between = BETWEEN[king][attacker];
            let blockers = between & occ;
            if blockers == 0 {
                evasion &= between | bit(attacker)
            } else if blockers & (blockers - 1) == 0 {
                pinned |= blockers & own
            }
        }
        (evasion, pinned)
    }

    // Each callback gets all legal destinations for one origin. Count-only
    // callers can use popcount without creating any moves or child positions.
    #[inline(always)]
    fn destinations<const COUNT: bool>(&self, emit: impl FnMut(usize, usize, u64)) {
        if self.side == 0 {
            self.by_side::<COUNT, 0>(emit)
        } else {
            self.by_side::<COUNT, 1>(emit)
        }
    }
    #[inline(always)]
    fn by_side<const COUNT: bool, const S: usize>(&self, mut emit: impl FnMut(usize, usize, u64)) {
        debug_assert_eq!(self.side, S);
        let s = S;
        let own = self.team(s);
        let opp = self.team(1 - s);
        let occ = own | opp;
        let king = self.bb[6 * s + 5].trailing_zeros() as usize;
        let (evasion, pinned) = self.constraints::<S>(king, own, occ);
        let allowed = evasion & !own;
        // Count pushes and captures by direction. Parallel captures onto
        // the same destination are distinct. Pinned pawns and en passant
        // need the origin-aware path below.
        let pawns = self.bb[6 * s];
        let ep = self.ep.filter(|&to| MASK[to][7 - s] & pawns != 0);
        let free = pawns & !pinned;
        let bulk = COUNT && ep.is_none();
        if bulk {
            let advance = |b: u64| if s == 0 { b << 8 } else { b >> 8 };
            let single = advance(free) & !occ;
            let double = advance(single & (0xff << (16 + 24 * s))) & !occ;
            let captures = advance(free);
            emit(0, 0, (single | double) & allowed);
            emit(0, 0, ((captures & 0x7f7f7f7f7f7f7f7f) << 1) & opp & allowed);
            emit(0, 0, ((captures & 0xfefefefefefefefe) >> 1) & opp & allowed);
        }
        macro_rules! group {
            ($p:literal) => {{
                let piece = $p;
                for from in squares(if piece == 0 && bulk {
                    pawns & pinned
                } else {
                    self.bb[6 * s + piece]
                }) {
                    let m = &MASK[from];
                    let slide = |k| attacks(occ, from, k);
                    let mut dest = match piece {
                        0 => {
                            let mut d = m[6 + s] & opp;
                            let step = if s == 0 { from + 8 } else { from - 8 };
                            if bit(step) & occ == 0 {
                                d |= bit(step);
                                if from / 8 == 1 + 5 * s {
                                    d |= bit(from ^ 16) & !occ
                                }
                            }
                            d
                        }
                        1 => m[4],
                        2 => slide(2),
                        3 => slide(0),
                        _ => slide(0) | slide(2),
                    } & allowed;
                    if pinned & bit(from) != 0 {
                        let rays = &MASK[king];
                        for &ray in &rays[..4] {
                            if ray & bit(from) != 0 {
                                dest &= ray;
                                break;
                            }
                        }
                    }
                    // En passant can remove a checker away from the destination
                    // or expose a rook behind both pawns. Check the resulting board.
                    if piece == 0
                        && let Some(to) = ep
                        && m[6 + s] & bit(to) != 0
                        && !self
                            .next(Move {
                                piece,
                                from,
                                to,
                                promo: 0,
                            })
                            .check(s)
                    {
                        dest |= bit(to);
                    }
                    if COUNT || dest != 0 {
                        emit(piece, from, dest)
                    }
                }
            }};
        }
        group!(0);
        group!(1);
        group!(2);
        group!(3);
        group!(4);
        let mut targets = MASK[king][5] & !own;
        let without_king = occ ^ bit(king);
        let rights = (self.rights >> (s * 2)) & 3;
        let offset = s * 56;
        let mut castles = 0;
        if rights != 0 && evasion == u64::MAX {
            if rights & 1 != 0 && occ & (0x60 << offset) == 0 {
                castles |= bit(king + 2);
            }
            if rights & 2 != 0 && occ & (0xe << offset) == 0 {
                castles |= bit(king - 2);
            }
        }
        if targets != 0 {
            let b = &self.bb[6 * (1 - s)..];
            let pawns = if s == 0 { b[0] >> 8 } else { b[0] << 8 };
            let mut danger = MASK[b[5].trailing_zeros() as usize][5]
                | (pawns & 0x7f7f7f7f7f7f7f7f) << 1
                | (pawns & 0xfefefefefefefefe) >> 1;
            for i in squares(b[1]) {
                danger |= MASK[i][4];
            }
            let rook = b[3] | b[4];
            let bishop = b[2] | b[4];
            if targets & (targets - 1) == 0 && castles == 0 {
                let i = targets.trailing_zeros() as usize;
                if (attacks(without_king, i, 0) & rook) | (attacks(without_king, i, 2) & bishop)
                    != 0
                {
                    targets = 0;
                }
            } else {
                for i in squares(bishop) {
                    danger |= attacks(without_king, i, 2);
                }
                for i in squares(rook) {
                    danger |= attacks(without_king, i, 0);
                }
            }
            targets &= !danger;
            targets |= castles & !danger & ((targets << 1) | (targets >> 1));
        }
        if COUNT || targets != 0 {
            emit(5, king, targets)
        }
    }
    #[inline]
    fn generate(&self, mut emit: impl FnMut(Move)) {
        self.destinations::<false>(|piece, from, dest| {
            for to in squares(dest) {
                if piece == 0 && !(8..56).contains(&to) {
                    for promo in 1..=4 {
                        emit(Move {
                            piece,
                            from,
                            to,
                            promo,
                        })
                    }
                } else {
                    emit(Move {
                        piece,
                        from,
                        to,
                        promo: 0,
                    })
                }
            }
        })
    }
    pub(crate) fn legal_into(&self, v: &mut Vec<Move>) {
        v.clear();
        self.generate(|m| v.push(m));
    }
    pub(crate) fn irreversible_since(&self, prev: &Self) -> bool {
        self.half == 0 || self.rights != prev.rights
    }
    pub fn legal(&self) -> Vec<Move> {
        let mut v = Vec::with_capacity(48);
        self.legal_into(&mut v);
        v
    }
    pub fn play(&self, uci: &str) -> Option<Self> {
        self.legal()
            .into_iter()
            .find(|m| m.matches(uci))
            .map(|m| self.next(m))
    }
    #[inline(never)]
    fn mobility<const S: usize>(&self) -> u64 {
        let mut n = 0;
        self.by_side::<true, S>(|piece, _, targets| {
            n += targets.count_ones() as u64;
            if piece == 0 {
                n += 3 * (targets & 0xff000000000000ff).count_ones() as u64;
            }
        });
        n
    }
    #[inline(never)]
    fn pairs<const US: usize, const THEM: usize>(&self) -> u64 {
        let mut n = 0;
        self.by_side::<false, US>(|piece, from, dest| {
            for to in squares(dest) {
                if piece == 0 && !(8..56).contains(&to) {
                    for promo in 1..=4 {
                        n += self
                            .apply_move::<US, true>(Move {
                                from,
                                to,
                                piece,
                                promo,
                            })
                            .mobility::<THEM>();
                    }
                } else {
                    n += self
                        .apply_move::<US, true>(Move {
                            from,
                            to,
                            piece,
                            promo: 0,
                        })
                        .mobility::<THEM>();
                }
            }
        });
        n
    }
    /// Count complete legal subtrees. This table is local to one invocation.
    /// Counters do not affect perft. Compare all bitboards and rights on a hit.
    pub fn perft(&self, depth: usize) -> u64 {
        if depth < 5 {
            return self.perft_uncached(depth);
        }
        let mut table = vec![None; 32768];
        self.count_tree(depth, &mut table)
    }
    fn count_tree(&self, depth: usize, table: &mut [Option<([u64; 5], u64)>]) -> u64 {
        if depth == 2 {
            // At a fixed depth in a single tree every node has the same turn.
            // Four bit planes encode one of twelve pieces or empty at every square.
            // Ignore an en passant target when no pawn can ever take it this ply.
            let b = &self.bb;
            let key = [
                self.team(1),
                b[0] | b[2] | b[4] | b[6] | b[8] | b[10],
                b[1] | b[2] | b[5] | b[7] | b[8] | b[11],
                b[3] | b[4] | b[5] | b[9] | b[10] | b[11],
                self.rights as u64
                    | self
                        .ep
                        .filter(|&to| MASK[to][7 - self.side] & b[6 * self.side] != 0)
                        .map_or(0, |x| (x as u64) << 4),
            ];
            let hash =
                key[0] ^ key[1].rotate_left(13) ^ key[2].rotate_left(29) ^ key[3].rotate_left(47);
            let slot = &mut table[(hash.wrapping_mul(0x9e3779b97f4a7c15) >> 49) as usize];
            if let Some((prev, n)) = slot
                && *prev == key
            {
                return *n;
            }
            let n = self.perft_uncached(2);
            *slot = Some((key, n));
            return n;
        }
        let mut n = 0;
        self.generate(|mv| n += self.next(mv).count_tree(depth - 1, table));
        n
    }
    pub fn perft_uncached(&self, depth: usize) -> u64 {
        match (depth, self.side) {
            (0, _) => 1,
            (1, 0) => self.mobility::<0>(),
            (1, _) => self.mobility::<1>(),
            (2, 0) => self.pairs::<0, 1>(),
            (2, _) => self.pairs::<1, 0>(),
            _ => {
                let mut n = 0;
                self.generate(|mv| n += self.next(mv).perft_uncached(depth - 1));
                n
            }
        }
    }
}

impl Move {
    pub fn matches(self, uci: &str) -> bool {
        let b = uci.as_bytes();
        b.len() == 4 + usize::from(self.promo != 0)
            && b[0] == b'a' + (self.from % 8) as u8
            && b[1] == b'1' + (self.from / 8) as u8
            && b[2] == b'a' + (self.to % 8) as u8
            && b[3] == b'1' + (self.to / 8) as u8
            && (self.promo == 0 || b[4] == PIECES[6 + self.promo])
    }
}
impl Position {
    pub(crate) fn san(&self, m: Move, legal: &[Move], check: bool, mate: bool) -> String {
        let mut text = String::with_capacity(8);
        if m.piece == 5 && m.from.abs_diff(m.to) == 2 {
            text.push_str(if m.to > m.from { "O-O" } else { "O-O-O" })
        } else {
            let capture = self.capture(m);
            if m.piece != 0 {
                text.push(PIECES[m.piece] as char);
                let mut rivals = legal
                    .iter()
                    .filter(|x| x.to == m.to && x.piece == m.piece && x.from != m.from)
                    .peekable();
                if rivals.peek().is_some() {
                    let file = rivals.clone().any(|x| x.from % 8 == m.from % 8);
                    if !file || rivals.any(|x| x.from / 8 == m.from / 8) {
                        text.push((b'a' + (m.from % 8) as u8) as char)
                    }
                    if file {
                        text.push((b'1' + (m.from / 8) as u8) as char)
                    }
                }
            } else if capture {
                text.push((b'a' + (m.from % 8) as u8) as char)
            }
            if capture {
                text.push('x')
            }
            text.push((b'a' + (m.to % 8) as u8) as char);
            text.push((b'1' + (m.to / 8) as u8) as char);
            if m.promo != 0 {
                text.push('=');
                text.push(PIECES[m.promo] as char)
            }
        }
        if mate {
            text.push('#')
        } else if check {
            text.push('+')
        }
        text
    }
    pub(crate) fn key(mut self, legal: &[Move]) -> Self {
        self.half = 0;
        self.full = 1;
        if !legal.iter().any(|m| m.piece == 0 && Some(m.to) == self.ep) {
            self.ep = None
        }
        self
    }
    pub(crate) fn status(&self, legal: &[Move], count: usize) -> (&'static str, Vec<&'static str>) {
        if legal.is_empty() {
            return (
                if self.in_check() {
                    "checkmate"
                } else {
                    "stalemate"
                },
                vec![],
            );
        }
        let b = &self.bb;
        let bishops = b[2] | b[8];
        let knights = b[1] | b[7];
        let dark = 0xaa55aa55aa55aa55;
        if (b[0] | b[3] | b[4] | b[6] | b[9] | b[10]) == 0
            && ((bishops | knights).count_ones() <= 1
                || knights == 0 && (bishops & dark == 0 || bishops & !dark == 0))
        {
            return ("insufficient", vec![]);
        }
        if self.proven_dead(legal) {
            return ("deadPosition", vec![]);
        }
        if self.half >= 150 {
            return ("seventyFive", vec![]);
        }
        if count >= 5 {
            return ("fivefold", vec![]);
        }
        let mut claims = vec![];
        if count >= 3 {
            claims.push("threefold")
        }
        if self.half >= 100 {
            claims.push("fiftyMove")
        }
        ("playing", claims)
    }
}

impl Position {
    /// Conservative material test for resignation and flag fall.
    /// A possible helpmate counts. A forced win is not required.
    pub fn has_mating_material(&self, black: bool) -> bool {
        let b = &self.bb;
        let us = usize::from(black) * 6;
        let them = 6 - us;
        if b[us] | b[us + 3] | b[us + 4] != 0 {
            return true;
        }
        if b[us + 1] != 0 {
            return b[us + 1].count_ones() > 1
                || b[us + 2] != 0
                || b[them] | b[them + 1] | b[them + 2] | b[them + 3] != 0;
        }
        if b[us + 2] == 0 {
            return false;
        }
        let bishops = b[2] | b[8];
        let dark = 0xaa55aa55aa55aa55;
        (bishops & dark != 0 && bishops & !dark != 0) || b[them] | b[them + 1] != 0
    }
    pub fn checked_square(&self) -> Option<String> {
        self.in_check()
            .then(|| name(self.bb[6 * self.side + 5].trailing_zeros() as usize))
    }
    // Deterministic Zobrist features. Exact position equality still decides claims.
    pub(crate) fn position_hash(&self, legal: &[Move]) -> String {
        fn feature(n: u64) -> u64 {
            let mut x = n.wrapping_add(0x9e3779b97f4a7c15);
            x = (x ^ (x >> 30)).wrapping_mul(0xbf58476d1ce4e5b9);
            x = (x ^ (x >> 27)).wrapping_mul(0x94d049bb133111eb);
            x ^ (x >> 31)
        }
        let key = self.key(legal);
        let mut z = feature(768 + key.side as u64) ^ feature(770 + u64::from(key.rights));
        if let Some(ep) = key.ep {
            z ^= feature(786 + (ep % 8) as u64)
        }
        for (i, bits) in key.bb.iter().enumerate() {
            for j in squares(*bits) {
                z ^= feature((64 * i + j) as u64)
            }
        }
        format!("{z:016x}")
    }
}

impl Position {
    // An intended move is examined on a copy, without changing the game.
    pub(crate) fn intended_claims(
        &self,
        legal: &[Move],
        history: &[Self],
    ) -> std::collections::BTreeMap<String, Vec<&'static str>> {
        let mut claims = std::collections::BTreeMap::new();
        let repetition = history.len() >= 8;
        if self.half < 99 && !repetition {
            return claims;
        }
        for &mv in legal {
            if mv.piece == 0 || self.capture(mv) {
                continue;
            }
            let next = self.next(mv);
            let mut reasons = Vec::new();
            if repetition && next.rights == self.rights {
                // A reversible move can never set en passant rights.
                let key = next.key(&[]);
                if history
                    .iter()
                    .rev()
                    .skip(1)
                    .step_by(2)
                    .filter(|pos| **pos == key)
                    .nth(1)
                    .is_some()
                {
                    reasons.push("threefold");
                }
            }
            if next.half >= 100 {
                reasons.push("fiftyMove");
            }
            if !reasons.is_empty() {
                claims.insert(mv.uci(), reasons);
            }
        }
        claims
    }
}
