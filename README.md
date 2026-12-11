# Kingdoms of Stone

Native Android MMORPG (APK, hardware-accelerated 3D, no browser or WebView) targeting the complete Metin2 experience 1:1. Working title; commercial trademark clearance pending; no claim of official affiliation. See [binding reference fidelity and reuse rules](docs/REFERENCE_FIDELITY.md).

**Status:** technical Android APK, graphical offscreen client and multiplayer integration tests exist; no complete playable 1:1 Android release or public server yet.

- [Binding permanent OWNER mandate — Metin2-only content, native Android, complete-base reuse](docs/OWNER_MANDATE.md)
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
