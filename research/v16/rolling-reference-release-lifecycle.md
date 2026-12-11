# Rolling official reference and update lifecycle — 2026-12-11

OWNER section 10: retain complete 1:1 Android native target, prefer newest verifiable official version, temporarily previous release, several versions behind only as documented recovery. This is a target, not achieved coverage or guaranteed update cadence. Use legal interoperability research, original independent implementations, public specifications, permitted local observations, no protection bypass or unauthorized access.

## Reference checkpoint
- Observed official client: 26.2.10, announced 2026-11-04, verified 2026-12-11: https://board.ro.metin2.gameforge.com/index.php?pageNo=30&thread%2F72388-intretinere-servere%2F=
- Official update family 26.2, released 2026-10-13: https://board.en.metin2.gameforge.com/index.php?pageNo=1&user-post-list%2F47866-web%2F= . Latest public announcements checked; no newer exact number established in this search. Not proof of today's live binary or server revision.
- Active target: 26.2.10. Independently compiled source schema 26.2.9 is qualified for specified table layouts only; not evidence of full previous release or official predecessor sequence.
- Last fully validated reference product: NONE. Historical 40250 remains a complementary technical source, not a release target. Authentic corpus still incomplete.

## Initial official change backlog
| Source release | Change | Product acceptance |
|---|---|---|
| 26.2 (2026-10-13) | Infernal instanced solo dungeons including Depths of Greed, level 75 | OPEN — instances, eligibility, rewards, persistence |
| 26.2 | Yin/Yang seals | OPEN — source semantics, item/bonus/UI/server behavior |
| 26.2 | Extended equipment customization | OPEN — exact content, rules, appearance and inventory compatibility |
| 26.2.10 (2026-11-04) | Guild Yang negative balance correction | OPEN — authoritative ledger and transaction regression |
| 26.2.10 | World boss rank-dependent reward correction | OPEN — reward eligibility and distribution regression |

This is a partial change register, not exhaustive release coverage; do not infer implementation details or invent mechanics from announcements. Server-specific access/monetization rules require separate evidence and lawful independent operation.

## Executable incremental comparison
Use successful local PR66 complementary assembly selection manifests, not loose guessed lists. Compare explicit version labels:
```sh
python3 tools/compare_reference_releases.py --old /local/old/selection.json --new /local/new/selection.json --old-version 26.2.9 --new-version 26.2.10 --out /local/delta.json
```
Report exact selected file identity, changed bytes, added paths, absent paths (not proof of official deletion), provenance/alternative changes, locale delta, counts by subsystem and both manifest SHA256. Reject malformed, duplicate or ambiguous identities and reversed versions. The output is a local data-delta report, not a patch installer, official release verification or gameplay acceptance. Tests use actual assembly inventory function with synthetic source trees. No real modern versions compared yet.

At each release: verify official announcements and candidate source revisions; acquire eligible complementary changes; compare bytes and source evidence; reconcile IDs and dependencies; implement only changes needed; preserve previous data and migration compatibility; test same client/server version, native Android, saved characters, multiplayer, visuals and reference behavior. Record unresolved gaps and rollback prerequisites. Do not silently overwrite selected files or declare that absent resources were removed officially.

PR68 at de286de355250539f0632794812a21a7cc19f463: Foundation 48789909338 and native paired 48789909370 SUCCESS, Android 48789909368 pending at first checkpoint. Keep development of runtime and actual acquisition in parallel; the delta tool does not substitute for either. No restart.
