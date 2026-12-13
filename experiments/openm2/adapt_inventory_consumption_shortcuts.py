#!/usr/bin/env python3
"""Clear item shortcuts when accepted consumption removes their stack."""
from pathlib import Path
import sys
root=Path(sys.argv[1])/"crates/m2-server-core/src/server"
def patch(file,old,new):
    p=root/file
    s=p.read_text()
    if s.count(old)!=1:
        raise ValueError(f"{file}: unexpected anchor {old[:80]}")
    p.write_text(s.replace(old,new,1))

patch("items.rs","/// The bag and what is worn, by place.", """/// Clear item shortcuts for one depleted cell, without affecting skill bindings.
pub(super) fn depleted_quickslots(slots: &mut [Quick; QUICKSLOTS], slot: u16) -> Vec<ServerMessage> {
    let mut updates = Vec::new();
    if slot < BAG {
        for (index, quick) in (0u8..).zip(slots.iter_mut()) {
            if *quick == Some((QUICK_ITEM, slot as u8)) {
                *quick = None;
                updates.push(ServerMessage::QuickSlotCleared(QuickSlotCleared { index }));
            }
        }
    }
    updates
}

/// The bag and what is worn, by place.""")
patch("items.rs","""        player.bag.set(slot, after);
        let (vid, percent) = (player.vid, player.health_percent());
        self.send(conn, item_set(slot, after));""","""        player.bag.set(slot, after);
        let shortcuts = if after.is_none() {
            depleted_quickslots(&mut player.quickslots, slot)
        } else { Vec::new() };
        let (vid, percent) = (player.vid, player.health_percent());
        self.send(conn, item_set(slot, after));
        for message in shortcuts { self.send(conn, message); }""")
patch("ground.rs","use super::items::{BAG, Held, INVENTORY, item_set};",
      "use super::items::{BAG, Held, INVENTORY, depleted_quickslots, item_set};")
patch("ground.rs","""        player.bag.set(drop.slot, after);
        player.drops.push(now);
        self.send(conn, item_set(drop.slot, after));""","""        player.bag.set(drop.slot, after);
        let shortcuts = if after.is_none() {
            depleted_quickslots(&mut player.quickslots, drop.slot)
        } else { Vec::new() };
        player.drops.push(now);
        self.send(conn, item_set(drop.slot, after));
        for message in shortcuts { self.send(conn, message); }""")
patch("shops.rs","use super::items::{BAG, Held, item_set};",
      "use super::items::{BAG, Held, depleted_quickslots, item_set};")
patch("shops.rs","""        player.bag.set(slot, left);
        player.character.gold = gold;
        self.send(conn, item_set(slot, left));""","""        player.bag.set(slot, left);
        let shortcuts = if left.is_none() {
            depleted_quickslots(&mut player.quickslots, slot)
        } else { Vec::new() };
        player.character.gold = gold;
        self.send(conn, item_set(slot, left));
        for message in shortcuts { self.send(conn, message); }""")
