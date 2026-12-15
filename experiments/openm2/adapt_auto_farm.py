#!/usr/bin/env python3
"""Extend the existing native Fighter/Gatherer with optional bounded PvE automation."""
from pathlib import Path
import sys
root=Path(sys.argv[1])
def patch(path,old,new):
    p=root/path
    s=p.read_text()
    if s.count(old)!=1:
        raise ValueError(f"{path}: expected unique auto-farm anchor {old[:100]}")
    p.write_text(s.replace(old,new,1))

p="crates/m2-cli/src/play.rs"
patch(p,"struct Game {",'''#[derive(Debug, Clone, Copy, PartialEq, Eq, serde::Serialize, serde::Deserialize)]
enum LootMode { All, Include, Exclude }

#[derive(Debug, Clone, Copy, PartialEq, Eq, serde::Serialize, serde::Deserialize)]
enum HuntPriority { Nearest, Monsters, Metin }

/// Player preferences only. Never persist an active automation session.
#[derive(Debug, Clone, PartialEq, Eq, serde::Serialize, serde::Deserialize)]
#[serde(default)]
struct AutoPreferences {
    format: u32,
    monsters: bool,
    stones: bool,
    radius: u32,
    mode: LootMode,
    filters: Vec<String>,
    priority: HuntPriority,
    return_center: bool,
}
impl Default for AutoPreferences {
    fn default() -> Self {
        Self { format: 1, monsters: true, stones: true, radius: 30,
            mode: LootMode::All, filters: Vec::new(), priority: HuntPriority::Nearest,
            return_center: true }
    }
}
impl AutoPreferences {
    fn parse(text: &str) -> Option<Self> {
        let mut p: Self = toml::from_str(text).ok()?;
        if p.format != 1 { return None; }
        p.radius = p.radius.clamp(5,60);
        let mut length=0usize;
        p.filters = p.filters.iter().map(|s| s.trim().to_lowercase())
            .filter(|s| !s.is_empty() && !s.contains(',')).take(64)
            .map(|s| s.chars().take(100).collect::<String>())
            .take_while(|s| { length+=s.chars().count()+2; length<=514 }).collect();
        Some(p)
    }
    fn path(settings: &Path) -> PathBuf { settings.with_extension("auto-farm.toml") }
    fn load(settings: &Path) -> Self {
        use std::io::Read as _;
        let mut text = String::new();
        if let Ok(file) = std::fs::File::open(Self::path(settings))
            && file.take(16_385).read_to_string(&mut text).is_ok()
            && text.len() <= 16_384
            && let Some(p) = Self::parse(&text) { return p; }
        Self::default()
    }
    fn write(&self, settings: &Path) -> Result<()> {
        let path = Self::path(settings);
        if let Some(folder) = path.parent().filter(|p| !p.as_os_str().is_empty()) {
            std::fs::create_dir_all(folder)?;
        }
        let part = path.with_extension("toml.part");
        std::fs::write(&part, toml::to_string(self)?)?;
        std::fs::rename(part,path)?;
        Ok(())
    }
}

#[derive(Debug)]
struct AutoFarm {
    hunt: bool,
    loot: bool,
    monsters: bool,
    stones: bool,
    radius: u32,
    mode: LootMode,
    filters: Vec<String>,
    priority: HuntPriority,
    return_center: bool,
    returning: bool,
    catalog: Vec<(u32,String)>,
    catalog_page: usize,
    origin: Option<Point>,
    attempted: BTreeMap<u32, (u32, Millis)>,
}

impl Default for AutoFarm {
    fn default() -> Self {
        Self { hunt: false, loot: false, monsters: true, stones: true,
            radius: 30, mode: LootMode::All, filters: Vec::new(),
            priority: HuntPriority::Nearest, return_center: true, returning: false,
            catalog: Vec::new(), catalog_page: 0,
            origin: None, attempted: BTreeMap::new() }
    }
}

impl AutoFarm {
    fn active(&self) -> bool { self.hunt || self.loot }
    fn from_preferences(p: AutoPreferences) -> Self {
        Self { monsters: p.monsters, stones: p.stones, radius: p.radius, mode: p.mode,
            filters: p.filters, priority: p.priority, return_center: p.return_center,
            ..Self::default() }
    }
    fn preferences(&self) -> AutoPreferences {
        AutoPreferences { monsters: self.monsters, stones: self.stones, radius: self.radius,
            mode: self.mode, filters: self.filters.clone(), priority: self.priority,
            return_center: self.return_center, ..AutoPreferences::default() }
    }
    fn search_catalog(&mut self, items: Option<&Items>, query: &str) {
        let q=query.trim().to_lowercase();
        let matches=|id: u32, name: &str| {
            q.parse::<u32>().map_or_else(|_|name.to_lowercase().contains(&q),|v| v==id)
        };
        self.catalog.clear();
        self.catalog_page=0;
        if matches(1,"Yang") { self.catalog.push((1,"Yang".to_owned())); }
        if let Some(items)=items {
            self.catalog.extend(items.iter().filter_map(|info| {
                let id=info.record.vnum;
                if id==1 { return None; }
                let name=ground::item_name(Some(items),id);
                matches(id,&name).then_some((id,name))
            }));
        }
    }
    fn catalog_rows(&self) -> &[(u32,String)] {
        let first=(self.catalog_page*4).min(self.catalog.len());
        &self.catalog[first..(first+4).min(self.catalog.len())]
    }
    fn toggle_catalog_row(&mut self, row: usize) {
        if let Some((id,_))=self.catalog_rows().get(row) {
            let key=id.to_string();
            if self.filters.contains(&key) { self.filters.retain(|v|v!=&key); }
            else if self.filters.len()<64 {
                // Keep the text representation lossless when edited by hand.
                let length=self.filters.join(", ").chars().count()+2+key.len();
                if length<=512 { self.filters.push(key); }
            }
            self.attempted.clear();
        }
    }
    fn priority_rank(&self, e: &Entity) -> u8 {
        match self.priority {
            HuntPriority::Monsters if e.kind != EntityKind::Monster => 1,
            HuntPriority::Metin if e.kind != EntityKind::MetinStone => 1,
            _ => 0,
        }
    }
    fn return_point(&self, here: Point, moving: bool) -> Option<Point> {
        self.origin.filter(|origin| self.return_center && !moving && !self.returning
            && self.inside(here) && here.distance(*origin) > 200.0)
    }
    fn inside(&self, point: Point) -> bool {
        self.origin.is_some_and(|origin| origin.distance(point) <= f64::from(self.radius) * 100.0)
    }
    fn accepts(&self, vnum: u32, name: &str) -> bool {
        let name = name.to_lowercase();
        let matched = self.filters.iter().any(|entry| {
            if let Ok(id) = entry.parse::<u32>() { id == vnum }
            else { (vnum == 1 && entry == "yang") || name.contains(entry.as_str()) }
        });
        match self.mode { LootMode::All => true, LootMode::Include => matched,
            LootMode::Exclude => !matched }
    }
    fn set_filters(&mut self, text: &str) {
        let mut length=0usize;
        self.filters = text.split(',').map(str::trim).filter(|s| !s.is_empty())
            .take(64).map(str::to_lowercase)
            .take_while(|s| { length+=s.chars().count()+2; length<=514 }).collect();
        self.attempted.clear();
    }
    fn foe_ok(&self, e: &Entity, now: Millis) -> bool {
        can_fight(e) && self.inside(e.track.point(now)) &&
            match e.kind { EntityKind::Monster => self.monsters,
                EntityKind::MetinStone => self.stones, _ => false }
    }
    fn nearest_foe(&self, world: &World, here: Point, now: Millis) -> Option<u32> {
        world.entities.values().filter(|e| self.foe_ok(e, now))
            .map(|e| (self.priority_rank(e),here.distance(e.track.point(now)), e.vid))
            .min_by(|a,b| a.0.cmp(&b.0).then(a.1.total_cmp(&b.1)).then(a.2.cmp(&b.2))).map(|(_,_,vid)|vid)
    }
    fn nearest_loot(&self, world: &World, here: Point, now: Millis, items: Option<&Items>) -> Option<u32> {
        world.ground.iter().filter(|(vid,item)| {
            self.inside(item.at) && !ground::others(item,world)
                && self.accepts(item.vnum, &ground::item_name(items,item.vnum))
                && !self.attempted.get(vid).is_some_and(|(vnum,at)| *vnum == item.vnum && now.since(*at) < 3_000)
        }).map(|(vid,item)|(here.distance(item.at),*vid))
            .min_by(|a,b|a.0.total_cmp(&b.0).then(a.1.cmp(&b.1))).map(|(_,vid)|vid)
    }
}

struct Game {''')
patch(p,"    fight_script: bool,","    fight_script: bool,\n    auto_farm: AutoFarm,")
patch(p,"            fight_script: args.fight,","            fight_script: args.fight,\n            auto_farm: AutoFarm::from_preferences(args.settings.as_deref().map(AutoPreferences::load).unwrap_or_default()),")
patch(p,"        self.fighter = Fighter::default();","        self.cancel_auto_farm();\n        self.fighter = Fighter::default();")
patch(p,"    /// A frame of picking up:",'''    /// Stop user automation; keep filter preferences for explicit reactivation.
    fn cancel_auto_farm(&mut self) {
        if self.auto_farm.active() {
            self.fighter.stop();
            self.fighter.key_up();
            self.gatherer.stop();
        }
        self.auto_farm.hunt = false;
        self.auto_farm.loot = false;
        self.auto_farm.origin = None;
        self.auto_farm.returning = false;
        self.auto_farm.attempted.clear();
    }

    fn configure_auto(&mut self, id: &str, value: &str, world: &World, now: Millis) {
        let was_active = self.auto_farm.active();
        match id {
            "hunt" => self.auto_farm.hunt = !self.auto_farm.hunt,
            "loot" => self.auto_farm.loot = !self.auto_farm.loot,
            "monsters" => self.auto_farm.monsters = !self.auto_farm.monsters,
            "stones" => self.auto_farm.stones = !self.auto_farm.stones,
            "minus" => self.auto_farm.radius = self.auto_farm.radius.saturating_sub(5).max(5),
            "plus" => self.auto_farm.radius = (self.auto_farm.radius + 5).min(60),
            "mode" => self.auto_farm.mode = match self.auto_farm.mode {
                LootMode::All => LootMode::Include, LootMode::Include => LootMode::Exclude,
                LootMode::Exclude => LootMode::All },
            "browse" | "search" => self.auto_farm.search_catalog(self.items.as_ref(),value),
            "prev" => self.auto_farm.catalog_page=self.auto_farm.catalog_page.saturating_sub(1),
            "next" => {
                if (self.auto_farm.catalog_page+1)*4 < self.auto_farm.catalog.len() {
                    self.auto_farm.catalog_page+=1;
                }
            }
            "row0" | "row1" | "row2" | "row3" => {
                if let Ok(row)=id[3..].parse() { self.auto_farm.toggle_catalog_row(row); }
            }
            "priority" => self.auto_farm.priority = match self.auto_farm.priority {
                HuntPriority::Nearest => HuntPriority::Monsters,
                HuntPriority::Monsters => HuntPriority::Metin,
                HuntPriority::Metin => HuntPriority::Nearest },
            "return" => { self.auto_farm.return_center = !self.auto_farm.return_center;
                self.auto_farm.returning = false; }
            "filter" => self.auto_farm.set_filters(value),
            "stop" => { self.cancel_auto_farm(); return; }
            _ => return,
        }
        if !self.auto_farm.active() {
            if was_active { self.fighter.stop(); self.gatherer.stop(); }
            self.auto_farm.origin = None;
            self.auto_farm.returning = false;
        } else if !was_active {
            if let Some(me) = world.my_entity().filter(|me| !me.dead) {
                self.auto_farm.origin = Some(me.track.point(now));
                self.fighter.stop();
                self.fighter.key_up();
                self.gatherer.stop();
                self.talker.stop();
                self.steering.release_all();
                self.charging = None;
            } else { self.cancel_auto_farm(); }
        }
        if was_active && !self.auto_farm.hunt { self.fighter.stop(); }
        if was_active && !self.auto_farm.loot { self.gatherer.stop(); }
        if matches!(id,"hunt" | "loot") { self.auto_farm.returning=false; }
    }

    /// The ordinary Fighter and Gatherer still emit all movement/hit/pickup commands.
    fn auto_frame(&mut self, world: &World, now: Millis, remote: &Remote) {
        if !self.auto_farm.active() { return; }
        let Some(me) = world.my_entity().filter(|me| !me.dead) else {
            self.cancel_auto_farm(); return;
        };
        let here = me.track.point(now);
        // No unattended pursuit outside the selected zone.
        if !self.auto_farm.inside(here) || world.shop.is_some() || self.talker.npc().is_some() {
            self.cancel_auto_farm();
            remote.send(Command::Stop);
            return;
        }
        self.auto_farm.attempted.retain(|vid,(vnum,at)| {
            now.since(*at) < 3_000 && world.ground.get(vid).is_some_and(|item| item.vnum == *vnum)
        });
        if let Some(vid) = self.fighter.foe() {
            if self.auto_farm.hunt && world.entities.get(&vid).is_some_and(|e|self.auto_farm.foe_ok(e,now)) {
                return;
            }
            self.fighter.stop();
            remote.send(Command::Stop);
        }
        if let Some(vid) = self.gatherer.item() {
            if self.auto_farm.loot && world.ground.get(&vid).is_some_and(|item|
                self.auto_farm.inside(item.at) && !ground::others(item,world)
                    && self.auto_farm.accepts(item.vnum,&ground::item_name(self.items.as_ref(),item.vnum))) {
                return;
            }
            self.gatherer.stop();
            remote.send(Command::Stop);
        }
        // Collect eligible nearby loot before selecting another foe.
        if self.auto_farm.loot && let Some(vid) = self.auto_farm.nearest_loot(world,here,now,self.items.as_ref()) {
            if self.auto_farm.returning { remote.send(Command::Stop); self.auto_farm.returning=false; }
            self.gatherer.go_for(vid);
        } else if self.auto_farm.hunt && let Some(vid) = self.auto_farm.nearest_foe(world,here,now) {
            if self.auto_farm.returning { remote.send(Command::Stop); self.auto_farm.returning=false; }
            self.fighter.press_auto(vid);
        } else if let Some(origin) = self.auto_farm.return_point(here,me.track.is_moving(now)) {
            let path = walls::path(self.walls(),here,origin);
            // Do not repeatedly request an unreachable route. Only reuse
            // the normal pathfinder, and reject routes leaving the zone.
            self.auto_farm.returning = true;
            if !path.is_empty() && path.iter().all(|p| self.auto_farm.inside(*p)) {
                remote.send(Command::MoveTo { path });
            }
        }
    }

    /// A frame of picking up:''')
patch(p,"        for command in self.gatherer.frame(world, now, walls) {\n            remote.send(command);\n        }",'''        let attempted = self.gatherer.item();
        let commands = self.gatherer.frame(world, now, walls);
        if self.auto_farm.active() && self.gatherer.item().is_none()
            && let Some(vid) = attempted && let Some(item) = world.ground.get(&vid) {
            self.auto_farm.attempted.insert(vid,(item.vnum,now));
        }
        for command in commands { remote.send(command); }''')
patch(p,"                self.game.fight(&world, now, &connection.remote);","                self.game.auto_frame(&world, now, &connection.remote);\n                self.game.fight(&world, now, &connection.remote);")
patch(p,"        if stage == Some(Stage::InGame) && self.game.left_map(&world, now) {","        if stage == Some(Stage::InGame) && self.game.left_map(&world, now) {\n            self.game.cancel_auto_farm();")
patch(p,"                Action::Settings(settings) => self.change_settings(settings),",'''                Action::Settings(settings) => self.change_settings(settings),
                Action::AutoFarm(id, value) => {
                    let before = self.game.auto_farm.active();
                    let preferences = self.game.auto_farm.preferences();
                    self.game.configure_auto(&id,&value,&world,now);
                    let after = self.game.auto_farm.preferences();
                    #[cfg(target_os = "android")]
                    eprintln!("KOS_AUTO_ACTION {} hunt={} loot={} mode={:?} filters={}",
                        id,self.game.auto_farm.hunt,self.game.auto_farm.loot,after.mode,after.filters.len());
                    if id.starts_with("row") {
                        self.interface.ui.set_text("auto.filter",&after.filters.join(", "));
                    }
                    if preferences != after && let Some(path) = &self.args.settings
                        && let Err(error) = after.write(path) {
                        self.interface.notice(&format!("Auto preferences not saved: {error:#}"));
                    }
                    if before && (matches!(id.as_str(), "hunt" | "loot" | "stop" | "return") || !self.game.auto_farm.active())
                        && let Some(connection) = &self.connection {
                        connection.remote.send(Command::Stop);
                    }
                }''')
patch(p,"        let screen = self.interface.screen();\n        let music",'''        let auto = &self.game.auto_farm;
        let ui = &mut self.interface.ui;
        ui.set_text("auto.hunt", if auto.hunt { "Hunt ON" } else { "Hunt OFF" });
        ui.set_text("auto.loot", if auto.loot { "Loot ON" } else { "Loot OFF" });
        ui.set_text("auto.monsters", if auto.monsters { "Mobs ON" } else { "Mobs OFF" });
        ui.set_text("auto.stones", if auto.stones { "Metin ON" } else { "Metin OFF" });
        ui.set_text("auto.radius", &format!("{} m", auto.radius));
        ui.set_text("auto.mode", match auto.mode { LootMode::All => "All loot",
            LootMode::Include => "Include only", LootMode::Exclude => "Exclude list" });
        if ui.is_visible("auto.catalog") {
            ui.set_text("auto.page",&format!("{} / {}",auto.catalog_page+1,
                auto.catalog.len().div_ceil(4).max(1)));
            for row in 0..4 {
                let key=format!("auto.row{row}");
                if let Some((id,name))=auto.catalog_rows().get(row) {
                    let mark=if auto.filters.contains(&id.to_string()) { "[x]" } else { "[ ]" };
                    let label: String=name.chars().take(26).collect();
                    ui.set_text(&key,&format!("{mark} {label} ({id})"));
                    ui.set_visible(&key,true);
                } else { ui.set_visible(&key,false); }
            }
        }
        ui.set_text("auto.priority", match auto.priority { HuntPriority::Nearest => "Nearest first",
            HuntPriority::Monsters => "Monsters first", HuntPriority::Metin => "Metin first" });
        ui.set_text("auto.return", if auto.return_center { "Return ON" } else { "Return OFF" });
        ui.set_text("auto.open", if auto.active() { "Auto ON" } else { "Auto" });
        let screen = self.interface.screen();
        let music''')
# Existing manual action paths take over from automation.
patch(p,"        let game = &mut self.client.game;\n        game.fighter.stop();\n        game.gatherer.stop();\n        game.talker.stop();\n        game.charging = None;\n        let path", "        let game = &mut self.client.game;\n        game.cancel_auto_farm();\n        game.fighter.stop();\n        game.gatherer.stop();\n        game.talker.stop();\n        game.charging = None;\n        let path")
patch(p,"        game.charging = None;\n        match picked {","        game.cancel_auto_farm();\n        game.charging = None;\n        match picked {")
patch(p,"        self.client.game.gatherer.stop();\n        self.client.game.talker.stop();\n        self.client.game.fighter.key_down(target);","        self.client.game.cancel_auto_farm();\n        self.client.game.gatherer.stop();\n        self.client.game.talker.stop();\n        self.client.game.fighter.key_down(target);")
patch(p,"        if game.steering.press(way) {","        if game.steering.press(way) {\n            game.cancel_auto_farm();")
patch(p,"            WindowEvent::Focused(false) => {","            WindowEvent::Focused(false) => {\n                if self.client.game.auto_farm.active() {\n                    self.client.game.cancel_auto_farm();\n                    if let Some(connection) = &self.client.connection { connection.remote.send(Command::Stop); }\n                }")

patch(p,"    #[test]\n    fn a_skill_aims_at_a_foe_a_friend_or_us_within_reach()",'''    #[test]
    fn kos_auto_farm_bounds_filters_and_ownership() {
        let mut world = around();
        let here = Point::new(0,0);
        let now = Millis(0);
        let mut auto = AutoFarm { origin: Some(here), radius: 5, ..AutoFarm::default() };
        assert_eq!(auto.nearest_foe(&world,here,now),Some(2));
        auto.monsters = false;
        assert_eq!(auto.nearest_foe(&world,here,now),None);
        world.entities.get_mut(&2).unwrap().kind = EntityKind::MetinStone;
        assert_eq!(auto.nearest_foe(&world,here,now),Some(2));
        world.entities.get_mut(&2).unwrap().dead = true;
        assert_eq!(auto.nearest_foe(&world,here,now),None);
        for (vid,vnum,x,owner) in [(10,1,100,None),(11,50,200,None),
            (12,50,50,Some("Bob".to_owned())),(13,50,900,None)] {
            world.ground.insert(vid,m2_core::GroundItem { vnum, at: Point::new(x,0), owner });
        }
        assert_eq!(auto.nearest_loot(&world,here,now,None),Some(10));
        auto.mode=LootMode::Include;
        auto.set_filters("50, potion");
        assert!(auto.accepts(99,"Red Potion"));
        assert!(!auto.accepts(1,"Yang"));
        assert_eq!(auto.nearest_loot(&world,here,now,None),Some(11));
        auto.attempted.insert(11,(50,now));
        assert_eq!(auto.nearest_loot(&world,here,Millis(100),None),None);
        assert_eq!(auto.nearest_loot(&world,here,Millis(3_001),None),Some(11));
        auto.mode=LootMode::Exclude;
        assert_eq!(auto.nearest_loot(&world,here,now,None),Some(10));
        auto.set_filters("yang");
        assert!(!auto.accepts(1,"Item 1"));
        auto.mode=LootMode::Include;
        auto.set_filters("");
        assert_eq!(auto.nearest_loot(&world,here,now,None),None);
        // A farther Metin can be chosen ahead of a nearer monster, but
        // players and targets outside the selected radius remain excluded.
        world.entities.get_mut(&2).unwrap().dead = false;
        world.entities.get_mut(&4).unwrap().track = m2_core::Track::still(Point::new(200,0),now);
        auto.monsters = true;
        auto.priority = HuntPriority::Nearest;
        assert_eq!(auto.nearest_foe(&world,here,now),Some(4));
        auto.priority = HuntPriority::Metin;
        assert_eq!(auto.nearest_foe(&world,here,now),Some(2));
        auto.priority = HuntPriority::Monsters;
        assert_eq!(auto.nearest_foe(&world,here,now),Some(4));
        assert_eq!(auto.return_point(Point::new(300,0),false),Some(here));
        assert_eq!(auto.return_point(Point::new(300,0),true),None);
        auto.returning = true;
        assert_eq!(auto.return_point(Point::new(300,0),false),None);
        auto.returning = false;
        assert_eq!(auto.return_point(Point::new(600,0),false),None);
        auto.return_center = false;
        assert_eq!(auto.return_point(Point::new(300,0),false),None);
        println!("KOS_NATIVE_AUTO_FARM_POLICY_PASS");
    }

    #[test]
    fn a_skill_aims_at_a_foe_a_friend_or_us_within_reach()''')

# Native, touch-compatible controls using the existing UI layout and action queue.
p="crates/m2-cli/ui/game.ron"
patch(p,"    windows: [",'''    windows: [
        (
            id: "auto.openbox", anchor: TopRight, pos: (8, 151),
            size: (104, 30), kind: Group,
            children: [(id: "auto.open", size: (104,30), kind: Button(skin: "large_button", text: "Auto"))],
        ),
        (
            id: "auto.panel", anchor: Center, pos: (0, -20), size: (320, 280),
            hidden: true, kind: Panel(skin: "board"),
            children: [
                (pos: (10,8), size: (300,22), kind: Text(text: "Auto Hunt / Auto Loot", align: Center)),
                (id: "auto.hunt", pos: (16,36), size: (138,30), kind: Button(skin: "large_button", text: "Hunt OFF")),
                (id: "auto.loot", pos: (166,36), size: (138,30), kind: Button(skin: "large_button", text: "Loot OFF")),
                (id: "auto.monsters", pos: (16,72), size: (138,30), kind: Button(skin: "large_button", text: "Mobs ON")),
                (id: "auto.stones", pos: (166,72), size: (138,30), kind: Button(skin: "large_button", text: "Metin ON")),
                (id: "auto.minus", pos: (16,108), size: (72,28), kind: Button(skin: "large_button", text: "-")),
                (id: "auto.radius", pos: (94,112), size: (132,22), kind: Text(text: "30 m", align: Center)),
                (id: "auto.plus", pos: (232,108), size: (72,28), kind: Button(skin: "large_button", text: "+")),
                (id: "auto.mode", pos: (16,142), size: (138,28), kind: Button(skin: "large_button", text: "All loot")),
                (id: "auto.browse", pos: (166,142), size: (138,28), kind: Button(skin: "large_button", text: "Item catalog")),
                (pos: (16,174), size: (288,18), kind: Text(text: "Names or IDs, comma separated")),
                (pos: (16,194), size: (210,22), kind: Panel(skin: "field"), children: [
                    (id: "auto.filter", pos: (4,2), size: (Fill(4),18), kind: Edit(max_chars: 512)),
                ]),
                (id: "auto.apply", pos: (230,194), size: (74,22), kind: Button(skin: "large_button", text: "Apply")),
                (id: "auto.priority", pos: (16,218), size: (138,28), kind: Button(skin: "large_button", text: "Nearest first")),
                (id: "auto.return", pos: (166,218), size: (138,28), kind: Button(skin: "large_button", text: "Return ON")),
                (id: "auto.stop", pos: (16,250), size: (138,26), kind: Button(skin: "large_button", text: "Stop")),
                (id: "auto.close", pos: (166,250), size: (138,26), kind: Button(skin: "large_button", text: "Close")),
            ],
        ),
        (
            id: "auto.catalog", anchor: Center, pos: (0,-20), size: (320,270),
            hidden: true, kind: Panel(skin: "board"),
            children: [
                (pos: (10,8), size: (300,22), kind: Text(text: "Select exact item IDs", align: Center)),
                (pos: (16,36), size: (210,24), kind: Panel(skin: "field"), children: [
                    (id: "auto.search", pos: (4,2), size: (Fill(4),18), kind: Edit(max_chars: 80)),
                ]),
                (id: "auto.find", pos: (230,36), size: (74,24), kind: Button(skin: "large_button", text: "Find")),
                (id: "auto.row0", pos: (16,68), size: (288,30), kind: Button(skin: "xlarge_button", text: "")),
                (id: "auto.row1", pos: (16,102), size: (288,30), kind: Button(skin: "xlarge_button", text: "")),
                (id: "auto.row2", pos: (16,136), size: (288,30), kind: Button(skin: "xlarge_button", text: "")),
                (id: "auto.row3", pos: (16,170), size: (288,30), kind: Button(skin: "xlarge_button", text: "")),
                (id: "auto.prev", pos: (16,206), size: (72,28), kind: Button(skin: "large_button", text: "<")),
                (id: "auto.page", pos: (94,210), size: (132,22), kind: Text(text: "1 / 1", align: Center)),
                (id: "auto.next", pos: (232,206), size: (72,28), kind: Button(skin: "large_button", text: ">")),
                (id: "auto.done", pos: (90,238), size: (140,26), kind: Button(skin: "large_button", text: "Done")),
            ],
        ),''')
p="crates/m2-cli/src/screens.rs"
patch(p,"                ids::AFFECTS,\n            ],","                ids::AFFECTS,\n                \"auto.openbox\",\n            ],")
patch(p,"        ids::TARGET,\n        ids::RESTART,","        ids::TARGET,\n        \"auto.panel\",\n        \"auto.catalog\",\n        ids::RESTART,")
patch(p,"    Settings(Settings),\n}","    Settings(Settings),\n    AutoFarm(String, String),\n}")
patch(p,"                UiEvent::Clicked(id) => {\n                    if self.screen == Screen::Game",'''                UiEvent::Clicked(id) => {
                    if self.screen == Screen::Game && id.starts_with("auto.") {
                        match id.as_str() {
                            "auto.open" => {
                                self.ui.set_visible("auto.catalog",false);
                                let show = !self.ui.is_visible("auto.panel");
                                self.ui.set_visible("auto.panel",show);
                                if show { self.ui.raise("auto.panel"); }
                            }
                            "auto.close" => { self.ui.blur(); self.ui.set_visible("auto.panel",false); }
                            "auto.browse" => {
                                self.ui.blur();
                                self.ui.set_visible("auto.panel",false);
                                self.ui.set_visible("auto.catalog",true);
                                self.ui.raise("auto.catalog");
                                let value=self.ui.text("auto.search").unwrap_or("").to_owned();
                                self.actions.push(Action::AutoFarm("browse".to_owned(),value));
                            }
                            "auto.done" => {
                                self.ui.blur();
                                self.ui.set_visible("auto.catalog",false);
                                self.ui.set_visible("auto.panel",true);
                                self.ui.raise("auto.panel");
                            }
                            "auto.find" => {
                                let value=self.ui.text("auto.search").unwrap_or("").to_owned();
                                self.ui.blur();
                                self.actions.push(Action::AutoFarm("search".to_owned(),value));
                            }
                            "auto.filter" => { self.ui.focus("auto.filter"); }
                            "auto.apply" => {
                                let value = self.ui.text("auto.filter").unwrap_or("").to_owned();
                                self.ui.blur();
                                self.actions.push(Action::AutoFarm("filter".to_owned(),value));
                            }
                            _ => self.actions.push(Action::AutoFarm(id.trim_start_matches("auto.").to_owned(),String::new())),
                        }
                    } else if self.screen == Screen::Game''')
patch(p,"    fn submitted(&mut self, id: &str, text: &str) {\n        match id {",'''    fn submitted(&mut self, id: &str, text: &str) {
        match id {
            "auto.search" if self.screen == Screen::Game => {
                self.ui.blur();
                self.actions.push(Action::AutoFarm("search".to_owned(),text.to_owned()));
            }
            "auto.filter" if self.screen == Screen::Game => {
                self.ui.blur();
                self.actions.push(Action::AutoFarm("filter".to_owned(),text.to_owned()));
            }''')
patch(p,"            Key::Named(NamedKey::Escape) => {\n                if self.menu.cancel",'''            Key::Named(NamedKey::Escape) => {
                if self.ui.is_visible("auto.catalog") {
                    self.ui.set_visible("auto.catalog",false);
                    self.ui.set_visible("auto.panel",true);
                    self.ui.raise("auto.panel");
                    return true;
                }
                if self.ui.is_visible("auto.panel") {
                    self.ui.set_visible("auto.panel",false);
                    return true;
                }
                if self.menu.cancel''')

# UI interaction uses actual pointer events, not a mock panel.
patch("crates/m2-cli/src/screens.rs", "    #[test]\n    fn the_character_window_opens_by_key_and_from_the_taskbar()", '''    #[test]
    fn kos_auto_farm_panel_actions() {
        let mut interface = interface();
        interface.follow(Progress::Playing, &World::default());
        assert!(interface.ui.is_visible("auto.openbox"));
        assert!(!interface.ui.is_visible("auto.panel"));
        assert!(click(&mut interface,"auto.open").is_empty());
        assert!(interface.ui.is_visible("auto.panel"));
        assert!(matches!(click(&mut interface,"auto.hunt").as_slice(),
            [Action::AutoFarm(id,value)] if id == "hunt" && value.is_empty()));
        assert!(matches!(click(&mut interface,"auto.loot").as_slice(),
            [Action::AutoFarm(id,_)] if id == "loot"));
        assert!(matches!(click(&mut interface,"auto.mode").as_slice(),
            [Action::AutoFarm(id,_)] if id == "mode"));
        interface.ui.set_text("auto.filter","50, potion");
        assert!(matches!(click(&mut interface,"auto.apply").as_slice(),
            [Action::AutoFarm(id,value)] if id == "filter" && value == "50, potion"));
        assert!(matches!(click(&mut interface,"auto.browse").as_slice(),
            [Action::AutoFarm(id,_)] if id == "browse"));
        assert!(interface.ui.is_visible("auto.catalog"));
        interface.ui.set_text("auto.search","potion");
        assert!(matches!(click(&mut interface,"auto.find").as_slice(),
            [Action::AutoFarm(id,value)] if id == "search" && value=="potion"));
        assert!(matches!(click(&mut interface,"auto.row0").as_slice(),
            [Action::AutoFarm(id,_)] if id == "row0"));
        assert!(click(&mut interface,"auto.done").is_empty());
        assert!(interface.ui.is_visible("auto.panel"));
        assert!(matches!(click(&mut interface,"auto.priority").as_slice(),
            [Action::AutoFarm(id,_)] if id == "priority"));
        assert!(matches!(click(&mut interface,"auto.return").as_slice(),
            [Action::AutoFarm(id,_)] if id == "return"));
        assert!(matches!(click(&mut interface,"auto.stop").as_slice(),
            [Action::AutoFarm(id,_)] if id == "stop"));
        assert!(click(&mut interface,"auto.close").is_empty());
        assert!(!interface.ui.is_visible("auto.panel"));
        interface.follow(Progress::Offline, &World::default());
        assert!(!interface.ui.is_visible("auto.openbox"));
        println!("KOS_NATIVE_AUTO_FARM_UI_PASS");
    }

    #[test]
    fn the_character_window_opens_by_key_and_from_the_taskbar()''')

p="crates/m2-cli/src/play.rs"
patch(p,"        let settings = player_settings(args);",'''        interface.ui.set_text("auto.filter", &game.auto_farm.filters.join(", "));
        let settings = player_settings(args);''')
patch(p,"    #[test]\n    fn kos_auto_farm_bounds_filters_and_ownership()",'''    #[test]
    fn kos_auto_farm_preferences_roundtrip() {
        let folder = std::env::temp_dir().join(format!("kos-auto-profile-{}",std::process::id()));
        let path = folder.join("settings.toml");
        let p = AutoPreferences { radius: 45, monsters: false, mode: LootMode::Exclude,
            filters: vec!["yang".into(),"123".into()], priority: HuntPriority::Metin,
            return_center: false, ..AutoPreferences::default() };
        p.write(&path).unwrap();
        assert_eq!(AutoPreferences::load(&path),p);
        let auto=AutoFarm::from_preferences(AutoPreferences::load(&path));
        assert!(!auto.active() && auto.origin.is_none());
        assert_eq!(auto.preferences(),p);
        assert!(AutoPreferences::parse("format = 2").is_none());
        assert_eq!(AutoPreferences::parse("format = 1\\nradius = 999").unwrap().radius,60);
        std::fs::write(AutoPreferences::path(&path),"invalid [").unwrap();
        assert_eq!(AutoPreferences::load(&path),AutoPreferences::default());
        let _=std::fs::remove_dir_all(folder);
        let items=Items::new(vec![
            m2_formats::ItemRecord { vnum: 10, locale_name: RawStr::from("Sword+0"), ..Default::default() },
            m2_formats::ItemRecord { vnum: 27001, locale_name: RawStr::from("Red Potion"), ..Default::default() },
            m2_formats::ItemRecord { vnum: 27002, locale_name: RawStr::from("Blue Potion"), ..Default::default() },
        ],&[]);
        let mut auto=AutoFarm::default();
        auto.search_catalog(Some(&items),"potion");
        assert_eq!(auto.catalog_rows().iter().map(|r|r.0).collect::<Vec<_>>(),vec![27001,27002]);
        auto.toggle_catalog_row(1);
        auto.mode=LootMode::Include;
        assert!(auto.accepts(27002,"Blue Potion") && !auto.accepts(27001,"Red Potion"));
        auto.toggle_catalog_row(1);
        assert!(auto.filters.is_empty());
        auto.search_catalog(Some(&items),"10");
        assert_eq!(auto.catalog_rows(),&[(10,"Sword+0".to_owned())]);
        auto.search_catalog(None,"yang");
        assert_eq!(auto.catalog_rows(),&[(1,"Yang".to_owned())]);
        println!("KOS_NATIVE_AUTO_FARM_PREFERENCES_PASS");
    }

    #[test]
    fn kos_auto_farm_bounds_filters_and_ownership()''')

# A manually triggered skill must take over cleanly from automated movement.
patch("crates/m2-cli/src/play.rs", "                Action::UseSkill(skill) => {", '''                Action::UseSkill(skill) => {
                    if self.game.auto_farm.active() {
                        self.game.cancel_auto_farm();
                        if let Some(connection)=&self.connection { connection.remote.send(Command::Stop); }
                    }''')

# Auto Hunt must not depend on a held physical mouse/touch button. Opening
# or closing a configuration panel emits button_up even while hunting.
p="crates/m2-cli/src/fight.rs"
patch(p,"    button: bool,\n    /// The attack key",
        "    button: bool,\n    /// Automated PvE attack intent, independent of physical pointer release.\n    auto: bool,\n    /// The attack key")
patch(p,"            || self.button\n            || self.key",
        "            || self.button\n            || self.auto\n            || self.key")
patch(p,"    /// The attack key went down:",'''    /// Automation selected a foe; ordinary attack timing still applies.
    pub fn press_auto(&mut self, vid: u32) {
        self.press_on(vid);
        self.button = false;
        self.auto = true;
    }

    /// The attack key went down:''')
patch(p,"        self.foe = None;\n        self.button = false;\n        self.pressed = false;",
        "        self.foe = None;\n        self.button = false;\n        self.auto = false;\n        self.pressed = false;")
patch(p,"            self.foe = None;\n            self.button = false;\n            self.approach = None;",
        "            self.foe = None;\n            self.button = false;\n            self.auto = false;\n            self.approach = None;")
patch(p,"        let wanted = self.button || self.key || self.pressed;",
        "        let wanted = self.button || self.auto || self.key || self.pressed;")
patch(p,"    /// A warrior's four steps",'''    #[test]
    fn kos_auto_farm_attack_survives_pointer_release() {
        let motions=sword();
        let mut f=Fighter::default();
        f.press_auto(WOLF);
        f.pressed=false; // initial swing request already consumed
        f.button_up(); // closing a native UI panel
        assert!(f.leads(&motions,Millis(0)));
        assert_eq!(f.next_swing(&motions,Millis(0)),Some(1));
        f.stop();
        assert_eq!(f.next_swing(&motions,Millis(0)),None);
        f.press_on(WOLF);
        f.pressed=false;
        f.button_up();
        assert_eq!(f.next_swing(&motions,Millis(0)),None);
        println!("KOS_AUTO_FARM_INDEPENDENT_ATTACK_INTENT_PASS");
    }

    /// A warrior's four steps''')
