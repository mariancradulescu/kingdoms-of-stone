#!/usr/bin/env python3
"""Preserve native item quickslot integrity during accepted upgrades."""
from pathlib import Path
import sys

root=Path(sys.argv[1])
def patch(path,old,new):
    p=root/path
    s=p.read_text()
    if s.count(old)!=1:
        raise ValueError(f"unexpected anchor in {path}")
    p.write_text(s.replace(old,new,1))

patch("crates/m2-server-core/src/server/items.rs",
      "const QUICK_ITEM: u8 = 1;", "pub(super) const QUICK_ITEM: u8 = 1;")
p="crates/m2-server-core/src/server/upgrades.rs"
patch(p,"GiveItem, ServerMessage, Upgrade, UpgradeCost, UpgradeOffer, UseItemOnItem,",
      "GiveItem, QuickSlotCleared, ServerMessage, Upgrade, UpgradeCost, UpgradeOffer, UseItemOnItem,")
patch(p,"use super::items::{BAG, Held, item_set, position_of, size_of};",
      "use super::items::{BAG, Held, QUICK_ITEM, item_set, position_of, size_of};")
patch(p,"        let changes = bag.changes(&player.bag);\n        player.bag = bag;",
      """        let changes = bag.changes(&player.bag);
        // Only accepted mutations can clear bindings, and only cells
        // emptied by this transaction. Partial stacks and in-place
        // replacements retain their bindings; skills are independent.
        let mut cleared = Vec::new();
        for (index, quick) in (0u8..).zip(player.quickslots.iter_mut()) {
            if quick.is_some_and(|(kind, position)| {
                kind == QUICK_ITEM && changes.iter().any(|(place, held)| {
                    *place == u16::from(position) && held.is_none()
                })
            }) {
                *quick = None;
                cleared.push(index);
            }
        }
        player.bag = bag;""")
patch(p,"""        for (place, held) in changes {
            self.send(conn, item_set(place, held));
        }
        let was = name(plan.held.vnum);""",
      """        for (place, held) in changes {
            self.send(conn, item_set(place, held));
        }
        for index in cleared {
            self.send(conn, ServerMessage::QuickSlotCleared(QuickSlotCleared { index }));
        }
        let was = name(plan.held.vnum);""")


# The preview already requires a living player and a distinct bag
# scroll. Enforce those same preconditions on the confirmation path.
patch(p,"""        if self.stage(conn) != Some(Stage::Game) {
            self.close(now, conn, "a game message outside the game");
            return;
        }
        let by = match (upgrade.smith, upgrade.scroll) {""",
      """        if !self.may_handle_items(now, conn) {
            return;
        }
        let by = match (upgrade.smith, upgrade.scroll) {""")
patch(p,"        let slot = upgrade.slot;\n        let still = self",
      """        let slot = upgrade.slot;
        if slot >= BAG || matches!(by, By::Scroll(at) if at >= BAG || at == slot) {
            return;
        }
        let still = self""")
