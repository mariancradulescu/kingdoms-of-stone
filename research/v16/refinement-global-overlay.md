# Explicit global refinement overlay — 2.44.0 on recovered 2.12.0 snapshot

The recovered update has a separately selected global mode, not unconditional replacement and not proof of official modern Metin2 parity. Source refine_global_2x.sql SHA256 912bc29fd08b5eb2cf2631a73c28a542d70afbc9eeaeed657e33534b5b37729a. Its original temporary-table selection requires the material IDs to exist, the source and result items to exist, and the previous target to match (or tr=1 with no previous target). The apply script subsequently saves/restores old mappings when selecting global/mt2009 mode. This converter reads only numeric tuples and reproduces the selection on the explicit supplied baseline; never executes SQL, never claims the missing intervening migrations have been applied.

Actual local execution of apply_overlay and convert_tables on the two recovered archives: 438 overlay recipes, 4003 steps, 848 material index rows; 2430 selected steps using 153 recipes. 1573 steps deferred (all missing both source and target; 1185 also missing material). 285 unused overlay recipes not activated. No collisions with baseline recipe IDs. All selected steps are within native candidate limits. Combined 1382 recipes, 2662 total candidate transitions, of which 2430 have revised recipe IDs. The 18 missing-set references in the baseline are not resolved. Baseline remains unchanged. This verifies candidate conversion, not the native runtime or gameplay.

Use the existing converter with an explicit optional update:
```sh
python3 -m tools.convert_source_refinement --archive /local/MT2009-PLUS-Serwer-2.12.0.zip --global-update /local/mt2009plus-metin2-server-update-2.44.0.zip --out /local/global-refine-candidate
```
The separate output contains operator/upgrades.toml, transitions.json and a receipt. Reconciliation with imported client item transitions and actual server operator validation remain necessary before activation; no automatic change to an existing content directory. No source data published.
