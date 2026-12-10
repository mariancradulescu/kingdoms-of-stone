"""Scoped source adaptation of the pinned EUPL-1.2 Knit converter.

Preserve author source notice. No runtime/game code or model data generated.
Only explicit model-to-skeleton linkage and documented legacy linear curves.
"""
from pathlib import Path
import sys
root=Path(sys.argv[1])
def one(s,a,b):
    if s.count(a)!=1: raise RuntimeError("pinned source boundary changed: "+a[:80])
    return s.replace(a,b,1)
p=root/"Knit/TypeDefinitions/CurveData.cs"
s=p.read_text()
s=one(s,"namespace Knit.TypeDefinitions;","using Knit.Meta;\n\nnamespace Knit.TypeDefinitions;")
s=one(s,'\t[GrannyMember("CurveData")] public CurveValue? Data { get; set; }', '''\t[GrannyMember("CurveData")] public CurveValue? Data { get; set; }

    // Legacy inline Degree/Knots/Controls, as observed in the original fixture.
    public int Degree { get; set; }
    public float[] Knots { get; set; } = [];
    public float[] Controls { get; set; } = [];

    public CurveValue? Resolve(CurveDimension expected) {
        if (Data is not null) return Data;
        if (Knots.Length == 0 && Controls.Length == 0) return null;
        if (Degree != 1 || Knots.Length < 2 ||
            Controls.Length != Knots.Length * (int)expected ||
            Knots.Any(t => !float.IsFinite(t)) ||
            Controls.Any(v => !float.IsFinite(v)) ||
            Knots.Zip(Knots.Skip(1), (a,b) => a < b).Any(ok => !ok))
            throw new InvalidDataException("Unsupported or malformed legacy linear curve");
        // Reuse the existing uncompressed float curve implementation.
        return new CurveDX32F {
            Header = new CurveDataHeader { Format = CurveFormat.Unknown, Degree = 1 },
            Knots = Knots, Controls = Controls
        };
    }''')
p.write_text(s)
p=root/"Knit.glTF/GrannyGLTF.cs"
s=p.read_text()
s=one(s,'''if (!SkeletonMap.TryGetValue(trackGroup.Name, out var skeletonId)) {
				continue;
			}''','''if (!SkeletonMap.TryGetValue(trackGroup.Name, out var skeletonId)) {
                // A track group can name the model, not its skeleton.
                // Match only the explicit model/skeleton relation, never guess.
                var names = Resource.Models.Where(m => m.Name == trackGroup.Name && m.Skeleton != null)
                    .Select(m => m.Skeleton!.Name).Distinct().ToArray();
                if (names.Length != 1 || !SkeletonMap.TryGetValue(names[0], out skeletonId))
                    throw new InvalidDataException($"Unresolved animation group: {trackGroup.Name}");
            }''')
s=one(s,'''if (!BoneMap.TryGetValue(skeletonId, out var boneMap)) {
				continue;
			}''','''if (!BoneMap.TryGetValue(skeletonId, out var boneMap))
                throw new InvalidDataException("Missing skeleton bone map");''')
s=one(s,'''if (!boneMap.TryGetValue(track.Name, out var pair)) {
					continue;
				}''','''if (!boneMap.TryGetValue(track.Name, out var pair))
                    throw new InvalidDataException($"Unresolved bone: {track.Name}");''')
for member,dim,var in [("OrientationCurve","Rotation","rotation"),("PositionCurve","Position","position"),("ScaleCurve","ScaleShear","scale")]:
    s=one(s,f"if (track.{member}?.Data != null) {{",f"if (track.{member}?.Resolve(CurveDimension.{dim}) is {{ }} {var}) {{")
    s=one(s,f"track.{member}.Data,",f"{var},")
s=one(s,'''return Root.CreateAccessor(time, Buffer, GL.BufferViewTarget.ArrayBuffer, GL.AccessorType.SCALAR, GL.AccessorComponentType.Float).Id;''','''if (timestamps.Count == 0 || timestamps.Any(t => !float.IsFinite(t)))
            throw new InvalidDataException("Missing or non-finite animation times");
        var accessor = Root.CreateAccessor(time, Buffer, null, GL.AccessorType.SCALAR, GL.AccessorComponentType.Float, stride: 0);
        accessor.Accessor.Min = [timestamps.Min()];
        accessor.Accessor.Max = [timestamps.Max()];
        return accessor.Id;''')
# Animation output accessors are not GPU vertex buffer views; preserve raw values.
for vtype,count in [("VEC3",2),("VEC4",1)]:
    old=f"Root.CreateAccessor(vec, Buffer, GL.BufferViewTarget.ArrayBuffer, GL.AccessorType.{vtype}, GL.AccessorComponentType.Float).Id"
    new=f"Root.CreateAccessor(vec, Buffer, null, GL.AccessorType.{vtype}, GL.AccessorComponentType.Float, stride: 0).Id"
    if s.count(old)!=count: raise RuntimeError("unexpected animation accessor source")
    s=s.replace(old,new)
p.write_text(s)
