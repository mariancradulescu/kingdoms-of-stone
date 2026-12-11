#!/usr/bin/env python3
"""Wire modern item visuals to existing asset importer, not gameplay."""
from pathlib import Path
import shutil
import sys
root=Path(sys.argv[1])
project=Path(sys.argv[2])
def patch(path,old,new):
    p=root/path
    s=p.read_text()
    if s.count(old)!=1:
        raise ValueError(f"{path}: unexpected boundary {old[:100]}")
    p.write_text(s.replace(old,new))
shutil.copyfile(project/"experiments/openm2/modern_item.rs",
                root/"crates/m2-formats/src/modern_item.rs")
patch("crates/m2-formats/src/lib.rs","pub mod modern_mob;","pub mod modern_mob;\npub mod modern_item;")
p="crates/m2-assets/src/items.rs"
patch(p,'''/// A monster's name and level, from the monster table.''','''/// Modern catalog: only representable graphical metadata enters Items.
/// All source identities and withheld categories remain visible.
pub struct ModernItemCatalog {
    pub items: Items,
    pub source_ids: Vec<u32>,
    pub unsupported_size_ids: Vec<u32>,
    pub declared_ranges: Vec<(u32,u32)>,
    pub duplicate_list_ids: Vec<u32>,
    pub conflicting_list_ids: Vec<u32>,
    pub missing_list_ids: Vec<u32>,
    pub unjoined_list_ids: Vec<u32>,
}

pub fn read_modern_item_catalog(vfs: &Vfs, locale: &str) -> Result<ModernItemCatalog, AssetError> {
    let records = read_parsed(vfs, &locale_file(locale, "item_proto"),
        m2_formats::modern_item::read_modern_items)?;
    let list = read_parsed(vfs, &locale_file(locale, "item_list.txt"), item_list::parse)?;
    let mut by_id = BTreeMap::new();
    let mut duplicates = std::collections::BTreeSet::new();
    let mut conflicts = std::collections::BTreeSet::new();
    for line in list {
        match by_id.entry(line.vnum) {
            std::collections::btree_map::Entry::Vacant(slot) => { slot.insert(line); }
            std::collections::btree_map::Entry::Occupied(slot) => {
                duplicates.insert(line.vnum);
                if slot.get() != &line { conflicts.insert(line.vnum); }
            }
        }
    }
    // A conflicting icon/model must not be chosen arbitrarily.
    let safe_list: Vec<_> = by_id.values().filter(|line| !conflicts.contains(&line.vnum))
        .cloned().collect();
    let mut source_ids = Vec::new();
    let mut unsupported_size_ids = Vec::new();
    let mut declared_ranges = Vec::new();
    let mut missing_list_ids = Vec::new();
    let mut visual = Vec::new();
    for record in records {
        source_ids.push(record.vnum);
        if record.vnum_range != 0 { declared_ranges.push((record.vnum,record.vnum_range)); }
        if !by_id.contains_key(&record.vnum) { missing_list_ids.push(record.vnum); }
        if !(1..=3).contains(&record.size) {
            unsupported_size_ids.push(record.vnum);
            continue;
        }
        // Deliberately do not project kind, subtype, wear flags, prices,
        // bonuses, values, sockets or glow into old gameplay semantics.
        visual.push(ItemRecord {
            vnum: record.vnum,
            locale_name: record.locale_name,
            size: record.size,
            ..ItemRecord::default()
        });
    }
    source_ids.sort_unstable();
    unsupported_size_ids.sort_unstable();
    declared_ranges.sort_unstable();
    missing_list_ids.sort_unstable();
    let unjoined_list_ids = by_id.keys().filter(|id| source_ids.binary_search(id).is_err())
        .copied().collect();
    Ok(ModernItemCatalog {
        items: Items::new(visual,&safe_list), source_ids, unsupported_size_ids,
        declared_ranges, duplicate_list_ids: duplicates.into_iter().collect(),
        conflicting_list_ids: conflicts.into_iter().collect(), missing_list_ids,
        unjoined_list_ids,
    })
}

/// A monster's name and level, from the monster table.''')
p="crates/m2-cli/src/assets.rs"
patch(p,'''    modern_mob_layout: Option<String>,
    /// Threads''','''    modern_mob_layout: Option<String>,
    /// Explicit modern clear item visual catalog; no gameplay projection.
    #[arg(long, value_parser = ["26.2.9"], requires = "coverage_report")]
    modern_item_layout: Option<String>,
    /// Threads''')
patch(p,'''    if !args.force && std::fs::read_dir(&args.out)''','''    let modern_items = if args.modern_item_layout.is_some() {
        if !args.actors.is_empty() || !args.maps.is_empty() || !args.effects.is_empty() {
            bail!("modern item catalog requires a complete asset import");
        }
        let locale = read_locale(&args.client)?;
        Some(m2_assets::items::read_modern_item_catalog(&vfs, &locale.name)
            .context("reading explicitly selected modern 26.2.9 item catalog")?)
    } else { None };
    if !args.force && std::fs::read_dir(&args.out)''')
patch(p,'''            modern_monsters.as_ref()));''','''            modern_monsters.as_ref(), modern_items.as_ref().map(|catalog| &catalog.items)));''')
patch(p,'''            "player_races": races,''','''            "modern_item_catalog": modern_items.as_ref().map(|catalog| serde_json::json!({
                "layout": "26.2.9",
                "source_ids": catalog.source_ids,
                "represented_ids": catalog.items.iter().map(|i|i.record.vnum).collect::<Vec<_>>(),
                "unsupported_size_ids": catalog.unsupported_size_ids,
                "declared_ranges": catalog.declared_ranges,
                "duplicate_list_ids": catalog.duplicate_list_ids,
                "conflicting_list_ids": catalog.conflicting_list_ids,
                "missing_list_ids": catalog.missing_list_ids,
                "unjoined_list_ids": catalog.unjoined_list_ids,
                "declared_icon_ids": catalog.items.iter().filter(|i|i.icon.is_some())
                    .map(|i|i.record.vnum).collect::<Vec<_>>(),
                "declared_model_ids": catalog.items.iter().filter(|i|i.model.is_some())
                    .map(|i|i.record.vnum).collect::<Vec<_>>(),
                "metadata_only": true, "range_expansion_applied": false,
                "equipment_and_economy_verified": false
            })),
            "player_races": races,''')
p="crates/m2-cli/src/assets/play.rs"
patch(p,'''        modern_monsters: Option<&m2_assets::items::Monsters>,
    ) -> PendingPlay {''','''        modern_monsters: Option<&m2_assets::items::Monsters>,
        modern_items: Option<&m2_assets::items::Items>,
    ) -> PendingPlay {''')
patch(p,'''                items = self.items(keys, locale);''','''                items = if let Some(catalog) = modern_items {
                    Some(self.item_visuals(catalog, locale))
                } else { self.items(keys, locale) };''')
patch(p,'''        let mut file = self.bag_only();
        for info in items.iter() {''','''        Some(self.item_visuals(&items, locale))
    }

    fn item_visuals(&mut self, items: &m2_assets::items::Items,
        locale: &LocaleSetting) -> ItemsFile {
        let mut file = self.bag_only();
        for info in items.iter() {''')
patch(p,'''        Some(file)
    }

    /// An item table of no items''','''        file
    }

    /// An item table of no items''')
