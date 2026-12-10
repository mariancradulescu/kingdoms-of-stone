"""Exercise unchanged graphical play command with actual server and licensed assets.
Linux and Android offscreen runs use the same test data, not a simulated UI.
"""
import json
import os
from pathlib import Path
import re
import shlex
import subprocess as sp
import sys
import time
from PIL import Image

host,assets,evidence=map(lambda x:Path(x).resolve(),sys.argv[1:4])
mode=sys.argv[4]
assert mode in ("linux","android")
evidence.mkdir(parents=True,exist_ok=True)
private=evidence.parent/"private-visual"
private.mkdir(exist_ok=True)
env=dict(os.environ,WGPU_BACKEND="gl",LIBGL_ALWAYS_SOFTWARE="1")
key=str(private/"key.pem") if mode=="linux" else "/data/local/tmp/kos-visual-private/key.pem"
remote="/data/local/tmp/kos-visual-private"
asset_path=str(assets) if mode=="linux" else remote+"/assets"
def adb(*args,timeout=120):
    return sp.check_output(["adb",*args],stderr=sp.STDOUT,timeout=timeout,text=True)
if mode=="android":
    adb("shell","mkdir","-p",remote)
    adb("push",str(assets),remote+"/assets")
    adb("reverse","tcp:11002","tcp:11002")
    adb("reverse","tcp:13001","tcp:13001")
log=(evidence/"server.log").open("w+")
proc=sp.Popen([str(host/"openm2-server"),"serve","--memory","--key-sign-in","--listen","127.0.0.1",
              "--auth-port","11002","--game-port","13001","--content",str(host/"content"),"--ready-line"],stdout=log,stderr=log)
def client(name,args):
    cmd=[str(host/"openm2"),*args] if mode=="linux" else ["adb","shell",shlex.join(["env","WGPU_BACKEND=gl","LD_LIBRARY_PATH=/data/local/tmp","/data/local/tmp/kos-openm2",*args])]
    p=sp.run(cmd,env=env,stdout=sp.PIPE,stderr=sp.STDOUT,text=True,timeout=120)
    (evidence/(name+".log")).write_text(p.stdout)
    print(p.stdout,flush=True)
    p.check_returncode()
    return p.stdout
try:
    pin=None
    for _ in range(120):
        if proc.poll() is not None: raise RuntimeError("server stopped")
        m=re.search(r"ready auth=11002 game=13001 key=(sha256:[0-9a-f]{64})",Path(log.name).read_text())
        if m:
            pin=m[1]
            break
        time.sleep(.25)
    assert pin
    base=["--host","127.0.0.1","--auth-port","11002","--game-port","13001","--server-key",pin]
    auth=["--provider","key","--device-key",key]
    out=client("create",["bot",*base,*auth,"--create","KOSVisual","--empire","jinno","--use","0","--stay","1"])
    assert "game: created KOSVisual" in out and "logged out" in out
    report={}
    for screen,extra in [("login",[]),("select",[]),("game",["--inventory","--walk","2,0"])]:
        path=str(evidence/(screen+".png")) if mode=="linux" else remote+"/"+screen+".png"
        args=["play",*base,"--assets",asset_path,"--mute","--size","960x540","--screenshot",path,"--screen",screen,"--stay","2"]
        if mode=="linux": args.append("--software")
        if screen!="login":args+=auth
        if screen=="game":args+=["--slot","0"]
        out=client(screen,args+extra)
        assert "wrote " in out
        if screen=="game": assert "KOSVisual" in out and " on m" in out
        pic=evidence/(screen+".png")
        if mode=="android":adb("pull",path,str(pic))
        with Image.open(pic) as im:
            assert im.size==(960,540)
            colors=len(im.convert("RGB").getcolors(960*540) or [])
            assert colors>16,(screen,colors)
        report[screen]={"size":[960,540],"distinct_colors":colors,"command_completed":True}
        (evidence/"result.json").write_text(json.dumps(report,indent=2))
    print("KOS_GRAPHICAL_SESSION_PASS",mode)
finally:
    proc.terminate()
    try:proc.wait(timeout=20)
    except sp.TimeoutExpired:proc.kill();proc.wait()
    log.close()
    if mode=="android":
        for port in (11002,13001):sp.run(["adb","reverse","--remove",f"tcp:{port}"],check=False)
        sp.run(["adb","shell","rm","-rf",remote],check=False)
