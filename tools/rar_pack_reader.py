#!/usr/bin/env python3
"""Read explicitly supplied clear single-volume RAR archives without extractall.

Expose only the archive member operations needed by the existing pack stager.
No executable launch, password attempts, or extraction to member-chosen paths.
Requires the pinned security-fixed rarfile release.
"""
from contextlib import contextmanager
from dataclasses import dataclass
from importlib.metadata import version
from pathlib import PurePosixPath
import re
import shutil
import subprocess
import os
import select
import time
import stat
import zipfile
import zlib

RAR_SIGNATURES=(b"Rar!\x1a\x07\x00",b"Rar!\x1a\x07\x01\x00")
MAX_MEMBERS=300000

def archive_format(path):
    with path.open("rb") as f:
        start=f.read(8)
    return "rar" if start.startswith(RAR_SIGNATURES) else "zip"

@dataclass
class Member:
    native: object
    filename: str
    file_size: int
    external_attr: int
    flag_bits: int
    directory: bool
    def is_dir(self):
        return self.directory

class BoundedMember:
    def __init__(self,source,size,crc):
        self.source=source
        self.remaining=size
        self.crc=crc
        self.actual_crc=0
    def read(self,n):
        if not 0<n<=1024*1024:
            raise ValueError("RAR reads must be bounded")
        data=self.source.read(min(n,self.remaining+1))
        if len(data)>self.remaining:
            raise ValueError("RAR member exceeded declared size")
        self.remaining-=len(data)
        self.actual_crc=zlib.crc32(data,self.actual_crc)
        if not data and (self.remaining or self.actual_crc!=self.crc):
            raise ValueError("RAR member size or CRC mismatch")
        return data

class DecoderPipe:
    """Bound each stdout read and the total duration of a selected decode."""
    def __init__(self,source,seconds=300):
        self.fd=source.fileno()
        self.deadline=time.monotonic()+seconds
    def read(self,n):
        left=self.deadline-time.monotonic()
        if left<=0 or not select.select([self.fd],[],[],left)[0]:
            raise TimeoutError("compressed RAR member exceeded time limit")
        return os.read(self.fd,n)

class RarPack:
    def __init__(self,path):
        if version("rarfile")!="4.5":
            raise RuntimeError("RAR staging requires pinned rarfile 4.5")
        import rarfile
        self.path=path
        self.archive=rarfile.RarFile(path,crc_check=True,errors="strict")
        try:
            if len(self.archive.volumelist())!=1 or self.archive.is_solid():
                raise ValueError("multi-volume and solid RAR are not qualified")
            if self.archive.needs_password():
                raise ValueError("encrypted RAR is not supported")
            infos=self.archive.infolist()
            if not 0<len(infos)<=MAX_MEMBERS:
                raise ValueError("RAR member count out of bounds")
            self.members=[]
            seen=set()
            for item in infos:
                name=item.filename
                p=PurePosixPath(name.replace("\\","/"))
                key=str(p).casefold()
                if key in seen:
                    raise ValueError("duplicate or case-conflicting RAR member")
                seen.add(key)
                directory=item.is_dir()
                regular=item.is_file() and not item.is_symlink() and item.file_redir is None
                kind=stat.S_IFDIR if directory else (stat.S_IFREG if regular else stat.S_IFLNK)
                self.members.append(Member(item,name,item.file_size,kind<<16,int(item.needs_password()),directory))
        except BaseException:
            self.archive.close()
            raise
    def __enter__(self):
        return self
    def __exit__(self,*args):
        self.archive.close()
    def infolist(self):
        return self.members
    @contextmanager
    def open(self,member):
        # The decoder may use an external backend. Only safe exact relative
        # filenames without command-option or wildcard syntax reach it.
        p=PurePosixPath(member.filename)
        if (p.is_absolute() or "\\" in member.filename or
            any(not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_. -]*",part)
                for part in member.filename.split("/")) or
            stat.S_IFMT(member.external_attr>>16)!=stat.S_IFREG or
            member.flag_bits or member.native.CRC is None):
            raise ValueError("unqualified RAR member path, type or CRC")
        if member.native.compress_type == 0x30:
            with self.archive.open(member.native) as source:
                reader=BoundedMember(source,member.file_size,member.native.CRC)
                yield reader
                if reader.read(1):
                    raise ValueError("RAR member not fully consumed")
            return
        # Explicit stdout-only decoder, no automatic backend selection or
        # extracting to archive-chosen paths. The original source is hashed
        # by the outer stager; each selected payload is CRC/size checked.
        tool=shutil.which("unrar")
        if tool is None:
            raise RuntimeError("compressed RAR requires an installed unrar decoder")
        with subprocess.Popen([tool,"p","-inul","-p-","-idq","-c-","--",
                               str(self.path),member.filename],
                              stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL) as process:
            try:
                reader=BoundedMember(DecoderPipe(process.stdout),member.file_size,member.native.CRC)
                yield reader
                if reader.read(1):
                    raise ValueError("RAR member not fully consumed")
                if process.wait(timeout=30)!=0:
                    raise ValueError("compressed RAR decoder rejected member")
            finally:
                if process.poll() is None:
                    process.kill()
                    process.wait()

def open_archive(path):
    if archive_format(path)=="rar":
        return RarPack(path)
    return zipfile.ZipFile(path)
