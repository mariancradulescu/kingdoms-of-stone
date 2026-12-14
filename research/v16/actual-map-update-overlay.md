# Recovered MT2009 map updates — 14 December 2026

Recovered client update 2.0.72 from the eight existing Drive parts: 728,228,733 bytes, SHA256 aacc07b1196a0d3cb5945fce84d506a6b5564dfd6156231342528ea1ee91a437, original receipt match. 135 outer entries, 64 INDEX/DATA pairs. All 64 index headers have a nonzero protected MCOZ length; no inner decoding performed.

Actual server ZIP comparison: 2.12.0 contains 194 spawn table files across 83 map identities; 2.44.0 contains 58 files across 16 maps. One overlapping file has changed, 57 are added. Combined selection has 251 files across 98 maps (35 with all four categories, 63 incomplete). No case conflict or duplicate found within these populations. This is a candidate local source overlay, not proof of full release compatibility or official parity.

Use existing native importer rather than reconstructing map tables:
```sh
python3 -m tools.stage_server_map_updates --archive /local/base.zip --archive /local/update.zip --out /local/staged
# supply /local/staged/maps to existing prepare_reference_corpus --server-map-root
```
Only explicit compatible-family ZIPs oldest first. Preserve unmentioned baseline files, respect explicit empty replacements, retain source hashes and missing categories. Do not mix independent server families arbitrarily. Local receipt contains file identities and is not published. No original data or proprietary code committed; only project-owned adapter and tests. The modern distribution's rights remain as documented by its NOTICE. Actual native world import remains pending an eligible compatible client corpus.
