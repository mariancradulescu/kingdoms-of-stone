"""Bind the exact qualified candidate's texture choices, retaining native sources.

No renderer/shader parity claim: the explicit policy is recorded in the receipt.
Existing glTF Transform performs actual GLB packing, not this adapter.
"""
import hashlib
import json
from pathlib import Path
import shutil
import sys


def local_name(value):
    if not isinstance(value, str) or not value or value.startswith('.') or any(c in value for c in '/\\:'):
        raise ValueError('only simple local filenames allowed')
    return value


def bind(source, receipt, target):
    document = json.loads(source.read_text())
    data = json.loads(receipt.read_text())
    if data['schema'] != 1 or document.get('images') or document.get('textures'):
        raise ValueError('unsupported input document or receipt')
    graph = document['extras']['kosGr2MaterialGraph']
    textures = {t['id']: t for t in data['textures']}
    mapping = {m['material_id']: m['texture_id'] for m in data['materials']}
    if len(textures) != len(data['textures']) or len(mapping) != len(data['materials']):
        raise ValueError('duplicate identity')
    needed = {mapping[m['extras']['kosGr2MaterialId']] for m in document['materials']}
    images, native, gltf_textures = [], [], []
    index = {}
    for texture_id in sorted(needed):
        t = textures[texture_id]
        original = graph['textures'][texture_id]
        if (original['id'], original['path'], original['width'], original['height']) != (
                t['id'], t['source_path'], t['width'], t['height']):
            raise ValueError('source texture identity/dimensions mismatch')
        payload = receipt.parent / local_name(t['source_file'])
        if payload.is_symlink() or hashlib.sha256(payload.read_bytes()).hexdigest() != t['source_sha256']:
            raise ValueError('source texture SHA256 mismatch')
        png = local_name(t['mips'][0]['png'])
        if not (receipt.parent / png).is_file() or t['alpha_mode'] not in ('MASK', 'OPAQUE'):
            raise ValueError('missing PNG or unsupported alpha policy')
        index[texture_id] = len(images)
        images.append({'name': t['image_name'], 'uri': png})
        gltf_textures.append({'source': len(images) - 1})
        native.append({'name': t['image_name'], 'source_texture_id': texture_id,
                       'file': t['source_file'], 'original_path': t['source_path'],
                       'sha256': t['source_sha256'],
                       'width': t['width'], 'height': t['height'], 'levels': len(t['mips'])})
    for material in document['materials']:
        source_id = material['extras']['kosGr2MaterialId']
        texture_id = mapping[source_id]
        if material.get('pbrMetallicRoughness'):
            raise ValueError('existing shader values require separate qualification')
        material['pbrMetallicRoughness'] = {'baseColorTexture': {'index': index[texture_id]}}
        material['alphaMode'] = textures[texture_id]['alpha_mode']
        material['extras']['kosGr2SourceTextureId'] = texture_id
    document['images'] = images
    document['textures'] = gltf_textures
    document['extras']['kosOriginalTextures'] = {'schema': 1, 'policy': data['policy'], 'images': native}
    if target.parent.resolve() != receipt.parent.resolve():
        raise ValueError('output must accompany the verified source containers and images')
    for buffer in document['buffers']:
        name = local_name(buffer['uri'])
        source_bin = source.parent / name
        if source_bin.is_symlink():
            raise ValueError('source buffer is a symlink')
        shutil.copyfile(source_bin, target.parent / name)
    target.write_text(json.dumps(document, indent=2))


if __name__ == '__main__':
    bind(*map(Path, sys.argv[1:]))
