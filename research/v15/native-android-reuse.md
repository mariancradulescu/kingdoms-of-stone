# Native Android reuse evidence — V15
Date: 2026-12-10. OWNER requires evidence-first reuse and parallel GitHub execution wherever independent. No product rule inferred from a fixture.

## Confirmed preceding gates
OpenM2 at 6f6e5710d56439c2212725105d856aef410d007b, run 48572707671:
- android-core job 149244790676 SUCCESS: m2-core, m2-protocol, m2-content, m2-assets and transitive m2-formats checked unmodified for aarch64-linux-android and x86_64-linux-android; artifact 16417654342.
- android-render job 149244791671 SUCCESS: m2-render and m2-ui checked unmodified for aarch64-linux-android; artifact 16417781830.
- postgres job 149244791496 SUCCESS: 64 tests passed, zero ignored/failed; upstream no-assets gate passed; artifact 16417093755.
- These results qualify the measured scope only. cargo check is not a linked APK or actual rendering.

## Native execution and dependency gates
New independent jobs: native-existing-tests links the original protocol vector test at both Android ABIs with NDK 28.0.13004108, inspects ELF LOAD alignment, and executes the original test in API35 x86_64 emulator via adb. This is native Android command-line execution, not an installed game. The existing verified emulator procedure is reused, not reinvented. Three fail-fast-disabled matrix jobs check unchanged m2-net, m2-audio, m2-cli on ARM64 and preserve target-specific dependency graphs and errors. A failure is an investigation result, not a basis for a guessed implementation.

## Pinned upstream platform evidence
- crates/m2-protocol/tests/openm2_vectors.rs 41ffcaf16f253468feedde699c30fc0eef8f7dbc: self-contained byte-exact vectors and property tests.
- crates/m2-cli/src/window.rs 3e566f3bb609f8f80078b218f6aebfd5e971214b and play.rs f51228e9bd5893342e4691ab74f9f0d2832ce8b6: existing winit ApplicationHandler, EventLoop::new and desktop mouse events; no verified Android activity entry point or touch/lifecycle handling.
- crates/m2-cli/src/clipboard.rs 1d70ddf7d2792b1c15af43d7e35925435c1ed8b3: arboard clipboard.
- crates/m2-net/src/tls.rs fa84455c448fce1857695dded855dacdeb1265a2: pinned-key and OS trust paths. Never replace certificate checking with an insecure bypass.
- https://docs.rs/winit/0.30.13/winit/platform/android/index.html : documented android-native-activity feature and AndroidApp binding to EventLoop builder. Reuse window/renderer code where feasible; qualify resume/suspend and surface recreation.
- https://docs.rs/rustls-platform-verifier/0.7.1/rustls_platform_verifier/android/index.html : Android JVM initialization plus Kotlin integration required for system trust.
- https://developer.android.com/guide/practices/page-sizes : NDK r28+ and 16 KiB native library alignment; actual ELF checks are not equivalent to a 16 KiB device run or signed APK qualification.

Remaining gates: native entrypoint/packaging, mobile touch/lifecycle, TLS initialization, full renderer runtime and original/licensed asset folder; target-specific license/advisory audit; no selection of final architecture yet. No unlicensed game files imported, no deployment, no costs.
