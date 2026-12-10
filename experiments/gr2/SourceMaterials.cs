// Scoped adapter for the existing EUPL-1.2 Knit converter.
// Preserves recognized source metadata, without guessing shader semantics.
using System.Text.Json;
using System.Text.Json.Nodes;
using Knit.TypeDefinitions;

namespace Knit.glTF;

internal sealed class SourceMaterials {
    private readonly Dictionary<Material,int> materials = new(ReferenceEqualityComparer.Instance);
    private readonly Dictionary<Texture,int> textures = new(ReferenceEqualityComparer.Instance);
    private readonly List<Material> materialOrder = [];
    private readonly List<Texture> textureOrder = [];

    public int? AddMaterial(Material? m) {
        if (m is null) return null;
        if (materials.TryGetValue(m,out int id)) return id;
        id=materialOrder.Count;
        materials.Add(m,id);
        materialOrder.Add(m);
        return id;
    }
    private int? AddTexture(Texture? t) {
        if (t is null) return null;
        if (textures.TryGetValue(t,out int id)) return id;
        id=textureOrder.Count;
        textures.Add(t,id);
        textureOrder.Add(t);
        return id;
    }
    public JsonValue Record(GrannyFileRoot root) {
        // Keep explicit table order and object identity; do not deduplicate names.
        foreach(var t in root.Textures) AddTexture(t);
        foreach(var m in root.Materials) AddMaterial(m);
        foreach(var m in root.Meshes)
            foreach(var b in m.MaterialBindings) AddMaterial(b.Material);
        foreach(var model in root.Models)
            foreach(var mb in model.MeshBindings)
                if(mb.Mesh is {} mesh)
                    foreach(var b in mesh.MaterialBindings) AddMaterial(b.Material);
        // Iterative graph traversal also retains cycles as IDs.
        for(int i=0;i<materialOrder.Count;i++) {
            var m=materialOrder[i];
            AddTexture(m.Texture);
            foreach(var map in m.Maps) AddMaterial(map.Material);
        }
        var result=new {
            schema=1,
            scope="recognized GR2 material and texture metadata; shader mapping not established",
            materials=materialOrder.Select((m,i)=>new {
                id=i,name=m.Name,texture=AddTexture(m.Texture),
                maps=m.Maps.Select(x=>new {usage=x.Usage,material=AddMaterial(x.Material)}).ToArray()
            }).ToArray(),
            textures=textureOrder.Select((t,i)=>new {
                id=i,path=t.Name,width=t.Width,height=t.Height,
                textureType=(int)t.TextureType,encoding=(int)t.Encoding,
                subFormat=t.SubFormat,layout=t.Layout
            }).ToArray()
        };
        // Use the generic overload for non-primitive objects, as Ceres AddExtension does.
        return JsonValue.Create(result)!;
    }
}
