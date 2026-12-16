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
p.write_text(s)
