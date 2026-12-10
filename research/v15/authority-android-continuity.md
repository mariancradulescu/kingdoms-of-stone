# V15 authority and Android continuity — 2026-12-10

Baseline main: 671cd1cd79b122ef8c75cc7efa26a50e0d85e3bd. Foundation run 48554011257 completed successfully. Preserve V14 snapshot and economy work. No current reference build measurement was performed in this increment.

## Implementation experiment

`kos_model/combat.py` derives synthetic damage, range and cooldown from a server-side skill table, reads trusted actor/target coordinates, and persists the reward, stone HP, cooldown and replay receipt in one transaction. `tests/test_combat.py` covers boundary range, cooldown, rejected commands, reconnect replay, competing final hits, rollback and balance cap. Neither skill values nor reward policy are validated balance decisions or reference-game measurements.

Important unresolved requirements: actual authenticated sessions and peer-to-character binding, server tick persistence across restart, movement validation, map/instance and line-of-sight checks, character skill unlocks, party contribution, respawn identity, common command routing and storage migration. The old encounter.hit helper is NOT a public network API; do not expose it or permit bypassing authority. Combat and market use a matching synthetic cap today, not yet a unified production wallet policy. SQLite is an experiment, not evidence of MMORPG scale.

## Official documentation rechecked

- Godot 4.7 Android export: https://docs.godotengine.org/en/4.7/tutorials/export/exporting_for_android.html — use matching export templates, Java 17 and Android SDK; debug APK evidence distinct from AAB/store release.
- Android Developers: https://developer.android.com/games/engines/godot/godot-export — export and architecture options; test an actual installation, not merely headless execution.
- Godot stable multiplayer: https://docs.godotengine.org/en/stable/tutorials/networking/high_level_multiplayer.html — Android requires INTERNET permission; RPC sender ID is obtained on the receiving side; gameplay-critical decisions must be server-authoritative.
- Godot SceneMultiplayer: https://docs.godotengine.org/en/4.4/classes/class_scenemultiplayer.html — the high-level wire protocol is an engine implementation detail; do not assume interoperability with a non-Godot backend.

## Next experimental gates (not final engine selection)

1. Android debug APK reproducibly generated using the already probed engine revision and matching templates; record SDK, template and archive hashes, package ID, ABI and APK verification. No commercial signing credentials.
2. Install and start on an Android device; check touch, camera, rendering, app suspend/resume and network permission.
3. Two clients and a dedicated local test server: sender-to-character binding, movement, validated attack intent, shared HP, single reward and reconnect. Record latency, duplicate input, disconnect and server restart.
4. Compare Godot-native ENet transport against an independently specified protocol suitable for a separate authoritative server. Do not select solely on local success; measure resource usage, latency, throughput, maintainability and security.
5. Continue V14 unresolved row/source reconciliation separately from implementation; historical documentary coverage does not demonstrate parity.

No deployment, public game access, proprietary assets, commercial publication or paid services used in this increment.
