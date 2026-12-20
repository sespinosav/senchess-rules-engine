use sanchess_rules_engine::{Position, START};
use std::{hint::black_box, time::Instant};
fn main() {
    for (fen, depth, expected) in [
        (START, 5, 4865609),
        (
            "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1",
            4,
            4085603,
        ),
    ] {
        let p = Position::parse(fen).unwrap();
        let mut samples = Vec::new();
        for i in 0..12 {
            let t = Instant::now();
            let n = black_box(p).perft(depth);
            let ns = t.elapsed().as_nanos();
            assert_eq!(n, expected);
            if i > 0 {
                samples.push(ns)
            }
        }
        samples.sort();
        println!(
            "{expected} leaves median {} ns, {:.2} M leaves/s, range {}–{} ns",
            samples[5],
            expected as f64 * 1000. / samples[5] as f64,
            samples[0],
            samples[10]
        )
    }
}
