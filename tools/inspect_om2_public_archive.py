#!/usr/bin/env python3
"""Inspect the distinct OM2 operator's ordinary MediaFire RAR distribution."""
import urllib.request
from inspect_public_client_download import RestrictedRedirect, get_link
from inspect_armonia_public_archive import inspect

PAGE="https://www.mediafire.com/file/sb1de5xt3enkf4l/OldMetin2.rar/file"

if __name__=="__main__":
    opener=urllib.request.build_opener(RestrictedRedirect())
    url=get_link(opener,PAGE,"OldMetin2.rar")
    inspect(url,opener,2*1024**3)
