"""Read the paired private MT2009 2.0.72 update using its recovered codec.
Outputs are source-assembler mounts; no original game scripts are executed.
"""
import argparse
import ctypes
import ctypes.util
import hashlib
import importlib
import json
from pathlib import Path
import struct
import sys
import tempfile
import zipfile
import zlib

CODEC_ROOT = 'linux-port/docker/seban-panel/m2clientpack/'
CODEC_HASHES = {
    'eterpack.py': 'f5123fb4971c866b361cf7b7e06b0ffc88af33cd0269b74bd1595f8a560343a4',
    'lzo1x.py': '114824649426e07900195083ed5f2907f1fac7e32a930a919d1e5e282587275f',
}
CLIENT_HASH = 'aacc07b1196a0d3cb5945fce84d506a6b5564dfd6156231342528ea1ee91a437'
SERVER_HASH = 'bda468ed87601c857937fe815b068b7d650d0df1fdf6bdcac9d6e333515c570c'


def digest(path):
    with Path(path).open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def fast_lzo(codec):
    lib = ctypes.util.find_library('lzo2')
    if not lib:
        return False
    try:
        fn = ctypes.CDLL(lib).lzo1x_decompress_safe
    except (OSError, AttributeError):
        return False
    fn.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_void_p,
                   ctypes.POINTER(ctypes.c_size_t), ctypes.c_void_p]
    fn.restype = ctypes.c_int

    def decompress(data, size):
        out = ctypes.create_string_buffer(size)
        length = ctypes.c_size_t(size)
        rc = fn(data, len(data), out, ctypes.byref(length), None)
        if rc or length.value != size:
            raise ValueError(f'LZO decode error {rc}, length {length.value}')
        return out.raw

    raw = b'KOS LZO readback '*4096
    compressed = codec.lzo1x.compress(raw)
    if codec.lzo1x.decompress(compressed, len(raw)) != decompress(compressed, len(raw)):
        raise ValueError('platform LZO differs from source codec')
    codec.lzo1x.decompress = decompress
    return True


def destination(name):
    canonical = name.replace('\\', '/').lower()
    mount, rest = ('drive_d', canonical[3:]) if canonical.startswith('d:/') else ('relative', canonical)
    if (not canonical.isascii() or len(canonical.encode()) > 160 or not rest
            or any(p in ('', '.', '..') for p in rest.split('/'))
            or any(ord(c) < 32 or ord(c) > 126 or c in ':*?"<>|' for c in rest)):
        return canonical, None
    return canonical, Path(mount, *rest.split('/'))


def export(client, server, out, packs=None):
    client, server, out = map(Path, (client, server, out))
    if digest(client) != CLIENT_HASH or digest(server) != SERVER_HASH:
        raise ValueError('expected paired recovered 2.0.72/2.44.0 snapshots')
    out.mkdir(parents=True, exist_ok=False)
    for sub in ('relative', 'drive_d', 'unmapped'):
        (out/sub).mkdir()
    rows, seen = [], set()
    total = 0
    with tempfile.TemporaryDirectory() as tmp:
        pkg = Path(tmp)/'m2clientpack'
        pkg.mkdir()
        (pkg/'__init__.py').write_text('')
        with zipfile.ZipFile(server) as z:
            for name, expected in CODEC_HASHES.items():
                b = z.read(CODEC_ROOT+name)
                if hashlib.sha256(b).hexdigest() != expected:
                    raise ValueError('source codec differs from inspected implementation')
                (pkg/name).write_bytes(b)
        sys.path.insert(0, tmp)
        try:
            if any(k == 'm2clientpack' or k.startswith('m2clientpack.') for k in sys.modules):
                raise ValueError('run exporter in a clean Python process')
            codec = importlib.import_module('m2clientpack.eterpack')
            accelerated = fast_lzo(codec)
            with zipfile.ZipFile(client) as z:
                indexes = sorted(n for n in z.namelist() if n.startswith('pack/') and n.endswith('.index'))
                if packs:
                    wanted = {f'pack/{name}.index' for name in packs}
                    if not wanted <= set(indexes):
                        raise ValueError('unknown source pack')
                    indexes = [n for n in indexes if n in wanted]
                for name in indexes:
                    version, entries = codec.read_index_bytes(z.read(name))
                    if version != 2:
                        raise ValueError('unsupported source index version')
                    data = z.read(name[:-6]+'.data')
                    for entry in entries:
                        canon, target = destination(entry.name)
                        if canon in seen:
                            raise ValueError('duplicate game path')
                        seen.add(canon)
                        if entry.size <= 0 or entry.pos < 0 or entry.pos+entry.size > len(data):
                            raise ValueError('invalid stored range')
                        blob = data[entry.pos:entry.pos+entry.size]
                        if zlib.crc32(blob) & 0xffffffff != entry.dcrc:
                            raise ValueError('stored CRC mismatch')
                        if entry.ctype in (1, 2):
                            magic, enc, comp, real = struct.unpack_from('<4I', blob)
                            if magic != codec.MCOZ or enc > len(blob)-16 or real > 64*1024**2:
                                raise ValueError('invalid MCOZ bounds')
                        elif entry.ctype == 0:
                            real = len(blob)
                        else:
                            raise ValueError('unsupported stored entry type')
                        raw = codec.decode_entry(blob, entry.ctype)
                        if len(raw) != real:
                            raise ValueError('decoded length mismatch')
                        status = 'written' if target is not None else 'unmapped_native_path'
                        if target is None:
                            target = Path('unmapped', f'{len(rows):06d}.bin')
                        path = out/target
                        path.parent.mkdir(parents=True, exist_ok=True)
                        with path.open('xb') as f:
                            f.write(raw)
                        total += len(raw)
                        rows.append({'game_path':canon,'source_archive':name,'kind':entry.ctype,
                                     'status':status,'relative_path':target.as_posix(),
                                     'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest(),
                                     'stored_crc32':entry.dcrc})
                    print(name, len(entries), flush=True)
        finally:
            sys.path.remove(tmp)
            for k in list(sys.modules):
                if k == 'm2clientpack' or k.startswith('m2clientpack.'):
                    del sys.modules[k]
    written = sum(r['status']=='written' for r in rows)
    report = {'schema':1,'mode':'mt2009_paired_source_codec','entries':rows,
              'written':written,'unmapped':len(rows)-written,'bytes':total,
              'client_sha256':CLIENT_HASH,'server_sha256':SERVER_HASH,
              'codec_sha256':CODEC_HASHES,'platform_lzo':accelerated,
              'partial_client_update':True,'runtime_verified':False}
    (out/'pack-export.json').write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n')
    print('KOS_MT2009_UPDATE_EXPORT_PASS',written,len(rows)-written,total,flush=True)
    return report


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('client','server','out'):
        p.add_argument('--'+name, type=Path, required=True)
    p.add_argument('--pack', action='append')
    a = p.parse_args()
    export(a.client,a.server,a.out,a.pack)
