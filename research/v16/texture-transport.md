# Texture pixels and native source preservation — V16
2026-12-11. Continuation from main 5f26aee841bfea02a86cf36d9fe7de4c06a80c25, PR32/34 material graph qualification. Metin2 1:1 on Android remains binding. Internal fixtures are not product content.

## Observed gaps and source evidence
Knit exports material references/geometry but its original material exporter has a TODO. KOS now preserves those references; metadata alone does not display any image. The existing OpenM2 importer converts DDS/TGA to PNG. OpenM2's render specification explicitly notes that a DDS file's stored mip levels are not in that PNG and minified rendering can differ. The same candidate distinguishes alpha coverage (BC1/one-bit DDS masks/TGA alpha) from opaque DDS alpha used for gloss. Preserve source bytes and defer interpretation to its original decoder instead of flattening all alpha into transparency or regenerating authored DDS mips.

OpenM2 default HEAD rechecked through GitHub: unchanged at 6f6e5710d56439c2212725105d856aef410d007b. Independent MIT/Apache implementation, no game data. Exact source seams:

| Source | Blob | Reused behavior |
|---|---|---|
| m2-assets/src/texture.rs | bf954ec7fcc7fdd2de87e6a20af9186a9d003128 | Actual normalized path, then model-folder lookup; no global basename search |
| m2-formats/src/dds.rs | 0f8e3e9ba0fbd455903d916298fe874777838bb3 | Original DDS writer, parser and every stored mip decoder |
| m2-formats/src/tga.rs | e587134d6a2b2e5d19e580e2a00c22c179918ea8 | Original TGA writer and decoder, including RLE/orientation/alpha |
| m2-render/src/png.rs | 686ed9aec1e3139cfdf0aa5a45bbbba1762b54e3 | Original RGBA8 PNG encoder/decoder |
| m2-render/src/model.rs | 1d15a37eb2582767184710bd0c80eab336ff825d | Original TextureData from DDS/TGA, original DDS mip chain and coverage policy |
| m2-update/src/hash.rs | 00cc96ddcf465b5b81583045a3db3593c01e115b | Existing SHA256, no additional hashing dependency |
| m2-cli/src/view.rs | 06b596134ee39975b1f354c77a61bad5c296623e | Existing model read/texture upload seam used by view and load_parts |
| docs/specs/render.md | cad2e20c99f58e52f97926bdf6ba5309e00d5ee8 | Candidate gamma, alpha and known PNG mip-loss behavior; not modern Metin2 parity proof |

No EUPL code is copied into the Rust candidate. The existing separate Knit process exports the qualified binary fixture; Python transports JSON/references; the existing glTF Transform CLI 4.5.1 packs the standard PNG images and model buffers. Keep each component's own licenses with test evidence.

## Implementation and acceptance
Reuse the exact original GR2 fixture writer and existing MaterialFileProbe. An adapter of the original Rust APIs writes internal DDS BC2 (32x16, six deliberately different mip levels) and bottom-up RLE TGA (16x32, RGBA including hidden RGB under zero alpha). The exact existing `material_texture` policy selects references from the source graph. The policy is explicitly recorded as OpenM2's, not approved as the original game's shader behavior.

Bind PNG base images without deleting the original material graph or changing UVs/triangle assignments. Name textures by source identity, retain the original DDS/TGA containers as simple local sidecars, and record their SHA256, dimensions and level count in `extras.kosOriginalTextures`. This is a package of GLB plus its declared source sidecars; the GLB alone is only the portable base-image fallback.

A narrow native load adapter validates this metadata and every required source hash, compares decoded source base pixels with the embedded PNG, then routes the same model texture to the original DDS/TGA loader with `Alpha::AsFile`. The original decoder/GPU code loads the original DDS levels; TGA follows the original candidate's generated-mip policy. Ordinary GLBs without KOS source metadata retain existing behavior. Declared KOS sources with missing files, duplicate/missing image identity, unsafe filenames, unknown schema, changed dimensions, lost mip counts, altered bytes or different PNG pixels fail before rendering. Disk source symlinks are refused.

Preserve original artist-path identity separately from transport filenames: the model layer keeps the original name and embedded source index, and its validated payload is passed to the existing texture upload path. The native source identity must agree with the retained GR2 graph. This keeps the original `SourceSkin`/`--texture` basename matching; a missing requested replacement retains the original embedded source. The render gate explicitly replaces `b.tga` by its original name and compares frames, then requests a missing replacement and requires byte-exact original pixels.

Required exact-head checks:

- Every stored mip's RGBA and exact source container bytes retained; independent Pillow base decode agrees for DDS and TGA.
- Original hidden RGB/alpha preserved in PNG; packed PNG bytes, UV floats, index order and material identity unchanged.
- Native readback restores two textures, six DDS levels and one TGA source image, coverage false/true according to the original candidate.
- Existing native renderer loads the package, draws four poses with actual textures, and reports no missing-texture fallback or graphics validation error. Captures are internal fixtures and not product visual evidence.
- Actual failure-injection cases test the native decoder and packer, with original positive data restored and accepted afterwards.
- Existing graphical NativeActivity builds for ARM64 and x86_64 include the adapter and the existing emulator entry check. That entry check stops at the missing-authorized-reference-content gate, so it does not exercise texture rendering on an Android device.

The host renderer for this workflow builds from the exact pinned source, independent of expiring historical artifact 16435935074. Other older GR2 workflows still reference that artifact; this increment does not claim to have repaired all historical workflows.

## Limits
This is actual texture transport and native loading code with authored binary interoperability inputs. No modern Metin2 game files, reference footage, complete shader mappings, real map/character content, physical-device rendering, performance or 1:1 product acceptance is provided by these tests. The candidate's own material fallback/alpha/lighting choices remain distinct from version-specific reference truth. JPEG, source formats beyond the qualified DDS/TGA cases, map/effect-specific loaders and full game-content integration need their own applicable evidence. Do not silently drop unsupported data or substitute unrelated art.

Execution outcomes and exact revisions are recorded in the development checkpoint after Actions completes; failures remain in the history. No spending, external game servers or commercial publishing.

Initial exact head 33155e41e160f19839588a09864475b42c073f16: native host build and both Android ABI builds succeeded. Texture run 48723131150 reached actual binary decode and GLB packing, then its Python reader failed with `KeyError: alphaMode`. The packer omitted OPAQUE, the normative default in KhronosGroup/glTF specification/2.0/schema/material.schema.json. The reader now uses that specified default; no image/UV/material/mip comparison or tolerance is relaxed. Preserve the failed run as evidence.
