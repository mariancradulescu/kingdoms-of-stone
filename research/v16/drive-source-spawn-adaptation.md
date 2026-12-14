# Actual Drive source adaptation — 2026-12-14

OWNER: use the existing private Drive corpus, adapt rather than rebuild, keep the newest verifiable official reference and make incremental updates simple. Public repository and existing engine unchanged. No new IAM infrastructure.

Actual Drive originals recovered and hash-checked against the preserved SHA256SUMS: OpenM2 88f0c42d4fcd950095c95cf5f5e7f0857c3c799cd1aa8013691821622e9ab378; proto unpacker 359516c2cf0130c477263516659bd249c9b38178cedf2c629b2153c086b26d86; Tieru supplement 325f053d8becf30070e4d1bebd161408a7770e7b1e11d1cfbe008f315cb13d51; MT2009 PLUS Server 2.12.0 0acd4048d078111dd3b0fcb7cc96aa1cecc0d739bc7b580152c58e8dc1dcf431 (43,520 entries); MT2009 PLUS server update 2.44.0 bda468ed87601c857937fe815b068b7d650d0df1fdf6bdcac9d6e333515c570c (10,968 entries). No original assets or private identifiers in Git.

The 2.12.0 archive's actual group.txt has 833 definitions (831 distinct), 2,410 member rows; group_group.txt has 224 definitions (223 distinct), 853 choices, no dangling pack references. The existing strict duplicate check prevents importing this population. Inspection of the local source loader shows child nodes traversed in file order and first successful map insertion retained; the collection loader reads but does not pass the probability column to its member insertion method, whose default is one. The 2.44.0 update contains a compatible member header but no replacement mob_manager.cpp or group tables; this is not proof of full update runtime compatibility. The new explicitly selected profile maps this observed 2.12.0 source behavior to the existing native pack engine, records shadowed definitions and raw weights, uses effective unit weights, keeps strict default for all other sources. It is not a statement of official modern Metin2 behavior. Original source code is not copied. Inspect source rights before using game tables or content in a distributable product; the archive's NOTICE excludes third-party game content and serverfiles from its general project license.

Local conversion with the existing converter:
```sh
python3 -m tools.convert_group_collections --group-txt /local/group.txt --group-group-txt /local/group_group.txt --out /local/converted --encoding latin1 --policy relative_weight_v1 --source-profile mt2009_2_12_loader_v1
```
The same option is available in prepare_reference_corpus as --group-source-profile. No source-specific semantics inferred for another archive. Native integration with actual client/server content is not yet demonstrated.

Incremental update: use the existing assembly and compare workflow for a new official version. When more source data arrives for the SAME official target, pass --refresh-same-reference with both version labels equal; no artificial version increment required. This only reports differences, not automatic installation or gameplay acceptance. Last exact public official client version located remains 26.2.10 (official RO maintenance thread page 30), not a claim about the current live binary. Keep modern releases as target, historic sources complementary only.

PR verification pending at creation. No APK, no actual scene, no public redistribution of private content, no change to repository visibility.
