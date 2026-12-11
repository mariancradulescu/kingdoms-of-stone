"""Exercise actual native loader failures and compare its rendered frames."""
import copy
import json
from pathlib import Path
import shutil
import subprocess
import sys
from PIL import Image

exe, packer, source_model, client, root = sys.argv[1:6]
extension = sys.argv[6] if len(sys.argv)==7 else 'tga'
assert extension in ('tga','jpg','jpeg')
coverage = [False, extension=='tga']
root, client = Path(root), Path(client)
passed = []


def reject(name, path, diagnostic):
    result = subprocess.run([exe, 'inspect', str(path)], capture_output=True, text=True)
    assert result.returncode != 0, f'{name}: altered model was accepted'
    assert diagnostic in result.stderr, (name, result.stderr)
    passed.append(name)


before = Image.open(root / 'baseline.png').convert('RGB')
after = Image.open(root / 'textured.png').convert('RGB')
assert before.size == after.size
a, b = before.tobytes(), after.tobytes()
changed = sum(a[i:i+3] != b[i:i+3] for i in range(0, len(a), 3))
assert changed > 256, f'no substantial rendered texture change: {changed}'
native = json.loads((root / 'native-readback.json').read_text())
assert native['native_model_textures'] == 2
assert [x['stored_levels'] for x in native['sources']] == [6, 1]
assert [x['coverage'] for x in native['sources']] == coverage
assert [x['original_path'] for x in native['sources']] == [r'D:\ymir work\test\a.dds', r'D:\ymir work\test\b.' + extension]
override = Image.open(root / 'override.png').convert('RGB')
fallback = Image.open(root / 'missing-override.png').convert('RGB')
assert override.size == after.size == fallback.size
pixels_override = override.tobytes()
override_changed = sum(b[i:i+3] != pixels_override[i:i+3] for i in range(0, len(b), 3))
assert override_changed > 256, 'original source identity did not select the replacement'
assert fallback.tobytes() == b, 'missing replacement did not retain the embedded original texture'

document = json.loads((root / 'bound.gltf').read_text())
variants = []
def altered(name, edit, diagnostic):
    d = copy.deepcopy(document)
    edit(d['extras']['kosOriginalTextures'])
    variants.append((name, d, diagnostic))

altered('unknown-schema', lambda x: x.update(schema=99), 'unknown/oversized')
altered('unsafe-local-path', lambda x: x['images'][0].update(file='../outside.dds'), 'local simple filename')
altered('wrong-sha256', lambda x: x['images'][0].update(sha256='0'*64), 'SHA256 mismatch')
altered('lost-mip-levels', lambda x: x['images'][0].update(levels=1), 'mip count changed')
altered('wrong-image-size', lambda x: x['images'][0].update(width=1), 'dimensions or mip count changed')
altered('duplicate-image-identity', lambda x: x['images'].append(copy.deepcopy(x['images'][0])), 'duplicate native image identity')
altered('missing-image-mapping', lambda x: x['images'].pop(), 'missing native image mapping')
altered('renamed-source-identity', lambda x: x['images'][0].update(original_path='renamed.dds'), 'identity disagrees with GR2 graph')
for name, data, diagnostic in variants:
    gltf, glb = root / f'negative-{name}.gltf', root / f'negative-{name}.glb'
    gltf.write_text(json.dumps(data))
    subprocess.run([packer, 'copy', str(gltf), str(glb)], check=True, capture_output=True)
    reject(name, glb, diagnostic)

first = root / document['extras']['kosOriginalTextures']['images'][0]['file']
payload = first.read_bytes()
try:
    changed_payload = bytearray(payload)
    changed_payload[-1] ^= 1
    first.write_bytes(changed_payload)
    reject('modified-source-container', root / 'bound.glb', 'SHA256 mismatch')
finally:
    first.write_bytes(payload)
held = first.with_suffix(first.suffix + '.held')
try:
    first.rename(held)
    reject('missing-source-container', root / 'bound.glb', 'No such file')
finally:
    held.rename(first)

# The VFS must not find an unrelated same-basename source in another folder.
original = client / 'ymir work/test/a.dds'
decoy = client / 'unrelated/a.dds'
decoy.parent.mkdir(parents=True, exist_ok=True)
shutil.copyfile(original, decoy)
saved = original.read_bytes()
try:
    original.unlink()
    result = subprocess.run([exe, 'decode', source_model, str(client), str(root / 'negative-lookup')],
                            capture_output=True, text=True)
    assert result.returncode != 0 and 'missing source texture' in result.stderr, result.stderr
    passed.append('unrelated-basename-rejected')
finally:
    original.write_bytes(saved)

# A correct source hash cannot conceal pixels altered in the portable PNG.
image_path = root / 'texture-0-mip-0.png'
original_png = image_path.read_bytes()
try:
    image = Image.open(image_path).convert('RGBA')
    pixel = image.getpixel((0, 0))
    image.putpixel((0, 0), (pixel[0] ^ 255, pixel[1], pixel[2], pixel[3]))
    image.save(image_path)
    mismatch = root / 'negative-pixels.glb'
    subprocess.run([packer, 'copy', str(root / 'bound.gltf'), str(mismatch)], check=True, capture_output=True)
    reject('source-png-disagreement', mismatch, 'embedded PNG pixels differ')
finally:
    image_path.write_bytes(original_png)

subprocess.run([exe, 'inspect', str(root / 'bound.glb')], check=True, capture_output=True)
report = {'pass': True, 'negative_cases': passed, 'negative_case_count': len(passed),
          'rendered_changed_pixels': changed, 'render_size': list(after.size),
          'original_texture_override_changed_pixels': override_changed, 'missing_override_original_pixels_exact': True,
          'native_source_levels': [6, 1], 'native_coverage': coverage,
          'rendered_reference_fidelity_claim': False}
(root / 'negative-render-readback.json').write_text(json.dumps(report, indent=2))
print(json.dumps(report))
