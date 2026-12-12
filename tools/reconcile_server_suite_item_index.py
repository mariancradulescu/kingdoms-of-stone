#!/usr/bin/env python3
"""Compare the eligible Server Suite item index with an actual native catalog.

Use the index only as an independent identity/category reference. Never
invent game rules, import its names as authoritative or overwrite native
templates. No source download in this tool and no game assets copied.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import subprocess
import tempfile

if __package__:
    from .prepare_reference_corpus import digest, inventory, write_json
    from .assemble_reference_sources import unique_object
else:
    from prepare_reference_corpus import digest, inventory, write_json
    from assemble_reference_sources import unique_object

MAX_BYTES=16*1024**2
MAX_ROWS=200000
def read_index(path):
    if path.is_symlink() or not path.is_file() or not 0<path.stat().st_size<=MAX_BYTES:
        raise ValueError("expected bounded local item index")
    raw=json.loads(path.read_text(encoding="utf-8"),object_pairs_hook=unique_object)
    if not isinstance(raw,list) or not 0<len(raw)<=MAX_ROWS:
        raise ValueError("invalid index count")
    result={}
    for row in raw:
        if not isinstance(row,dict) or set(row)!={"v","n","k","c"}:
            raise ValueError("unexpected Server Suite item index fields")
        v=row["v"]
        if type(v) is not int or not 0<v<=0xffffffff or v in result:
            raise ValueError("invalid or duplicate item identity")
        if any(not isinstance(row[k],str) for k in ("n","k","c")) or not row["c"]:
            raise ValueError("invalid index metadata")
        result[v]={"category":row["c"],"name":row["n"]}
    return result

def read_native(content,reader):
    p=subprocess.run([str(reader),str(content)],capture_output=True,check=False)
    if p.returncode:
        raise RuntimeError("actual native catalog loader rejected input")
    raw=json.loads(p.stdout)
    if raw["schema"]!=1 or raw["native_content_validated"] is not True or raw["server_started"] is not False:
        raise RuntimeError("unexpected native catalog response")
    rows={}
    for row in raw["items"]:
        v=row["vnum"]
        if type(v) is not int or not 0<v<=0xffffffff or v in rows:
            raise ValueError("invalid native identity")
        rows[v]=row
    return rows

def compare(index,native):
    ids=set(index)
    result={"reference_count":len(ids),"categories":dict(sorted(Counter(r["category"] for r in index.values()).items())),
            "native_catalog_compared":native is not None,"semantic_equivalence_verified":False}
    if native is None:
        return result
    common=sorted(ids&native.keys())
    result.update(native_count=len(native),matched_count=len(common),
        reference_only=sorted(ids-native.keys()),native_only=sorted(native.keys()-ids),
        matched=[{"vnum":v,"reference_category":index[v]["category"],
                  "name_exact_match":index[v]["name"]==native[v]["name"]} for v in common],
        matched_categories=dict(sorted(Counter(index[v]["category"] for v in common).items())))
    return result

def qualify(index,out,source_revision,provenance,content=None,reader=None):
    if not source_revision.strip() or not provenance.strip():
        raise ValueError("source revision and provenance required")
    if (content is None)!=(reader is None):
        raise ValueError("native content and native reader must be supplied together")
    index,out=Path(index),Path(out)
    if out.exists() or out.is_symlink() or index.is_symlink():
        raise ValueError("new separate output required")
    index,out=index.resolve(strict=True),out.resolve()
    ih=digest(index)
    source=read_index(index)
    hashes=None
    native=None
    if content is not None:
        content,reader=Path(content),Path(reader)
        if content.is_symlink() or reader.is_symlink():
            raise ValueError("symbolic link input")
        content,reader=content.resolve(strict=True),reader.resolve(strict=True)
        if out.is_relative_to(content) or content.is_relative_to(out):
            raise ValueError("output must be separate from native content")
        hashes={"content":inventory(content),"reader_sha256":digest(reader)}
        native=read_native(content,reader)
        if hashes!={"content":inventory(content),"reader_sha256":digest(reader)}:
            raise RuntimeError("native content or reader changed")
    if digest(index)!=ih:
        raise RuntimeError("reference index changed")
    report={"schema":1,"source_revision":source_revision,"provenance":provenance,
            "index_sha256":ih,"native_input":hashes,"runtime_verified":False,
            "source_rights_verified":False,"templates_modified":False,**compare(source,native)}
    with tempfile.TemporaryDirectory(prefix=".kos-item-index-",dir=out.parent) as tmp:
        target=Path(tmp)/"report"
        target.mkdir()
        write_json(target/"coverage.json",report)
        if out.exists() or out.is_symlink():
            raise FileExistsError(out)
        target.rename(out)
    return report

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--index",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--source-revision",required=True)
    p.add_argument("--provenance",required=True)
    p.add_argument("--content",type=Path)
    p.add_argument("--reader",type=Path)
    a=p.parse_args()
    r=qualify(a.index,a.out,a.source_revision,a.provenance,a.content,a.reader)
    print("KOS_SERVER_SUITE_REAL_INDEX_PASS",r["reference_count"],len(r["categories"]))

if __name__=="__main__":
    main()
