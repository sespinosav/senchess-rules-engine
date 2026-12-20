//! The caller fills a bounded ASCII buffer, then asks about a single move.
//! Position parsing and legal move generation are the native implementation.
#![cfg(target_arch = "wasm32")]
use senchess_rules_engine::Position;
use std::cell::RefCell;
thread_local! {
    static INPUT:RefCell<[u8;134]>=const { RefCell::new([0;134]) };
}
#[unsafe(no_mangle)]
pub extern "C" fn input() -> *mut u8 {
    INPUT.with_borrow_mut(|b| b.as_mut_ptr())
}
#[unsafe(no_mangle)]
pub extern "C" fn legal(len: usize) -> i32 {
    INPUT.with_borrow(|b| {
        let Some(text) = b.get(..len).and_then(|v| std::str::from_utf8(v).ok()) else {
            return -1;
        };
        let Some((fen, uci)) = text.split_once('\n') else {
            return -1;
        };
        let Some(p) = Position::parse(fen) else {
            return -1;
        };
        i32::from(p.play(uci).is_some())
    })
}
