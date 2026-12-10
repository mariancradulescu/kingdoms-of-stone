"""Preserve original signed normal vectors in the existing Knit exporter.
Scoped to the confirmed numeric defect; no recalculation or art change.
"""
from pathlib import Path
import sys
p=Path(sys.argv[1])/"Knit.glTF/GrannyGLTF.cs"
s=p.read_text()
old="""if (vertNormal.X > 0 || vertNormal.Y > 0 || vertNormal.Z > 0) {
				MemoryMarshal.Write(alloc.Normal[(index * 12)..], vertNormal);
			}"""
new="""if ((attributePresence & VertexAttributePresence.Normal) != 0) {
                if (!float.IsFinite(vertNormal.X) || !float.IsFinite(vertNormal.Y) || !float.IsFinite(vertNormal.Z))
                    throw new InvalidDataException("Non-finite source normal");
                MemoryMarshal.Write(alloc.Normal[(index * 12)..], vertNormal);
            }"""
assert s.count(old)==1,"source boundary changed"
p.write_text(s.replace(old,new,1))
