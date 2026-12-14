"""Verify original public mirror bytes against the owner's recorded archive.
Pilot transfers a small encrypted chunk only; no owner Drive links, no archive
publication, and no implication of a completed local whole-file transfer.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()

def run(source, manifest, certificate, out):
    src = json.loads(manifest.read_text())[source]
    out.mkdir(parents=True, exist_ok=False)
    with tempfile.TemporaryDirectory() as temp:
        path = Path(temp)/'original'
        url = src.get('direct') or ('https://drive.usercontent.google.com/download?id=' +
               src['mirror'] + '&export=download&confirm=t')
        result = subprocess.run(['curl','--fail','--silent','--show-error',
            '--location','--retry','2','--connect-timeout','20','--max-time','1500',
            '--output',str(path),url], check=False)
        if result.returncode or not path.exists() or path.stat().st_size != src['bytes']:
            path.unlink(missing_ok=True)
            if src.get('direct'):
                raise ValueError('official direct mirror did not return expected size')
            # Ordinary public download confirmation handling; no quota bypass.
            subprocess.run(['gdown',src['mirror'],'-O',str(path),'--quiet'],check=True)
        if path.stat().st_size != src['bytes'] or digest(path) != src['sha256']:
            raise ValueError('original mirror differs from recorded archive')
        with path.open('rb') as f:
            sample = f.read(1024*1024)
        raw = Path(temp)/'sample'
        raw.write_bytes(sample)
        subprocess.run(['openssl','cms','-encrypt','-binary','-aes-256-gcm',
            '-in',str(raw),'-outform','DER','-out',str(out/'part-0000.cms'),
            str(certificate)],check=True)
        report = {'source':source,'archive':src['file'],'runner_full_bytes':src['bytes'],
                  'archive_sha256':src['sha256'],'offset':0,'sample_bytes':len(sample),
                  'sample_sha256':hashlib.sha256(sample).hexdigest(),
                  'encrypted_sample_sha256':digest(out/'part-0000.cms'),
                  'full_local_transfer_verified':False}
        (out/'receipt.json').write_text(json.dumps(report,indent=2)+'\n')
        print('KOS_ORIGINAL_MIRROR_FULL_SHA256_PASS',source,src['bytes'],src['sha256'],flush=True)
        print('KOS_ENCRYPTED_SAMPLE_READY',len(sample),flush=True)

if __name__ == '__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source',required=True)
    for name in ('manifest','certificate','out'):
        p.add_argument('--'+name,required=True,type=Path)
    a=p.parse_args()
    run(a.source,a.manifest,a.certificate,a.out)
