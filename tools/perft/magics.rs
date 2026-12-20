//! Recreate the chess slider index multipliers with a deterministic sequence.
//! Compile with rustc -O, then redirect stdout to src/rules/multipliers.rs.
fn main() {
    let mut seed = 0x478cafeu64;
    let mut next = || {
        seed ^= seed << 13;
        seed ^= seed >> 7;
        seed ^= seed << 17;
        seed
    };
    println!("[");
    for piece in 0..2 {
        for i in 0..64i32 {
            let mut mask = 0u64;
            for dx in -1..=1 {
                for dy in -1..=1 {
                    if (dx == 0 && dy == 0) || ((dx != 0 && dy != 0) as i32 != piece) {
                        continue;
                    }
                    let (mut x, mut y) = (i % 8 + dx, i / 8 + dy);
                    while (0..8).contains(&(x + dx)) && (0..8).contains(&(y + dy)) {
                        mask |= 1 << (x + 8 * y);
                        x += dx;
                        y += dy;
                    }
                }
            }
            let size = 1 << mask.count_ones();
            let mut seen = vec![0u32; size];
            let mut subset = 0u64;
            let values: Vec<_> = (0..size)
                .map(|_| {
                    let x = subset;
                    subset = subset.wrapping_sub(mask) & mask;
                    x
                })
                .collect();
            for round in 1..u32::MAX {
                let m = next() & next() & next();
                if (mask.wrapping_mul(m) >> 56).count_ones() < 6 {
                    continue;
                }
                if values.iter().all(|x| {
                    let k = (x.wrapping_mul(m) >> (64 - mask.count_ones())) as usize;
                    let fresh = seen[k] != round;
                    seen[k] = round;
                    fresh
                }) {
                    println!("0x{m:016x},");
                    break;
                }
            }
        }
    }
    println!("]");
}
