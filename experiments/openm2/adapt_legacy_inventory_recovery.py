#!/usr/bin/env python3
"""Repair unambiguous legacy stacks before activation; never save a lossy load."""
from pathlib import Path
import sys

root = Path(sys.argv[1]) / "crates/m2-server-core"

def patch(path, old, new):
    p = root / path
    s = p.read_text()
    if s.count(old) != 1:
        raise ValueError(f"{path}: unexpected recovery boundary {old[:80]}")
    p.write_text(s.replace(old, new, 1))

patch("src/server/items.rs", """    /// Whether \x60held\x60 may lie at \x60slot\x60: in the bag where its places are""",
"""    /// Normalize historical oversized stacks transactionally. Only
    /// ordinary bag quantities with known stack rules and no socket
    /// state may be split. Preserve the source slot and use the same
    /// allocation rules as current grants. Refusal leaves this bag exact.
    pub(super) fn repair_legacy_stacks(&mut self, content: &Content) -> bool {
        let excess: Vec<_> = self.items().filter_map(|(slot, held)| {
            let item = content.item(held.vnum);
            let cap = item.map_or(1, Item::stack);
            (held.count > cap).then_some((slot, held, cap, item.is_some()))
        }).collect();
        if excess.is_empty() {
            return true;
        }
        let mut planned = self.clone();
        for (slot, held, cap, known) in excess {
            if !known || cap == 0 || slot >= BAG || held.sockets != [0; 3] {
                return false;
            }
            planned.set(slot, Some(Held { count: cap, ..held }));
            if planned.give(content, held.vnum, held.count - cap).is_none() {
                return false;
            }
        }
        *self = planned;
        true
    }

    /// Whether \x60held\x60 may lie at \x60slot\x60: in the bag where its places are""")

patch("src/server/select.rs", """    /// the maximum come down to it; stored items with no place in the bag
    /// are left out.""",
"""    /// the maximum come down to it. Refuse an unrecoverable inventory
    /// before entering the world so the original storage is not overwritten.""")
patch("src/server/select.rs", """        let vid = self.take_vid(Holder::Player(conn));
        let (max_hp, max_sp) = maxima(&self.config, &character);""",
"""        // Validate the detached candidate before allocating a player or
        // entering a state that can save. Never discard unresolved rows.
        let (mut bag, lost) = Bag::from_stored(&self.content, &character.items);
        if !lost.is_empty() || !bag.repair_legacy_stacks(&self.content) {
            self.close(now, conn, "inventory recovery required");
            return;
        }
        let vid = self.take_vid(Holder::Player(conn));
        let (max_hp, max_sp) = maxima(&self.config, &character);""")
patch("src/server/select.rs", """        let (bag, lost) = Bag::from_stored(&self.content, &character.items);
        let quickslots = quickslots_of(&character.quickslots);""",
"""        let quickslots = quickslots_of(&character.quickslots);""")
patch("src/server/select.rs", """        for item in lost {
            self.event(Event::ItemLeftOut {
                character: character.id,
                vnum: item.vnum,
                count: item.count,
            });
        }
""", "")

# Keep the existing full-bag wear/refusal regression, but remove the
# extra invalid necklace: a separate regression now verifies lossless
# refusal of that precise old input instead of accepting item loss.
patch("tests/items.rs", """        list.push((95, PEBBLE, 1));
        c.items = items(&list);""", """        c.items = items(&list);""")
patch("tests/items.rs", """    h.note("a pebble worn as a necklace goes to a free place, and there is none");
    enter(&mut h, game);""", """    h.note("a full bag with valid worn equipment");
    enter(&mut h, game);""")
patch("tests/snapshots/items__a_full_bag_keeps_worn_items_on.snap",
      "-- a pebble worn as a necklace goes to a free place, and there is none",
      "-- a full bag with valid worn equipment")
patch("tests/snapshots/items__a_full_bag_keeps_worn_items_on.snap",
      "   -> event: character 1: 1 of item 3005 had no place in its bag and were left out\n", "")

p = root / "tests/items.rs"
with p.open("a") as out:
    out.write("""

fn kos_saved_items(h: &Harness) -> Vec<StoredItem> {
    h.store.characters.values().find(|(_, c)| c.name == "Alice").unwrap().1.items.clone()
}

fn kos_legacy_refused(h: &mut Harness, game: ConnId, before: &[StoredItem]) {
    h.sent.clear();
    h.events.clear();
    h.select(game, 0);
    assert!(!h.sent.iter().any(|(conn, packet)| *conn == game &&
        matches!(packet, ServerMessage::MainCharacter(_))));
    assert!(h.events.iter().any(|event| matches!(event,
        m2_server_core::Event::Closed { conn, reason }
        if *conn == game && reason == "inventory recovery required")));
    assert_eq!(kos_saved_items(h), before);
}

#[test]
fn kos_legacy_inventory_splits_and_persists_without_losing_quantity() {
    let mut h = harness();
    let game = edited(&mut h, "alice", "Alice", |c| {
        c.items = items(&[(0, RED_DROP, 255), (3, RED_DROP, 190)]);
        c.quickslots = vec![m2_server_core::store::QuickSlot { index: 0, kind: 1, position: 0 }];
    });
    enter(&mut h, game);
    h.close(game);
    let saved = kos_saved_items(&h);
    assert_eq!(saved, items(&[(0, RED_DROP, 200), (1, RED_DROP, 45), (3, RED_DROP, 200)]));
    let character = &h.store.characters.values().find(|(_, c)| c.name == "Alice").unwrap().1;
    assert_eq!(character.gold, 500);
    assert_eq!(character.quickslots.len(), 1);
    assert_eq!(character.quickslots[0].position, 0);
    let game = h.join("alice");
    enter(&mut h, game);
    h.close(game);
    assert_eq!(kos_saved_items(&h), saved);
}

#[test]
fn kos_legacy_inventory_full_bag_refuses_and_preserves_storage() {
    let mut h = harness();
    let game = edited(&mut h, "alice", "Alice", |c| {
        let mut list = vec![(0, RED_DROP, 255)];
        list.extend((1..90).map(|slot| (slot, RED_DROP, 200)));
        c.items = items(&list);
    });
    let before = kos_saved_items(&h);
    kos_legacy_refused(&mut h, game, &before);
    let retry = h.join("alice");
    kos_legacy_refused(&mut h, retry, &before);
}

#[test]
fn kos_legacy_inventory_ambiguous_socket_metadata_refused() {
    let mut h = harness();
    let game = edited(&mut h, "alice", "Alice", |c| {
        c.items = vec![StoredItem { slot: 0, vnum: RED_DROP, count: 201, sockets: [7, 9, 0] }];
    });
    let before = kos_saved_items(&h);
    kos_legacy_refused(&mut h, game, &before);
}

#[test]
fn kos_legacy_inventory_unplaced_item_refuses_instead_of_discarding() {
    let mut h = harness();
    let game = edited(&mut h, "alice", "Alice", |c| {
        let mut list: Vec<(u16, u32, u8)> = (1..90).map(|slot| (slot, PEBBLE, 1)).collect();
        list.push((0, WOOD_BLADE, 1));
        list.push((94, IRON_BLADE, 1));
        list.push((95, PEBBLE, 1));
        c.items = items(&list);
    });
    let before = kos_saved_items(&h);
    kos_legacy_refused(&mut h, game, &before);
}
""")
