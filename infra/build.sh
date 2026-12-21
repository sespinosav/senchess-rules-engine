#!/bin/sh
set -eu
sh infra/wasm.sh
export CARGO_TARGET_AARCH64_UNKNOWN_LINUX_MUSL_LINKER=rust-lld
cargo build --locked --release --target aarch64-unknown-linux-musl
