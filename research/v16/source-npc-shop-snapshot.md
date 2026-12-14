# Original NPC shop snapshot adaptation

Continuation at 3c19b68c0aaf4969189d9d880a30ac586009e7d0. Reused the private MT2009 Plus 2.12.0 world SQL snapshot (archive SHA256 0acd4048d078111dd3b0fcb7cc96aa1cecc0d739bc7b580152c58e8dc1dcf431; world.sql SHA256 03aba48d5e57da867f14ca4e57e24d00cca9bc55147e4e6ff7a11c6ee0a486b4). Actual local literal-only extraction: 28,473 item_proto rows, 1,680 mob_proto rows, 44 shops, 602 shop_item rows. No SQL or legacy server executed. No player or account data extracted.

Source CShop::SetShopItems uses dwGold multiplied by count, except ITEM_FLAG_COUNT_PER_1GOLD (bit 3), when price is count divided by dwGold (or count for zero gold). Do not use shop_buy_price for the base offer. Source cross-empire multiplier, Valentine event price, event flags, special shop currencies and update migrations are not covered. The snapshot is not the final 2.44.0 database; INSERT IGNORE supplements and later mutations must not be blindly applied or inferred. Native 5x8 shop grid and maximum stack 200 inspected in pinned OpenM2 model. The adapter retains the exact base offer values and defers an entire shop on any unsupported good rather than silently presenting a truncated selection.

Local actual snapshot result: 12 standard direct-NPC shop candidates, 129 goods, 473 deferred goods in 32 shops; all 602 accounted for. 31 shops lack direct NPC bindings; one direct NPC shop contains nonrepresentable counts (500/1000). Additional reasons overlap, including empty shop and grid overflow. Candidate TOML readback verified 129 goods, no zero prices. The source archive is unchanged. No original data or proprietary code committed.

Local use:
```sh
python3 -m tools.convert_source_shops --archive /local/MT2009-PLUS-Serwer-2.12.0.zip --out /local/shop-candidate
python3 -m tools.qualify_operator_content --content /local/paired/content --operator /local/shop-candidate/operator --out /local/qualified-shops --server /local/openm2-server
```

The existing native operator validator must check the actual imported item/NPC identities, stack limits, geometry and sell-back price constraints. The conversion alone is not qualified gameplay, and price behavior is baseline-only even if native validation succeeds. No automatic activation, no modern official parity claim, no change to rendering or storage architecture. Actual matching client content not yet available.