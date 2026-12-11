# OWNER rule: evidence before implementation — 2026-12-10

Permanent project rule: ZERO ASSUMPTIONS. No inferred reference-game values, rules, formulas, probabilities, limits, architecture capabilities, legal rights or completion claims may be represented as established facts. Search existing official sources, public repositories, documented Android ports, forums and version-specific evidence before recreating a component. Reuse verified eligible work instead of rebuilding it unnecessarily. A public file or private server proves availability or reported existence, not copyright authorization. The project charter and provenance controls remain active; no unauthorized code/assets copied, no paid purchase or commercial release without approval.

## Binding OWNER clarification — 2026-12-11
[Permanent mandate](OWNER_MANDATE.md) requires broad search and qualification of complete Metin2 client/server bases before unnecessary subsystem reconstruction, complementary Metin2-only product content, and exclusively native Android delivery. Web research is not an approved runtime. Distinguish source existence, actual completeness, rights, version and integration evidence. No unrelated art or guessed rules.

## Binding OWNER clarification — Metin2 1:1
See [Reference fidelity](REFERENCE_FIDELITY.md). Do not use any unrelated game or generic art as the product's visual direction. The previous technical fixtures, tests, and source audits are not product content or parity proof. Prefer existing Metin2 ports, data interfaces and conversion tools; establish component-specific rights and reference-version compatibility. No guessing or synthetic substitution for missing reference evidence.

## Evidence classes
- DOCUMENTED: exact source, edition/revision, relevant statement, date, limitations.
- OBSERVED: reproducible authorized run and actual output, not merely a README claim.
- REUSABLE: component-specific license/provenance and technical qualification, with attribution.
- UNKNOWN / CONFLICT / BLOCKED: investigate; never substitute a guessed rule.
- ORIGINAL DESIGN: explicit design decision separate from reference parity; do not adopt guessed numerical mechanics. Historical synthetic test values are test fixtures only, not product rules.

## Execution order and boundaries
1. Reference evidence: preserve V14 immutable, link criteria IDs to source revisions, evidence and unresolved conflicts. Primary 26.2, secondary 26.1 per historical OWNER selection; exact profile not fully verified.
2. Reuse-first architecture: pin candidate repositories, inspect license and dependencies, compare build, functionality and Android viability. Do not select Godot or the Python prototype as final without evidence. Avoid repeating finished research or isolated tests that do not address a named gate.
3. Android: reproduce clean emulator render/touch, then physical ARM64, lifecycle, network, memory, frame-time and package qualification. Emulation is not a physical device.
4. Integration: each implementation task has evidence IDs, explicit remaining uncertainty, tests for behavior and interaction, CI on exact revision. Preserve test fixtures as fixtures and prevent them from becoming production config by accident.
5. Content: reference inventory of mechanics, entities and interactions; only reference-appropriate assets with verified rights; no unrelated artwork as a substitute and no copying unlicensed proprietary game files. 
6. Completion: no percentage of final game inferred from unit-test count or documentary coverage. Report verified result, blocker and next concrete gate. No forced restart. No spending.

## Pinned port candidate inventory, inspected 2026-12-10
| Candidate | Exact revision | Evidence | Reuse decision |
|---|---|---|---|
| cemreefe/metin2-android | 4ac33651d49000de95e520e6de4373213dc54405 | README and docs/SELF_HOSTING.md (blob 2e88b03a3c673d5763b0e65669e134983a1df9ab), author article 2026-10-05. Author describes native C++/Java client, embedded server, both ABIs, touch and lifecycle. | Technical reference; root LICENSE path 404, guide explicitly identifies proprietary assets. No direct build/import until provenance resolved. Author's claims not independently tested here. |
| D3yuu/Lupus2-Android | bb8df5f0f7023076c5e73b97ae3e0200612a77cf | README, BUILDING.md (48901bf20a5be0742b28712f0fb8e0ac4e8bf667), THIRD_PARTY_NOTICES.md (07260330313dfc989cac0557303cf55596b006fe). Native ARM64; SDK33, NDK28, Windows-only build verified by author; server absent. | Technical reference; notices explicitly retain rights of legacy middleware and game assets. No blanket reuse. |
| EnriqueGF/metin2-godot | 078d39a41a3ef17c9e09fb9807956cb1a2f16641 | README, LICENSE (MIT, original contributions). Describes 40250/0.4.1 migration, terrain converter and feasibility proof, not finished game. | Audit independently authored files and dependencies for reuse; no original game assets or implied 26.2 parity. |
| OpenM2-dev/openm2 | 6f6e5710d56439c2212725105d856aef410d007b | README, docs/source-policy.md, LICENSE-MIT (f8e47884f6d2f7817c35bf5c6df954c903d859fd), LICENSE-APACHE (d645695673349e3947e8e5ae42332d0ac3164cd7). Declares independent Rust engine/client/server, MIT or Apache 2.0. | Strong candidate for scoped source/build audit with original fixtures, not a confirmed Android port or complete parity. |
| xxMachDxx/client | 57e3f93dbebcff8c0a3eedfcf69e294395372ec2 | Search index calls it Android Metin2; pinned README instead describes generic Node.js client, LICENSE path 404. | Conflicting evidence: do not classify as a usable port without further evidence. |

Sources: https://cemrekarakas.com/posts/2026/10/05/porting-metin2-to-android ; https://metin2.forum/anunt-lupus2-metin2-native-android-client-apk-source-code-t7731 ; https://github.com/cemreefe/metin2-android ; https://github.com/D3yuu/Lupus2-Android ; https://github.com/EnriqueGF/metin2-godot ; https://github.com/OpenM2-dev/openm2 ; https://github.com/xxMachDxx/client.

Existing results: PR #11 merged, 68 tests (48564209131), post-merge foundation/Godot SUCCESS (48564612662,48564612704); PR #5 emulator swangle run 48563930852 SUCCESS, APK artifact 16413178971, screenshot/log artifact 16414566108; actual touch marker, no configured shader-error matches and changed captures. Android physical device and final engine selection still open. No external code imported in this audit.
