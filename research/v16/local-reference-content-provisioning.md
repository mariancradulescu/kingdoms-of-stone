# Local Metin2 reference content provisioning (2026-12-11)
A real client corpus is not bundled. This is the native debug APK's private installation path; no game content is replaced with other art. Use an existing local Metin2 client directory supplied by the operator or a folder already imported by the project's adapted host tool. No upload to GitHub or external transfer other than ADB to the explicitly selected Android device. The native app uses the existing internal_data_path/assets and launch.json convention. The tool requires a fresh app-private content directory and refuses overwrite. It stops the app, streams only the checked asset folder, verifies every file's SHA-256 on the device, verifies the manifest digest, and moves launch.json last. The device key is created locally by existing native key sign-in, not exported. For interrupted first installation, preserve existing content and inspect app-private assets/launch.json before retrying; no automatic deletion of committed content.
 
Example (operator supplies actual paths and authorized server pin):
```sh
python tools/install_reference_content.py --openm2 /path/to/adapted/openm2 \
  --client /path/to/local/metin2 --out /path/to/new-import \
  --host 192.168.1.10 --server-key sha256:<64-hex-digits>
```
For a pre-imported asset folder, replace --client and --out with --assets. For several ADB devices specify --serial. No implicit external endpoint or browser login. Debuggable APK required for run-as; not the final distribution/install architecture. Existing importer and checker must be built from adapted source. This does not bypass client pack protection or download assets. The tests validate deterministic archive bytes, path/endpoint rejection, local simulated device SHA-256 and no-overwrite behavior, not physical Android execution. Actual Android provisioning and authentic modern visuals remain open. PR50 same-run graphical server integration is separate, pending. No new game assets in this change.
