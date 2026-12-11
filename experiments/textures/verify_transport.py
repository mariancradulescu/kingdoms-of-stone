"""Independent PNG/DDS/TGA pixel, graph, UV and exact stored-payload readback."""
import hashlib
import io
import json
from pathlib import Path
import struct
import sys
from PIL import Image

source, packed, receipts_path, output = map(Path, sys.argv[1:5])
extension = sys.argv[5] if len(sys.argv)==6 else 'tga'
assert extension in ('tga','jpg','jpeg')
j = json.loads(source.read_text())
b = packed.read_bytes()
magic, version, size = struct.unpack_from('<4sII', b)
assert magic == b'glTF' and version == 2 and size == len(b)
n, kind = struct.unpack_from('<II', b, 12)
assert kind == 0x4e4f534a
g = json.loads(b[20:20+n])
bin_length, bin_kind = struct.unpack_from('<II', b, 20+n)
assert bin_kind == 0x004e4942
binary = b[28+n:28+n+bin_length]
data = json.loads(receipts_path.read_text())
assert j['extras']['kosGr2MaterialGraph'] == g['extras']['kosGr2MaterialGraph']
assert g['extras']['kosOriginalTextures']['schema'] == 1
assert len(g['images']) == 2
assert len(g['materials']) == 2
assert [m['extras']['kosGr2MaterialId'] for m in g['materials']] == [0, 1]
assert [m['extras']['kosGr2SourceTextureId'] for m in g['materials']] == [0, 1]
# glTF 2.0 material.schema.json defines omitted alphaMode as OPAQUE; the
# standard packer legitimately omits this default. Pixel checks stay exact.
assert [m.get('alphaMode', 'OPAQUE') for m in g['materials']] == ['OPAQUE', 'MASK' if extension=='tga' else 'OPAQUE']
checked = []
for texture in data['textures']:
    identity = texture['image_name']
    image = next(i for i in g['images'] if i['name'] == identity)
    view = g['bufferViews'][image['bufferView']]
    png = binary[view.get('byteOffset', 0):view.get('byteOffset', 0)+view['byteLength']]
    assert hashlib.sha256(png).digest() == hashlib.sha256((receipts_path.parent / texture['mips'][0]['png']).read_bytes()).digest()
    payload = (receipts_path.parent / texture['source_file']).read_bytes()
    assert hashlib.sha256(payload).hexdigest() == texture['source_sha256']
    original_pixels = Image.open(io.BytesIO(payload)).convert('RGBA')
    image_pixels = Image.open(io.BytesIO(png)).convert('RGBA')
    assert original_pixels.size == image_pixels.size
    assert original_pixels.tobytes() == image_pixels.tobytes(), 'independent decoder disagreement'
    for mip in texture['mips']:
        rgba = (receipts_path.parent / mip['rgba']).read_bytes()
        assert hashlib.sha256(rgba).hexdigest() == mip['rgba_sha256']
        decoded = Image.open(receipts_path.parent / mip['png']).convert('RGBA')
        assert decoded.size == (mip['width'], mip['height'])
        assert decoded.tobytes() == rgba
    native = next(x for x in g['extras']['kosOriginalTextures']['images'] if x['name'] == identity)
    assert native['sha256'] == texture['source_sha256']
    assert native['original_path'] == texture['source_path']
    assert native['levels'] == len(texture['mips'])
    checked.append({'texture_id': texture['id'], 'stored_levels': len(texture['mips']),
                    'base_rgba_bytes': len(image_pixels.tobytes()), 'source_sha256': texture['source_sha256']})
assert [x['stored_levels'] for x in checked] == [6, 1]
assert [p['material'] for p in g['meshes'][0]['primitives']] == [0, 1]
# Packing may relocate buffer views; compare actual UV floats and index bytes.
def accessor(document, binary_data, index):
    a = document['accessors'][index]
    view = document['bufferViews'][a['bufferView']]
    start = view.get('byteOffset', 0) + a.get('byteOffset', 0)
    width = {'SCALAR': 1, 'VEC2': 2}[a['type']]
    fmt, size = {5123: ('H', 2), 5125: ('I', 4), 5126: ('f', 4)}[a['componentType']]
    stride = view.get('byteStride', width * size)
    return [struct.unpack_from('<' + fmt * width, binary_data, start+i*stride) for i in range(a['count'])]
src_bin = (source.parent / j['buffers'][0]['uri']).read_bytes()
for before, after in zip(j['meshes'][0]['primitives'], g['meshes'][0]['primitives'], strict=True):
    assert accessor(j, src_bin, before['indices']) == accessor(g, binary, after['indices'])
    assert accessor(j, src_bin, before['attributes']['TEXCOORD_0']) == accessor(g, binary, after['attributes']['TEXCOORD_0'])
report = {'pass': True, 'scope': 'authored binary fixture, qualified candidate policy; no game art or shader parity',
          'textures': checked, 'all_source_containers_identical': True, 'embedded_base_pixels_exact': True,
          'all_stored_mip_pixels_preserved': True, 'independent_pillow_base_decode_equal': True,
          'uvs_indices_material_assignments_exact': True}
output.write_text(json.dumps(report, indent=2))
print(json.dumps(report))
