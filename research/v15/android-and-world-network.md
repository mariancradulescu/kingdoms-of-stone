# Android qualification and integrated world network — 2026-12-10

Baseline main 9e3c643ddd9fc3f8abac2a93caf3c73b486bc75e, PR #2 merged after 3/3 workflow success. Post-merge runs 48558221279 (foundation), 48558221134 (Godot scene), 48558221303 (Android export) all SUCCESS.

## Android evidence

- Initial HTTP 403 (runs 48556167079 and 48556167250): public metadata request failed; read-only ephemeral CI token corrected access. Subsequent export run 48556516168 failed on required ETC2/ASTC import; fixed in 594b63ead20880414ee7f09807e35b3f544b8d49.
- Run 48558051925 SUCCESS: official engine and matching templates passed SHA-256 metadata checks; runtime 4.7.2.stable.official.ed1daf0bf; JDK 17.0.21.1; APK signature v2/v3 verified; package org.kos.prototype; min SDK 24, target/compile SDK 36; arm64-v8a and x86_64; INTERNET permission; ZIP 16KB alignment check passed. Artifact 16411430721, 57,029,803 bytes (ZIP), SHA-256 41cfde5ca162e8ad9ac3aa459e04dd375a19b92c937366f3984f13b7d50c9e3b, expiry 2026-12-17. This is a debug scene probe, not a game client. No device launch, ELF alignment verification, real touch input, frame timing, or AAB qualification yet.
- Foundation on combined PR #2 and #3: 34/34 tests (run 48558051718).

## Integrated network experiment

The same local TCP handler now accepts bounded movement and attack intent shapes, resolves actor from fixture session, and obtains tick from server-owned clock. The SQLite logical clock persists across recreation and advances atomically under concurrent calls. Four new tests cover two peers, shared reward, motion-to-combat range, rejection of client-supplied tick and actor, restart replay and concurrent tick increments.

Important limits: logical ticks explicitly advanced by a trusted test driver, not a production scheduler; reading tick before an action is not a globally serialized tick-phase barrier. One world; no collision geometry, AOI, live authentication, TLS, durable session issuance, cross-operation command identity, receipt retention, rate limiting, client reconciliation, distributed persistence or Android-to-server networking yet. Transport and engine remain candidates, not final decisions. Next gates: deterministic tick scheduling and ordering, actual Android launch and touch, client-to-server experiment, engine comparison, reference evidence and original gameplay content.

No paid or public deployment. No external proprietary content.
