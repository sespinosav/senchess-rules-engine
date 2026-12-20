use senchess_rules_engine::*;
use serde_json::{Value, json};
fn run(mut request: Value) -> Value {
    request["protocol"] = json!(1);
    evaluate(&request.to_string()).1
}
#[test]
fn pilot() {
    let a = json!({"fen":"r1bq3k/pp4pp/8/3pN3/3P4/8/PP3PPP/R2Q2K1 w - - 0 1","uci":"e5f7"});
    let r = run(a.clone());
    assert_eq!(r["san"][0], "Nf7+");
    assert_eq!(run(a)["fen"], r["fen"]);
    assert_eq!(r["version"], 1)
}
#[test]
fn pins_and_en_passant() {
    for (fen, m) in [
        ("k3r3/8/8/8/8/8/4R3/4K3 w - - 0 1", "e2f2"),
        ("k7/8/8/r4pPK/8/8/8/8 w - f6 0 1", "g5f6"),
        ("k4r2/8/8/8/8/8/8/4K2R w K - 0 1", "e1g1"),
    ] {
        assert_eq!(run(json!({"fen":fen,"uci":m}))["code"], "ILLEGAL_MOVE")
    }
    assert_eq!(
        run(json!({"moves":["e2e4","a7a6","e4e5","d7d5"],"uci":"e5d6"}))["san"][4],
        "exd6"
    );
}
#[test]
fn castle() {
    let r = run(json!({"fen":"r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1","moves":["e1c1","e8g8"]}));
    assert_eq!(r["san"], json!(["O-O-O", "O-O"]));
    assert_eq!(r["fen"], "r4rk1/8/8/8/8/8/8/2KR3R w - - 2 2")
}
#[test]
fn promotions() {
    for piece in ["q", "r", "b", "n"] {
        let r = run(json!({"fen":"7k/P7/8/8/8/8/8/7K w - - 0 1","uci":format!("a7a8{piece}")}));
        assert!(
            r["san"][0]
                .as_str()
                .unwrap()
                .starts_with(&format!("a8={}", piece.to_uppercase()))
        )
    }
}
#[test]
fn history() {
    let cycle = ["g1f3", "g8f6", "f3g1", "f6g8"];
    let r = run(json!({"moves":cycle.repeat(2)}));
    assert_eq!(r["claimable"][0], "threefold");
    assert_eq!(run(json!({"fen":r["fen"]}))["claimable"], json!([]));
    assert_eq!(run(json!({"moves":cycle.repeat(4)}))["status"], "fivefold");
    assert_eq!(
        run(json!({"moves":cycle.repeat(4),"uci":"e2e4"}))["code"],
        "GAME_OVER"
    );
}
#[test]
fn terminal() {
    assert_eq!(
        run(json!({"moves":["f2f3","e7e5","g2g4","d8h4"]}))["san"][3],
        "Qh4#"
    );
    for (fen, status) in [
        ("7k/5Q2/6K1/8/8/8/8/8 b - - 0 1", "stalemate"),
        ("7k/8/6K1/8/8/8/8/8 b - - 0 1", "insufficient"),
        ("7k/8/6K1/8/8/8/8/R7 b - - 150 76", "seventyFive"),
    ] {
        assert_eq!(run(json!({"fen":fen}))["status"], status)
    }
}
#[test]
fn invalid() {
    for fen in [
        "",
        "8/8/8/8/8/8/8/8 w - - 0 1",
        "kK6/8/8/8/8/8/8/8 w - - 0 1",
        "7k/8/8/8/8/8/8/7K w K - 0 1",
    ] {
        assert_eq!(run(json!({"fen":fen}))["code"], "INVALID_FEN")
    }
    assert_eq!(evaluate("{}").0, 400);
    assert_eq!(evaluate(&"x".repeat(8193)).0, 413);
    assert_eq!(run(json!({"moves":["e2e4","e2e4","bad"]}))["ply"], 2)
}
#[test]
fn undo_snapshots() {
    let mut seed = 7331u64;
    for _ in 0..30 {
        let mut p = Position::parse(START).unwrap();
        let mut snapshots = vec![];
        for _ in 0..80 {
            let legal = p.legal();
            if legal.is_empty() {
                break;
            }
            seed = seed.wrapping_mul(6364136223846793005).wrapping_add(1);
            let uci = legal[seed as usize % legal.len()].uci();
            snapshots.push((p, uci.clone()));
            p = p.play(&uci).unwrap();
        }
        while let Some((prev, uci)) = snapshots.pop() {
            assert_eq!(prev.play(&uci), Some(p));
            p = prev
        }
        assert_eq!(p.fen(), START)
    }
}

#[test]
fn rules_only_advance_on_explicit_moves() {
    use senchess_rules_engine::evaluate;
    let (_, start) = evaluate(r#"{"protocol":1}"#);
    let (_, repeated) = evaluate(r#"{"protocol":1}"#);
    assert_eq!(start["version"], 0);
    assert_eq!(start["position_hash"], repeated["position_hash"]);
    assert_eq!(start["legal"].as_array().unwrap().len(), 20);
    let (_, response) = evaluate(r#"{"protocol":1,"uci":"e2e4"}"#);
    assert_eq!(response["version"], 1);
    assert_eq!(response["san"], serde_json::json!(["e4"]));
    assert_eq!(response["sideToMove"], "black");
    assert_eq!(response["clock"], serde_json::Value::Null);
    for metadata in ["actor_id", "rating", "mode", "opponent", "bestmove"] {
        let q = serde_json::json!({"protocol":1,(metadata):"external"});
        assert_eq!(evaluate(&q.to_string()).0, 400);
    }
}

#[test]
fn full_history_beyond_512_plies() {
    let fen = "4k3/pppppppp/8/8/8/8/PPPPPPPP/4K3 w - - 0 1";
    let mut p = Position::parse(fen).unwrap();
    let mut seed = 47u64;
    let mut moves = vec![];
    let mut seen = std::collections::HashMap::new();
    for ply in 0..600 {
        let mut candidates = p.legal();
        candidates.sort_by_cached_key(|m| {
            seed = seed.wrapping_mul(6364136223846793005).wrapping_add(1);
            let u = m.uci();
            let back_rank =
                matches!(u.as_bytes()[1], b'1' | b'8') && matches!(u.as_bytes()[3], b'1' | b'8');
            let double = u.as_bytes()[1].abs_diff(u.as_bytes()[3]) == 2;
            let key = p
                .play(&u)
                .unwrap()
                .fen()
                .split_whitespace()
                .next()
                .unwrap()
                .to_owned();
            (
                if ply % 90 == 89 {
                    back_rank
                } else {
                    !back_rank
                },
                double,
                *seen.get(&key).unwrap_or(&0u32),
                seed,
            )
        });
        let u = candidates[0].uci();
        p = p.play(&u).unwrap();
        *seen
            .entry(p.fen().split_whitespace().next().unwrap().to_owned())
            .or_insert(0u32) += 1;
        moves.push(u);
    }
    let r = run(json!({"fen":fen,"moves":moves}));
    assert_eq!(r["version"], 600, "{r}");
}
