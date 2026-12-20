use std::io::{BufRead, stdin};
fn main() {
    for line in stdin().lock().lines().map_while(Result::ok) {
        let (depth, fen) = line.split_once(' ').unwrap();
        let p = gigachess::fen::parse_fen(fen).unwrap();
        println!("{}", p.perft(depth.parse().unwrap()));
    }
}
