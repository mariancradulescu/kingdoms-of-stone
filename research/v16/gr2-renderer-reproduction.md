# V16 — reproduce historical GR2 render qualification from source
Base 9d28ed4b541a40194e029419ded75c4328cf1484. Pending exact-head CI.

The format-7 and numeric-fidelity workflows depended on prior host artifact 16435935074 (recorded ZIP hash 76445069e2d02bda54e05efbcace02ae50e4f27206303cf38a9ffe99e87b10a1). Its expiry would make otherwise reproducible tests fail. The new shared script builds the upstream native OpenM2 executable from the same commit, 6f6e5710d56439c2212725105d856aef410d007b, used by PR36's source-built renderer. These two historical GLBs contain no KOS texture manifest, so the baseline uses the unmodified upstream renderer. The separate texture workflow retains the adapted renderer tests.

Keep the upstream source commit, lockfile blob, toolchain, licenses, build log and executable hash in the same execution's evidence. This verifies build provenance, not byte-for-byte equality to the historical artifact. No previous failure or acceptance criterion is erased. Numerical/structural comparisons and actual four-pose native rendering stay unchanged; the actual pose capture is now also retained. Increase timeouts for the extra compilation and remove the now-unnecessary actions:read permission. The old artifact and prior results remain historical evidence.

This is durability of the regression checks; it is not new game content, Android rendering validation or reference visual parity.
