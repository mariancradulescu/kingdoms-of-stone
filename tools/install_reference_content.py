#!/usr/bin/env python3
"""Install locally available Metin2 reference assets into the native debug APK.

No browser, public upload, download, external service, or secret export.
The supplied asset checker must be the project's adapted OpenM2 host tool.
This validates file integrity, not ownership or visual parity.
"""
import argparse
import hashlib
import io
import ipaddress
import json
from pathlib import Path
import re
import shlex
import subprocess as sp
import tarfile
import tempfile
import uuid

PACKAGE = "org.kos.referenceclient"
# Serializes cooperating installers. The journal precedes either move, so
# a lost ADB acknowledgement remains recoverable.
INSTALL_LOCK = "files/kos-install-lock"
COMMIT = """set -eu
cd files
test ! -e assets && test ! -L assets && test ! -e launch.json && test ! -L launch.json
test -d "$1/assets" && test -f "$1/launch.json"
test ! -e "$1/commit-started"
: > "$1/commit-started"
mv "$1/assets" assets
mv "$1/launch.json" launch.json
printf "KOS_REFERENCE_COMMIT_OK\n"
"""
ROLLBACK = """set -eu
cd files
test -d "$1"
if test -f "$1/commit-started"; then
    # Deactivate first. Never remove an existing installation or unrelated data.
    for name in launch.json assets; do
        if test -e "$1/$name" || test -L "$1/$name"; then
            test ! -e "$name" && test ! -L "$name"
        else
            test -e "$name" && test ! -L "$name"
            mv "$name" "$1/$name"
        fi
    done
    test ! -e assets && test ! -L assets && test ! -e launch.json && test ! -L launch.json
    rm "$1/commit-started"
fi
printf "KOS_REFERENCE_ROLLBACK_OK\n"
"""
CHECK = """set -eu
cd "files/$1"
sha256sum -c SHA256SUMS
test -f assets/assets.toml
test -f launch.json
"""

def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()

def inventory(root):
    root = Path(root).resolve(strict=True)
    if not root.is_dir() or not (root/"assets.toml").is_file():
        raise ValueError("the imported asset folder must contain assets.toml")
    files = []
    for path in sorted(root.rglob("*")):
        name = path.relative_to(root).as_posix()
        if path.is_symlink() or any(ord(c) < 32 or ord(c) == 127 or c == "\\" for c in name):
            raise ValueError(f"unsupported or unsafe asset path: {name!r}")
        if path.is_dir():
            continue
        if not path.is_file():
            raise ValueError(f"unsupported asset type: {name!r}")
        files.append((path, "assets/"+name, digest(path)))
    if not files:
        raise ValueError("empty asset folder")
    return files

def launch_args(root, host, auth_port, game_port, pin, slot=None, mute=False, terrain_quality="balanced"):
    if terrain_quality not in {"economy","balanced","high"}:
        raise ValueError("unsupported terrain quality")
    try:
        ipaddress.ip_address(host)
    except ValueError:
        if not re.fullmatch(r"(?=.{1,253}$)[A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?", host):
            raise ValueError("host must be a hostname or IP address")
    if not (1 <= auth_port <= 65535 and 1 <= game_port <= 65535):
        raise ValueError("invalid server port")
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", pin):
        raise ValueError("explicit server TLS SHA-256 pin required")
    if slot is not None and not 0 <= slot <= 3:
        raise ValueError("slot must be 0 to 3")
    if not root.startswith("/") or any(ord(c) < 32 for c in root):
        raise ValueError("invalid Android private path")
    args = ["--host",host,"--auth-port",str(auth_port),"--game-port",str(game_port),
            "--server-key",pin,"--provider","key","--no-browser",
            "--device-key",root+"/device.pem","--settings",root+"/settings.toml"]
    if slot is not None: args.extend(["--slot",str(slot)])
    if mute: args.append("--mute")
    if terrain_quality != "balanced": args.extend(["--terrain-quality",terrain_quality])
    return args

def add_bytes(tar, name, data):
    info=tarfile.TarInfo(name)
    info.mode=0o600
    info.size=len(data)
    tar.addfile(info, io.BytesIO(data))

def write_bundle(stream, files, args):
    launch=(json.dumps(args, ensure_ascii=False)+"\n").encode()
    manifest="".join(f"{h}  {name}\n" for _,name,h in files)
    manifest+=f"{hashlib.sha256(launch).hexdigest()}  launch.json\n"
    with tarfile.open(fileobj=stream,mode="w|") as tar:
        dirs={"assets"}
        for _, name, _ in files:
            parent=Path(name).parent
            while parent != Path("."):
                dirs.add(parent.as_posix())
                parent=parent.parent
        for name in sorted(dirs,key=lambda n:(n.count("/"),n)):
            info=tarfile.TarInfo(name)
            info.type=tarfile.DIRTYPE
            info.mode=0o700
            tar.addfile(info)
        for path,name,_ in files:
            info=tarfile.TarInfo(name)
            info.mode=0o600
            info.size=path.stat().st_size
            with path.open("rb") as source:
                tar.addfile(info,source)
        add_bytes(tar,"launch.json",launch)
        add_bytes(tar,"SHA256SUMS",manifest.encode())
    return hashlib.sha256(manifest.encode()).hexdigest()

class Device:
    def __init__(self, adb="adb", serial=None, timeout=3600):
        self.command=[adb]+(["-s",serial] if serial else [])
        self.timeout=timeout
    def run(self,*args,**kw):
        return sp.run(self.command+list(args),check=True,timeout=self.timeout,
                      stdout=sp.PIPE,stderr=sp.PIPE,**kw).stdout
    def app(self,*args):
        try:
            return self.run("shell",shlex.join(["run-as",PACKAGE,*args])).decode().strip()
        except sp.CalledProcessError as error:
            # Do not hide the device-side reason (including a failing file name).
            for label, raw in [("stdout",error.stdout),("stderr",error.stderr)]:
                if raw:
                    print("ADB "+label+": "+raw.decode(errors="replace")[-8000:],flush=True)
            raise
    def write_private_file(self, source, target):
        # shell v2 without PTY preserves binary stdin and reports the remote
        # exit status. exec-in did not create its target in run 48758266863.
        # Restrict writes to app-private, relative paths.
        if not re.fullmatch(r"files/(?:[A-Za-z0-9._-]+/)*[A-Za-z0-9._-]+",target) or any(
                part in (".","..") for part in target.split("/")):
            raise ValueError("invalid private transfer target")
        expected=digest(source)
        size=source.stat().st_size
        command=shlex.join(["run-as",PACKAGE,"sh","-c",
            'set -eu; umask 077; test ! -e "$1"; cat > "$1"; printf "KOS_PRIVATE_WRITE_OK\\n"',
            "transfer",target])
        with source.open("rb") as stream:
            try:
                reply=self.run("shell","-T",command,stdin=stream)
            except sp.CalledProcessError as error:
                raise RuntimeError("ADB private write failed: "+(error.stderr or b"").decode(errors="replace")[-2000:]) from error
        if reply.strip()!=b"KOS_PRIVATE_WRITE_OK":
            raise RuntimeError("ADB private write did not acknowledge completion")
        remote_size=int(self.app("stat","-c","%s",target))
        remote_hash=self.app("sha256sum",target).split()[0]
        if remote_size!=size or remote_hash!=expected:
            raise RuntimeError("ADB private file size or SHA-256 mismatch")
        return size,expected

    def stream(self,stage,files,args):
        # ADB exec-in streaming directly to tar can leave an incomplete
        # extraction without a useful diagnosis. Stage the archive privately,
        # verify its complete bytes, then extract. No shared /sdcard or
        # world-readable temp file; clean up only the unique private stage.
        target="files/"+stage+"/bundle.tar"
        with tempfile.TemporaryDirectory(prefix="kos-archive-") as directory:
            archive=Path(directory)/"bundle.tar"
            with archive.open("wb") as stream:
                checksum=write_bundle(stream,files,args)
            size,expected=self.write_private_file(archive,target)
            self.app("tar","-xf",target,"-C","files/"+stage)
            self.app("rm",target)
            print(f"KOS_REFERENCE_ARCHIVE_VERIFIED bytes={size} sha256={expected}",flush=True)
            return checksum

def install(device, assets, host, auth_port, game_port, pin, slot=None, mute=False, terrain_quality="balanced"):
    files=inventory(assets)
    private=device.app("pwd")+"/files"
    args=launch_args(private,host,auth_port,game_port,pin,slot,mute,terrain_quality)
    device.app("mkdir","-p","files")
    device.app("mkdir",INSTALL_LOCK)
    release_lock=True
    stage="kos-stage-"+uuid.uuid4().hex
    try:
        # Refuse pre-existing activation paths before stopping the app.
        device.app("sh","-c","test ! -e files/assets && test ! -L files/assets && test ! -e files/launch.json && test ! -L files/launch.json")
        device.run("shell","am","force-stop",PACKAGE)
        device.app("mkdir","files/"+stage)
        commit_attempted=False
        try:
            manifest=device.stream(stage,files,args)
            result=device.app("sh","-c",CHECK,"check",stage)
            remote=device.app("sha256sum","files/"+stage+"/SHA256SUMS").split()[0]
            if remote!=manifest:
                raise RuntimeError("device manifest digest mismatch")
            if not result:
                raise RuntimeError("device did not report file checks")
            expected_count=len(files)+1
            verified_count=sum(line.endswith(": OK") for line in result.splitlines())
            if verified_count != expected_count:
                raise RuntimeError(f"device file verification incomplete: {verified_count}/{expected_count}\n{result[-8000:]}")
            print(f"KOS_REFERENCE_FILES_VERIFIED count={verified_count}",flush=True)
            commit_attempted=True
            acknowledgement=device.app("sh","-c",COMMIT,"commit",stage)
            if acknowledgement!="KOS_REFERENCE_COMMIT_OK":
                raise RuntimeError("installation commit not acknowledged")
            installed=device.app("sh","-c",
                'set -eu; cd files; sha256sum -c "$1/SHA256SUMS"; printf "KOS_REFERENCE_READBACK_OK\\n"',
                "readback",stage)
            lines=installed.splitlines()
            if not lines or lines[-1]!="KOS_REFERENCE_READBACK_OK" or sum(
                    line.endswith(": OK") for line in lines)!=expected_count:
                raise RuntimeError("installed content readback incomplete")
        except BaseException:
            if commit_attempted:
                try:
                    acknowledgement=device.app("sh","-c",ROLLBACK,"rollback",stage)
                    if acknowledgement!="KOS_REFERENCE_ROLLBACK_OK":
                        raise RuntimeError("rollback not acknowledged")
                except BaseException as error:
                    # An interrupted transport or conflicting paths may make
                    # ownership uncertain. Preserve journal and lock rather
                    # than deleting evidence or allowing another installation.
                    release_lock=False
                    raise RuntimeError(f"installation recovery required; preserve files/{stage} and {INSTALL_LOCK}") from error
            raise
        finally:
            if release_lock:
                try:
                    device.app("rm","-rf","files/"+stage)
                except BaseException:
                    release_lock=False
                    raise
    finally:
        if release_lock:
            device.app("rmdir",INSTALL_LOCK)
    print(f"KOS_REFERENCE_CONTENT_INSTALLED files={len(files)} manifest_sha256={manifest}")
    return manifest

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    source=parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--assets",type=Path,help="existing imported asset folder")
    source.add_argument("--client",type=Path,help="locally available original Metin2 client directory")
    parser.add_argument("--out",type=Path,help="new local asset folder for --client")
    parser.add_argument("--coverage-report",type=Path,help="new private source coverage JSON for --client")
    parser.add_argument("--openm2",type=Path,required=True,help="adapted project host executable")
    parser.add_argument("--adb",default="adb")
    parser.add_argument("--serial")
    parser.add_argument("--host",required=True)
    parser.add_argument("--auth-port",type=int,default=11002)
    parser.add_argument("--game-port",type=int,default=13001)
    parser.add_argument("--server-key",required=True)
    parser.add_argument("--slot",type=int)
    parser.add_argument("--mute",action="store_true")
    parser.add_argument("--terrain-quality",choices=["economy","balanced","high"],default="balanced")
    args=parser.parse_args()
    binary=args.openm2.resolve(strict=True)
    # Validate launch options before expensive import or device mutations.
    launch_args("/private/files",args.host,args.auth_port,args.game_port,args.server_key,args.slot,args.mute,args.terrain_quality)
    if args.client:
        if args.out is None or args.out.exists():
            parser.error("--client requires a new --out directory")
        assets=args.out.resolve()
        command=[str(binary),"assets","import","--client",str(args.client.resolve(strict=True)),
                 "--out",str(assets),"--preserve-effect-sources"]
        if args.coverage_report is not None:
            command.extend(["--coverage-report",str(args.coverage_report.resolve())])
        sp.run(command,check=True)
    else:
        if args.out is not None or args.coverage_report is not None:
            parser.error("--out and --coverage-report are only for --client")
        assets=args.assets.resolve(strict=True)
    sp.run([str(binary),"assets","check",str(assets)],check=True)
    install(Device(args.adb,args.serial),assets,args.host,args.auth_port,args.game_port,
            args.server_key,args.slot,args.mute,args.terrain_quality)
    print("Start the installed native app. The device key is generated locally when needed.")

if __name__=="__main__":
    main()
