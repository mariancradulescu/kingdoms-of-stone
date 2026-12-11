//! Read the actual server's validated content model. This does not start
//! listeners, create a database, or convert modern source values.
use anyhow::{Context, Result, ensure};
use std::path::PathBuf;
use serde_json::json;

fn main() -> Result<()> {
    let mut args=std::env::args_os().skip(1);
    let path=PathBuf::from(args.next().context("missing server content folder")?);
    ensure!(args.next().is_none(),"unexpected arguments");
    let content=m2_server::content::load_catalog_dir(&path)?;
    let items:Vec<_>=content.items().map(|r|json!({
        "vnum":r.vnum, "name":r.name, "type":r.kind, "subtype":r.subtype,
        "size":r.size, "anti_flags":r.anti_flags, "flags":r.flags,
        "wear_flags":r.wear_flags, "immune_flags":r.immune_flags,
        "shop_buy_price":r.buy_price, "shop_sell_price":r.sell_price,
        "limits":r.limits.iter().map(|b|[i32::from(b.kind),b.value]).collect::<Vec<_>>(),
        "applies":r.applies.iter().map(|b|[i32::from(b.kind),b.value]).collect::<Vec<_>>(),
        "values":r.values, "sockets":r.sockets, "refined_vnum":r.upgrade,
        "refine_set":r.upgrade_set, "alter_to_magic_item_pct":r.magic_percent,
        "gain_socket_pct":r.socket_percent, "specular":r.specular
    })).collect();
    let mobs:Vec<_>=content.monsters().map(|r|json!({
        "vnum":r.vnum, "name":r.name, "type":r.kind.wire(), "rank":r.rank,
        "battle_type":r.battle, "level":r.level, "max_hp":r.hp,
        "def":r.defence, "exp":r.experience,"damage_range":r.damage,
        "gold":[r.gold[0],r.gold[1]],"damage_multiply":r.damage_multiplier,
        "str":r.stats.st,"dex":r.stats.dx,"con":r.stats.ht,"iq":r.stats.iq,
        "attack_speed":r.attack_speed,"moving_speed":r.move_speed,
        "attack_range_metres":r.attack_range,"aggressive_sight_metres":r.aggressive_sight,
        "aggressive":r.aggressive,"moves":r.moves,"calls":r.calls,
        "regen":r.hp_regen.as_ref().map(|g|json!([g.every,g.percent])),
        "run_speed":r.run_speed
    })).collect();
    println!("{}",json!({"schema":1,"native_content_validated":true,
        "monster_vnum_limit":m2_content::MAX_MONSTER_VNUM,
        "source_apply_kind_limit":u16::MAX,
        "runtime_wide_apply_blocker":content.first_wide_apply(),
        "runtime_extended_template_blocker":content.first_extended_template(),
        "template_value_capacity":12,"template_socket_capacity":7,
        "item_size_limit":m2_content::MAX_ITEM_SIZE,
        "items":items,"mobs":mobs,
        "modern_gameplay_verified":false,"server_started":false}));
    Ok(())
}
