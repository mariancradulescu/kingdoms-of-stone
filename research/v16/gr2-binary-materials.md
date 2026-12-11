# Material graphs read from binary GR2 — V16
2026-12-11. Continuation of the Metin2 1:1 Android project, same repository.

PR32 is merged at aa405b3c774f389fa6d947bbda7ad976f59d804e. Its exact head a3624e156d10af8eef968a00d0c36eda7af70530 passed Foundation 48718530613, material graph 48718530596, format-7 conversion 48718530687 and numerical conservation 48718530594. Material artifact 16489392258; numeric artifact 16488284828. The material graph gate used objects injected **after** reading the original author's geometry-only GR2. It did not establish binary material parsing.

This increment closes that specific test gap by reusing the exact original OpenGr2ndma make_yarn_worm.py builder and Writer (de364b5669e3dc899956ce6c18632b7bc053bcb0, blob 9b477616e756d535ae8cacd35eeeb2a0797e9b36). The fixture adapter supplies material, texture, layout and binding type definitions to that writer. Geometry, skeleton and animation generation remain the author's code. It writes actual uncompressed little-endian 32-bit format-7 GR2 with two distinct same-name materials, nested maps, a cycle, shared texture references, two triangle groups, null and zero metadata and all four layout components. No new decoder, game assets, game formulas or product art.

Schema seams verified against exact Knit 30c0b48255bd3e8c845dd6de77aefded1eb7fd4e:

| Source | Blob | Field used |
|---|---|---|
| Knit/TypeDefinitions/Material.cs | 6329ab9a0bff0761d888edc7496a082737813c00 | Name, Maps, Texture |
| Knit/TypeDefinitions/MaterialMap.cs | 11d4a2e9e9407a6938d914e95a7d32e0e881c6af | Usage; source `Map` mapped to Material |
| Knit/TypeDefinitions/MaterialBinding.cs | 516d6d300bb42ee9c515dec8b9d45a4b6da5e1c8 | Material reference |
| Knit/TypeDefinitions/Texture.cs | ca309ae2a2db7d72eb6d5aba3392b89e66fcce43 | FromFileName, type, dimensions, encoding, SubFormat, Layout |
| Knit/TypeDefinitions/TextureLayout.cs | 6a5b6e319096e4c92262e6d916c6f701dedad3f9 | BytesPerPixel and four component shifts/bits |
| Knit/Granny2File.cs | 12773ea06773b43cb60a59a6805f639c9a41ce85 | Existing pointer cache and typed material deserialization |

Independent OpenGr2ndma gr2info must read two textures and three materials from the bytes. A separate C# probe only parses the file and checks actual object reference identity across root tables, mesh bindings, nested maps, textures and cycles; it injects nothing into the root. The same adapted Knit exporter and actual glTF Transform packer must preserve the graph and exact triangle-group assignments under the original strict verifier. Keep the prior injected-object gate as a separate regression, and retain binary input, glTF/BIN/GLB, hashes, source diff and readback reports.

Limits remain: an authored interoperability fixture is not a real Metin2 asset or a modern corpus; no embedded texture pixels, shader/PBR/alpha semantics, compressed variant coverage, final engine choice or 1:1 rendering acceptance is established by this gate. Next substantive content work requires qualified source/version/provenance, existing texture resolution/decoding and actual pixel/animation comparison. No cost or commercial distribution.
