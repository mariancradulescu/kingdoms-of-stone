
// Uses the pinned upstream upgrades.rs fixture and harness.
fn kos_cleared(h: &Harness, conn: ConnId) -> Vec<u8> {
    h.sent.iter().filter_map(|(to,msg)| match msg {
        ServerMessage::QuickSlotCleared(x) if *to==conn => Some(x.index),
        _ => None,
    }).collect()
}

#[test]
fn kos_refinement_quickslot_integrity_and_reconnect() {
    let mut h=harness();
    let game=player(&mut h,"alice",|c| c.gold=1000);
    let blade=give(&mut h,game,BLADE,1);
    let grit=give(&mut h,game,GRIT,2);
    let sure=give(&mut h,game,SURE,1);
    let odd=give(&mut h,game,ODD,1);
    for (index,kind,position) in [(0,1,blade),(1,1,grit),(2,1,sure),
            (3,2,grit),(4,1,odd),(5,1,grit)] {
        h.set_quickslot(game,index,kind,u8::try_from(position).unwrap());
    }
    h.sent.clear();
    h.use_item_on_item(game,sure,blade);
    assert!(kos_cleared(&h,game).is_empty());
    h.upgrade(game,None,Some(sure),blade,BLADE);
    assert_eq!(item_at(&h,game,blade),Some(BLADE_1));
    assert_eq!(kos_cleared(&h,game),vec![2]);
    h.sent.clear();
    h.give_item(game,SMITH,blade);
    h.upgrade(game,Some(SMITH),None,blade,BLADE_1);
    assert_eq!(item_at(&h,game,blade),None);
    assert_eq!(item_at(&h,game,grit),None);
    assert!(lines(&h,game).iter().any(|s|s.contains("broke")));
    assert_eq!(kos_cleared(&h,game),vec![0,1,5]);
    h.close(game);
    let (_,c)=h.store.characters.values().find(|(_,c)|c.name=="alice").unwrap();
    let saved:Vec<_>=c.quickslots.iter().map(|q|(q.index,q.kind,q.position)).collect();
    assert_eq!(saved,vec![(3,2,grit as u8),(4,1,odd as u8)]);
    assert_eq!(c.gold,700);
    assert!(!c.items.iter().any(|i|[blade,grit,sure].contains(&i.slot)));
    let game=h.join("alice");
    h.sent.clear();
    h.select(game,0);
    h.enter(game);
    let restored:Vec<_>=h.sent.iter().filter_map(|(to,msg)| match msg {
        ServerMessage::QuickSlotSet(x) if *to==game=>Some((x.index,x.kind,x.position)),
        _=>None,
    }).collect();
    assert_eq!(restored,saved);
    println!("KOS_REFINEMENT_QUICKSLOT_RECONNECT_PASS");
}

#[test]
fn kos_refinement_partial_stack_and_refusal_preserve_bindings() {
    let mut h=harness();
    let game=player(&mut h,"alice",|c|c.gold=150);
    let blade=give(&mut h,game,BLADE,1);
    let grit=give(&mut h,game,GRIT,3);
    h.set_quickslot(game,0,1,blade as u8);
    h.set_quickslot(game,1,1,grit as u8);
    h.sent.clear();
    h.upgrade(game,Some(SMITH),None,blade,BLADE);
    assert!(kos_cleared(&h,game).is_empty());
    h.sent.clear();
    h.upgrade(game,Some(SMITH),None,blade,BLADE_1);
    assert_eq!(lines(&h,game),["You do not have enough gold."]);
    assert!(kos_cleared(&h,game).is_empty());
    h.say(game,0,"/gold 1000");
    h.sent.clear();
    h.upgrade(game,Some(SMITH),None,blade,BLADE_1);
    assert_eq!(kos_cleared(&h,game),vec![0]);
    assert_eq!(item_at(&h,game,grit),Some(GRIT));
    h.close(game);
    let (_,c)=h.store.characters.values().find(|(_,c)|c.name=="alice").unwrap();
    assert_eq!(c.quickslots.len(),1);
    assert_eq!(c.quickslots[0].position,grit as u8);
    assert_eq!(c.items.iter().find(|i|i.slot==grit).unwrap().count,1);
    println!("KOS_REFINEMENT_QUICKSLOT_PARTIAL_AND_REFUSAL_PASS");
}
