#!/usr/bin/env python3
"""Allocate incoming item quantities atomically within existing stack limits."""
from pathlib import Path
import sys

p = Path(sys.argv[1]) / "crates/m2-server-core/src/server/items.rs"
s = p.read_text()

def patch(old, new):
    global s
    if s.count(old) != 1:
        raise ValueError("unexpected bag allocation boundary: " + old[:100])
    s = s.replace(old, new, 1)

patch("""        if left > 0 {
            let slot = self.free_place(content, size_of(content, vnum), None)?;
            changes.push((slot, Held::new(vnum, left)));
        }
        for (slot, held) in &changes {""",
"""        // Reserve all new footprints before mutating the bag. A grant
        // can exceed one stack, including nonstackable items (stack == 1).
        // If any placement fails, neither existing merges nor new items
        // are committed. The caller retains the original payment/loot.
        let size = size_of(content, vnum);
        let mut occupied = self.taken(content, None);
        while left > 0 {
            let slot = (0..BAG).find(|slot| {
                cells(*slot, size).is_some_and(|mut covered| {
                    covered.all(|cell| !occupied.contains(&cell))
                })
            })?;
            occupied.extend(cells(slot, size)?);
            let quantity = left.min(stack);
            if quantity == 0 { return None; }
            changes.push((slot, Held::new(vnum, quantity)));
            left -= quantity;
        }
        for (slot, held) in &changes {""")

patch("""    #[test]
    fn stored_items_out_of_place_move_or_are_left_out() {""",
"""    #[test]
    fn kos_bag_grant_respects_stack_cap() {
        let content = content();
        let mut bag = Bag::default();
        assert_eq!(bag.give(&content, 30, 255).unwrap(),
                   [(0, Held::new(30, 200)), (1, Held::new(30, 55))]);
        assert_eq!(bag.count_of(30), 255);
        assert!(bag.items().all(|(_, held)| held.count <= 200));
    }

    #[test]
    fn kos_bag_grant_merges_then_splits_remainder() {
        let content = content();
        let mut bag = Bag::default();
        bag.set(3, Some(Held::new(30, 190)));
        assert_eq!(bag.give(&content, 30, 255).unwrap(),
                   [(3, Held::new(30, 200)), (0, Held::new(30, 200)),
                    (1, Held::new(30, 45))]);
        assert_eq!(bag.count_of(30), 445);
    }

    #[test]
    fn kos_bag_grant_nonstackable_reserves_separate_footprints() {
        let content = content();
        let mut bag = Bag::default();
        assert_eq!(bag.give(&content, 20, 3).unwrap(),
                   [(0, Held::new(20, 1)), (1, Held::new(20, 1)),
                    (2, Held::new(20, 1))]);
        assert_eq!(bag.taken(&content, None).len(), 9);
        assert_eq!(bag.count_of(20), 3);
    }

    #[test]
    fn kos_bag_grant_failure_keeps_existing_merge_and_free_cell_unchanged() {
        let content = content();
        let mut bag = Bag::default();
        for slot in 0..BAG {
            bag.set(slot, Some(Held::new(10, 1)));
        }
        bag.set(3, Some(Held::new(30, 190)));
        bag.set(0, None);
        let before: Vec<_> = bag.items().collect();
        // 10 fit into slot 3, 200 in free slot 0, 45 cannot fit.
        assert_eq!(bag.give(&content, 30, 255), None);
        assert_eq!(bag.items().collect::<Vec<_>>(), before);
        assert_eq!(bag.count_of(30), 190);
    }

    #[test]
    fn kos_bag_grant_nonstackable_failure_is_atomic() {
        let content = content();
        let mut bag = Bag::default();
        for slot in 1..BAG {
            bag.set(slot, Some(Held::new(10, 1)));
        }
        let before: Vec<_> = bag.items().collect();
        assert_eq!(bag.give(&content, 10, 2), None);
        assert_eq!(bag.items().collect::<Vec<_>>(), before);
    }

    #[test]
    fn stored_items_out_of_place_move_or_are_left_out() {""")
# Preserve the existing no-merge rule for socketed grants. An oversized
# stack with metadata is ambiguous: do not clone, truncate or redistribute
# sockets across items. Refuse it before changing the bag or ground loot.
patch("""        if held.sockets == [0; 3] {
            return self.give(content, held.vnum, held.count);
        }
        let slot = self.free_place(content, size_of(content, held.vnum), None)?;""",
"""        if held.count == 0 {
            return None;
        }
        if held.sockets == [0; 3] {
            return self.give(content, held.vnum, held.count);
        }
        let cap = content.item(held.vnum).map_or(1, Item::stack);
        if held.count > cap {
            return None;
        }
        let slot = self.free_place(content, size_of(content, held.vnum), None)?;""")

patch("""    #[test]
    fn stored_items_out_of_place_move_or_are_left_out() {""",
"""    #[test]
    fn kos_socketed_grant_preserves_exact_metadata() {
        let content = content();
        let mut bag = Bag::default();
        let held = Held { vnum: 20, count: 1, sockets: [17, 0, u32::MAX] };
        assert_eq!(bag.give_held(&content, held), Some(vec![(0, held)]));
        assert_eq!(bag.get(0), Some(held));
        assert_eq!(bag.taken(&content, None).len(), 3);
    }

    #[test]
    fn kos_socketed_grant_does_not_merge_even_matching_metadata() {
        let content = content();
        let mut bag = Bag::default();
        let held = Held { vnum: 30, count: 100, sockets: [7, 9, 0] };
        bag.set(0, Some(held));
        assert_eq!(bag.give_held(&content, held), Some(vec![(1, held)]));
        assert_eq!(bag.get(0), Some(held));
        assert_eq!(bag.get(1), Some(held));
        assert_eq!(bag.count_of(30), 200);
    }

    #[test]
    fn kos_socketed_grant_refuses_oversized_stack_without_mutation() {
        let content = content();
        let mut bag = Bag::default();
        bag.set(3, Some(Held::new(30, 190)));
        let before: Vec<_> = bag.items().collect();
        let held = Held { vnum: 30, count: 201, sockets: [7, 9, 0] };
        assert_eq!(bag.give_held(&content, held), None);
        assert_eq!(bag.items().collect::<Vec<_>>(), before);
    }

    #[test]
    fn kos_socketed_grant_refuses_multiple_nonstackable_items() {
        let content = content();
        let mut bag = Bag::default();
        let held = Held { vnum: 20, count: 2, sockets: [17, 0, 9] };
        assert_eq!(bag.give_held(&content, held), None);
        assert_eq!(bag.items().count(), 0);
    }

    #[test]
    fn kos_socketed_grant_refuses_empty_quantity() {
        let content = content();
        let mut bag = Bag::default();
        for sockets in [[7, 9, 0], [0; 3]] {
            let held = Held { vnum: 30, count: 0, sockets };
            assert_eq!(bag.give_held(&content, held), None);
        }
        assert_eq!(bag.items().count(), 0);
    }

    #[test]
    fn kos_socketed_grant_full_bag_preserves_all_existing_items() {
        let content = content();
        let mut bag = Bag::default();
        for slot in 0..BAG {
            bag.set(slot, Some(Held::new(10, 1)));
        }
        let held = Held { vnum: 30, count: 20, sockets: [7, 9, 0] };
        let before: Vec<_> = bag.items().collect();
        assert_eq!(bag.give_held(&content, held), None);
        assert_eq!(bag.items().collect::<Vec<_>>(), before);
    }

    #[test]
    fn stored_items_out_of_place_move_or_are_left_out() {""")
p.write_text(s)
