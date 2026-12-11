#!/usr/bin/env bash
# Build the independent upstream renderer instead of fetching an expiring KOS artifact.
set -euo pipefail
export GIT_TERMINAL_PROMPT=0
host="$1"
evidence="$2"
mkdir "$host"
mkdir "$host/source"
cd "$host/source"
git init -q
git remote add origin https://github.com/OpenM2-dev/openm2.git
git fetch --depth=1 origin 6f6e5710d56439c2212725105d856aef410d007b
git checkout --detach FETCH_HEAD
test "$(git rev-parse HEAD)" = 6f6e5710d56439c2212725105d856aef410d007b
test "$(git rev-parse HEAD:LICENSE-MIT)" = f8e47884f6d2f7817c35bf5c6df954c903d859fd
test "$(git rev-parse HEAD:docs/source-policy.md)" = 8a5e81d6d642fae720cd40fcf84ad0f2891f3484
git rev-parse HEAD > "$evidence/renderer-source-commit.txt"
git rev-parse HEAD:Cargo.lock > "$evidence/renderer-lock-blob.txt"
cp LICENSE-MIT "$evidence/RENDERER-LICENSE-MIT"
cp LICENSE-APACHE "$evidence/RENDERER-LICENSE-APACHE"
sudo apt-get update
sudo apt-get install -y --no-install-recommends libasound2-dev pkg-config libvulkan1 mesa-vulkan-drivers
rustup toolchain install 1.99.1 --profile minimal
rustc +1.99.1 --version > "$evidence/renderer-toolchain.txt"
cargo +1.99.1 build --locked -p m2-cli --bin openm2 2>&1 | tee "$evidence/renderer-build.log"
cp target/debug/openm2 "$host/openm2"
cd "$host"
sha256sum openm2 > "$evidence/renderer.sha256"
