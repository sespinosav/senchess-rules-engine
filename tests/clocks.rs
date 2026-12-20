use sanchess_rules_engine::clock::{Clock, Control};
use serde_json::{Value, json};

fn timer(mode: &str, c: Value) -> (Control, Clock) {
    let t: Control = serde_json::from_value(json!({"type":mode,"white_config":c})).unwrap();
    let clock = t.start("w", 1000).unwrap().unwrap();
    (t, clock)
}
#[test]
fn untimed_and_asymmetric() {
    let u: Control = serde_json::from_value(json!({"type":"unlimited"})).unwrap();
    assert!(u.start("b", 1).unwrap().is_none());
    let c:Control=serde_json::from_value(json!({"type":"sudden_death","white_config":{"initial_ms":3000},"black_config":{"initial_ms":5000}})).unwrap();
    let mut t = c.start("b", 0).unwrap().unwrap();
    assert_eq!(c.deadline(&t), Some(5000));
    assert!(!c.settle(&mut t, 4999, 1, true));
    assert_eq!(t.black_ms, 1);
    assert!(c.settle(&mut t, 7999, 1, true));
    assert_eq!(t.white_ms, 0);
}
#[test]
fn bonus_and_exact_flag() {
    let (c, mut t) = timer("fischer", json!({"initial_ms":4000,"increment_ms":2000}));
    let mut late = t.clone();
    assert!(!c.settle(&mut t, 2000, 1, true));
    assert_eq!(t.white_ms, 5000);
    assert!(c.settle(&mut late, 5000, 1, true));
    assert_eq!(late.white_ms, 0);
}
#[test]
fn delays_differ_at_flag() {
    for mode in ["bronstein", "simple_delay"] {
        let (c, mut t) = timer(mode, json!({"initial_ms":1000,"delay_ms":500}));
        let mut copy = t.clone();
        assert!(!c.settle(&mut copy, 1200, 1, true));
        assert_eq!(copy.white_ms, 1000);
        assert_eq!(c.settle(&mut t, 2100, 1, true), mode == "bronstein");
        if mode == "simple_delay" {
            assert_eq!(t.white_ms, 400)
        }
    }
}
#[test]
fn byoyomi() {
    let (c, mut t) = timer(
        "byoyomi",
        json!({"initial_ms":500,"periods":3,"period_ms":1000}),
    );
    assert_eq!(c.deadline(&t), Some(4500));
    assert!(!c.settle(&mut t, 2500, 1, true));
    assert_eq!((t.white_ms, t.white_byoyomi_periods), (0, 2));
    assert!(!c.settle(&mut t, 2550, 1, true));
    assert_eq!(c.deadline(&t), Some(4550));
    assert!(c.settle(&mut t, 4550, 2, true))
}
#[test]
fn stages_and_days() {
    let (c, mut t) = timer(
        "multistage",
        json!({"stages":[{"moves":40,"initial_ms":5400000,"increment_ms":30000},{"moves":null,"initial_ms":1800000,"increment_ms":30000}]}),
    );
    c.settle(&mut t, 2000, 40, true);
    assert_eq!((t.white_ms, t.white_stage, t.black_stage), (7229000, 1, 0));
    let (c, mut t) = timer("correspondence", json!({"days_per_move":2}));
    assert!(!c.settle(&mut t, 500000, 1, true));
    assert_eq!(t.white_ms, 172800000);
}
#[test]
fn reject_bad_clock() {
    for v in [
        json!({"type":"fischer"}),
        json!({"type":"byoyomi","white_config":{"periods":3}}),
        json!({"type":"multistage","white_config":{"stages":[]}}),
        json!({"type":"sudden_death","white_config":{"initial_ms":123,"delay_ms":1}}),
    ] {
        let t: Control = serde_json::from_value(v).unwrap();
        assert!(t.start("w", 0).is_err())
    }
}

#[test]
fn incorrect_draw_claim_penalties() {
    let (fast, _) = timer("fischer", json!({"initial_ms":300000,"increment_ms":2000}));
    let (standard, _) = timer(
        "fischer",
        json!({"initial_ms":1800000,"increment_ms":30000}),
    );
    assert_eq!(fast.claim_penalty_ms(true), 60_000);
    assert_eq!(standard.claim_penalty_ms(true), 120_000);
}
