#!/usr/bin/env python3
"""Ordinary public Hardcore distribution inspection; no retained payload."""
from inspect_armonia_public_archive import inspect

if __name__=="__main__":
    inspect("https://download.hardcore.cx/HARDCORE.rar",max_bytes=8*1024**3)
