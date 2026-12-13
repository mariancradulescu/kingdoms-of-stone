
#[test]
fn kos_shop_shortcuts_clear_only_on_accepted_depletion() {
    use m2_protocol::profile::openm2::ServerMessage;
    let mut h=harness();
    let game=warrior(&mut h);
    h.set_quickslot(game,0,1,0);
    h.set_quickslot(game,1,2,0);
    h.set_quickslot(game,2,1,0);
    let cleared=|h:&Harness,before:usize| h.sent[before..].iter().filter_map(|(to,m)| match m {
        ServerMessage::QuickSlotCleared(q) if *to==game=>Some(q.index),_=>None,
    }).collect::<Vec<_>>();
    let before=h.sent.len();
    h.sell(game,0,195); // no shop
    h.talk(game,KEEPER);
    h.sell(game,0,196); // excessive count
    h.sell(game,0,5); // partial
    assert!(cleared(&h,before).is_empty());
    let before=h.sent.len();
    h.sell(game,0,190);
    assert_eq!(cleared(&h,before),vec![0,2]);
    h.close(game);
    let c=&h.store.characters.values().next().unwrap().1;
    assert_eq!(c.gold,1390);
    assert!(c.items.is_empty());
    assert_eq!(c.quickslots.iter().map(|q|(q.index,q.kind,q.position)).collect::<Vec<_>>(),vec![(1,2,0)]);
    println!("KOS_SHOP_DEPLETION_SHORTCUTS_PASS");
}
