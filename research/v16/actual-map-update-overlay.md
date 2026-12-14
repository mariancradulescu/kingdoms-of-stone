# Recovered MT2009 map updates — 14 December 2026

Recovered client update 2.0.72 from the eight existing Drive parts: 728,228,733 bytes, SHA256 aacc07b1196a0d3cb5945fce84d506a6b5564dfd6156231342528ea1ee91a437, original receipt match. 135 outer entries, 64 INDEX/DATA pairs. All 64 index headers have a nonzero protected MCOZ length; no inner decoding performed.

Actual server ZIP comparison: 2.12.0 contains 194 spawn table files across 83 map identities; 2.44.0 contains 58 files across 16 maps. One overlapping file has changed, 57 are added. Combined selection has 251 files across 98 maps (35 with all four categories, 63 incomplete). No case conflict or duplicate found within these populations. This is a candidate local source overlay, not proof of full release compatibility or official parity.

Use existing native importer rather than reconstructing map tables:
```sh
python3 -m tools.stage_server_map_updates --archive /local/base.zip --archive /local/update.zip --out /local/staged
# supply /local/staged/maps to existing prepare_reference_corpus --server-map-root
```
Only explicit compatible-family ZIPs oldest first. Preserve unmentioned baseline files, respect explicit empty replacements, retain source hashes and missing categories. Do not mix independent server families arbitrarily. Local receipt contains file identities and is not published. No original data or proprietary code committed; only project-owned adapter and tests. The modern distribution's rights remain as documented by its NOTICE. Actual native world import remains pending an eligible compatible client corpus.


## Actual source schedule compatibility — 14 December 2026

The recovered 2.12.0 and 2.44.0 regen.cpp **and regen.h** were inspected. Both GetSpawnDelay implementations choose between time and endTime when endTime is nonzero; the world regen_event calls GetSpawnDelay for its recurring delay. Special h constrains spawning by server clock and d changes the initial scheduling. The existing native runtime instead uses fixed death-relative timers, so replacing an interval with its lower bound or treating special rows as ordinary would invent behavior. A dungeon event's fixed delay does not justify applying it to world spawns.

Local actual-byte verification of the partition algorithm on the 251 selected files / 98 maps: 32,235 noncomment rows, 31,859 ordinary syntax candidates, 334 ordinary interval rows, 39 high-traffic-hours rows and 3 delayed-first-spawn rows. 45 affected files. Every original file reconstructed byte-for-byte from candidate plus deferred line records. Parsed timer bounds preserve source interpretation, including the repeated unit suffix observed in one original upper bound. No claim that ordinary syntax means complete source gameplay semantics.

The existing stage command now accepts the explicit --partition-source-schedules option, retains the original maps directory and creates a separate maps_ordinary_candidate directory and local receipt. The partial candidate is not the complete world and is not automatically used by native import. The 376 deferred rows are preserved in full (original line number and bytes, interpreted timer bounds, schedule flag). Native scheduling adaptation and real client/server gameplay remain pending. No original data committed or redistributed. The complete-client Drive transfer was retried through both available routes and still returns HTTP 413 on Armonia2; no supported authenticated byte-range action found. No new infrastructure or public archive sharing.

## Native periodic single-monster candidate

Of the 334 ordinary interval rows, actual local inspection found 186 m rows, 185 with count exactly one and simple timer tokens. The remaining 148 ordinary group/collection rows, one count-two m row and 42 special rows remain deferred. The new native opt-in parser, content schema and server world timer support ordinary count-one interval rows: inclusive whole-second draws, immediate initial population, periodic checks even while occupied, no death-relative restart. The underlying server still reuses its native corpse-removal, entity and placement logic; event-rate overrides, exact original lifetime/release semantics, group/shared slots and special schedules are not certified. No claim of 185 imported rows until a compatible real client and server run succeed. Default import and fixed timers are unchanged. The same-source wrapper forwards --source-single-intervals only for an explicitly supplied server map root. Existing originals and partition stay untouched; use only the eligible subset when opting in. CI exercises actual importer, content readback and native world timer. No private files published.
