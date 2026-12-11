#!/usr/bin/env python3
"""Widen the actual native item template apply carrier without truncation.

The classic runtime still queries its existing u8 apply kinds. A separate
catalog loader supports inspecting wide source kinds, while the real server
loader and start boundary reject wide applies until behavior is qualified.
"""
from pathlib import Path
import sys
root=Path(sys.argv[1])
def patch(path,old,new):
    p=root/path
    s=p.read_text()
    if s.count(old)!=1:
        raise ValueError(f"{path}: unexpected boundary {old[:120]}")
    p.write_text(s.replace(old,new))
p="crates/m2-content/src/model.rs"
patch(p,'''pub struct ItemBonus {
    /// What it limits or adds.
    pub kind: u8,''','''pub struct ItemBonus {
    /// Exact source kind. Modern applies use 16 bits; limits remain 8-bit.
    pub kind: u16,''')
patch(p,".filter(|limit| limit.kind == LEVEL_LIMIT)",".filter(|limit| limit.kind == u16::from(LEVEL_LIMIT))")
patch(p,'''    pub fn applied(&self, kind: u8) -> i64 {
        self.applies''','''    pub fn applied(&self, kind: u8) -> i64 {
        self.applied_source(u16::from(kind))
    }

    /// Exact source-kind aggregation, not authorization of modern effects.
    pub fn applied_source(&self, kind: u16) -> i64 {
        self.applies''')
patch(p,'''    /// The item numbered `vnum`.
    pub fn item(&self, vnum: u32) -> Option<&Item> {''','''    /// First source apply not representable by the classic runtime.
    /// No narrowing, wrapping or aliasing is permitted.
    pub fn first_wide_apply(&self) -> Option<(u32, u16)> {
        self.items.values().find_map(|item| {
            item.applies.iter().find(|apply| apply.kind > u16::from(u8::MAX))
                .map(|apply| (item.vnum, apply.kind))
        })
    }

    /// The item numbered `vnum`.
    pub fn item(&self, vnum: u32) -> Option<&Item> {''')
p="crates/m2-content/src/validate.rs"
patch(p,'''    if i.limits.len() > MAX_BONUSES || i.applies.len() > MAX_BONUSES {''','''    if i.limits.iter().any(|limit| limit.kind > u16::from(u8::MAX)) {
        ctx.error(loc, "item limit kind exceeds the source u8 width");
    }
    if i.limits.len() > MAX_BONUSES || i.applies.len() > MAX_BONUSES {''')
p="crates/m2-cli/src/content.rs"
patch(p,"            kind: bonus.kind,\n            value: bonus.value,","            kind: u16::from(bonus.kind),\n            value: bonus.value,")
p="crates/m2-server/src/content.rs"
patch(p,'''pub fn load_dir(dir: &Path) -> Result<Content, LoadError> {
    let mut sources = Sources::new();''','''pub fn load_dir(dir: &Path) -> Result<Content, LoadError> {
    let content = load_catalog_dir(dir)?;
    if let Some((vnum, kind)) = content.first_wide_apply() {
        return Err(LoadError::Invalid(vec![ContentError::file(
            "items.toml",
            format!("item {vnum}: source apply {kind} has no qualified classic runtime behavior"),
        )].into_iter().collect()));
    }
    Ok(content)
}

/// Validate and conserve catalog fields for offline inspection only.
/// Call load_dir for a content folder intended for actual gameplay.
pub fn load_catalog_dir(dir: &Path) -> Result<Content, LoadError> {
    let mut sources = Sources::new();''')
p="crates/m2-server/src/runner.rs"
patch(p,'''pub async fn start(config: ServerConfig, store: Store) -> Result<Running, StartError> {
    let identity''','''pub async fn start(config: ServerConfig, store: Store) -> Result<Running, StartError> {
    if let Some((vnum, kind)) = config.content.first_wide_apply() {
        return Err(std::io::Error::new(std::io::ErrorKind::InvalidData,
            format!("item {vnum}: source apply {kind} has no qualified classic runtime behavior")).into());
    }
    let identity''')

# Keep the original randomized regression's source u8 limits while testing
# full u16 applies independently. No change to its iteration count.
patch("crates/m2-content/tests/random.rs",
      ".map(|(kind, value)| ItemBonus { kind, value })",
      ".map(|(kind, value)| ItemBonus { kind: u16::from(kind), value })")
