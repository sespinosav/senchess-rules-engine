use std::io::{BufRead, stdin};
#[allow(dead_code, unused_imports)]
#[path = "../../src/rules.rs"]
mod rules;
fn main() {
    for line in stdin().lock().lines().map_while(Result::ok) {
        let (depth, fen) = line.split_once(' ').unwrap();
        let p = rules::Position::parse(fen).unwrap();
        println!("{}", p.perft_uncached(depth.parse().unwrap()));
    }
}
