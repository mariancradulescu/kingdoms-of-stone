# Recovered level-conditioned drops

Continuation of #130. Inspected recovered server item_manager_read_tables.cpp and item_manager.cpp, plus char_battle.cpp Reward ordering: experience distribution precedes CreateDropItem; the limit group uses killer level >= level_limit and an independent 1..1000000 roll against truncated f32(10000 * source percent). This differs from neutral standard drops (range 4000000); it is not a weighted kill group.

All 78 original limit groups (687 rows) have distinct monster IDs; all four fields per row. Actual local conversion on the same SHA-verified private 2.12 archive produced 675 additional compatible rows; 12 are missing/NPC mob references. Combined candidates 3237/4343, deferred 1106 (699 weighted kill, 258 special groups, 73 unsupported fields, 62 ambiguous numbering, 13 missing/NPC, 1 inexact probability). Both normal and level-limited denominators are kept separately. Local TOML roundtrip passed. No source payload committed.

The existing Drop type and ground loot mechanism now support min_killer_level, absent/0 preserving prior behavior, read/write roundtrip and native gameplay at levels below/equal/above threshold. No new runtime subsystem or paid bonus. Native CI pending; actual paired corpus validation and game balance still outstanding. The five large unsplit archives are not blocked by a new security policy; direct transfer previously returned HTTP 413, and the connected interface has no byte-range input. No Google Cloud.

