#!/usr/bin/env python3
"""Stage unencrypted EIX/EPK pairs and original locale.cfg and BGM MP3 files from an eligible local ZIP or qualified RAR.
Never run a client executable or extract arbitrary archive paths.
"""
import argparse
import re
import shutil
import stat
import tempfile
from pathlib import Path, PurePosixPath

if __package__:
    from .prepare_reference_corpus import digest, inventory, write_json
    from .rar_pack_reader import open_archive, archive_format
else:
    from prepare_reference_corpus import digest, inventory, write_json
    from rar_pack_reader import open_archive, archive_format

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
    with open_archive(archive) as z:
        roots={}
        locales={}
        music={}
        indexes_meta={}
        for m in z.infolist():
            if m.is_dir():
                continue
            p=PurePosixPath(m.filename.replace("\\","/"))
            if p.name.lower()=="index" and p.parent.name.lower()=="pack":
                indexes_meta.setdefault(str(p.parent).casefold(),[]).append(m)
                continue
            if p.parent.name.lower()=="bgm" and p.suffix.lower()==".mp3":
                music.setdefault(str(p.parent.parent).casefold(),[]).append(m)
                continue
            if p.name.lower()=="locale.cfg":
                locales.setdefault(str(p.parent).casefold(),[]).append(m)
                continue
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
        pack_root,files=next(iter(roots.items()))
        order_candidates=indexes_meta.get(pack_root.casefold(),[])
        if len(order_candidates)>1:
            raise ValueError("duplicate or case-conflicting pack Index")
        order=order_candidates[0] if order_candidates else None
        if order is not None:
            p=PurePosixPath(order.filename.replace("\\","/"))
            kind=stat.S_IFMT(order.external_attr>>16)
            if (p.is_absolute() or ".." in p.parts or ":" in str(p) or
                    kind not in (0,stat.S_IFREG) or order.flag_bits&1 or
                    not 0<order.file_size<=64*1024):
                raise ValueError("unsafe, encrypted or oversized pack Index")
        locale_candidates=locales.get(str(PurePosixPath(pack_root).parent).casefold(),[])
        if len(locale_candidates)>1:
            raise ValueError("duplicate or case-conflicting locale.cfg")
        locale=locale_candidates[0] if locale_candidates else None
        if locale is not None:
            p=PurePosixPath(locale.filename.replace("\\","/"))
            kind=stat.S_IFMT(locale.external_attr>>16)
            if (p.is_absolute() or ".." in p.parts or ":" in str(p) or
                    kind not in (0,stat.S_IFREG) or locale.flag_bits&1 or
                    not 0<locale.file_size<=4096):
                raise ValueError("unsafe, encrypted or oversized locale.cfg")
        tracks={}
        for m in music.get(str(PurePosixPath(pack_root).parent).casefold(),[]):
            p=PurePosixPath(m.filename.replace("\\","/"))
            kind=stat.S_IFMT(m.external_attr>>16)
            if p.is_absolute() or ".." in p.parts or ":" in str(p) or kind not in (0,stat.S_IFREG) or m.flag_bits&1:
                raise ValueError("unsafe or encrypted BGM file")
            if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*",p.name) or not 0<m.file_size<=64*1024**2:
                raise ValueError("unsupported BGM name or size")
            name=p.name.lower()
            if name in tracks:
                raise ValueError("duplicate or case-conflicting BGM file")
            tracks[name]=m
        indexes={n[:-4] for n in files if n.endswith(".eix")}
        data={n[:-4] for n in files if n.endswith(".epk")}
        if not indexes or indexes!=data:
            raise ValueError("incomplete EIX/EPK pairs")
        size=sum(m.file_size for m in files.values())+(locale.file_size if locale else 0)+sum(m.file_size for m in tracks.values())+(order.file_size if order else 0)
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
            if order is not None:
                with z.open(order) as source, (pack/"Index").open("xb") as target:
                    shutil.copyfileobj(source,target,64*1024)
                if (pack/"Index").stat().st_size!=order.file_size:
                    raise ValueError("pack Index size mismatch")
            if locale is not None:
                with z.open(locale) as source, (work/"client/locale.cfg").open("xb") as target:
                    shutil.copyfileobj(source,target,4096)
                if (work/"client/locale.cfg").stat().st_size!=locale.file_size:
                    raise ValueError("locale.cfg size mismatch")
            if tracks:
                bgm=work/"client/BGM"
                bgm.mkdir()
                for name,m in sorted(tracks.items()):
                    with z.open(m) as source, (bgm/name).open("xb") as target:
                        shutil.copyfileobj(source,target,1024*1024)
                    if (bgm/name).stat().st_size!=m.file_size:
                        raise ValueError("BGM size mismatch")
            if digest(archive)!=expected_sha256:
                raise ValueError("archive changed during staging")
            manifest=inventory(work/"client")
            write_json(work/"manifest.json",{"archive_sha256":expected_sha256,"archive_format":archive_format(archive),
                "declared_provenance":provenance,"pairs":len(indexes),
                "pack_files":[r for r in manifest if r["path"].startswith("pack/") and r["path"]!="pack/Index"],
                "pack_original_members":{name:m.filename for name,m in sorted(files.items())},
                "pack_index":next((r for r in manifest if r["path"]=="pack/Index"),None),
                "pack_index_original_member":order.filename if order else None,
                "locale_cfg":next((r for r in manifest if r["path"]=="locale.cfg"),None),
                "locale_cfg_original_member":locale.filename if locale else None,
                "music_files":[{**r,"original_member":tracks[PurePosixPath(r["path"]).name].filename} for r in manifest if r["path"].startswith("BGM/")],
                "source_rights_verified":False,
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
