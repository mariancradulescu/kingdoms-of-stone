# Complementary Metin2 corpus assembly — 2026-12-11

OWNER reconfirmed that acquiring and integrating complementary Metin2 sources is a permanent priority, not a phase that ends with choosing an engine. The new OWNER_MANDATE section 9 records this explicitly. Do not wait for one perfect package. No restart, no non-Metin2 art, no assumption of third-party rights.

## Existing reusable implementation
Pinned OpenM2 6f6e5710d56439c2212725105d856aef410d007b already implements normalized EterPack game paths, ArchiveWriter (stored entries), Archive::open/read_name and Vfs. crates/m2-formats/src/eterpack.rs specifies names up to 160 bytes and 32-bit offsets. Existing m2-cli native assets/content importers accept a client/pack folder. The original source is reused, not a second archive implementation. Separate upstream licenses remain recorded by common-source preparation. The new native example is compiled against that same source, not a substitute renderer.

tools/assemble_reference_sources.py accepts a JSON manifest for local eligible decoded resource trees. Each source declares exact version, provenance, permission evidence and game-path mount prefix. These declarations are retained, not independently certified by the assembler. Choose sources by compatibility, completeness and actual version, never by folder name or update timestamp. Same normalized path with identical bytes is deduplicated; differing bytes require an explicit source choice. Within-source case collisions and unused choices reject. Records retain all alternatives and SHA256. The locale.cfg is selected explicitly. Original sources remain unchanged.

Example schema (placeholder paths and metadata, not evidence that these sources have been acquired):
```json
{
  "schema": 1,
  "sources": [
    {
      "id": "base",
      "root": "/local/eligible/base",
      "version": "verified source revision",
      "provenance": "source and revision evidence",
      "permission": "verified permission evidence",
      "mounts": [{"directory": "locale", "prefix": "locale"}]
    },
    {
      "id": "maps",
      "root": "/local/eligible/maps",
      "version": "verified source revision",
      "provenance": "source and revision evidence",
      "permission": "verified permission evidence",
      "mounts": [
        {"directory": "terrain", "prefix": "d:/ymir work"}
      ]
    }
  ],
  "choices": {},
  "locale": {"source": "base", "path": "locale.cfg"}
}
```

Build experiments/openm2/assemble_selected_pack.rs as an example in pinned m2-cli (see CI). Run:
```sh
python3 tools/assemble_reference_sources.py --manifest /local/sources.json --out /local/assembled --packer /local/kos_pack_selected
python3 tools/prepare_reference_corpus.py --client /local/assembled/client --out /local/imported --openm2 /local/openm2 --server /local/openm2-server
```
The second command is the established paired importer; server group, collection and map inputs remain supported. Use only a complete successful assembly. Outputs are local; no automatic upload of game files, scripts or keys. No game script execution, no bypass of protected archives. The assembly tool uses ASCII normalized game paths (including d:/ymir work), max 160 bytes, max file and batch 64 MiB, max 4096 entries per archive and bounded inventory. These are currently explicit intake limits, not claims about the modern reference. It stores original selected bytes in compatibility archives, not claims that the modern source format is classic EterPack. Modern proto records still need native runtime mapping; PR65's lossless 26.2.9 schema is not automatically converted to classic.

## Required verification
Python regressions: disjoint complementary files, identical duplicate, differing file choice, rejection of ambiguity and unsafe input, bounded batching. Native Rust reader verifies every written entry against local source bytes. Actual paired test partitions the original upstream test fixture into two sources, creates a differing alternative and identical duplicate, assembles, compares every game path and byte using original Vfs, runs actual assets and content importers, server validator and reconciliation, compares parsed server content and paired identities against baseline. All prior PR63/64 gates remain mandatory. Test fixture only, no claim of authentic graphics or 26.2.10. CI pending.

## Checkpoint
PR64 integrated 351bf8ad4501bf0b4f4a699fa5916d5ffd7c3bfe, exact head 53617bc549d8a12ee52f1797af912d6717ce3ffb, four 48780813748/48780813796/48780813925/48780813764 SUCCESS, postmerge 48782827023 SUCCESS. PR65 exact head d54e303746c76b0108909db198a12edc6438a3aa, Foundation 48782797255 and original-header Windows ABI qualification 48782797538 SUCCESS; merged 2dc505cdbe7965d8d44e534c674296478a3692e2. These verify the 26.2.9 independent schema, not actual modern game data or physical Android-device operation. Priority remains actual lawful complementary acquisition, modern compression/archive support, full reference gameplay and native visuals. No external server/deployment/purchase.
