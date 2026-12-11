"""Adapt exact exporter source to retain source material identity and metadata."""
from pathlib import Path
import shutil,sys
root=Path(sys.argv[1])
p=root/"Knit.glTF/GrannyGLTF.cs"
s=p.read_text()
def one(a,b):
    global s
    assert s.count(a)==1,"source boundary changed: "+a
    s=s.replace(a,b,1)
one("public Dictionary<string, int> MaterialMap { get; } = [];",
    "public Dictionary<Material, int> MaterialMap { get; } = new(ReferenceEqualityComparer.Instance);\n    private SourceMaterials SourceMaterialGraph { get; } = new();")
one("Debug.Assert(Resource.Models.Count > 0);",'''Debug.Assert(Resource.Models.Count > 0);
        Root.Extras ??= [];
        Root.Extras["kosGr2MaterialGraph"] = SourceMaterialGraph.Record(Resource);''')
one("MaterialMap.TryGetValue(material.Name, out var materialId)","MaterialMap.TryGetValue(material, out var materialId)")
one("MaterialMap[material.Name] = id;\n\t\t// todo.",'''MaterialMap[material] = id;
        mat.Extras ??= [];
        mat.Extras["kosGr2MaterialId"] = System.Text.Json.Nodes.JsonValue.Create(SourceMaterialGraph.AddMaterial(material))!;
        // Source graph retained; actual shader/texture mapping must be separately verified.''')
p.write_text(s)
shutil.copyfile(Path(sys.argv[2])/"SourceMaterials.cs",root/"Knit.glTF/SourceMaterials.cs")
