//! Ten supplied plies per active game. Four local workers, no network or signing.
use senchess_rules_engine::{START, resume};
use std::{thread, time::Instant};
fn main() {
    let n: usize = std::env::args().nth(1).unwrap().parse().unwrap();
    assert!(n >= 4 && n.is_multiple_of(4));
    let mut games = vec![(START.to_owned(), Vec::<String>::new()); n];
    let start = Instant::now();
    let mut samples = thread::scope(|s| {
        let jobs: Vec<_> = games
            .chunks_mut(n / 4)
            .map(|batch| {
                s.spawn(move || {
                    let mut times = Vec::with_capacity(batch.len() * 10);
                    for uci in
                        "e2e4 e7e5 g1f3 b8c6 f1b5 a7a6 b5a4 g8f6 e1g1 f8e7".split_ascii_whitespace()
                    {
                        for (fen, prior) in batch.iter_mut() {
                            let t = Instant::now();
                            let (code, mut result) = resume(fen, prior, uci);
                            assert_eq!(code, 200);
                            *fen = serde_json::from_value(result["fen"].take()).unwrap();
                            *prior = serde_json::from_value(result["prior"].take()).unwrap();
                            times.push(t.elapsed().as_nanos());
                        }
                    }
                    times
                })
            })
            .collect();
        jobs.into_iter()
            .flat_map(|job| job.join().unwrap())
            .collect::<Vec<_>>()
    });
    let rate = samples.len() as f64 / start.elapsed().as_secs_f64();
    samples.sort_unstable();
    let percentile = |i| samples[samples.len() * i / 100 - 1];
    println!(
        "{n},{},{rate:.0},{},{},{}",
        samples.len(),
        percentile(50usize),
        percentile(95usize),
        percentile(99usize)
    );
}
