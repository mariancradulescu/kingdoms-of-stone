# Existing foundation qualification (V15)
Date: 2026-12-10. OWNER rule: docs/EVIDENCE_AND_REUSE.md. Preserve the existing KOS executable models as regression specifications; their fixture values are not product values. No further speculative gameplay implementation in this batch.

## Candidate 1: OpenM2
Repository https://github.com/OpenM2-dev/openm2 at 6f6e5710d56439c2212725105d856aef410d007b.
Evidence inspected at this commit:
- Cargo.toml blob 2faa980513380ba493c7035d5f050df5100e1b59: workspace 0.21.0, Rust edition 2024, MIT OR Apache-2.0, explicit dependency versions.
- rust-toolchain.toml blob 35440c48c9e69d34a72a2882f2cdd7bf9ba631f3: 1.99.1.
- crates/m2-server-core/Cargo.toml blob d161ea68e7450c67a874fa97b79facc329f1e9b8: deterministic state machine, no I/O or clock.
- crates/m2-content/Cargo.toml blob f08920a99653d1733074a5637db1e345dc925c50: validated content format, no I/O.
- crates/m2-protocol/Cargo.toml blob 282cf6249dd300a73858f1ab25d767258e018ae9: frames and message codecs, no I/O.
- crates/m2-server/Cargo.toml blob 2b7458586e47accfb292255f320c132b78da348e: networking, storage, OIDC.
- docs/roadmap.md blob c4aaaac425ebda6c8ad47b6c6f426c14f77208fb: author reports substantial working functionality (world, monsters, combat, items, skill progress, shops, mounts, fishing, chat, warp, persistence, TLS). Not independent verification or 26.2 parity.
- docs/specs/assets.md blob 47473db9ebd57f53d31275d37180619f70c4936c: documented asset-folder runtime inputs; no original Metin2 client needed at runtime if an appropriate independent asset folder exists. No KOS-compatible folder demonstrated yet.
- docs/source-policy.md blob 8a5e81d6d642fae720cd40fcf84ad0f2891f3484: upstream policy separates facts and licensed code from proprietary material. This is a declared policy, not a complete provenance audit.

Execute upstream tests for m2-protocol, m2-content, m2-server-core at exact revision via cargo --locked. No external server access, no proprietary asset import. Build results and metadata retained. If successful, inspect reusable interfaces and validate same KOS behavior contracts; do not reimplement working server features before that comparison. Android remains unqualified for this candidate: winit desktop feature set, fontconfig, clipboard, launcher, native Android surface/input/lifecycle, and device GPU require evidence.

## Candidate 2: Quantum Core X
Repository https://github.com/MeikelLP/quantum-core-x at b814054847d0f0be1b78a225da807f42bd0fe40c.
- LICENSE blob a612ad9813b006ce81d1ee438dd784da99a54007, MPL-2.0; covered files require license compliance on redistribution.
- README blob a51b9e8fe86b99bcd9674fd84892e427a01ecec8: open source server, explicitly excludes rights to Metin2 art/lore.
- src/global.json blob 8e1c474c084d70f4b7860788cc372cadc88a64ea: SDK 11.0.100, Microsoft.Testing.Platform. Developer guide still mentions SDK 10. Pinned configuration controls qualification.
- src/QuantumCore.slnx blob ec0fbcd487a997716986713f5acb7c839957d754: auth/game executables, networking, data and caching, seven test projects, benchmark project.
- .github/workflows/dotnet-pipeline.yml blob 92169b6d24dbb704925227d7f72d57c7d13cb251: upstream build and test commands. Only these test steps replicated; no publish, registry write or deployment.
- Developer guide blob 012ccdbaaf1a471e00d71d0975aafcd7fb814c91, user guide blob 26f64891d3aea2a08f2a12f03d381b78716bba63: TMP4/40250-compatible client; setup for testing. Not an Android client or reference 26.2.

Execute exact SDK and upstream solution build/test. A passing build is not sufficient to choose QCX; inventory gameplay and storage, determine interface compatibility, license scope, and compare actual scenarios. No copyrighted game data fetched.

## Existing port candidates
Cemre and Lupus2 remain evidence sources rather than cleared dependencies; their pinned guides explicitly identify unresolved rights. EnriqueGF/metin2-godot MIT original contributions are a scoped candidate for independent reusable components; the documented 40250 feasibility work is not the selected version baseline or a finished Android game.

## V14 traceability
V-005, V-025/026, V-136, V-146, V-163/164/165/166, V-198 through V-205, V-195, V-271/272: architecture, reuse, provenance and common test gates remain open pending results. V-050/053/135: KOS debug APK and one emulator touch run qualified on main at 883cd547ff4256c46e72029034e0f6079d1088aa (runs 48565178708,48565178959,48565179146 SUCCESS), not AAB, physical ARM64, multiplayer UI or full lifecycle. V-059/060/061/062/063/254/255/256/257/258: 68 KOS tests cover original prototypes, not reference rule parity; do not change historical V14 status to verified. Preserve immutable V14 and attach actual evidence as deltas.

## Acceptance and next gates
- Pass/fail or blocked with exact logs, versions and dependency evidence. Never infer build success from README.
- Inspect source and license scope per reused file before integration; scan dependencies. Do not copy entire unrelated projects.
- Compare common functional scenarios, actual service persistence and load before final server choice. Prefer existing working implementation when applicable and eligible.
- Keep Android client qualification independent of server selection. No new guessed gameplay rules or values. No new costs, deployment, secrets, or imported proprietary content.
