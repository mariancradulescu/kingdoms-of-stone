#!/usr/bin/env python3
"""Honor the existing native MoveItem quantity, without changing its wire layout."""
from pathlib import Path
import sys
root=Path(sys.argv[1])
p=root/"crates/m2-server-core/src/server/items.rs"
s=p.read_text()
def patch(old,new):
    global s
    if s.count(old)!=1:
        raise ValueError("unexpected inventory move boundary: "+old[:100])
    s=s.replace(old,new)
patch("""    /// MoveItem: the whole stack moves (the count is not read). Into""",
"""    /// MoveItem: count zero moves the whole stack, otherwise the requested
    /// quantity (partial moves only for stackable bag items). Into""")
patch("""        if from == to {
            return;
        }
        if let (Some(there), Some(item)) = (player.bag.get(to), item)""",
"""        if from == to {
            return;
        }
        let requested = if moved.count == 0 { held.count } else { moved.count };
        if requested > held.count || requested == 0 {
            return;
        }
        let partial = requested < held.count;
        if partial && (from >= BAG || to >= BAG || !item.is_some_and(|i| i.stackable())) {
            return;
        }
        if let (Some(there), Some(item)) = (player.bag.get(to), item)""")
patch("""            self.merge(conn, from, to, held, there, item.stack());""",
"""            self.merge(conn, from, to, held, there, item.stack(), requested);""")
patch("""                .fits(&content, to, size_of(&content, held.vnum), Some(from)),""",
"""                .fits(&content, to, size_of(&content, held.vnum),
                      if partial { None } else { Some(from) }),""")
patch("""        player.bag.set(from, None);
        player.bag.set(to, Some(held));
        if worn_before || position_of(to).is_some()""",
"""        let left = partial.then(|| Held { count: held.count - requested, ..held });
        player.bag.set(from, left);
        player.bag.set(to, Some(Held { count: requested, ..held }));
        if worn_before || position_of(to).is_some()""")
patch("""        self.send(conn, item_set(from, None));
        self.send(conn, item_set(to, held));
    }

    /// A stackable item moved onto the same item: as many as the stack
    /// takes move onto it, the rest stays.
    fn merge(&mut self, conn: ConnId, from: u16, to: u16, held: Held, there: Held, stack: u8) {
        let moved = stack.saturating_sub(there.count).min(held.count);""",
"""        self.send(conn, item_set(from, left));
        self.send(conn, item_set(to, held));
    }

    /// Move at most the requested quantity and the available capacity.
    /// Any untransferred quantity stays in the source stack.
    #[allow(clippy::too_many_arguments)]
    fn merge(&mut self, conn: ConnId, from: u16, to: u16, held: Held, there: Held, stack: u8, requested: u8) {
        let moved = stack.saturating_sub(there.count).min(requested);""")
p.write_text(s)
