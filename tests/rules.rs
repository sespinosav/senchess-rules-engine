use senchess_engine::*;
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
