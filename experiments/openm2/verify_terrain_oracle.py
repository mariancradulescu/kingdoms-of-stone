#!/usr/bin/env python3
"""Exercise the actual independent and native readers on test-only sectors."""
from pathlib import Path
import json
import struct
import subprocess
import sys
import hashlib

def make(root,bad=False,missing=False):
    root.mkdir()
    (root/"setting.txt").write_text(
        "ScriptType MapSetting\nCellScale 200\nHeightScale 0.5\nMapSize 2 2\n"
        "BasePosition 460800 972800\nTextureSet textureset/test.txt\n",encoding="ascii")
    for y in range(2):
        for x in range(2):
            if missing and (x,y)==(1,1):
                continue
            tile=root/f"{x:03}{y:03}"
            tile.mkdir()
            # Nonflat terrain with all 4 shared edges and corner, including
            # asymmetric border values. Independent expected global core.
            data=[65535]*131*131
            for row in range(129):
                for col in range(129):
                    value=(x*128+col)*11+(y*128+row)*37
                    if bad and x==1 and y==0 and col==0:
                        value+=1
                    data[(row+1)*131+col+1]=value
            (tile/"height.raw").write_bytes(struct.pack("<17161H",*data))

def main(native,oracle,evidence,tool):
    for name,bad,missing in [("valid",False,False),("bad-seam",True,False),("missing",False,True)]:
        source=evidence/name
        make(source,bad,missing)
        out=evidence/(name+"-report")
        result=subprocess.run([sys.executable,tool,"--map",str(source),"--out",str(out),
            "--native-reader",native,"--oracle",oracle],capture_output=True,text=True)
        if name=="valid":
            assert result.returncode==0,result.stdout+result.stderr
            r=json.loads((out/"result.json").read_text())
            assert r["complete"] and r["native_matches_independent_atlas"] and r["source_unchanged"]
            assert r["tiles"]==4 and r["vertices"]==257**2
            assert r["oracle_dimensions"]["overlap_samples_compared"]==515
            assert r["oracle_dimensions"]["overlap_samples_equal"]==515
            expected=struct.pack(f"<{257**2}H",*(x*11+y*37 for y in range(257) for x in range(257)))
            assert r["atlas_sha256"]==hashlib.sha256(expected).hexdigest()
            assert not r["reference_fidelity_verified"] and not r["runtime_verified"]
        else:
            assert result.returncode!=0,name
            if name=="bad-seam":
                r=json.loads((out/"result.json").read_text())
                assert not r["complete"] and "seam mismatch" in r["error"]
            else:
                assert not out.exists()
    print("KOS_NATIVE_TERRAIN_ORACLE_VALID_AND_NEGATIVE_PASS")

if __name__=="__main__":
    main(sys.argv[1],sys.argv[2],Path(sys.argv[3]),sys.argv[4])
