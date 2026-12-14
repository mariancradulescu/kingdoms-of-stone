# Kingdoms of Stone

Native Android MMORPG (APK, hardware-accelerated 3D, no browser or WebView) targeting a demonstrably superior next-generation MMORPG with Metin2's core identity, three kingdoms and all five classes, including Lycan. Working title; commercial trademark clearance pending; no claim of official affiliation. See [binding reference fidelity and reuse rules](docs/REFERENCE_FIDELITY.md).

**Status:** technical Android APK, graphical offscreen client and multiplayer integration tests exist; no complete playable product, authentic modern-scene acceptance or public server yet.

- [Next-generation product plan and acceptance gates](docs/PRODUCT_DESIGN_PLAN.md)
- [Binding permanent OWNER mandate — native Android, complete-base reuse and next-generation direction](docs/OWNER_MANDATE.md)
- [Current state, verified work and next steps](docs/CONTINUITY.md)
- [Project charter](docs/CHARTER.md)
- [OWNER evidence and reuse-first rule](docs/EVIDENCE_AND_REUSE.md)
- [Architecture and gates](docs/ARCHITECTURE.md)
- [Research continuity](research/README.md)
- [Rights and provenance](docs/PROVENANCE.md)
- [Roadmap](docs/ROADMAP.md)

The repository is public for development visibility. No general open-source license is granted at this time. Third-party components retain their own licenses. Do not add credentials, proprietary third-party game content or personal data.

Run the provisional engine-independent model tests with Python 3.11+:

```sh
python -m unittest discover -s tests -v
```
