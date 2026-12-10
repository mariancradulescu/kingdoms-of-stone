# OpenM2 runtime and mobile feasibility — evidence increment
Date: 2026-12-10. OWNER evidence/reuse rule remains mandatory. This is a qualification of already existing components, not a decision to reimplement them or adopt their numerical rules.

## Readback of previous qualification
- OpenM2 exact 6f6e5710d56439c2212725105d856aef410d007b: job 149223359011 ran 382 tests, zero failed/ignored; repeated run 48567413065 again passed 382. Protocol, content and deterministic server core, not full runtime or APK. 
- QCX exact b814054847d0f0be1b78a225da807f42bd0fe40c: initial failure in GitVersion due shallow clone (run 48566714012). Full history and tags with identical checked-out revision corrected build procedure, not upstream code. Run 48567413065: build success, 239 succeeded, zero failed.
- Go exact bced45fd3b6118581a0b94113d487c78d1b5fe5d: run 48567276819 passed existing tests, go vet and binary compilation; output counts packages, not individual cases. No aggregate test count invented.
- PR 13 and 14 integrated. No claim of parity from any of these results.

## Reuse priority (not final selection)
OpenM2 receives the first runtime/mobile feasibility experiment because it supplies its own client, protocol, deterministic client state, server, renderer, content format and tests in one pinned tree. QCX and Go remain qualified server candidates, not discarded. Their protocol baselines are older TMP4/40250, not demonstrated reference 26.2. OpenM2's source policy explicitly documents original design choices and synthetic test values; none of those constitute reference formulas or finalized KOS rules.

## Actual source inventory
Pinned OpenM2 commit 6f6e5710d56439c2212725105d856aef410d007b:
- crates/m2-core/Cargo.toml (b486f15cea0bb7d37b8505e18597006175fe8b9c): deterministic client state without I/O or clock.
- crates/m2-net/Cargo.toml (8d287c3955da3682fc66edbdf362dfecafead5d6): TLS, client core and provider sign-in; platform verifier/Android initialization requires separate validation.
- crates/m2-cli/Cargo.toml (c2d2cd0750e0adfb8c367bbc7b6c5fdb7df5832b): existing desktop CLI/play and headless bot, winit and wgpu, clipboard.
- crates/m2-render/Cargo.toml (a3d2820a1136dea01c6b825121fea19c75cd3f08), crates/m2-ui/Cargo.toml (659c2e7fad34667a4b1112a084c31c03b0a9498c), crates/m2-audio/Cargo.toml (0c2d36ea4f943f6997b2b052ef09d4dfa46e9f62): platform-sensitive dependencies; compile check is required, not assumed portable.
- docs/server.md (edf330f3a118cfa293fc6c65b0eee2fad816fbd1): own protocol, TLS, local bindings, PostgreSQL, OIDC/key sign-in, content folder.
- crates/m2-cli/tests/own_server.rs (a4518425fb3b014fedabcd2a803630ce1e6a893e): real bot/server TCP/TLS loopback, fake provider, test fixtures; covers actual gameplay exchange and two-client friends/whispers. 
- crates/m2-cli/tests/bot_transcript.rs (7e992358781e0b92fe20abf0545e7f50e8a5b14f): byte-exact transcript tests against scripted local peer, credential capture redaction.
- deny.toml (c79634ddb1af9ff6ad6b87c0e4809e2f6e163986): license/advisory rules cover listed desktop targets, NOT Android. An Android-target dependency/license audit remains mandatory.
- justfile (82ee5aec1dff3a283b051e3541760b6073dc4d84): upstream no-assets and dependency checks.

## Four independently observable gates
1. Existing m2-server suite on the same pinned PostgreSQL container as upstream, plus its no-assets check. Local throwaway service only.
2. Existing bot transcript and selected real-wire tests (the_bot and two_bots_whisper) on loopback. The renderer screenshot test is explicitly outside this scope; the known upstream GPU SIGSEGV remains open. This is not a full client GUI test.
3. Android ARM64 and x86_64 cargo check of m2-core, m2-protocol, m2-content, m2-assets. It checks compilation, not a linked APK or actual device.
4. ARM64 cargo check of unmodified m2-render and m2-ui. Treat any errors as concrete dependency investigation, not rejection of the whole candidate or a reason to guess replacement code.

Android authoritative references: https://docs.rs/winit/0.30.13/winit/platform/android/index.html and https://docs.rs/winit/0.30.13/winit/platform/android/activity/index.html document the required Android activity feature and entry point. The upstream desktop CLI does not demonstrate a mobile entry point. https://doc.rust-lang.org/rustc/platform-support/android.html documents target support. Android lifecycle, input, TLS platform setup, graphics surface, audio, font handling, ABI, 16 KiB ELF and packaging require separate tests after these compile gates. No Android-specific gameplay rewrite authorized by a failing dependency check.

No proprietary assets, no live third-party servers, no real credentials, no publishing or spending. CI fixtures are not a production deployment. V14 V-005/136/146/163/164/165/166/198–205 and V-079/119/271/272 remain open until common behavior, provenance, portability, operational and load gates are met. Preserve immutable V14 and exact artifacts.
