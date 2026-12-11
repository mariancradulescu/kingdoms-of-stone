#!/usr/bin/env python3
"""Real native Activity session against the adapted server; test-only assets."""
import io
import json
from pathlib import Path
import re
import shlex
import shutil
import subprocess as sp
import sys
import tarfile
import time

host, evidence = (Path(x).resolve() for x in sys.argv[1:])
package = "org.kos.referenceclient"
activity = package+"/android.app.NativeActivity"
evidence.mkdir(parents=True, exist_ok=True)
private = evidence.parent/"native-session-private"
private.mkdir()
save=private/"save"
save.mkdir()
key=private/"device.pem"
server=None

def adb(*args, **kw):
    return sp.run(["adb",*args], check=True, stdout=sp.PIPE, stderr=sp.PIPE,
                  timeout=90, **kw).stdout
def shell(*args):
    return adb("shell",shlex.join(args)).decode(errors="replace").strip()
def app(*args):
    return shell("run-as",package,*args)
def wait_log(marker, filename, seconds=100):
    end=time.monotonic()+seconds
    while time.monotonic()<end:
        log=adb("logcat","-d").decode(errors="replace")
        (evidence/filename).write_text(log)
        if re.search(r"FATAL EXCEPTION|Fatal signal|UnsatisfiedLinkError|KOS_REFERENCE_NATIVE_ERROR",log):
            raise RuntimeError("native error: inspect log")
        if marker in log:
            return log
        time.sleep(2)
    raise RuntimeError("missing native runtime marker: "+marker)
def start_server():
    global server
    path=evidence/"graphical-server.log"
    with path.open("wb") as stream:
        server=sp.Popen([str(host/"openm2-server"),"serve","--listen","127.0.0.1",
            "--auth-port","11002","--game-port","13001","--key-sign-in","--save",str(save),
            "--content",str(host/"content"),"--ready-line"],stdout=stream,stderr=stream)
    for _ in range(120):
        if server.poll() is not None: raise RuntimeError("server exited")
        match=re.search(r"ready auth=11002 game=13001 key=(sha256:[0-9a-f]{64})",path.read_text())
        if match: return match[1]
        time.sleep(.25)
    raise RuntimeError("server not ready")
try:
    pin=start_server()
    for port in (11002,13001): adb("reverse",f"tcp:{port}",f"tcp:{port}")
    common=["--host","127.0.0.1","--auth-port","11002","--game-port","13001",
            "--server-key",pin,"--provider","key"]
    report=sp.check_output([str(host/"openm2"),"bot",*common,"--device-key",str(key),
                            "--create","KOSNative","--empire","jinno","--stay","1"],
                            stderr=sp.STDOUT,timeout=90,text=True)
    (evidence/"graphical-create.log").write_text(report)
    assert "game: created KOSNative" in report and "logged out" in report
    adb("shell","am","force-stop",package)
    app("mkdir","-p","files")
    root=app("pwd")+"/files"
    args=common+["--slot","0","--no-browser","--device-key",root+"/device.pem",
                 "--settings",root+"/settings.toml","--mute"]
    bundle=private/"stage.tar"
    with tarfile.open(bundle,"w") as tar:
        assets=host/"runtime-assets"
        assert (assets/"assets.toml").is_file()
        for p in sorted(assets.rglob("*")):
            if p.is_symlink() or not (p.is_dir() or p.is_file()):
                raise RuntimeError("unexpected asset type")
            tar.add(p,arcname=str(Path("assets")/p.relative_to(assets)),recursive=False)
        for name,data in [("launch.json",json.dumps(args).encode()),("device.pem",key.read_bytes())]:
            info=tarfile.TarInfo(name); info.size=len(data); info.mode=0o600
            tar.addfile(info,io.BytesIO(data))
    with bundle.open("rb") as stream:
        sp.run(["adb","exec-in","run-as",package,"tar","-xf","-","-C","files"],
               stdin=stream,check=True,timeout=90)
    app("test","-f","files/assets/assets.toml")
    app("test","-f","files/launch.json")
    adb("logcat","-c")
    shell("am","start","-n",activity)
    log=wait_log("KOS_REFERENCE_SCREEN: KOSNative on m", "graphical-device.log")
    assert "KOS_REFERENCE_NATIVE_ENTRY" in log
    shell("input","tap","400","300")
    wait_log("KOS_REFERENCE_TOUCH","graphical-device.log",30)
    shell("input","keyevent","KEYCODE_HOME")
    wait_log("KOS_REFERENCE_SUSPENDED","graphical-device.log",40)
    adb("logcat","-c")
    shell("am","start","-n",activity)
    wait_log("KOS_REFERENCE_SCREEN: KOSNative on m","graphical-resumed.log")
    print("KOS_NATIVE_GRAPHICAL_REAL_SERVER_TOUCH_RESUME_PASS",flush=True)
    (evidence/"graphical-result.json").write_text(json.dumps({
        "native_activity":True,"same_patched_server":True,
        "touch_event":True,"suspend_resume":True,"test_fixture_only":True},indent=2))
finally:
    sp.run(["adb","shell","am","force-stop",package],check=False)
    for port in (11002,13001):
        sp.run(["adb","reverse","--remove",f"tcp:{port}"],check=False)
    if server:
        server.terminate()
        try: server.wait(timeout=20)
        except sp.TimeoutExpired: server.kill(); server.wait()
    shutil.rmtree(private)
