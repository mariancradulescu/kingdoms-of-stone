#!/usr/bin/env python3
"""Exercise the selected decoder on actual upstream RAR3/RAR5 fixtures."""
import hashlib
from pathlib import Path
import sys
import tarfile
import tempfile
import zlib

sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from tools.rar_pack_reader import RarPack

EXPECTED="7425d0afa180f0092db903abb1526a130b36858980aad90b3694f48e41420155"

def main(source):
    source=Path(source)
    assert source.stat().st_size<1024*1024
    assert hashlib.sha256(source.read_bytes()).hexdigest()==EXPECTED
    with tempfile.TemporaryDirectory() as tmp, tarfile.open(source,"r:gz") as t:
        root=Path(tmp)
        for name in ("seektest.rar","rar5-crc.rar","rar3-solid.rar","rar5-solid.rar"):
            matches=[m for m in t.getmembers() if m.name.endswith("/test/files/"+name)]
            assert len(matches)==1 and matches[0].isfile() and 0<matches[0].size<65536
            (root/name).write_bytes(t.extractfile(matches[0]).read())
        total=0
        for name in ("seektest.rar","rar5-crc.rar"):
            path=root/name
            original=hashlib.sha256(path.read_bytes()).hexdigest()
            compressed=0
            with RarPack(path) as a:
                for m in a.infolist():
                    if m.directory or m.native.compress_type==0x30:
                        continue
                    assert m.file_size<4*1024**2
                    with a.open(m) as reader:
                        blocks=[]
                        while block:=reader.read(4096):
                            blocks.append(block)
                    data=b"".join(blocks)
                    assert len(data)==m.file_size and zlib.crc32(data)==m.native.CRC
                    # Upstream decoder's ordinary API is a second path.
                    assert data==a.archive.read(m.native)
                    print(name,m.filename,len(data),hashlib.sha256(data).hexdigest())
                    compressed+=1
            assert compressed>0,name
            assert hashlib.sha256(path.read_bytes()).hexdigest()==original
            total+=compressed
        for name in ("rar3-solid.rar","rar5-solid.rar"):
            try:
                with RarPack(root/name):
                    raise AssertionError("unqualified solid archive accepted")
            except ValueError as err:
                assert "solid" in str(err)
        print("KOS_COMPRESSED_RAR3_RAR5_DECODER_PASS",total)

if __name__=="__main__":
    main(sys.argv[1])
