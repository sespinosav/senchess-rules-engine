use sanchess_rules_engine::*;
#[test]
fn start() {
    let p = Position::parse(START).unwrap();
    for (i, n) in [1, 20, 400, 8902, 197281, 4865609].into_iter().enumerate() {
        assert_eq!(p.perft(i), n)
    }
}
#[test]
fn kiwipete() {
    let p = Position::parse("r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1")
        .unwrap();
    assert_eq!(p.perft(3), 97862)
}

#[test]
fn published_special_positions() {
    for (fen, depth, n) in [
        ("8/2p5/3p4/KP5r/1R3p1k/8/4P1P1/8 w - - 0 1", 5, 674624),
        (
            "r3k2r/Pppp1ppp/1b3nbN/nP6/BBP1P3/q4N2/Pp1P2PP/R2Q1RK1 w kq - 0 1",
            4,
            422333,
        ),
        (
            "rnbq1k1r/pp1Pbppp/2p5/8/2B5/8/PPP1NnPP/RNBQK2R w KQ - 1 8",
            4,
            2103487,
        ),
        (
            "r4rk1/1pp1qppp/p1np1n2/2b1p1B1/2B1P1b1/P1NP1N2/1PP1QPPP/R4RK1 w - - 0 10",
            4,
            3894594,
        ),
    ] {
        assert_eq!(Position::parse(fen).unwrap().perft(depth), n, "{fen}")
    }
}

#[test]
fn leaf_counter_matches_enumeration() {
    let mut seed = 387231u64;
    for _ in 0..100 {
        let mut pos = Position::parse(START).unwrap();
        for _ in 0..120 {
            let legal = pos.legal();
            assert_eq!(pos.perft(1), legal.len() as u64, "{}", pos.fen());
            if legal.is_empty() {
                break;
            }
            seed = seed.wrapping_mul(6364136223846793005).wrapping_add(1);
            pos = pos.play(&legal[seed as usize % legal.len()].uci()).unwrap();
        }
    }
}

#[test]
fn flags_consider_the_non_flagging_sides_material() {
    for (fen, white, black) in [
        ("7k/8/8/8/8/8/4P3/4K3 w - - 0 1", true, false),
        ("7k/8/8/8/8/8/4P3/4K1n1 w - - 0 1", true, true),
        ("7k/8/8/8/8/8/4Q3/4K1n1 w - - 0 1", true, false),
        ("7k/8/8/8/8/8/4R3/4K1b1 w - - 0 1", true, false),
        ("7k/8/8/8/8/8/8/4KNN1 w - - 0 1", true, false),
    ] {
        let p = sanchess_rules_engine::Position::parse(fen).unwrap();
        assert_eq!(
            (p.has_mating_material(false), p.has_mating_material(true)),
            (white, black),
            "{fen}"
        );
    }
}

#[test]
fn transpositions_and_pair_counts_agree_with_full_generation() {
    for fen in [
        START,
        "8/2p5/3p4/KP5r/1R3p1k/8/4P1P1/8 w - - 0 1",
        "r3k2r/Pppp1ppp/1b3nbN/nP6/BBP1P3/q4N2/Pp1P2PP/R2Q1RK1 w kq - 0 1",
    ] {
        let pos = Position::parse(fen).unwrap();
        assert_eq!(pos.perft(5), pos.perft_uncached(5));
        for m in pos.legal() {
            let next = pos.play(&m.uci()).unwrap();
            let replies = next
                .legal()
                .iter()
                .map(|x| next.play(&x.uci()).unwrap().legal().len() as u64)
                .sum::<u64>();
            assert_eq!(next.perft(2), replies, "{}", next.fen());
        }
    }
}
