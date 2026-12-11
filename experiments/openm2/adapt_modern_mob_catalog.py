#!/usr/bin/env python3
"""Explicit modern mob catalog for the actual native graphical importer.

Preserve modern records in a separate native reader; only vnum, locale
name and level enter the existing graphical catalog. No server conversion
or use of guessed combat, scale or other modern mechanics.
"""
from pathlib import Path
import shutil
import sys
root=Path(sys.argv[1])
project=Path(sys.argv[2])
def patch(path,old,new):
    p=root/path
    s=p.read_text()
    if s.count(old)!=1:
        raise ValueError(f"{path}: unexpected patch boundary: {old[:100]}")
    p.write_text(s.replace(old,new))
shutil.copyfile(project/"experiments/openm2/modern_mob.rs",
                root/"crates/m2-formats/src/modern_mob.rs")
patch("crates/m2-formats/src/lib.rs","pub mod proto;","pub mod proto;\npub mod modern_mob;")
p="crates/m2-assets/src/items.rs"
patch(p,'''/// Reads locale `locale`'s monster table. It needs the `proto.mob` key.''','''/// Explicit modern 26.2.9 clear catalog. The caller selected the layout;
/// a failed parse must not fall back to another schema.
pub fn read_modern_monsters(vfs: &Vfs, locale: &str) -> Result<Monsters, AssetError> {
    let records = read_parsed(vfs, &locale_file(locale, "mob_proto"),
        m2_formats::modern_mob::read_modern_mobs)?;
    Ok(Monsters::from_entries(records.into_iter().map(|record|
        (record.vnum, MonsterInfo { name: record.locale_name, level: record.level }))))
}

/// Reads locale `locale`'s monster table. It needs the `proto.mob` key.''')
p="crates/m2-cli/src/assets.rs"
patch(p,'''    coverage_report: Option<PathBuf>,
    /// Threads''','''    coverage_report: Option<PathBuf>,
    /// Explicit modern clear mob_proto layout for graphical names and levels.
    /// Requires a complete asset import and a local coverage report.
    #[arg(long, value_parser = ["26.2.9"], requires = "coverage_report")]
    modern_mob_layout: Option<String>,
    /// Threads''')
patch(p,'''    let vfs = open_vfs(&args.client, &keys)?;
    if !args.force''','''    let vfs = open_vfs(&args.client, &keys)?;
    // Preflight before writing anything, including an output folder.
    let modern_monsters = if args.modern_mob_layout.is_some() {
        if !args.actors.is_empty() || !args.maps.is_empty() || !args.effects.is_empty() {
            bail!("modern mob catalog requires a complete asset import");
        }
        let locale = read_locale(&args.client)?;
        Some(m2_assets::items::read_modern_monsters(&vfs, &locale.name)
            .context("reading explicitly selected modern 26.2.9 mob catalog")?)
    } else { None };
    if !args.force''')
patch(p,'''        everything.then(|| import.play(&args.client, &keys, locale.as_ref(), &mut folder));''','''        everything.then(|| import.play(&args.client, &keys, locale.as_ref(), &mut folder,
            modern_monsters.as_ref()));''')
patch(p,'''            "reference_version_verified": false,
            "official_fidelity_verified": false,''','''            "reference_version_verified": false,
            "official_fidelity_verified": false,
            "modern_mob_catalog": modern_monsters.as_ref().map(|catalog| serde_json::json!({
                "layout": "26.2.9",
                "source_ids": catalog.iter().map(|(id,_)| id).collect::<Vec<_>>(),
                "actor_ids": catalog.iter().filter(|(id,_)| imported_npcs.contains(id))
                    .map(|(id,_)| id).collect::<Vec<_>>(),
                "missing_actor_ids": catalog.iter().filter(|(id,_)| !imported_npcs.contains(id))
                    .map(|(id,_)| id).collect::<Vec<_>>(),
                "metadata_only": true, "server_behavior_verified": false,
                "scale_applied": false
            })),''')
p="crates/m2-cli/src/assets/play.rs"
patch(p,'''        folder: &mut FolderFile,
    ) -> PendingPlay {''','''        folder: &mut FolderFile,
        modern_monsters: Option<&m2_assets::items::Monsters>,
    ) -> PendingPlay {''')
patch(p,'''                self.monsters(keys, locale, folder);''','''                if let Some(monsters) = modern_monsters {
                    Self::apply_monster_catalog(monsters, locale, folder);
                } else {
                    self.monsters(keys, locale, folder);
                }''')
patch(p,'''        for (vnum, info) in monsters.iter() {
            let name = text(info.name.as_bytes(), locale.codepage);''','''        Self::apply_monster_catalog(&monsters, locale, folder);
    }

    fn apply_monster_catalog(monsters: &m2_assets::items::Monsters,
        locale: &LocaleSetting, folder: &mut FolderFile) {
        for (vnum, info) in monsters.iter() {
            let name = text(info.name.as_bytes(), locale.codepage);''')
