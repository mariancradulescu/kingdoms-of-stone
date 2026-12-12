#!/usr/bin/env python3
"""Add an opt-in quantity selector to the existing shared native inventory UI."""
from pathlib import Path
import sys
root=Path(sys.argv[1])
def patch(path,old,new):
    p=root/path
    s=p.read_text()
    if s.count(old)!=1:
        raise ValueError(f"{path}: unexpected boundary {old[:100]}")
    p.write_text(s.replace(old,new,1))

p="crates/m2-cli/src/interface.rs"
patch(p,'    pub const DROP_NO: &str = "drop.no";','''    pub const DROP_NO: &str = "drop.no";
    pub const SPLIT_MODE: &str = "inventory.split";
    pub const SPLIT: &str = "split";
    pub const SPLIT_TEXT: &str = "split.text";
    pub const SPLIT_MINUS: &str = "split.minus";
    pub const SPLIT_PLUS: &str = "split.plus";
    pub const SPLIT_OK: &str = "split.ok";
    pub const SPLIT_CANCEL: &str = "split.cancel";''')
patch(p,'pub const ALL: [&str; 353]', 'pub const ALL: [&str; 360]')
patch(p,'        DROP_NO,\n        FORGET,','''        DROP_NO,
        SPLIT_MODE,
        SPLIT,
        SPLIT_TEXT,
        SPLIT_MINUS,
        SPLIT_PLUS,
        SPLIT_OK,
        SPLIT_CANCEL,
        FORGET,''')
p="crates/m2-cli/ui/inventory.ron"
patch(p,'                // The bag\'s two pages of 5 × 9.','''                (id: "inventory.split", pos: (8, 233), size: (44, 19), kind: Button(skin: "tab", text: "Split")),
                // The bag's two pages of 5 × 9.''')
p="crates/m2-cli/ui/game.ron"
patch(p,'''        (
            // Before a book that makes the character forget its skills is''','''        (
            id: "split",
            anchor: Center,
            pos: (0, -100),
            size: (320, 132),
            hidden: true,
            kind: Panel(skin: "board"),
            children: [
                (id: "split.text", anchor: Top, pos: (0, 15), size: (Fill(12), 21), kind: Text(text: "", align: Center)),
                (id: "split.minus", anchor: Top, pos: (-58, 44), size: (96, 28), kind: Button(skin: "large_button", text: "-")),
                (id: "split.plus", anchor: Top, pos: (58, 44), size: (96, 28), kind: Button(skin: "large_button", text: "+")),
                (id: "split.ok", anchor: Bottom, pos: (-58, 12), size: (96, 28), kind: Button(skin: "large_button", text: "Move")),
                (id: "split.cancel", anchor: Bottom, pos: (58, 12), size: (96, 28), kind: Button(skin: "large_button", text: "Cancel")),
            ],
        ),
        (
            // Before a book that makes the character forget its skills is''')
p="crates/m2-cli/src/inventory.rs"
patch(p,'/// The item kind of books that make a character forget its skills', '''/// A quantity request bound to the observed source and target stacks.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
struct Splitting {
    from: u16,
    to: u16,
    vnum: u32,
    source_count: u8,
    target_count: Option<u8>,
    count: u8,
}
/// The item kind of books that make a character forget its skills''')
patch(p,'    asking: Option<Dropping>,','''    asking: Option<Dropping>,
    split_mode: bool,
    splitting: Option<Splitting>,''')
patch(p,'            asking: None,','''            asking: None,
            split_mode: false,
            splitting: None,''')
patch(p,'        self.asking = None;\n        ui.set_visible(ids::DROP, false);','''        self.asking = None;
        self.split_mode = false;
        self.splitting = None;
        ui.set_visible(ids::SPLIT, false);
        ui.set_visible(ids::DROP, false);''')
patch(p,'        let open = !ui.is_visible(ids::INVENTORY);','''        let open = !ui.is_visible(ids::INVENTORY);
        if !open {
            self.split_mode = false;
            self.splitting = None;
            ui.set_visible(ids::SPLIT, false);
        }''')
patch(p,'        if self.asking.take().is_some() {','''        if self.splitting.take().is_some() || self.split_mode {
            self.split_mode = false;
            self.drop_held();
            ui.set_visible(ids::SPLIT, false);
            true
        } else if self.asking.take().is_some() {''')
patch(p,'        self.held.is_some() || self.asking.is_some() || self.forgetting.is_some()','''        self.held.is_some() || self.asking.is_some() || self.forgetting.is_some()
            || self.splitting.is_some() || self.split_mode''')
patch(p,'        let held = self.held?;\n        self.drop_held();\n        match held {\n            Held::Quick(index)', '''        let held = self.held?;
        self.drop_held();
        if self.split_mode {
            self.split_mode = false;
            return None;
        }
        match held {
            Held::Quick(index)''')
patch(p,'        match id {\n            ids::INVENTORY_PAGE1', '''        if self.splitting.is_some() {
            return !matches!(id, ids::SPLIT_MINUS | ids::SPLIT_PLUS | ids::SPLIT_OK | ids::SPLIT_CANCEL);
        }
        match id {
            ids::SPLIT_MODE => {
                self.drop_held();
                self.split_mode = !self.split_mode;
            }
            ids::INVENTORY_PAGE1''')
patch(p,'    pub fn on_event(&mut self, event: &UiEvent) -> Option<Command> {\n        match event {','''    pub fn on_event(&mut self, event: &UiEvent) -> Option<Command> {
        if self.splitting.is_some() {
            return None;
        }
        match event {''')
patch(p,'                    PointerButton::Secondary => {\n                        if self.held.is_some() {','''                    PointerButton::Secondary => {
                        if self.split_mode {
                            self.split_mode = false;
                            self.drop_held();
                            return None;
                        }
                        if self.held.is_some() {''')
patch(p,'        match (held, place) {\n            (Held::Item(from), Place::Slot(to))', '''        if self.split_mode {
            self.split_mode = false;
            if let (Held::Item(from), Place::Slot(to)) = (held, place)
                && from < BAG_SLOTS && to < BAG_SLOTS && from != to
                && let Some(item) = self.item_at(from)
                && item.count > 1
                && self.covering(to).is_none_or(|slot| {
                    slot == to && self.item_at(slot).is_some_and(|other| other.vnum == item.vnum)
                })
            {
                let target_count = self.item_at(to).map(|other| other.count);
                self.splitting = Some(Splitting {
                    from, to, vnum: item.vnum, source_count: item.count,
                    target_count, count: 1,
                });
            }
            return None;
        }
        match (held, place) {
            (Held::Item(from), Place::Slot(to))''')
patch(p,'    /// The icon, size and count of an item for a slot.','''    fn split_valid(&self, asked: Splitting) -> bool {
        self.item_at(asked.from).is_some_and(|i| i.vnum == asked.vnum && i.count == asked.source_count)
            && self.covering(asked.to).is_none_or(|slot| slot == asked.to)
            && match (self.item_at(asked.to), asked.target_count) {
                (None, None) => true,
                (Some(i), Some(count)) => i.vnum == asked.vnum && i.count == count,
                _ => false,
            }
    }

    pub fn answer_split(&mut self, id: &str) -> Option<Command> {
        let asked = self.splitting?;
        if !self.split_valid(asked) || id == ids::SPLIT_CANCEL {
            self.splitting = None;
            return None;
        }
        match id {
            ids::SPLIT_MINUS | ids::SPLIT_PLUS => {
                let count = if id == ids::SPLIT_MINUS {
                    asked.count.saturating_sub(1).max(1)
                } else {
                    asked.count.saturating_add(1).min(asked.source_count)
                };
                self.splitting = Some(Splitting { count, ..asked });
                None
            }
            ids::SPLIT_OK => {
                self.splitting = None;
                Some(Command::MoveItem {
                    from: (Window::Inventory, asked.from),
                    to: (Window::Inventory, asked.to),
                    count: asked.count,
                })
            }
            _ => None,
        }
    }

    /// The icon, size and count of an item for a slot.''')
patch(p,'        ui.set_latched(ids::INVENTORY_PAGE2, self.page == 1);','''        ui.set_latched(ids::INVENTORY_PAGE2, self.page == 1);
        ui.set_latched(ids::SPLIT_MODE, self.split_mode);
        if self.splitting.is_some_and(|asked| !self.split_valid(asked)) {
            self.splitting = None;
        }
        if let Some(asked) = self.splitting {
            if !ui.is_visible(ids::SPLIT) {
                ui.raise(ids::SPLIT);
            }
            ui.set_text(ids::SPLIT_TEXT, &format!("Move {} / {}?", asked.count, asked.source_count));
        }
        ui.set_visible(ids::SPLIT, self.splitting.is_some());''')
p="crates/m2-cli/src/screens.rs"
patch(p,'        ids::DROP,\n        ids::ATLAS,','        ids::DROP,\n        ids::SPLIT,\n        ids::ATLAS,')
patch(p,'            ids::DROP_YES | ids::DROP_NO => {','''            ids::SPLIT_MINUS | ids::SPLIT_PLUS | ids::SPLIT_OK | ids::SPLIT_CANCEL => {
                if let Some(command) = self.inventory.answer_split(id) {
                    self.actions.push(Action::Command(command));
                }
            }
            ids::DROP_YES | ids::DROP_NO => {''')


p="crates/m2-cli/src/inventory.rs"
patch(p,"    #[test]\n    fn the_windows_show_the_bag_page_the_worn_items_and_the_quickslots() {",'''    #[test]
    fn kos_quantity_selector_emits_requested_move_and_cancels_stale() {
        let (mut ui, mut inventory) = (ui(), inventory());
        let mut world = world();
        inventory.update(&mut ui, &world);
        let choose = |inv: &mut Inventory, ui: &mut Ui, to: usize| {
            assert!(inv.clicked(ui, ids::SPLIT_MODE));
            assert_eq!(inv.on_event(&press(ids::INVENTORY_BAG, 7, PointerButton::Main)), None);
            assert_eq!(inv.on_event(&release(ids::INVENTORY_BAG, to)), None);
        };
        choose(&mut inventory, &mut ui, 8);
        inventory.update(&mut ui, &world);
        assert!(ui.is_visible(ids::SPLIT));
        assert_eq!(ui.text(ids::SPLIT_TEXT), Some("Move 1 / 5?"));
        assert!(!inventory.clicked(&mut ui, ids::SPLIT_PLUS));
        assert_eq!(inventory.answer_split(ids::SPLIT_MINUS), None);
        assert_eq!(inventory.answer_split(ids::SPLIT_PLUS), None);
        assert_eq!(inventory.answer_split(ids::SPLIT_PLUS), None);
        inventory.update(&mut ui, &world);
        assert_eq!(ui.text(ids::SPLIT_TEXT), Some("Move 3 / 5?"));
        assert_eq!(inventory.answer_split(ids::SPLIT_OK), Some(Command::MoveItem {
            from: (Window::Inventory, 7), to: (Window::Inventory, 8), count: 3,
        }));
        inventory.update(&mut ui, &world);
        assert!(!ui.is_visible(ids::SPLIT));
        choose(&mut inventory, &mut ui, 8);
        world.items.get_mut(&(Window::Inventory, 7)).unwrap().count = 4;
        inventory.update(&mut ui, &world);
        assert_eq!(inventory.answer_split(ids::SPLIT_OK), None);
        assert!(!ui.is_visible(ids::SPLIT));
        choose(&mut inventory, &mut ui, 8);
        for _ in 0..10 { inventory.answer_split(ids::SPLIT_PLUS); }
        inventory.update(&mut ui, &world);
        assert_eq!(ui.text(ids::SPLIT_TEXT), Some("Move 4 / 4?"));
        assert_eq!(inventory.answer_split(ids::SPLIT_CANCEL), None);
        choose(&mut inventory, &mut ui, 5); // lower cell of a tall sword
        assert_eq!(inventory.answer_split(ids::SPLIT_OK), None);
        choose(&mut inventory, &mut ui, 8);
        assert!(inventory.cancel(&mut ui));
        assert_eq!(inventory.answer_split(ids::SPLIT_OK), None);
        println!("KOS_NATIVE_QUANTITY_UI_PASS");
    }

    #[test]
    fn the_windows_show_the_bag_page_the_worn_items_and_the_quickslots() {''')


# Snapshot the full observed item records, not just vnum/count: a same-count
# replacement with different sockets or bonuses must not inherit the request.
p="crates/m2-cli/src/inventory.rs"
patch(p,"#[derive(Debug, Clone, Copy, PartialEq, Eq)]\nstruct Splitting {", "#[derive(Debug, Clone, PartialEq, Eq)]\nstruct Splitting {")
patch(p,"    vnum: u32,\n    source_count: u8,\n    target_count: Option<u8>,\n    count: u8,", "    source: Item,\n    target: Option<Item>,\n    count: u8,")
patch(p,"                let target_count = self.item_at(to).map(|other| other.count);\n                self.splitting = Some(Splitting {\n                    from, to, vnum: item.vnum, source_count: item.count,\n                    target_count, count: 1,\n                });",
'''                let source = item.clone();
                let target = self.item_at(to).cloned();
                self.splitting = Some(Splitting {
                    from, to, source, target, count: 1,
                });''')
patch(p,'''    fn split_valid(&self, asked: Splitting) -> bool {
        self.item_at(asked.from).is_some_and(|i| i.vnum == asked.vnum && i.count == asked.source_count)
            && self.covering(asked.to).is_none_or(|slot| slot == asked.to)
            && match (self.item_at(asked.to), asked.target_count) {
                (None, None) => true,
                (Some(i), Some(count)) => i.vnum == asked.vnum && i.count == count,
                _ => false,
            }
    }''',
'''    fn split_valid(&self, asked: &Splitting) -> bool {
        self.item_at(asked.from) == Some(&asked.source)
            && self.covering(asked.to).is_none_or(|slot| slot == asked.to)
            && self.item_at(asked.to) == asked.target.as_ref()
    }''')
patch(p,"        let asked = self.splitting?;\n        if !self.split_valid(asked)", "        let asked = self.splitting.as_ref()?.clone();\n        if !self.split_valid(&asked)")
patch(p,"asked.count.saturating_add(1).min(asked.source_count)", "asked.count.saturating_add(1).min(asked.source.count)")
patch(p,"self.splitting.is_some_and(|asked| !self.split_valid(asked))", "self.splitting.as_ref().is_some_and(|asked| !self.split_valid(asked))")
patch(p,"        if let Some(asked) = self.splitting {", "        if let Some(asked) = &self.splitting {")
patch(p,'format!("Move {} / {}?", asked.count, asked.source_count)', 'format!("Move {} / {}?", asked.count, asked.source.count)')
# A split gesture is not an implicit sale or NPC refinement request.
patch(p,"    pub fn put_back(&mut self) -> Option<u16> {\n        let held = self.held?;",
'''    pub fn put_back(&mut self) -> Option<u16> {
        if self.split_mode || self.splitting.is_some() {
            self.split_mode = false;
            self.splitting = None;
            self.drop_held();
            return None;
        }
        let held = self.held?;''')
patch(p,'''        choose(&mut inventory, &mut ui, 8);
        for _ in 0..10 { inventory.answer_split(ids::SPLIT_PLUS); }''',
'''        choose(&mut inventory, &mut ui, 8);
        world.items.get_mut(&(Window::Inventory, 7)).unwrap().sockets[0] = 123;
        inventory.update(&mut ui, &world);
        assert_eq!(inventory.answer_split(ids::SPLIT_OK), None);
        assert!(!ui.is_visible(ids::SPLIT));
        // A selected destination may also change without changing its count.
        world.items.insert((Window::Inventory, 8), item(27001, 2));
        inventory.update(&mut ui, &world);
        choose(&mut inventory, &mut ui, 8);
        world.items.get_mut(&(Window::Inventory, 8)).unwrap().sockets[0] = 321;
        inventory.update(&mut ui, &world);
        assert_eq!(inventory.answer_split(ids::SPLIT_OK), None);
        assert!(!ui.is_visible(ids::SPLIT));
        world.items.remove(&(Window::Inventory, 8));
        inventory.update(&mut ui, &world);
        assert!(inventory.clicked(&mut ui, ids::SPLIT_MODE));
        assert_eq!(inventory.on_event(&press(ids::INVENTORY_BAG, 7, PointerButton::Main)), None);
        assert_eq!(inventory.put_back(), None);
        assert!(!inventory.holding());
        choose(&mut inventory, &mut ui, 8);
        for _ in 0..10 { inventory.answer_split(ids::SPLIT_PLUS); }''')
