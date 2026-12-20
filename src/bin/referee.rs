#![forbid(unsafe_code)]
use senchess_rules_engine::{
    Position,
    clock::{Clock, Control},
    evaluate,
};
use serde_json::{Value, json};
#[cfg(feature = "gateway")]
#[path = "referee/proof.rs"]
mod proof;
fn process(v: Value) -> Option<Value> {
    #[cfg(feature = "gateway")]
    match v.get("proof").and_then(Value::as_str) {
        Some("sign") => return proof::sign(&v),
        Some("verify") => return proof::verify(&v),
        _ => {}
    }
    if let Some(fen) = v.get("checkpoint") {
        let fen = fen.as_str()?;
        let uci = v["uci"].as_str();
        let result = if v["prior"].is_array() {
            senchess_rules_engine::resume(
                fen,
                &serde_json::from_value::<Vec<String>>(v["prior"].clone()).ok()?,
                uci?,
            )
        } else {
            senchess_rules_engine::restore(
                fen,
                &serde_json::from_value::<Vec<String>>(v["moves"].clone()).ok()?,
                uci,
            )
        };
        return Some(json!(result));
    }
    if let Some(color) = v.get("mating_side") {
        let pos = Position::parse(v["fen"].as_str()?)?;
        return Some(json!(match pos.mating_evidence(color.as_str()? == "b") {
            senchess_rules_engine::Reachability::Possible => "possible",
            senchess_rules_engine::Reachability::Impossible => "impossible",
            senchess_rules_engine::Reachability::Unknown => "unknown",
        }));
    }
    if v.get("time_control").is_none() {
        let (status, body) = evaluate(&v.to_string());
        return Some(json!([status, body]));
    }
    let c: Control = serde_json::from_value(v["time_control"].clone()).ok()?;
    let now = v["now"].as_u64()?;
    let mut clock: Option<Clock> = if v["clock"].is_null() {
        c.start(v["turn"].as_str()?, now).ok()?
    } else {
        serde_json::from_value(v["clock"].clone()).ok()?
    };
    let mut penalty = 0;
    if let Some(t) = clock.as_mut()
        && v["incorrect_claim"] == true
    {
        let white = t.running_for.as_deref() == Some("w");
        penalty = c.claim_penalty_ms(white);
        if white {
            t.black_ms += penalty;
        } else {
            t.white_ms += penalty;
        }
    }
    let expired = if let (Some(t), Some(commit)) = (&mut clock, v["commit"].as_bool()) {
        c.settle(t, now, v["played"].as_u64().unwrap_or(0), commit)
    } else {
        false
    };
    let end = clock.as_ref().and_then(|t| c.deadline(t));
    Some(json!({"penalty_ms":penalty,"clock":clock,"deadline":end,"expired":expired}))
}
fn main() {
    for line in std::io::stdin().lines().map_while(Result::ok) {
        println!(
            "{}",
            serde_json::from_str(&line)
                .ok()
                .and_then(process)
                .unwrap_or(Value::Null)
        )
    }
}
