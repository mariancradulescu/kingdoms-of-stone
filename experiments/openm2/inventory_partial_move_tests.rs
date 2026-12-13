
// Reuse the pinned upstream items.rs test harness and its authored content.
#[test]
fn kos_partial_inventory_move_and_reconnect() {
    use m2_protocol::profile::openm2::{ClientMessage, MoveItem};
    let mut h = harness();
    let game = edited(&mut h, "alice", "Alice", |c| {
        c.items = items(&[(0, RED_DROP, 150), (1, RED_DROP, 195),
                          (2, IRON_BLADE, 1), (4, PEBBLE, 12)]);
    });
    enter(&mut h, game);
    let send = |h: &mut Harness, game: ConnId, from: u16, to: u16, count: u8| {
        h.send(game, ClientMessage::MoveItem(MoveItem {
            from_window: 1, from_slot: from, to_window: 1, to_slot: to, count,
        }));
    };
    let snapshot = |h: &Harness| {
        let c = &h.store.characters.values().find(|(_, c)| c.name == "Alice").unwrap().1;
        let mut rows = c.items.iter().map(|i| (i.slot, i.vnum, i.count)).collect::<Vec<_>>();
        rows.sort_unstable();
        rows
    };
    send(&mut h, game, 0, 3, 20); // split into empty cell
    send(&mut h, game, 0, 1, 10); // capacity only 5
    send(&mut h, game, 3, 0, 7); // merge only requested 7
    send(&mut h, game, 3, 1, 4); // full target, no change
    send(&mut h, game, 3, 6, 14); // exceeds 13 remaining
    send(&mut h, game, 2, 8, 2); // exceeds nonstackable count
    send(&mut h, game, 4, 94, 1); // partial move to worn slot refused
    let before = h.sent.len();
    send(&mut h, game, 4, 7, 5); // occupied by the blade footprint: refused
    assert!(!h.sent[before..].iter().any(|(_, m)| matches!(m, ServerMessage::ItemSet(_))));
    let before = h.sent.len();
    send(&mut h, game, 4, 6, 5); // second item type
    let changes = h.sent[before..].iter().filter_map(|(conn,m)| match m {
        ServerMessage::ItemSet(i) if *conn == game => Some((i.slot,i.count)),
        _ => None,
    }).collect::<Vec<_>>();
    assert_eq!(changes,vec![(4,7),(6,5)]);
    send(&mut h, game, 6, 4, 0); // zero retains legacy full move
    send(&mut h, game, 3, 3, 1); // same cell refused
    h.close(game);
    let expected = vec![(0, RED_DROP, 132), (1, RED_DROP, 200),
                        (2, IRON_BLADE, 1), (3, RED_DROP, 13), (4, PEBBLE, 12)];
    assert_eq!(snapshot(&h), expected);
    let game = h.join("alice");
    enter(&mut h, game);
    send(&mut h, game, 3, 8, 0);
    h.close(game);
    assert_eq!(snapshot(&h), vec![(0, RED_DROP, 132), (1, RED_DROP, 200),
                        (2, IRON_BLADE, 1), (4, PEBBLE, 12), (8, RED_DROP, 13)]);
    println!("KOS_INVENTORY_PARTIAL_MOVE_RECONNECT_PASS");
}


#[test]
fn kos_inventory_quickslots_follow_complete_moves_only() {
    use m2_protocol::profile::openm2::{ClientMessage, MoveItem};
    let mut h = harness();
    let game = edited(&mut h, "alice", "Alice", |c| {
        c.items = items(&[(0, RED_DROP, 150), (1, RED_DROP, 195),
                          (2, IRON_BLADE, 1), (4, PEBBLE, 12), (8, RED_DROP, 40),
                          (94, WOOD_BLADE, 1)]);
    });
    enter(&mut h, game);
    for (index, kind, position) in [(0,1,0),(1,1,0),(2,2,0),(3,1,4),(4,1,2)] {
        h.set_quickslot(game,index,kind,position);
    }
    let send = |h: &mut Harness, game: ConnId, from: u16, to: u16, count: u8| {
        h.send(game, ClientMessage::MoveItem(MoveItem {
            from_window: 1, from_slot: from, to_window: 1, to_slot: to, count,
        }));
    };
    let changes = |h: &Harness, before: usize, game: ConnId| {
        h.sent[before..].iter().filter_map(|(conn,m)| {
            if *conn != game { return None; }
            match m {
                ServerMessage::QuickSlotSet(q) => Some((q.index,Some((q.kind,q.position)))),
                ServerMessage::QuickSlotCleared(q) => Some((q.index,None)),
                _ => None,
            }
        }).collect::<Vec<_>>()
    };
    let before=h.sent.len();
    send(&mut h,game,0,3,20);
    send(&mut h,game,0,1,10);
    send(&mut h,game,4,7,5); // sword footprint
    assert!(changes(&h,before,game).is_empty());
    h.set_quickslot(game,5,1,3);
    let before=h.sent.len();
    send(&mut h,game,3,0,0);
    assert_eq!(changes(&h,before,game),vec![(5,Some((1,0)))]);
    let before=h.sent.len();
    send(&mut h,game,0,6,0);
    assert_eq!(changes(&h,before,game),vec![(0,Some((1,6))),(1,Some((1,6))),(5,Some((1,6)))]);
    let before=h.sent.len();
    send(&mut h,game,6,8,0);
    assert_eq!(changes(&h,before,game),vec![(0,Some((1,8))),(1,Some((1,8))),(5,Some((1,8)))]);
    let before=h.sent.len();
    h.use_item(game,2); // equip the blade, replacing old equipment in its bag cell
    assert_eq!(changes(&h,before,game),vec![(4,None)]);
    h.close(game);
    let c=&h.store.characters.values().find(|(_,c)| c.name=="Alice").unwrap().1;
    let mut persisted=c.quickslots.iter().map(|q|(q.index,q.kind,q.position)).collect::<Vec<_>>();
    persisted.sort_unstable();
    assert_eq!(persisted,vec![(0,1,8),(1,1,8),(2,2,0),(3,1,4),(5,1,8)]);
    let game=h.join("alice");
    let before=h.sent.len();
    enter(&mut h,game);
    assert_eq!(changes(&h,before,game),persisted.into_iter().map(|(i,k,p)|(i,Some((k,p)))).collect::<Vec<_>>());
    println!("KOS_INVENTORY_QUICKSLOT_FOLLOW_PASS");
}


#[test]
fn kos_depleted_inventory_shortcuts_are_cleared() {
    let mut h = harness();
    let game = edited(&mut h, "alice", "Alice", |c| {
        c.hp=1; c.sp=0;
        c.items=items(&[(0,RED_DROP,1),(1,BLUE_DROP,1),(2,PEBBLE,3)]);
    });
    enter(&mut h,game);
    for (index,kind,position) in [(0,1,0),(1,1,1),(2,1,2),(3,2,2),(4,1,2)] {
        h.set_quickslot(game,index,kind,position);
    }
    let cleared = |h: &Harness, before: usize| h.sent[before..].iter().filter_map(|(to,m)| match m {
        ServerMessage::QuickSlotCleared(q) if *to==game => Some(q.index),
        _=>None,
    }).collect::<Vec<_>>();
    let before=h.sent.len();
    h.use_item(game,0);
    h.use_item(game,1);
    assert_eq!(cleared(&h,before),vec![0,1]);
    let before=h.sent.len();
    h.drop_item(game,2,4); // invalid count
    h.drop_item(game,2,1); // partial
    assert!(cleared(&h,before).is_empty());
    let before=h.sent.len();
    h.drop_item(game,2,2); // depleted
    assert_eq!(cleared(&h,before),vec![2,4]);
    h.close(game);
    let c=&h.store.characters.values().find(|(_,c)| c.name=="Alice").unwrap().1;
    assert!(c.items.is_empty());
    assert_eq!(c.quickslots.iter().map(|q|(q.index,q.kind,q.position)).collect::<Vec<_>>(),vec![(3,2,2)]);
    let game=h.join("alice");
    let before=h.sent.len();
    enter(&mut h,game);
    let seen=h.sent[before..].iter().filter_map(|(to,m)| match m {
        ServerMessage::QuickSlotSet(q) if *to==game=>Some((q.index,q.kind,q.position)),
        _=>None,
    }).collect::<Vec<_>>();
    assert_eq!(seen,vec![(3,2,2)]);
    println!("KOS_DEPLETED_INVENTORY_SHORTCUTS_PASS");
}
