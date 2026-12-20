//! Occupancy indexes for rook and bishop attacks. Edge occupancies never
//! affect the set of squares reached. Each included subset has a unique slot.
use super::{MASK, bit, line};
const MULTIPLIERS: [u64; 128] = include!("multipliers.rs");
const LEN: usize = 107648;
#[derive(Clone, Copy)]
struct Index {
    mask: u64,
    multiplier: u64,
    shift: u32,
    base: usize,
}
impl Index {
    const fn address(&self, occ: u64) -> usize {
        self.base + (((occ & self.mask).wrapping_mul(self.multiplier)) >> self.shift) as usize
    }
}
const fn indexes() -> [Index; 128] {
    let mut out = [Index {
        mask: 0,
        multiplier: 0,
        shift: 0,
        base: 0,
    }; 128];
    let mut n = 0;
    let mut base = 0;
    while n < 128 {
        let square = n % 64;
        let k = (n / 64) * 2;
        let m = MASK[square];
        let edges = (0xff000000000000ff & !(m[0] | bit(square)))
            | (0x8181818181818181 & !(m[1] | bit(square)));
        let mask = (m[k] | m[k + 1]) & !edges;
        out[n] = Index {
            mask,
            multiplier: MULTIPLIERS[n],
            shift: 64 - mask.count_ones(),
            base,
        };
        base += 1 << mask.count_ones();
        n += 1;
    }
    assert!(base == LEN);
    out
}
static INDEX: [Index; 128] = indexes();
#[allow(long_running_const_eval)]
static TABLE: [u64; LEN] = {
    let mut out = [0; LEN];
    let mut n = 0;
    while n < 128 {
        let idx = INDEX[n];
        let mut subset = 0u64;
        let k = (n / 64) * 2;
        loop {
            let address = idx.address(subset);
            assert!(out[address] == 0);
            out[address] = line(subset, n % 64, k) | line(subset, n % 64, k + 1);
            subset = subset.wrapping_sub(idx.mask) & idx.mask;
            if subset == 0 {
                break;
            }
        }
        n += 1;
    }
    out
};
#[inline(always)]
pub(super) fn attacks(occ: u64, square: usize, k: usize) -> u64 {
    TABLE[INDEX[square + 32 * k].address(occ)]
}
