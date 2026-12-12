#!/usr/bin/env python3
"""Read only ZIP directory metadata by bounded HTTPS range requests.
Never extract, execute, persist or publish archive members.
"""
import io
import json
import re
import sys
import urllib.request
import zipfile
from pathlib import PurePosixPath

LIMIT=8*1024*1024
TOTAL_LIMIT=16*1024*1024

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None

class RemoteZip(io.RawIOBase):
    def __init__(self,url):
        if not url.startswith("https://"):
            raise ValueError("HTTPS required")
        self.url=url
        self.opener=urllib.request.build_opener(NoRedirect())
        self.pos=0
        self.transferred=0
        self.length=None
        self.etag=None
        self.fetch(0,0)
    def fetch(self,start,end):
        size=end-start+1
        if size<=0 or size>LIMIT or self.transferred+size>TOTAL_LIMIT:
            raise ValueError("metadata transfer bound exceeded")
        headers={"Range":f"bytes={start}-{end}","Accept-Encoding":"identity"}
        if self.etag:
            headers["If-Match"]=self.etag
        with self.opener.open(urllib.request.Request(self.url,headers=headers),timeout=30) as r:
            if r.status!=206 or r.headers.get("Content-Encoding","identity")!="identity":
                raise ValueError("server did not honor exact uncompressed range")
            m=re.fullmatch(r"bytes (\d+)-(\d+)/(\d+)",r.headers.get("Content-Range",""))
            if not m or (int(m[1]),int(m[2]))!=(start,end):
                raise ValueError("unexpected content range")
            length=int(m[3])
            if end>=length or (self.length is not None and length!=self.length):
                raise ValueError("archive length changed")
            tag=r.headers.get("ETag")
            if self.length is not None and self.etag!=tag:
                raise ValueError("archive ETag changed")
            self.etag=tag
            self.length=length
            data=r.read(size+1)
            if len(data)!=size:
                raise ValueError("unexpected response size")
        self.transferred+=size
        return data
    def seekable(self):
        return True
    def readable(self):
        return True
    def tell(self):
        return self.pos
    def seek(self,offset,whence=0):
        pos={0:0,1:self.pos,2:self.length}[whence]+offset
        if pos<0:
            raise OSError("negative position")
        self.pos=pos
        return pos
    def read(self,size=-1):
        remaining=max(0,self.length-self.pos)
        n=remaining if size<0 else min(size,remaining)
        if not n:
            return b""
        data=self.fetch(self.pos,self.pos+n-1)
        self.pos+=n
        return data

def summarize(z):
    members=z.infolist()
    paths=set()
    pairs=set()
    extensions={}
    collisions=0
    unsafe=0
    for m in members:
        if m.is_dir():
            continue
        name=m.filename.replace("\\","/")
        p=PurePosixPath(name)
        if p.is_absolute() or ".." in p.parts or ":" in name or not p.parts:
            unsafe+=1
            continue
        k=name.casefold()
        if k in paths:
            collisions+=1
        paths.add(k)
        ext=p.suffix.lower() or "(none)"
        extensions[ext]=extensions.get(ext,0)+1
        if "pack" in [x.casefold() for x in p.parts[:-1]] and ext==".eix":
            pairs.add(k[:-4])
    return {"members":len(members),"regular_path_count":len(paths),
            "extension_counts":dict(sorted(extensions.items())),
            "eix_epk_pairs_in_pack":sum(k+".epk" in paths for k in pairs),
            "unpaired_eix_in_pack":sum(k+".epk" not in paths for k in pairs),
            "case_conflicts":collisions,"unsafe_names":unsafe,
            "encrypted_members":sum(bool(m.flag_bits&1) for m in members),
            "advertised_uncompressed_bytes":sum(m.file_size for m in members),
            "member_payloads_read":False,"source_rights_verified":False,
            "reference_version_verified":False,"native_import_verified":False}

def self_test():
    b=io.BytesIO()
    with zipfile.ZipFile(b,"w") as z:
        for name in ("Client/pack/a.eix","Client/pack/a.epk","Client/pack/b.eix",
                     "Client/launcher.exe","../unsafe","client/PACK/A.EPK"):
            z.writestr(name,b"metadata test only")
    with zipfile.ZipFile(b) as z:
        s=summarize(z)
    assert s["eix_epk_pairs_in_pack"]==1 and s["unpaired_eix_in_pack"]==1
    assert s["case_conflicts"]==1 and s["unsafe_names"]==1
    assert s["member_payloads_read"] is False
    print("KOS_ZIP_LAYOUT_METADATA_SELF_TEST_PASS")

if __name__=="__main__":
    if sys.argv[1:]==["--self-test"]:
        self_test()
    else:
        with RemoteZip(sys.argv[1]) as f:
            with zipfile.ZipFile(f) as z:
                s=summarize(z)
            s.update(archive_bytes=f.length,metadata_bytes_read=f.transferred,
                     stable_etag_observed=bool(f.etag))
        print(json.dumps(s,sort_keys=True))
