# Clear MCSP native decoder and modern record intake — 2026-12-11

Continue the whole native product and permanent multi-source acquisition mandate. PR66 exact head 59c7878efc36234740fdf2ae400245839d5ce9fa passed Foundation 48786892491 and actual paired native corpus 48786892493; merged 5c1ff26d29579067282737f17c86b40dacd2ef1b. OWNER_MANDATE section 9 is now permanent on main. The complementary assembler has real native archive readback and paired importer baseline parity on the partitioned upstream test fixture; no authentic modern game files acquired by that test.

## Verified technical sources and scope
- https://metin2.dev/docs/pages/file-formats/crypted-object-r7/ documents MCOZ/LZO and MCSP/Snappy, outer header and inner algorithm marker. https://metin2.dev/docs/pages/file-formats/eterpack-r9/ documents later EterPack type 6 (protected MCSP), which remains outside this increment. No encryption keys retrieved or copied.
- Owsap/m2-proto-unpacker at af97affceb100474e2f04e5eccf642cdbb9223d4 uses Snappy and LZO and modern schema 26.2.9. Its original header layout has already been compiled and verified in PR65. No game files in the independent tool.
- Reuse the existing pure Rust Snappy library https://docs.rs/crate/snap/1.1.2 and https://github.com/BurntSushi/rust-snappy, latest published 1.1.2 at time of research (2026-07-15). crates.io index https://github.com/rust-lang/crates.io-index/blob/master/sn/ap/snap records checksum 199905e6153d6405f9728fe44daace35f8f837bbf830bb6e85fbd5828709a886, non-yanked, no normal dependencies. Pin exactly in Cargo manifest and lock. Source uses MIT/Unlicense per crate metadata. Independent encoder is the existing system libsnappy C library; package versions captured in CI. No compression algorithm reinvented.
- Pinned OpenM2 native base 6f6e5710d56439c2212725105d856aef410d007b container.rs previously rejected MCSP and proto.rs supported item 156/mob 255 only. Adapt the common source container reader to accept clear MCSP, verify matching marker, actual decoded length and bounded sizes before allocation, preserve legacy LZO behavior. Support clear compressed index containers on this same path. Protected MCSP and entry type 6 remain unsupported, no changes to protected access or existing key policy.

## Actual data path
Native example export_clear_modern_proto.rs reads a local unencrypted MIPX v1 211-byte item envelope or MMPT 292-byte mob envelope (the independent 26.2.9 schema), verifies exact count/stride, outer and inner lengths and bounds, exports raw records to a new file. Both clear MCOZ and MCSP use the existing native container interface. This is a separate lossless intake path, not gameplay mapping. Local command after building the example in the pinned workspace:
```sh
kos_export_clear_proto item /local/eligible/item_proto /local/item.clear
kos_export_clear_proto mob /local/eligible/mob_proto /local/mob.clear
python3 tools/prepare_modern_proto.py --source-layout 26.2.9 --item-clear /local/item.clear --mob-clear /local/mob.clear --out /local/modern-records
```
Only use accessible eligible sources. Do not copy rights-restricted data into repository or artifacts. A matching stride does not establish a version or official behavior. Modern record runtime mapping, protected formats, other EterPack variants and full authentic Android reference validation remain open.

## Verification
Dedicated workflow compiles actual common source and full m2-formats regressions with locked dependencies, tests canonical independent MCSP literal and corrupt/truncated/size/protected negative cases, property-based codec roundtrips. Independent C Snappy encoder creates test-only modern payloads; native exporter must recover identical bytes; PR65 intake reconstructs both tables and verifies digests; strict rejects for wrong stride/length, trailing bytes, protected flag. No game data, no new keys or deployment. CI pending. Other common-source workflows must remain valid. No restart or change to overall target.
