"""Compare two existing, independently implemented GR2 readers on identical bytes.

This is a scoped metadata comparison, not vertex/animation equivalence or
modern Metin2 compatibility. The fixture is authored by OpenGr2ndma.
"""
import hashlib
import json
from pathlib import Path
import re
import subprocess as sp
import sys

cpp,rust,fixture,out=map(lambda p:Path(p).resolve(),sys.argv[1:])
out.mkdir(parents=True,exist_ok=True)
def run(name,cmd):
    p=sp.run([str(x) for x in cmd],stdout=sp.PIPE,stderr=sp.STDOUT,text=True,timeout=60)
    (out/(name+".log")).write_text(p.stdout)
    p.check_returncode()
    return p.stdout

def extract(pattern,text):
    values=re.findall(pattern,text,re.M)
    assert len(values)==1,(pattern,values)
    return values[0]

a=run("cpp",[cpp,fixture])
b=run("rust",[rust,"gr2","model",fixture])
c={
 "bones":int(extract(r"^\s*skeleton '[^']+': (\d+) bones$",a)),
 "vertices":int(extract(r"^\s*mesh '[^']+': (\d+) vertices,",a)),
 "triangles":int(extract(r"^\s*mesh '[^']+': \d+ vertices, (\d+) indices,",a))//3,
 "duration_seconds":float(extract(r"^\s*animation '[^']+': ([\d.]+)s,",a)),
 "track_groups":int(extract(r"^\s*animation '[^']+': [\d.]+s, (\d+) track groups$",a)),
}
d={
 "bones":int(extract(r"^skeleton \d+: .+, (\d+) bones, \d+ roots$",b)),
 "vertices":int(extract(r"^mesh \d+: .+, (\d+) vertices,",b)),
 "triangles":int(extract(r"^mesh \d+: .+, \d+ vertices, (\d+) triangles,",b)),
 "duration_seconds":float(extract(r"^animation \d+: ([\d.]+) s,",b)),
 "track_groups":int(extract(r"^animation \d+: [\d.]+ s, step [\d.]+ s, (\d+) track groups,",b)),
}
expected={"bones":6,"vertices":629,"triangles":1152,"duration_seconds":2.0,"track_groups":1}
report={"fixture_sha256":hashlib.sha256(fixture.read_bytes()).hexdigest(),
 "scope":"author-generated GR2 metadata only","cpp":c,"rust":d,"expected":expected,
 "equal":c==d==expected}
(out/"result.json").write_text(json.dumps(report,indent=2))
print(json.dumps(report),flush=True)
assert report["equal"],report
