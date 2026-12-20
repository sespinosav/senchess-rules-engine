use crate::{Position, START};
use serde::Deserialize;
use serde_json::{Value, json};
use std::time::Instant;

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Request {
    protocol: u8,
    fen: Option<String>,
    #[serde(default)]
    moves: Vec<String>,
    uci: Option<String>,
}
pub fn evaluate(body: &str) -> (u16, Value) {
    if body.len() > 8192 {
        return (413, json!({"code":"LIMIT"}));
    }
    let Ok(mut req) = serde_json::from_str::<Request>(body) else {
        return (400, json!({"code":"BAD_REQUEST"}));
    };
    if req.protocol != 1 {
        return (400, json!({"code":"BAD_REQUEST"}));
    }
    let submitted = req.uci.is_some();
    req.moves.extend(req.uci);
    if req.moves.len() > 512 {
        return (413, json!({"code":"LIMIT"}));
    }
    let start = Instant::now();
    let Some(mut pos) = Position::parse(req.fen.as_deref().unwrap_or(START)) else {
        return (422, json!({"code":"INVALID_FEN"}));
    };
    let mut legal = pos.legal();
    let mut replies = Vec::with_capacity(48);
    let mut history = vec![pos.key(&legal)];
    let mut verdict = pos.status(&legal, 1);
    let mut san = Vec::with_capacity(req.moves.len());
    let mut elapsed = None;
    for (i, uci) in req.moves.iter().enumerate() {
        let timer = Instant::now();
        if verdict.0 != "playing" {
            return (422, json!({"code":"GAME_OVER","ply":i+1}));
        }
        let Some(&mv) = legal.iter().find(|m| m.matches(uci)) else {
            return (422, json!({"code":"ILLEGAL_MOVE","ply":i+1}));
        };
        let next = pos.next(mv);
        next.legal_into(&mut replies);
        // No earlier board can recur after a pawn move, capture or rights loss.
        if next.irreversible_since(&pos) {
            history.clear()
        }
        let key = next.key(&replies);
        let count = 1 + history.iter().filter(|p| **p == key).count();
        history.push(key);
        verdict = next.status(&replies, count);
        san.push(pos.san(mv, &legal, next.in_check(), verdict.0 == "checkmate"));
        pos = next;
        std::mem::swap(&mut legal, &mut replies);
        if submitted && i + 1 == req.moves.len() {
            elapsed = Some(timer.elapsed().as_nanos() as u64)
        }
    }
    let hash = pos.position_hash(&legal);
    if verdict.0 != "playing" {
        legal.clear()
    }
    let claim_moves = pos.intended_claims(&legal, &history);
    let total = start.elapsed().as_nanos() as u64;
    (
        200,
        json!({"protocol":1,"version":san.len(),"san":san,"fen":pos.fen(),"status":verdict.0,"claimable":verdict.1,"claim_moves":claim_moves,"check":pos.in_check(),"in_check":pos.in_check(),"checked_king_square":pos.checked_square(),"position_hash":hash,"clock":null,"sideToMove":if pos.black(){"black"}else{"white"},"legal":legal.into_iter().map(|m|m.uci()).collect::<Vec<_>>(),"engineNs":elapsed,"totalNs":total}),
    )
}
