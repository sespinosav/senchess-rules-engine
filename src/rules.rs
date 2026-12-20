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
static MASK: [[u64; 8]; 64] = masks();
// Hyperbola Quintessence with source excluded from the line.
fn line(occ: u64, i: usize, k: usize) -> u64 {
    let m = MASK[i][k];
    let o = occ & m;
    (o.wrapping_sub(bit(i)) ^ o.reverse_bits().wrapping_sub(bit(63 - i)).reverse_bits()) & m
}
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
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
        let mut s = name(self.from) + &name(self.to);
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
        if p.full == 0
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
                    p.bb[a + k]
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
            p.ep = Some(i)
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
    fn attacked(&self, i: usize, s: usize) -> bool {
        let a = 6 * (1 - s);
        let b = &self.bb;
        let m = &MASK[i];
        let o = self.occ();
        (m[6 + s] & b[a] | m[4] & b[a + 1] | m[5] & b[a + 5]) != 0
            || (line(o, i, 0) | line(o, i, 1)) & (b[a + 3] | b[a + 4]) != 0
            || (line(o, i, 2) | line(o, i, 3)) & (b[a + 2] | b[a + 4]) != 0
    }
    fn check(&self, s: usize) -> bool {
        self.attacked(self.bb[6 * s + 5].trailing_zeros() as usize, s)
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
    pub(crate) fn next(mut self, m: Move) -> Self {
        let s = self.side;
        let a = 6 * s;
        let t = bit(m.to);
        let z = bit(m.from);
        let capture = self.capture(m);
        self.bb[a + m.piece] ^= z;
        self.bb[a + m.piece.max(m.promo)] |= t;
        if capture {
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
        for (k, i) in [7, 0, 63, 56].iter().enumerate() {
            if (z | t) & bit(*i) != 0 {
                self.rights &= !(1 << k)
            }
        }
        self.ep = (m.piece == 0 && m.from.abs_diff(m.to) == 16).then_some((m.from + m.to) / 2);
        self.half = if capture || m.piece == 0 {
            0
        } else {
            self.half.saturating_add(1)
        };
        self.full = self.full.saturating_add(s as u32);
        self.side = 1 - s;
        self
    }
    fn generate(&self, mut emit: impl FnMut(Move, Self)) {
        let s = self.side;
        let own = self.team(s);
        let opp = self.team(1 - s);
        let o = own | opp;
        // A stationary safe king can only become attacked by uncovering a ray.
        // En passant also vacates the captured pawn square, so always check it.
        let rays = &MASK[self.bb[6 * s + 5].trailing_zeros() as usize];
        let sensitive = if self.in_check() {
            u64::MAX
        } else {
            rays[0] | rays[1] | rays[2] | rays[3]
        };
        for piece in 0..6 {
            for from in squares(self.bb[6 * s + piece]) {
                let m = &MASK[from];
                let slide = |k| line(o, from, k) | line(o, from, k + 1);
                let dest = match piece {
                    0 => {
                        let mut d = m[6 + s] & (opp | self.ep.map_or(0, bit));
                        let step = if s == 0 { from + 8 } else { from - 8 };
                        if bit(step) & o == 0 {
                            d |= bit(step);
                            if from / 8 == 1 + 5 * s {
                                d |= bit(from ^ 16) & !o
                            }
                        }
                        d
                    }
                    1 => m[4],
                    2 => slide(2),
                    3 => slide(0),
                    4 => slide(0) | slide(2),
                    _ => {
                        let mut d = m[5];
                        let r = self.rights >> (s * 2);
                        let offset = 56 * s;
                        if r & 3 != 0 && !self.in_check() {
                            if r & 1 != 0
                                && o & (0x60 << offset) == 0
                                && !self.attacked(from + 1, s)
                            {
                                d |= bit(from + 2)
                            }
                            if r & 2 != 0 && o & (0xe << offset) == 0 && !self.attacked(from - 1, s)
                            {
                                d |= bit(from - 2)
                            }
                        }
                        d
                    }
                };
                for to in squares(dest & !own) {
                    let range = if piece == 0 && !(8..56).contains(&to) {
                        1..=4
                    } else {
                        0..=0
                    };
                    for promo in range {
                        let mv = Move {
                            from,
                            to,
                            piece,
                            promo,
                        };
                        let p = self.next(mv);
                        let verify = piece == 5
                            || sensitive & bit(from) != 0
                            || (piece == 0 && Some(to) == self.ep);
                        if !verify || !p.check(s) {
                            emit(mv, p)
                        }
                    }
                }
            }
        }
    }
    pub fn legal(&self) -> Vec<Move> {
        let mut v = Vec::with_capacity(48);
        self.generate(|m, _| v.push(m));
        v
    }
    pub fn play(&self, uci: &str) -> Option<Self> {
        self.legal()
            .into_iter()
            .find(|m| m.matches(uci))
            .map(|m| self.next(m))
    }
    pub fn perft(&self, depth: usize) -> u64 {
        if depth == 0 {
            return 1;
        }
        let mut n = 0;
        self.generate(|_, p| n += if depth == 1 { 1 } else { p.perft(depth - 1) });
        n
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
        let mut text = String::new();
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
            text.push_str(&name(m.to));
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
