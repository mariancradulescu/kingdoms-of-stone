# Upstream execution evidence and additional reusable candidates
2026-12-10; direct upstream GitHub Actions logs inspected at pinned commits. No KOS parity or final selection claim.

## Existing candidate tests — avoid treating workflow labels as proofs
| Project / revision | Authentic upstream run | Result verified |
|---|---|---|
| OpenM2 / 6f6e5710d56439c2212725105d856aef410d007b | https://github.com/OpenM2-dev/openm2/actions/runs/45200350292 | Server PostgreSQL job 137781875194 SUCCESS, Windows workspace job and server image SUCCESS; Linux workspace job 137781876086 FAILURE: m2-render GPU test process SIGSEGV. Do not equate server result with client qualification. |
| Quantum Core X / b814054847d0f0be1b78a225da807f42bd0fe40c | https://github.com/MeikelLP/quantum-core-x/actions/runs/48516423272 | Test job 149047573053: build succeeded; test summary 239 succeeded, 0 failed. Author's release/deploy jobs are not replicated by KOS. |
| go-metin2-server / bced45fd3b6118581a0b94113d487c78d1b5fe5d | https://github.com/MikelCalvo/go-metin2-server/actions/runs/47962698684 | Overall SUCCESS but go-checks and docker-build SKIPPED (docs-only change). No claim that code passed at that exact revision. |

## Additional candidate: Go server
https://github.com/MikelCalvo/go-metin2-server/tree/bced45fd3b6118581a0b94113d487c78d1b5fe5d
- README blob 80c6bd27499263af9edc64e588aefc769bb00177: pre-alpha, TMP4-era compatibility, author reports PvE, shared world, items and economy in limited form.
- LICENSE blob 460107fb38c79515ccfd6ccebe0584b2e9af079e: MIT.
- docs/clean-room-policy.md blob 167a53c6f75ba2a8fe6df22c060b4c3c4afdd4d8: forbids unlicensed legacy files and requires independently generated fixtures.
- go.mod blob bb3b452da00e4eb86380a0a99226bf89dbfaaecd: Go 1.26, SQLite and crypto dependencies.
- .github/workflows/ci.yml blob 1a23928e5936a77e62141343629e6a31f0cc7304: existing go test, go vet and binary build.
- docs/qa/smoke.md blob 5b6e5ee91bd42bc656dfd7ad1f6868f06317a822: real-client smoke procedure with reconnect, rewards and inventory. No completed run established by template.
- docs/roadmap.md blob 2ea60df67b15daa04b5f629f54f377eab21dc01a: expressly defers full quests, skill/class formulas, PvP, complete party/guild/trade, content, scale and production operations.
Qualification workflow runs its own tests/static checks/build, with read-only permissions, no live server or third-party game assets. A successful result qualifies only this build and test suite.

## Discovery not yet cleared
- https://github.com/open-mt2/neoeter, fdfd32692b51ec9405bd76689105153bb050e517: README explicitly describes derivation from old client Eterlib; root LICENSE lookup 404. No direct source import. Its organization docs https://open-mt2.github.io/docs/ may be technical references.
- https://github.com/willianmarquess/open-mt2: web listing GPL-3.0, main commit lookup returned 422. Resolve default branch and provenance before considering. 
- https://github.com/iahgod/metin2-singleplayer-mobile: public search index describes browser-based mobile client; direct connector main commit lookup 404, so not qualified or claimed inaccessible everywhere.
- https://metin2.gg/en/blog/metin2-android-client-build-server-setup: community secondary review, not proof of license, current game parity, or independent build.

V14 evidence links: V-005/V-136/V-146 architecture qualification, V-163/164/165/166 OpenM2, V-195/V-271 reference scope. None is closed by document review or upstream test success alone.
