#!/usr/bin/env python3
"""Stage unencrypted EIX/EPK pairs from an eligible local ZIP.
Never run a client executable or extract arbitrary ZIP paths.
"""
import argparse
import re
import shutil
import stat
import tempfile
import zipfile
from pathlib import Path, PurePosixPath

if __package__:
    from .prepare_reference_corpus import digest, inventory, write_json
else:
    from prepare_reference_corpus import digest, inventory, write_json

def stage(archive,out,expected_sha256,provenance,limit=12*1024**3):
    archive=Path(archive)
    out=Path(out)
    if archive.is_symlink() or out.is_symlink():
        raise ValueError("symbolic link input or output")
    archive=archive.resolve(strict=True)
    out=out.resolve()
    if not archive.is_file() or out.exists() or archive.is_relative_to(out):
        raise ValueError("expected local archive and new separate output")
    if not re.fullmatch(r"[a-f0-9]{64}",expected_sha256) or not provenance.strip():
        raise ValueError("explicit SHA-256 and provenance required")
    if digest(archive)!=expected_sha256:
        raise ValueError("source archive SHA-256 mismatch")
    with zipfile.ZipFile(archive) as z:
        roots={}
        for m in z.infolist():
            if m.is_dir():
                continue
            p=PurePosixPath(m.filename.replace("\\","/"))
            if p.suffix.lower() not in (".eix",".epk") or p.parent.name.lower()!="pack":
                continue
            if (p.is_absolute() or ".." in p.parts or ":" in str(p) or
                    not re.fullmatch(r"[A-Za-z0-9_.-]+",p.name)):
                raise ValueError("unsafe archive member")
            kind=stat.S_IFMT(m.external_attr>>16)
            if kind not in (0,stat.S_IFREG) or m.flag_bits&1:
                raise ValueError("nonregular or encrypted archive member")
            root=roots.setdefault(str(p.parent),{})
            name=p.name.lower()
            if name in root:
                raise ValueError("duplicate or case-conflicting pack member")
            root[name]=m
        if len(roots)!=1:
            raise ValueError("expected one unambiguous pack directory")
        files=next(iter(roots.values()))
        indexes={n[:-4] for n in files if n.endswith(".eix")}
        data={n[:-4] for n in files if n.endswith(".epk")}
        if not indexes or indexes!=data:
            raise ValueError("incomplete EIX/EPK pairs")
        size=sum(m.file_size for m in files.values())
        if size>limit:
            raise ValueError("uncompressed pack limit exceeded")
        with tempfile.TemporaryDirectory(prefix=".kos-pack-",dir=out.parent) as tmp:
            work=Path(tmp)/"stage"
            pack=work/"client"/"pack"
            pack.mkdir(parents=True)
            for name,m in sorted(files.items()):
                with z.open(m) as source, (pack/name).open("xb") as target:
                    shutil.copyfileobj(source,target,1024*1024)
                if (pack/name).stat().st_size!=m.file_size:
                    raise ValueError("member size mismatch")
            if digest(archive)!=expected_sha256:
                raise ValueError("archive changed during staging")
            manifest=inventory(work/"client")
            write_json(work/"manifest.json",{"archive_sha256":expected_sha256,
                "declared_provenance":provenance,"pairs":len(indexes),
                "pack_files":manifest,"source_rights_verified":False,
                "native_import_verified":False,"client_executables_extracted":False})
            if out.exists():
                raise FileExistsError(out)
            work.rename(out)
    return out/"client"

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--archive",required=True,type=Path)
    p.add_argument("--out",required=True,type=Path)
    p.add_argument("--sha256",required=True)
    p.add_argument("--provenance",required=True)
    a=p.parse_args()
    client=stage(a.archive,a.out,a.sha256,a.provenance)
    print("KOS_LOCAL_PACK_STAGED",client)

if __name__=="__main__":
    main()
