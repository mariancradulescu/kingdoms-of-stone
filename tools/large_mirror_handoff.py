"""Temporary, bounded handoff of a verified original archive."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time

CHUNK = 224 * 1024 * 1024
ROOT = Path(__file__).parent
SOURCES = json.loads((ROOT/'handoff-sources.json').read_text())
CERT = ROOT/'handoff-certificate.pem'


def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def acquire(source, dest):
    src = SOURCES[source]
    url = src.get('direct') or ('https://drive.usercontent.google.com/download?id=' +
                               src['mirror'] + '&export=download&confirm=t')
    result = subprocess.run(['curl','--fail','--silent','--show-error','--location',
        '--retry','2','--connect-timeout','20','--max-time','1500','--output',str(dest),url])
    if result.returncode or not dest.exists() or dest.stat().st_size != src['bytes']:
        dest.unlink(missing_ok=True)
        if src.get('direct'):
            raise ValueError('official direct mirror failed')
        subprocess.run(['gdown',src['mirror'],'-O',str(dest),'--quiet'],check=True)
    if dest.stat().st_size != src['bytes'] or digest(dest) != src['sha256']:
        raise ValueError('original archive mismatch')
    print('KOS_FULL_ARCHIVE_SHA256_PASS',source,src['bytes'],flush=True)


def seal(source, original, index, out):
    src = SOURCES[source]
    offset = index*CHUNK
    size = min(CHUNK, src['bytes']-offset)
    if not 0 < size <= CHUNK:
        raise ValueError('invalid chunk')
    out.mkdir(exist_ok=False)
    raw = out.parent/'handoff-raw.bin'
    with original.open('rb') as f, raw.open('xb') as w:
        f.seek(offset)
        remaining = size
        while remaining:
            b = f.read(min(1024*1024,remaining))
            if not b:
                raise ValueError('truncated archive')
            w.write(b)
            remaining -= len(b)
    part_hash = digest(raw)
    subprocess.run(['openssl','cms','-encrypt','-binary','-aes-256-gcm','-in',str(raw),
        '-outform','DER','-out',str(out/'part.cms'),str(CERT)],check=True)
    raw.unlink()
    receipt={'source':source,'archive':src['file'],'archive_bytes':src['bytes'],
             'archive_sha256':src['sha256'],'index':index,'offset':offset,'bytes':size,
             'part_sha256':part_hash,'encrypted_sha256':digest(out/'part.cms')}
    (out/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
    print('KOS_CHUNK_SEALED',index,offset,size,flush=True)


def acknowledge(source, index, artifact, out):
    repo=os.environ['GITHUB_REPOSITORY']
    owner=repo.split('/')[0]
    run=os.environ['GITHUB_RUN_ID']
    pr=os.environ['PR_NUMBER']
    receipt=json.loads((out/'receipt.json').read_text())
    target=f"KOS_HANDOFF_ACK {run} {source} {index} {receipt['part_sha256']}"
    deadline=time.monotonic()+360
    accepted=False
    try:
        while time.monotonic()<deadline:
            r=subprocess.run(['gh','api',f'repos/{repo}/issues/{pr}/comments?per_page=100'],
                             capture_output=True,text=True,check=True)
            if any(c['user']['login'].lower()==owner.lower() and target in c['body'].splitlines()
                   for c in json.loads(r.stdout)):
                accepted=True
                break
            time.sleep(4)
    finally:
        subprocess.run(['gh','api','--method','DELETE',
                         f'repos/{repo}/actions/artifacts/{artifact}'],check=True)
        (out/'part.cms').unlink()
        (out/'receipt.json').unlink()
        out.rmdir()
    if not accepted:
        raise RuntimeError('chunk not confirmed in time; temporary artifact removed')
    print('KOS_CHUNK_RECEIVED_AND_ARTIFACT_REMOVED',index,flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('mode',choices=['acquire','seal','ack'])
    p.add_argument('--source',required=True,choices=SOURCES)
    p.add_argument('--original',type=Path)
    p.add_argument('--index',type=int)
    p.add_argument('--out',type=Path)
    p.add_argument('--artifact')
    a=p.parse_args()
    if a.mode=='acquire':
        acquire(a.source,a.original)
    elif a.mode=='seal':
        seal(a.source,a.original,a.index,a.out)
    else:
        acknowledge(a.source,a.index,a.artifact,a.out)
