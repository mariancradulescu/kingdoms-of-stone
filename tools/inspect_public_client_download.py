#!/usr/bin/env python3
"""Inspect a normally offered public ZIP download in temporary storage.
No account creation, access-control circumvention, member extraction,
execution, artifact upload, cache, or reuse/redistribution approval.
"""
import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path
import tempfile
import urllib.parse
import urllib.request
import zipfile

if __package__:
    from .probe_remote_zip_layout import summarize
else:
    from probe_remote_zip_layout import summarize

PAGE="https://www.mediafire.com/file/bl7dlsumm50fmxs/Midnight.zip/file"
MAX_BYTES=4*1024**3

def allowed(url):
    p=urllib.parse.urlsplit(url)
    return (p.scheme=="https" and p.hostname is not None
            and (p.hostname=="mediafire.com" or p.hostname.endswith(".mediafire.com"))
            and p.username is None and p.password is None and p.port in (None,443))

class RestrictedRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        if not allowed(newurl):
            raise ValueError("unexpected download redirect")
        return super().redirect_request(req,fp,code,msg,headers,newurl)

class DownloadLink(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links=[]
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag=="a" and a.get("id")=="downloadButton" and a.get("href"):
            self.links.append(a["href"])

def get_link(opener,page=PAGE,filename="Midnight.zip"):
    with opener.open(page,timeout=30) as r:
        if not allowed(r.geturl()):
            raise ValueError("unexpected source page")
        raw=r.read(2*1024*1024+1)
    if len(raw)>2*1024*1024:
        raise ValueError("source page too large")
    parser=DownloadLink()
    parser.feed(raw.decode("utf-8",errors="replace"))
    links=set(parser.links)
    if len(links)!=1:
        raise ValueError("no unique normal public download button")
    url=links.pop()
    if not allowed(url) or not urllib.parse.urlsplit(url).path.lower().endswith("/"+filename.lower()):
        raise ValueError("unexpected download target")
    return url

def inspect():
    opener=urllib.request.build_opener(RestrictedRedirect())
    url=get_link(opener)
    with tempfile.TemporaryDirectory(prefix="kos-client-inspection-") as directory:
        path=Path(directory)/"source.zip"
        h=hashlib.sha256()
        total=0
        with opener.open(url,timeout=45) as response, path.open("xb") as target:
            if response.status!=200 or not allowed(response.geturl()):
                raise ValueError("normal download not available")
            content_type=response.headers.get("Content-Type","").split(";")[0].strip().lower()
            if content_type not in ("application/zip","application/x-zip-compressed","application/octet-stream"):
                raise ValueError("not a ZIP download response")
            length=int(response.headers.get("Content-Length","0"))
            if length<0 or length>MAX_BYTES:
                raise ValueError("advertised download exceeds bound")
            while chunk:=response.read(1024*1024):
                total+=len(chunk)
                if total>MAX_BYTES:
                    raise ValueError("actual download exceeds bound")
                h.update(chunk)
                target.write(chunk)
            if length and length!=total:
                raise ValueError("truncated transfer")
        with zipfile.ZipFile(path) as archive:
            result=summarize(archive)
        result.update(source="Midnight operator-linked MediaFire",download_completed=True,
                      downloaded_bytes=total,archive_sha256=h.hexdigest(),
                      publisher_hash_verified=False,source_rights_verified=False,
                      source_payload_retained=False)
        return result

if __name__=="__main__":
    print(json.dumps(inspect(),sort_keys=True),flush=True)
