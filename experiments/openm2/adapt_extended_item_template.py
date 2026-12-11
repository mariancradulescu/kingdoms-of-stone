#!/usr/bin/env python3
"""Widen real server item templates, without changing instance save/wire data.

Accept exact classic or modern widths, preserve signed entries and reject
partial lengths. Classic serializer stays compatible when tails are zero.
Nonzero extended template slots block unqualified runtime activation.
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
patch(p,'''    #[serde(default)]
    pub values: [i32; 6],
    /// Its sockets.
    #[serde(default)]
    pub sockets: [i32; 3],''','''    #[serde(default, deserialize_with = "item_template_values")]
    pub values: [i32; 12],
    /// Source template sockets, not the sockets of a player's item instance.
    #[serde(default, deserialize_with = "item_template_sockets")]
    pub sockets: [i32; 7],''')
patch(p,'''let [_, _, _, least, most, bonus] = self.values.map''','''let [_, _, _, least, most, bonus, ..] = self.values.map''')
patch(p,'''let [_, base, _, _, _, bonus] = self.values.map''','''let [_, base, _, _, _, bonus, ..] = self.values.map''')
patch(p,'''let [level, gain, points, chance, fails_to, _] =''','''let [level, gain, points, chance, fails_to, _, ..] =''')
patch(p,'''/// An item's limit or bonus: a kind in the client's numbering and a value.''','''// Exact lengths only. Accept existing content without requiring a save
// migration; canonical source record bytes remain in the separate intake.
fn template_array<'de, D, const CLASSIC: usize, const MODERN: usize>(
    deserializer: D,
) -> Result<[i32; MODERN], D::Error>
where D: serde::Deserializer<'de> {
    let source = Vec::<i32>::deserialize(deserializer)?;
    if source.len() != CLASSIC && source.len() != MODERN {
        return Err(serde::de::Error::custom(format!(
            "expected {CLASSIC} or {MODERN} template entries, got {}", source.len()
        )));
    }
    let mut values = [0; MODERN];
    values[..source.len()].copy_from_slice(&source);
    Ok(values)
}

fn item_template_values<'de, D: serde::Deserializer<'de>>(
    d: D,
) -> Result<[i32; 12], D::Error> {
    template_array::<D, 6, 12>(d)
}

fn item_template_sockets<'de, D: serde::Deserializer<'de>>(
    d: D,
) -> Result<[i32; 7], D::Error> {
    template_array::<D, 3, 7>(d)
}

/// An item's limit or bonus: a kind in the client's numbering and a value.''')
patch(p,'''    /// The item numbered `vnum`.
    pub fn item(&self, vnum: u32) -> Option<&Item> {''','''    /// First source template whose extra entries have not been qualified
    /// for the classic runtime. Zero tails are representational padding.
    pub fn first_extended_template(&self) -> Option<u32> {
        self.items.values().find(|item|
            item.values[6..].iter().any(|&v| v != 0) ||
            item.sockets[3..].iter().any(|&v| v != 0)
        ).map(|item| item.vnum)
    }

    /// The item numbered `vnum`.
    pub fn item(&self, vnum: u32) -> Option<&Item> {''')
p="crates/m2-content/src/write.rs"
patch(p,'''    let _ = writeln!(out, "values = {}", ints(&i.values));
    let _ = writeln!(out, "sockets = {}", ints(&i.sockets));''','''    let values = if i.values[6..].iter().all(|&v| v == 0) {
        &i.values[..6]
    } else { &i.values[..] };
    let sockets = if i.sockets[3..].iter().all(|&v| v == 0) {
        &i.sockets[..3]
    } else { &i.sockets[..] };
    let _ = writeln!(out, "values = {}", ints(values));
    let _ = writeln!(out, "sockets = {}", ints(sockets));''')
p="crates/m2-cli/src/content.rs"
patch(p,'''        values: record.values,
        sockets: record.sockets,''','''        values: std::array::from_fn(|i| record.values.get(i).copied().unwrap_or(0)),
        sockets: std::array::from_fn(|i| record.sockets.get(i).copied().unwrap_or(0)),''')
p="crates/m2-content/tests/random.rs"
patch(p,'''                    values,
                    sockets,
                    upgrade: buy_price,''','''                    values: std::array::from_fn(|i| values.get(i).copied().unwrap_or(0)),
                    sockets: std::array::from_fn(|i| sockets.get(i).copied().unwrap_or(0)),
                    upgrade: buy_price,''')
patch("crates/m2-cli/tests/content.rs",
      "assert_eq!(stick.values, [0, 0, 0, 5, 9, 1]);",
      "assert_eq!(stick.values, [0, 0, 0, 5, 9, 1, 0, 0, 0, 0, 0, 0]);")
p="crates/m2-server/src/content.rs"
patch(p,'''    Ok(content)
}

/// Validate and conserve catalog fields''','''    if let Some(vnum) = content.first_extended_template() {
        return Err(LoadError::Invalid(ContentError::file(
            "items.toml", format!("item {vnum}: extended source template has no qualified classic runtime behavior")
        ).into()));
    }
    Ok(content)
}

/// Validate and conserve catalog fields''')
p="crates/m2-server/src/runner.rs"
patch(p,'''    let identity = match config.tls.clone() {''','''    if let Some(vnum) = config.content.first_extended_template() {
        return Err(std::io::Error::new(std::io::ErrorKind::InvalidData,
            format!("item {vnum}: extended source template has no qualified classic runtime behavior")).into());
    }
    let identity = match config.tls.clone() {''')

# The internal bag-test constructor is a template, not an inventory instance.
# Preserve all its assertions and leave protocol/store socket arrays untouched.
patch("crates/m2-server-core/src/server/items.rs",
      "            values: [0; 6],\n            sockets: [0; 3],",
      "            values: [0; 12],\n            sockets: [0; 7],")

# The original parser tests must verify the whole padded template, not
# just its prefix. Leave all classic wire and per-instance tests unchanged.
patch("crates/m2-content/tests/parse.rs",
      "assert_eq!(stick.values, [0, 0, 0, 5, 9, 1]);",
      "assert_eq!(stick.values, [0, 0, 0, 5, 9, 1, 0, 0, 0, 0, 0, 0]);")
patch("crates/m2-content/tests/parse.rs",
      "assert_eq!(stick.sockets, [0, 0, 0]);",
      "assert_eq!(stick.sockets, [0; 7]);")
