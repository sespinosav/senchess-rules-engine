#!/bin/sh
set -eu
cargo build --locked --release --no-default-features --target wasm32-unknown-unknown --example browser
cp target/wasm32-unknown-unknown/release/examples/browser.wasm web/rules-1.wasm
