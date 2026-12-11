"""Extend the pinned author's GR2 fixture using its existing binary writer.

No game content: the material graph is an internal interoperability test. The
author's geometry, rig and animation builder and Writer remain unchanged.
"""
import importlib.util
from pathlib import Path
import sys


def build(generator_path, output_path, extension='tga'):
    if extension not in ('tga', 'jpg', 'jpeg'):
        raise ValueError('unsupported fixture extension')
    spec = importlib.util.spec_from_file_location("original_gr2_fixture", generator_path)
    generator = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(generator)
    g = generator
    layout_type = g.T(
        (g.INT32, "BytesPerPixel", None, 0),
        (g.INT32, "ShiftForComponent", None, 4),
        (g.INT32, "BitsForComponent", None, 4),
    )
    texture_type = g.T(
        (g.STRING, "FromFileName", None, 0),
        (g.INT32, "TextureType", None, 0),
        (g.INT32, "Width", None, 0),
        (g.INT32, "Height", None, 0),
        (g.INT32, "Encoding", None, 0),
        (g.INT32, "SubFormat", None, 0),
        (g.INLINE, "Layout", layout_type, 0),
    )
    material_type = []
    map_type = g.T(
        (g.STRING, "Usage", None, 0),
        (g.REF, "Map", material_type, 0),
    )
    material_type.extend(g.T(
        (g.STRING, "Name", None, 0),
        (g.REF_ARRAY, "Maps", map_type, 0),
        (g.REF, "Texture", texture_type, 0),
    ))
    binding_type = g.T((g.REF, "Material", material_type, 0))
    assert not any(member[1] == "MaterialBindings" for member in g.MeshT)
    g.MeshT.append((g.REF_ARRAY, "MaterialBindings", binding_type, 0))
    root_type = list(g.FileInfoT)
    root_type[1:1] = [
        (g.ARRAY_REFS, "Textures", texture_type, 0),
        (g.ARRAY_REFS, "Materials", material_type, 0),
    ]
    root = g.build()
    first_texture = {
        "FromFileName": r"D:\ymir work\test\a.dds",
        "Width": 32, "Height": 16, "SubFormat": 1,
        "Layout": {"BytesPerPixel": 4, "ShiftForComponent": [16, 8, 0, 24],
                   "BitsForComponent": [8, 8, 8, 8]},
    }
    second_texture = {
        "FromFileName": r"D:\ymir work\test\b." + extension,
        "Width": 16, "Height": 32, "SubFormat": 2,
    }
    first = {"Name": "same", "Texture": first_texture}
    second = {"Name": "same"}
    leaf = {"Name": "nested", "Texture": second_texture}
    second["Maps"] = [{"Usage": "Diffuse Color", "Map": leaf}]
    leaf["Maps"] = [{"Usage": "fixture-cycle", "Map": second}]
    root["Textures"] = [first_texture, second_texture]
    root["Materials"] = [first, second, leaf]
    mesh = root["Meshes"][0]
    mesh["MaterialBindings"] = [{"Material": first}, {"Material": second}]
    topology = mesh["PrimaryTopology"]
    original = topology["Groups"][0]
    topology["Groups"] = [
        {"MaterialIndex": 0, "TriFirst": original["TriFirst"], "TriCount": 1},
        {"MaterialIndex": 1, "TriFirst": original["TriFirst"] + 1,
         "TriCount": original["TriCount"] - 1},
    ]
    Path(output_path).write_bytes(g.Writer().file(root_type, root))


if __name__ == "__main__":
    build(*sys.argv[1:])
