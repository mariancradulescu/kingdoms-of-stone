# Movement and Android export experiments — 2026-12-10

Baseline main 0d41e7f7d2c3db65a12f67eac3b6132a48b67735; post-merge foundation run 48555529995 SUCCESS. No change to charter or engine decision.

Movement: trusted fixed-step displacement with Euclidean limit (including diagonal), one accepted movement per trusted tick per actor, persistent idempotency, world bounds and atomic rollback. Combat reads the same authoritative position. Values are synthetic. Real tick generation and restart continuity, collision/navmesh, map instances, authentication, rate limiting, client reconciliation and replay retention are still open.

Android: official Godot 4.7 docs https://docs.godotengine.org/en/4.7/tutorials/export/exporting_for_android.html and https://docs.godotengine.org/en/4.7/classes/class_editorexportplatformandroid.html specify the SDK and export options; https://docs.godotengine.org/en/4.7/tutorials/export/exporting_projects.html specifies CLI debug export. Existing 4.7.2 candidate pinned; matching official release assets checked against release metadata SHA-256. Temporary CI debug key only. ARM64 and x86_64 are experimental ABIs. Inspect package ID, manifest permissions, signing, ZIP alignment and APK checksum. ZIP alignment alone does not establish ELF or device 16 KB compatibility. Artifact retention seven days; no release or commercial signing. SDK/engine availability and successful export must be evidenced by the run, not presumed.

Next: actual installation and rendering, touch controls, two-peer protocol with actor binding and server ticks, and independent reference-mechanic/source reconciliation. This is not a playable game or proof of final architecture.
