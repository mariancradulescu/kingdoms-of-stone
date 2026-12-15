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
import hashlib
from collections import Counter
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
def require_device_ready(label, seconds=30):
    # Retry only read-only transport checks before beginning a phase.
    # Never replay a mutating install or activity operation after lost ACK.
    end=time.monotonic()+seconds
    observations=[]
    while time.monotonic()<end:
        result=sp.run(["adb","get-state"],capture_output=True,text=True,timeout=10)
        observations.append({"returncode":result.returncode,
                             "stdout":result.stdout.strip(),"stderr":result.stderr.strip()})
        (evidence/(label+"-adb-state.json")).write_text(json.dumps(observations,indent=2))
        if result.returncode==0 and result.stdout.strip()=="device":
            return
        time.sleep(2)
    raise RuntimeError("ADB transport unavailable before "+label)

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
    require_device_ready("graphical-entry")
    pin=start_server()
    for port in (11002,13001): adb("reverse",f"tcp:{port}",f"tcp:{port}")
    common=["--host","127.0.0.1","--auth-port","11002","--game-port","13001",
            "--server-key",pin,"--provider","key"]
    report=sp.check_output([str(host/"openm2"),"bot",*common,"--device-key",str(key),
                            "--create","KOSNative","--class","shaman-female","--empire","jinno","--stay","1"],
                            stderr=sp.STDOUT,timeout=90,text=True)
    (evidence/"graphical-create.log").write_text(report)
    # The upstream graphical fixture provides actual bare-handed attack motion
    # only for the female shaman. The previous default warrior had no motion.
    assert "game: created KOSNative" in report and "logged out" in report
    assert "ShamanFemale" in report, "graphical combat fixture class mismatch"
    # Use a normal landscape handset resolution rather than the tiny
    # 640x320 default emulator surface. It also makes UI hit tests meaningful.
    shell("wm","size","720x1280")
    shell("wm","density","160")
    (evidence/"display-config.txt").write_text(shell("wm","size")+"\n"+shell("wm","density")+"\n")
    # Positive control: same adapted client, asset folder, server, character,
    # default camera and interface, with a desktop offscreen GPU target.
    from PIL import Image
    desktop=private/"desktop.png"
    out=sp.check_output(["xvfb-run","-a",str(host/"openm2"),"play",*common,
        "--device-key",str(key),"--slot","0","--no-browser","--mute",
        "--assets",str(host/"runtime-assets"),"--size","1280x720","--terrain-quality","high",
        "--screen","game","--stay","2","--screenshot",str(desktop)],
        stderr=sp.STDOUT,timeout=150,text=True)
    (evidence/"desktop-reference.log").write_text(out)
    assert "KOSNative on m" in out
    def stats(raw):
        image=Image.open(io.BytesIO(raw)).convert("RGB")
        hist=image.getcolors(image.width*image.height)
        assert hist is not None
        total=image.width*image.height
        green=sum(n for n,(r,g,b) in hist if g>r+20 and g>b+20 and g>40)
        return {"width":image.width,"height":image.height,
                "sha256":hashlib.sha256(raw).hexdigest(),
                "green_fraction":green/total,
                "unique_colors":len(hist),
                "top_colors":sorted(hist,reverse=True)[:12],
                "internal_fixture_only":True}
    # This script only receives the upstream authored regression fixture.
    # Preserve exact raw captures, never label them as real Metin2 art.
    frames=evidence/"INTERNAL_FIXTURE_ONLY"
    frames.mkdir()
    (frames/"SCOPE.txt").write_text(
        "Technical test-only captures. Not authentic Metin2 art, not visual acceptance.\n"
        "Native desktop and Android emulator frames; no synthetic image generation.\n")
    desktop_raw=desktop.read_bytes()
    baseline=stats(desktop_raw)
    (frames/"desktop-reference.png").write_bytes(desktop_raw)
    (evidence/"desktop-reference-frame.json").write_text(json.dumps(baseline,indent=2))
    if baseline["green_fraction"]<0.01:
        raise RuntimeError("desktop reference terrain not visible: "+str(baseline))
    require_device_ready("before-provisioning")
    adb("shell","am","force-stop",package)
    app("mkdir","-p","files")
    root=app("pwd")+"/files"
    args=common+["--slot","0","--no-browser","--device-key",root+"/device.pem",
                 "--settings",root+"/settings.toml","--mute"]
    # Exercise the production-side provisioning tool itself, not another
    # ad-hoc transfer implementation. The host tool already checked assets.
    sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
    from tools.install_reference_content import Device, install
    manifest=install(Device(timeout=120),host/"runtime-assets","127.0.0.1",
                     11002,13001,pin,slot=0,mute=True,terrain_quality="high")
    (evidence/"provisioning-result.json").write_text(json.dumps({
        "manifest_sha256":manifest,"device_sha256_verified":True,
        "test_fixture_only":True},indent=2))
    # No-overwrite check on the actual device.
    # Establish the content remains byte-identical across a refused install.
    before=app("sha256sum","files/assets/assets.toml","files/launch.json")
    try:
        install(Device(timeout=120),host/"runtime-assets","127.0.0.1",
                11002,13001,pin,slot=0,mute=True)
    except sp.CalledProcessError:
        assert app("sha256sum","files/assets/assets.toml","files/launch.json")==before
    else:
        raise RuntimeError("existing assets were overwritten")
    # Transfer only the test identity into app-private storage.
    Device(timeout=30).write_private_file(key,"files/device.pem")
    app("test","-f","files/assets/assets.toml")
    app("test","-f","files/launch.json")
    require_device_ready("before-native-activity")
    adb("logcat","-c")
    shell("am","start","-n",activity)
    log=wait_log("KOS_REFERENCE_SCREEN: KOSNative on m", "graphical-device.log")
    assert "KOS_REFERENCE_NATIVE_ENTRY" in log
    assert "KOS_ANDROID_SURFACE_SAMPLES=1" in log
    assert "KOS_GAME_GRAPHICS_PROFILE=High" in log
    # Keep graphics errors visible; a world title is not successful drawing.
    def require_clean_gl(log):
        errors=[x for x in log.splitlines() if
                re.search(r"GL error 0x506|depth attachment not complete|FRAMEBUFFER_INCOMPLETE",x)]
        if errors: raise RuntimeError(f"GPU framebuffer errors: {len(errors)}")
    require_clean_gl(log)
    # Verify a real displayed frame contains the upstream fixture terrain.
    # This is only an internal graphics regression, never product imagery.
    def check_frame(label):
        # Wait for the compositor, not only the client's world title.
        for _ in range(10):
            raw=adb("exec-out","screencap","-p")
            result=stats(raw)
            (evidence/(label+"-frame.json")).write_text(json.dumps(result,indent=2))
            if result["green_fraction"]>=0.01:
                (frames/(label+".png")).write_bytes(raw)
                break
            time.sleep(1)
        else:
            (evidence/(label+"-window.txt")).write_text(shell("dumpsys","window","windows"))
            (evidence/(label+"-layers.txt")).write_text(shell("dumpsys","SurfaceFlinger","--list"))
            raise RuntimeError("expected fixture terrain not visible: "+str(result))
        return result
    assert "KOS_ANDROID_FIRST_PRESENT" in log
    assert "KOS_ANDROID_VULKAN_SHADER_DEBUG_METADATA_OFF" in log
    assert "KOS_ANDROID_SURFACE_FORMAT" in log
    assert "(Vulkan" in log, "Vulkan native path was not exercised"
    require_clean_gl(log)
    check_frame("before")
    pid_before=shell("pidof",package)
    assert pid_before
    # Exercise an actual unclaimed ground drag on the native Activity, not
    # merely a mathematical unit test. Choose a terrain-colored interior
    # patch outside the HUD and away from the character at screen center.
    image=Image.open(frames/"before.png").convert("RGB")
    width,height=image.size
    candidates=[]
    for y in range(int(height*.47),int(height*.65),8):
        for x in range(int(width*.60),int(width*.73),8):
            pixels=[image.getpixel((x+dx,y+dy)) for dx in (-2,0,2) for dy in (-2,0,2)]
            if all(g>r+20 and g>b+20 and g>40 for r,g,b in pixels):
                candidates.append((x,y))
    if not candidates:
        raise RuntimeError("no interior fixture terrain point for orbit probe")
    x,y=min(candidates,key=lambda p:(p[0]-width*.66)**2+(p[1]-height*.56)**2)
    dx=max(20,round(width*.04))
    shell("input","swipe",str(x),str(y),str(x+dx),str(y),"450")
    orbit_log=wait_log("KOS_ANDROID_CAMERA_ORBIT_RELEASE","graphical-orbit.log",30)
    require_clean_gl(orbit_log)
    def camera_event(label):
        matches=re.findall(r"KOS_ANDROID_CAMERA_ORBIT_"+label+r" yaw=([-+0-9.eE]+) pitch=([-+0-9.eE]+)",orbit_log)
        assert len(matches)==1,(label,matches)
        return tuple(map(float,matches[0]))
    start_yaw,start_pitch=camera_event("BEGIN")
    end_yaw,end_pitch=camera_event("RELEASE")
    import math
    assert all(math.isfinite(v) for v in (start_yaw,start_pitch,end_yaw,end_pitch))
    assert end_yaw < start_yaw-.05,(start_yaw,end_yaw)
    assert abs(end_pitch-start_pitch)<.03,(start_pitch,end_pitch)
    assert shell("pidof",package)==pid_before
    check_frame("orbit")
    (evidence/"camera-orbit.json").write_text(json.dumps({
        "gesture":"native input swipe","start":[x,y],"end":[x+dx,y],
        "yaw_before":start_yaw,"yaw_after":end_yaw,"pitch_before":start_pitch,
        "pitch_after":end_pitch,"deferred_ground_click_suppressed":True,
        "test_fixture_only":True},indent=2))
    print("KOS_ANDROID_NATIVE_CAMERA_ORBIT_PASS",flush=True)

    # Real native client -> actual server -> durable character state.
    # Upstream fixture starts with 100 Yang and 5 potions, and its single
    # monster yields 50 XP, 20 Yang and 2 potions. No synthetic combat input
    # or bot command after character creation; every action is a UI tap.
    def tap_auto(id):
        current=adb("logcat","-d").decode(errors="replace")
        matches=re.findall(r"KOS_AUTO_UI_RECT "+re.escape(id)+
                           r" ([-+0-9.eE]+) ([-+0-9.eE]+) ([-+0-9.eE]+) ([-+0-9.eE]+)",current)
        assert matches,id
        x,y,w,h=map(float,matches[-1])
        assert w>0 and h>0 and 0<=x+w/2<width and 0<=y+h/2<height,(id,matches[-1])
        shell("input","tap",str(round(x+w/2)),str(round(y+h/2)))
        time.sleep(.35)
    def action(marker):
        result=wait_log("KOS_AUTO_ACTION "+marker,"graphical-auto-farm.log",20)
        require_clean_gl(result)
        return result
    def character_state():
        try:
            world=json.loads((save/"world.json").read_text())
        except FileNotFoundError:
            return None
        rows=[c for c in world["characters"] if c["name"]=="KOSNative"]
        assert len(rows)==1
        c=rows[0]
        return {"exp":c["exp"],"gold":c["gold"],
                "potions":sum(i["count"] for i in c["items"] if i["vnum"]==3004)}
    def wait_state(expected, seconds=35):
        end=time.monotonic()+seconds
        observations=[]
        while time.monotonic()<end:
            state=character_state()
            observations.append(state)
            (evidence/"auto-farm-state-observations.json").write_text(json.dumps(observations,indent=2))
            if state==expected:
                return state
            time.sleep(.5)
        raise RuntimeError("native auto-farm durable state differs: "+str(observations[-1]))
    initial=wait_state({"exp":0,"gold":100,"potions":5},10)
    tap_auto("auto.open")
    tap_auto("auto.mode")
    action("mode hunt=false loot=false mode=Include filters=0")
    tap_auto("auto.browse")
    action("browse hunt=false loot=false mode=Include filters=0")
    tap_auto("auto.row0")
    action("row0 hunt=false loot=false mode=Include filters=1")
    tap_auto("auto.done")
    tap_auto("auto.loot")
    action("loot hunt=false loot=true mode=Include filters=1")
    tap_auto("auto.hunt")
    action("hunt hunt=true loot=true mode=Include filters=1")
    tap_auto("auto.close")
    included=wait_state({"exp":50,"gold":120,"potions":5})
    # While the potion remains excluded, disable only hunting and allow
    # the complementary loot policy to collect it without another kill.
    tap_auto("auto.open")
    tap_auto("auto.hunt")
    action("hunt hunt=false loot=true mode=Include filters=1")
    tap_auto("auto.mode")
    action("mode hunt=false loot=true mode=Exclude filters=1")
    excluded=wait_state({"exp":50,"gold":120,"potions":7},20)
    tap_auto("auto.stop")
    action("stop hunt=false loot=false mode=Exclude filters=1")
    tap_auto("auto.close")
    check_frame("auto-farm")
    assert shell("pidof",package)==pid_before
    assert character_state()==excluded
    (evidence/"auto-farm-result.json").write_text(json.dumps({
        "initial":initial,"include_yang_only":included,"exclude_yang":excluded,
        "native_ui_taps":True,"durable_character_readback":True,
        "test_fixture_only":True},indent=2))
    print("KOS_ANDROID_NATIVE_AUTO_FARM_FILTERED_REWARD_PASS",flush=True)
    shell("input","tap","800","400")
    require_clean_gl(wait_log("KOS_REFERENCE_TOUCH","graphical-device.log",30))
    # HOME on the tiny rotating emulator returned immediately to our task
    # in the previous log. Launch an explicit opaque settings activity and
    # require the OS to confirm that it is resumed before accepting suspend.
    shell("am","start","-W","-a","android.settings.SETTINGS")
    for _ in range(20):
        state=shell("dumpsys","activity","activities")
        (evidence/"background-activity.txt").write_text(state)
        if re.search(r"(?:mResumedActivity|topResumedActivity).*com.android.settings",state):
            break
        time.sleep(1)
    else:
        raise RuntimeError("settings did not become the foreground Activity")
    require_clean_gl(wait_log("KOS_REFERENCE_SUSPENDED","graphical-device.log",40))
    adb("logcat","-c")
    shell("am","start","-W","-n",activity)
    resumed=wait_log("KOS_REFERENCE_SCREEN: KOSNative on m","graphical-resumed.log")
    require_clean_gl(resumed)
    assert "KOS_ANDROID_FIRST_PRESENT" in resumed
    assert "KOS_REFERENCE_NATIVE_ENTRY" not in resumed, "Activity restarted instead of resumed"
    assert shell("pidof",package)==pid_before, "process changed across suspend"
    time.sleep(2)
    require_clean_gl(adb("logcat","-d").decode(errors="replace"))
    check_frame("resumed")
    for filename,label in [("desktop-reference.png","desktop-reference"),("before.png","before"),("orbit.png","orbit"),("auto-farm.png","auto-farm"),("resumed.png","resumed")]:
        saved=frames/filename
        metadata=json.loads((evidence/(label+"-frame.json")).read_text())
        assert hashlib.sha256(saved.read_bytes()).hexdigest()==metadata["sha256"]
        assert metadata["internal_fixture_only"] is True
    print("KOS_INTERNAL_FIXTURE_FRAME_BYTES_RETAINED_PASS",flush=True)
    print("KOS_ANDROID_HIGH_PROFILE_SESSION_PASS",flush=True)
    print("KOS_NATIVE_GRAPHICAL_REAL_SERVER_TOUCH_RESUME_PASS",flush=True)
    (evidence/"graphical-result.json").write_text(json.dumps({
        "native_activity":True,"same_patched_server":True,
        "touch_event":True,"camera_orbit":True,"auto_farm_filtered_rewards":True,"suspend_resume":True,"test_fixture_only":True},indent=2))
finally:
    sp.run(["adb","shell","am","force-stop",package],check=False)
    for port in (11002,13001):
        sp.run(["adb","reverse","--remove",f"tcp:{port}"],check=False)
    if server:
        server.terminate()
        try: server.wait(timeout=20)
        except sp.TimeoutExpired: server.kill(); server.wait()
    sp.run(["adb","shell","wm","size","reset"],check=False)
    sp.run(["adb","shell","wm","density","reset"],check=False)
    shutil.rmtree(private)
