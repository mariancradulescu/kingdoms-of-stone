#!/usr/bin/env python3
"""Exercise the existing OpenM2 client on Android against its actual server.
Synthetic fixtures and expected rewards come from upstream own_server.rs.
No private key or server certificate private material is exported.
"""
import json
import os
from pathlib import Path
import re
import subprocess as sp
import sys
import time

host, evidence = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
evidence.mkdir(parents=True, exist_ok=True)
save = evidence.parent / "private-save"
save.mkdir()
server = host / "openm2-server"
client = host / "openm2"
proc = None
def start():
    global proc
    log = (evidence / f"server-{time.time_ns()}.log").open("w+")
    proc = sp.Popen([str(server),"serve","--listen","127.0.0.1",
                     "--auth-port","11002","--game-port","13001",
                     "--key-sign-in","--save",str(save),"--content",str(host/"content"),
                     "--ready-line"],stdout=log,stderr=log)
    for _ in range(120):
        if proc.poll() is not None:
            raise RuntimeError(f"server exited: {proc.returncode}")
        text = Path(log.name).read_text()
        m = re.search(r"ready auth=11002 game=13001 key=(sha256:[0-9a-f]{64})",text)
        if m:
            log.close()
            return m[1]
        time.sleep(0.25)
    raise RuntimeError("no ready marker")

def stop():
    global proc
    if proc:
        proc.terminate()
        try:
            proc.wait(timeout=20)
        except sp.TimeoutExpired:
            proc.kill()
            proc.wait()
            raise RuntimeError("server failed graceful stop")
        if proc.returncode != 0:
            raise RuntimeError(f"server stop failed {proc.returncode}")
        proc = None

def adb(*args, timeout=120):
    return sp.check_output(["adb",*args],stderr=sp.STDOUT,timeout=timeout,text=True)

def bot(pin, name, args):
    base=["env","LD_LIBRARY_PATH=/data/local/tmp","/data/local/tmp/kos-openm2","bot","--host","127.0.0.1",
          "--auth-port","11002","--game-port","13001","--server-key",pin,
          "--provider","key","--device-key","/data/local/tmp/kos-device.pem",
          "--capture",f"/data/local/tmp/{name}.m2cap"]
    import shlex
    p=sp.run(["adb","shell",shlex.join(base+args)],stdout=sp.PIPE,stderr=sp.STDOUT,
             timeout=120,text=True)
    (evidence/f"{name}.log").write_text(p.stdout)
    print(p.stdout,flush=True)
    p.check_returncode()
    assert "auth: logged in" in p.stdout and "logged out" in p.stdout
    assert "over 2 connection(s), 1 resumed (TLS included)" in p.stdout
    cap=evidence/f"{name}.m2cap"
    adb("pull",f"/data/local/tmp/{name}.m2cap",str(cap))
    decoded=sp.check_output([str(client),"cap","decode",str(cap)],text=True)
    (evidence/f"{name}-decoded.txt").write_text(decoded)
    return p.stdout,decoded

def saved():
    data=json.loads((save/"world.json").read_text())
    chars=[c for c in data["characters"] if c["name"]=="KOSMobile"]
    assert len(chars)==1
    c=chars[0]
    assert c["gold"]==120,c
    assert sum(i["count"] for i in c["items"] if i["vnum"]==3004)==7,c
    assert any(i["vnum"]==3001 and i["slot"]>=90 for i in c["items"]),c
    return {k:c[k] for k in ("id","slot","name","level","exp","gold","x","y","items")}

try:
    pin=start()
    adb("reverse","tcp:11002","tcp:11002")
    adb("reverse","tcp:13001","tcp:13001")
    out,decoded=bot(pin,"first",["--create","KOSMobile","--empire","jinno","--use","0",
                                    "--fight","--drop","1","--drop-gold","30","--pick-up","--stay","8"])
    for marker in ["game: created KOSMobile","vid 1 died","dropping 30 gold of 120",
                   "dropping 7 from slot 1","picking up vid"]:
        assert marker in out,marker
    stop()
    before=saved()
    # Restart actual server with the same persisted account and same TLS identity.
    assert start()==pin,"TLS identity did not persist"
    out,decoded=bot(pin,"reconnect",["--slot","0","--walk","2,0","--stay","2"])
    assert "game: 1 character(s)" in out and "entered as KOSMobile" in out
    assert "arrived at" in out
    assert re.search(r"point: 11, value: 120\b",decoded), "gold not returned to Android"
    assert re.search(r"vnum: 3004, count: 7\b",decoded), "loot not returned to Android"
    stop()
    after=saved()
    assert before["id"]==after["id"]
    assert before["exp"]==after["exp"]
    assert after["x"]==before["x"]+200 and after["y"]==before["y"],(before,after)
    (evidence/"result.json").write_text(json.dumps({"before":before,"after":after,"pass":True},indent=2))
    print("KOS_ANDROID_GAMEPLAY_PERSISTENCE_PASS",flush=True)
finally:
    if proc:
        stop()
    for port in (11002,13001):
        sp.run(["adb","reverse","--remove",f"tcp:{port}"],check=False)
    sp.run(["adb","shell","rm","-f","/data/local/tmp/kos-device.pem"],check=False)
