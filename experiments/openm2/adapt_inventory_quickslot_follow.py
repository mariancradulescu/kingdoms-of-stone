#!/usr/bin/env python3
"""Keep item quickslots attached across accepted inventory moves."""
from pathlib import Path
import sys
p=Path(sys.argv[1])/"crates/m2-server-core/src/server/items.rs"
s=p.read_text()
def patch(old,new):
    global s
    if s.count(old)!=1:
        raise ValueError("unexpected move binding boundary: "+old[:100])
    s=s.replace(old,new,1)
patch("""/// The bag and what is worn, by place.""",
"""/// Rebind shortcuts only when an accepted operation removes the complete
/// source stack. Equipment has no supported item quickslot position.
fn moved_quickslots(slots: &mut [Quick; QUICKSLOTS], from: u16, to: u16) -> Vec<ServerMessage> {
    let mut updates = Vec::new();
    if from >= BAG {
        return updates;
    }
    for (index, quick) in (0u8..).zip(slots.iter_mut()) {
        if *quick != Some((QUICK_ITEM, from as u8)) {
            continue;
        }
        if to < BAG {
            let position = to as u8;
            *quick = Some((QUICK_ITEM, position));
            updates.push(ServerMessage::QuickSlotSet(QuickSlotSet {
                index, kind: QUICK_ITEM, position,
            }));
        } else {
            *quick = None;
            updates.push(ServerMessage::QuickSlotCleared(QuickSlotCleared { index }));
        }
    }
    updates
}

/// The bag and what is worn, by place.""")
patch("""        player.bag.set(to, Some(Held { count: requested, ..held }));
        if worn_before || position_of(to).is_some()""",
"""        player.bag.set(to, Some(Held { count: requested, ..held }));
        let shortcuts = if left.is_none() {
            moved_quickslots(&mut player.quickslots, from, to)
        } else { Vec::new() };
        if worn_before || position_of(to).is_some()""")
patch("""        self.send(conn, item_set(from, left));
        self.send(conn, item_set(to, held));
    }""",
"""        self.send(conn, item_set(from, left));
        self.send(conn, item_set(to, held));
        for message in shortcuts { self.send(conn, message); }
    }""")
patch("""        player.bag.set(to, Some(onto));
        self.send(conn, item_set(from, left));
        self.send(conn, item_set(to, Some(onto)));""",
"""        player.bag.set(to, Some(onto));
        let shortcuts = if left.is_none() {
            moved_quickslots(&mut player.quickslots, from, to)
        } else { Vec::new() };
        self.send(conn, item_set(from, left));
        self.send(conn, item_set(to, Some(onto)));
        for message in shortcuts { self.send(conn, message); }""")
patch("""        if let Some((to, old)) = back {
            player.bag.set(to, Some(old));
        }
        self.gear_changed(conn);""",
"""        if let Some((to, old)) = back {
            player.bag.set(to, Some(old));
        }
        // The source item is now worn. Never retarget its shortcut to the
        // old equipment that may have replaced it in the source cell.
        let shortcuts = moved_quickslots(&mut player.quickslots, slot, target);
        self.gear_changed(conn);""")
patch("""        if let Some((to, _)) = back {
            self.send(conn, item_set(to, now_at(self, to)));
        }
    }""",
"""        if let Some((to, _)) = back {
            self.send(conn, item_set(to, now_at(self, to)));
        }
        for message in shortcuts { self.send(conn, message); }
    }""")
p.write_text(s)
