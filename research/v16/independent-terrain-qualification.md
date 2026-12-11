# Independent Metin2 terrain geometry qualification — 2026-12-11

Continue the whole native product and OWNER sections 9–10. This increment executes a previously identified complementary existing MIT tool, rather than recreating its terrain stitcher.

- Independent source: https://github.com/EnriqueGF/metin2-godot/tree/078d39a41a3ef17c9e09fb9807956cb1a2f16641, original work MIT (LICENSE cf0c5a4e2dd969881c61718c1def6cb6ef4a59bf), converter tools/convert_city_terrain.py ea80393f6db65dfe0027002f01ec56dabfcd78fc and audit_sources.py c66a74719c0897f5596b4e3c334ca85309d1bd04. Upstream tests test_convert_city_terrain.py 3def8187cd2c715a71a35763b7fb0c88b5b1c2da. No proprietary assets are supplied by this tool. Keep existing native OpenM2 base 6f6e5710d56439c2212725105d856aef410d007b and common adapters. No engine switch.
- Native example qualify_native_terrain.rs uses actual MapSetting, HeightMap, vertex and m2_render PNG encoder/decoder from the same existing source as the asset import. Reads each 131×131 source sector including border and verifies all samples via PNG readback; extracts 129×129 core.
- tools/qualify_reference_terrain.py invokes original independent stitch_height_tiles with strict rejection policy (not prefer_first), checks scales and dimensions, compares all native cores and entire stitched atlas, source hashes and unchanged input. Explicitly bounded complete rectangular maps, at most 128 sectors, 32 per axis. Missing sectors and nonmatching edges reject; irregular maps and larger scope require later qualification, not fabricated fills. Source data remains local. Reports only, no terrain rewriting. Successful geometry comparison does not imply matching visual rendering or official game version.
- Dedicated Actions run independent original terrain tests and actual native example on a nonflat four-sector authored fixture, exact 66,049 global vertices and 515 overlaps, shared corner and independent expected SHA256. Negative tests deliberately disagree at a sector edge and omit one sector. Test data only. CI pending.
- Local invocation after building example in pinned m2-cli:
```sh
python3 tools/qualify_reference_terrain.py --map /local/eligible/map --out /local/terrain-report --native-reader /local/kos_terrain_readback --oracle /local/pinned-metin2-godot
```
Only use eligible local resources. Native maps with authentic graphics remain unverified. Keep actual acquisition and complete modern gameplay fronts in parallel. No external servers, paid tools or distribution.

PR69 integrated b254ee19870743937805bd75e9352d4b52899ec1; postmerge Foundation 48791371130 SUCCESS. PR70 at ea7c4dde96c1be99444ed063b90b76fae3992df3, Foundation 48791973764 and paired native 48791973250 SUCCESS, NativeActivity 48791973252 pending at time of record. No merge before all required checks.
