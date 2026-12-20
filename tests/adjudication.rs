use sanchess_rules_engine::evaluate;
use serde_json::{Value, json};

fn state(mut q: Value) -> Value {
    q["protocol"] = json!(1);
    evaluate(&q.to_string()).1
}

#[test]
fn intended_third_occurrence_does_not_change_the_board() {
    let r = state(json!({"moves":["g1f3","g8f6","f3g1","f6g8","g1f3","g8f6","f3g1"]}));
    assert_eq!(r["version"], 7);
    assert_eq!(r["claimable"], json!([]));
    assert_eq!(r["claim_moves"], json!({"f6g8":["threefold"]}));
    assert_eq!(r["sideToMove"], "black");
}

#[test]
fn prospective_fifty_excludes_pawns_and_captures() {
    let r = state(json!({"fen":"7k/8/8/8/8/r7/4P3/R3K3 w - - 99 56"}));
    assert_eq!(r["claim_moves"]["a1a2"], json!(["fiftyMove"]));
    assert!(r["claim_moves"]["a1a3"].is_null());
    assert!(r["claim_moves"]["e2e4"].is_null());
    assert_eq!(
        state(json!({"fen":"7k/8/8/8/8/r7/4P3/R3K3 w - - 98 56"}))["claim_moves"],
        json!({})
    );
}

#[test]
fn blocked_pawns_and_forced_liquidation_are_dead() {
    for fen in [
        "7k/8/8/p1p1p1p1/P1P1P1P1/8/8/K7 w - - 0 1",
        "8/8/8/8/8/1k6/8/Kr6 w - - 0 1",
    ] {
        let r = state(json!({"fen":fen}));
        assert_eq!(r["status"], "deadPosition", "{fen}");
        assert_eq!(r["legal"], json!([]));
    }
    let fen = "7k/8/8/p1p1p1p1/2P1P1P1/P7/8/K7 w - - 0 1";
    assert_eq!(state(json!({"fen":fen}))["status"], "playing");
    assert_eq!(
        state(json!({"fen":fen,"uci":"a3a4"}))["status"],
        "deadPosition"
    );
    assert_eq!(
        state(json!({"fen":fen,"moves":["a3a4"],"uci":"h8h7"}))["code"],
        "GAME_OVER"
    );
}

#[test]
fn keep_real_escape_and_possible_helpmate() {
    for fen in [
        "7k/8/8/p1p1p3/P1P1P3/8/8/K7 w - - 0 1",
        "8/8/8/8/8/2k5/8/Kr6 w - - 0 1",
        "7k/8/8/8/8/8/8/4KNN1 w - - 0 1",
    ] {
        assert_eq!(state(json!({"fen":fen}))["status"], "playing", "{fen}");
    }
}

#[test]
fn exact_solver_distinguishes_cutoff_from_proof() {
    use sanchess_rules_engine::{Position, Reachability::*};
    let forced = Position::parse("8/8/8/8/8/1k6/8/Kr6 w - - 0 1").unwrap();
    assert_eq!(forced.mate_reachability(None, Some(0)), Unknown);
    assert_eq!(forced.mate_reachability(None, None), Impossible);
    let mate = Position::parse("7k/6Q1/6K1/8/8/8/8/8 b - - 0 1").unwrap();
    assert_eq!(mate.mate_reachability(Some(false), None), Possible);
    assert_eq!(mate.mate_reachability(Some(true), None), Impossible);
}

#[test]
fn both_claims_and_lost_castling_rights() {
    let r = state(
        json!({"fen":"rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 92 47",
       "moves":["g1f3","g8f6","f3g1","f6g8","g1f3","g8f6","f3g1"]}),
    );
    assert_eq!(r["claim_moves"]["f6g8"], json!(["threefold", "fiftyMove"]));
    let r = state(json!({"fen":"4k2r/8/8/8/8/8/8/4K2R w Kk - 0 1",
        "moves":["h1h2","h8h7","h2h1","h7h8","h1h2","h8h7","h2h1"]}));
    assert_eq!(r["claim_moves"], json!({}));
}

#[test]
fn mate_takes_precedence_at_150() {
    let r = state(json!({"fen":"7k/5Q2/6K1/8/8/8/8/8 w - - 149 76","uci":"f7g7"}));
    assert_eq!(r["status"], "checkmate");
    assert_eq!(r["claim_moves"], json!({}));
}

#[test]
fn sealed_regions_with_minor_pieces() {
    // Ambrona, FUN 2022, position 1. A check need not imply a possible mate.
    for fen in [
        "8/1p3k2/pPp3p1/P1Pp1pPp/2bP1P1P/4BK2/8/8 w - - 0 1",
        "8/1k5B/7b/8/1p1p1p1p/1PpP1P1P/2P3K1/N3b3 b - - 0 1",
    ] {
        assert_eq!(state(json!({"fen":fen}))["status"], "deadPosition", "{fen}");
    }
}

#[test]
fn an_extra_blocker_can_enable_a_cooperative_mate() {
    let r = state(json!({"fen":"8/1p3k2/pPp3p1/P1Pp1pPp/2bP1P1P/4BK2/8/2B5 w - - 0 1"}));
    assert_eq!(r["status"], "playing");
    let witness = state(json!({"fen":"8/1p3k2/pPp3p1/P1Pp1pPp/3P1P1P/6BK/7B/5b2 w - - 0 1"}));
    assert_eq!(witness["status"], "checkmate");
}
