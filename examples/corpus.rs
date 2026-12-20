use senchess_rules_engine::{Position, START, restore};
use std::io::{BufRead, stdin};
fn main() {
    let mut count = 0;
    let mut games = 0;
    for row in stdin().lock().lines() {
        let row = row.unwrap();
        if let Some((fen, list)) = row.split_once('\t') {
            let p = Position::parse(fen).unwrap_or_else(|| panic!("{fen}"));
            let mut actual: Vec<_> = p.legal().iter().map(|m| m.uci()).collect();
            let mut expected: Vec<_> = list.split_ascii_whitespace().collect();
            actual.sort_unstable();
            expected.sort_unstable();
            assert_eq!(actual, expected, "{fen}");
            assert_eq!(p.perft(1), expected.len() as u64);
            count += 1;
        } else {
            let (moves, san, fen): (Vec<String>, Vec<String>, String) =
                serde_json::from_str(&row).unwrap();
            let (code, value) = restore(START, &moves, None);
            if code != 200 {
                let i = value["ply"].as_u64().unwrap() as usize - 1;
                assert_eq!(value["code"], "GAME_OVER");
                let (status, prefix) = restore(START, &moves[..i], None);
                assert_eq!(status, 200);
                assert_eq!(prefix["san"], serde_json::json!(san[..i]));
                assert_eq!(prefix["status"], "deadPosition");
                let p = Position::parse(prefix["fen"].as_str().unwrap()).unwrap();
                assert!(p.legal().iter().all(|m| {
                    let child = p.play(&m.uci()).unwrap();
                    child.legal().is_empty() && !child.in_check()
                }));
                assert_eq!(i + 1, moves.len());
                assert_eq!(p.play(&moves[i]).unwrap().fen(), fen);
                println!(
                    "Game {} ended one ply earlier by forced stalemate",
                    games + 1
                );
                games += 1;
                count += i;
                continue;
            }
            assert_eq!(value["san"], serde_json::json!(san));
            assert_eq!(value["fen"], fen);
            count += moves.len();
            games += 1;
        }
    }
    assert!(count > 0);
    println!("{count} positions verified, {games} complete games");
}
