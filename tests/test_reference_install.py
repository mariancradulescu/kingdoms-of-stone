import hashlib
import io
from pathlib import Path
import subprocess
import tarfile
import tempfile
import unittest

from tools.install_reference_content import CHECK, COMMIT, ROLLBACK, INSTALL_LOCK, Device, inventory, launch_args, write_bundle, install

PIN="sha256:"+"a"*64

class ReferenceInstallTests(unittest.TestCase):
    def assets(self, root):
        assets=root/"original"
        assets.mkdir()
        (assets/"assets.toml").write_text("format = 1\n")
        (assets/"with space").mkdir()
        (assets/"with space"/"source.dds").write_bytes(b"fixture bytes")
        return assets

    def test_exact_bytes_and_no_host_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); assets=self.assets(root)
            files=inventory(assets)
            args=launch_args("/data/user/0/org.kos.referenceclient/files","127.0.0.1",11002,13001,PIN,0)
            stream=io.BytesIO()
            manifest=write_bundle(stream,files,args)
            stream.seek(0)
            with tarfile.open(fileobj=stream) as tar:
                self.assertEqual(tar.extractfile("assets/with space/source.dds").read(),b"fixture bytes")
                raw=tar.extractfile("SHA256SUMS").read()
                self.assertEqual(hashlib.sha256(raw).hexdigest(),manifest)
                self.assertNotIn(str(assets).encode(),raw)
                self.assertIn(b"--no-browser",tar.extractfile("launch.json").read())
                self.assertNotIn("device.pem",tar.getnames())
    def test_reject_unsafe_paths_and_options(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); assets=self.assets(root)
            (assets/"escape").symlink_to(root,target_is_directory=True)
            with self.assertRaises(ValueError): inventory(assets)
        with tempfile.TemporaryDirectory() as tmp:
            assets=self.assets(Path(tmp))
            (assets/"bad\nname").write_bytes(b"x")
            with self.assertRaises(ValueError): inventory(assets)
        for host,port,pin,slot in [("bad host",1,PIN,None),("localhost",0,PIN,None),
                                   ("localhost",1,"unverified",None),("localhost",1,PIN,4)]:
            with self.assertRaises(ValueError):
                launch_args("/private/files",host,port,13001,pin,slot)
    def test_install_and_readback_refuse_overwrite(self):
        # Exercise the actual check and commit shell fragments against a
        # temporary filesystem; no device or real game asset is required.
        class LocalDevice:
            def __init__(self,root): self.root=root
            def run(self,*args): return b""
            def app(self,*args):
                return subprocess.check_output(args,cwd=self.root,text=True).strip()
            def stream(self,stage,files,args):
                stream=io.BytesIO()
                h=write_bundle(stream,files,args)
                result=subprocess.run(["tar","-xf","-","-C",str(self.root/"files"/stage)],
                                      input=stream.getvalue(),check=True)
                return h
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); assets=self.assets(root)
            device=root/"app"; device.mkdir()
            d=LocalDevice(device)
            install(d,assets,"localhost",11002,13001,PIN)
            self.assertEqual((device/"files/assets/with space/source.dds").read_bytes(),b"fixture bytes")
            original=(device/"files/launch.json").read_bytes()
            with self.assertRaises(subprocess.CalledProcessError):
                install(d,assets,"localhost",11002,13001,PIN)
            self.assertEqual((device/"files/launch.json").read_bytes(),original)
            self.assertFalse(any((device/"files").glob("kos-stage-*")))

    def test_binary_shell_v2_transport_and_corruption(self):
        import shlex
        class LocalShellDevice(Device):
            def __init__(self,root,mode="normal"):
                self.root=root
                self.mode=mode
                self.calls=[]
                super().__init__()
            def run(self,*args,**kw):
                self.calls.append(args)
                if args[:2]==("shell","am"): return b""
                assert args[0]=="shell" and "exec-in" not in args
                if args[1]=="-T":
                    argv=shlex.split(args[2])
                    assert argv[:2]==["run-as","org.kos.referenceclient"]
                    if self.mode=="no_ack":
                        return b""
                    result=subprocess.run(argv[2:],cwd=self.root,stdout=subprocess.PIPE,
                        stderr=subprocess.PIPE,check=True,**kw)
                    if self.mode=="corrupt":
                        target=self.root/argv[-1]
                        target.write_bytes(target.read_bytes()+b"x")
                    return result.stdout
                argv=shlex.split(args[1])
                assert argv[:2]==["run-as","org.kos.referenceclient"]
                return subprocess.check_output(argv[2:],cwd=self.root)
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); assets=self.assets(root)
            # Binary data and names containing spaces survive the exact path.
            (assets/"binary.dds").write_bytes(bytes(range(256))*1025)
            for mode in ["no_ack","corrupt","normal"]:
                device=root/mode; device.mkdir()
                d=LocalShellDevice(device,mode)
                if mode!="normal":
                    with self.assertRaises(RuntimeError):
                        install(d,assets,"localhost",11002,13001,PIN)
                    self.assertFalse((device/"files/assets").exists())
                    self.assertFalse((device/"files/launch.json").exists())
                    self.assertFalse(any((device/"files").glob("kos-stage-*")))
                else:
                    install(d,assets,"localhost",11002,13001,PIN)
                    self.assertEqual((device/"files/assets/binary.dds").read_bytes(),
                                     (assets/"binary.dds").read_bytes())
                    self.assertTrue(any(x[:2]==("shell","-T") for x in d.calls))
                    with self.assertRaises(ValueError):
                        d.write_private_file(assets/"binary.dds","files/../escape")


    def test_commit_and_destination_acknowledgement_fail_closed(self):
        import contextlib
        class LocalDevice:
            def __init__(self,root,mode): self.root=root; self.mode=mode
            def run(self,*args): return b""
            def app(self,*args):
                if args[:4]==("sh","-c",COMMIT,"commit"):
                    if self.mode=="commit_no_ack":
                        return ""
                    if self.mode=="partial_commit":
                        stage=self.root/"files"/args[-1]
                        (stage/"commit-started").touch()
                        (stage/"assets").rename(self.root/"files/assets")
                        raise subprocess.CalledProcessError(1,args)
                    result=subprocess.check_output(args,cwd=self.root,text=True).strip()
                    if self.mode=="lost_commit_ack":
                        return ""
                    if self.mode=="corrupt_after_commit":
                        (self.root/"files/assets/with space/source.dds").write_bytes(b"corrupt")
                    return result
                if len(args)>3 and args[0]=="sh" and args[3]=="readback" and self.mode in ("readback_no_ack","rollback_no_ack"):
                    return ""
                if args[:4]==("sh","-c",ROLLBACK,"rollback") and self.mode=="rollback_no_ack":
                    return ""
                return subprocess.check_output(args,cwd=self.root,text=True).strip()
            def stream(self,stage,files,args):
                stream=io.BytesIO()
                h=write_bundle(stream,files,args)
                subprocess.run(["tar","-xf","-","-C",str(self.root/"files"/stage)],
                               input=stream.getvalue(),check=True)
                return h
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); assets=self.assets(root)
            for mode in ("commit_no_ack","lost_commit_ack","partial_commit","readback_no_ack","corrupt_after_commit","rollback_no_ack"):
                device=root/mode; device.mkdir()
                log=io.StringIO()
                with contextlib.redirect_stdout(log), self.assertRaises((RuntimeError,subprocess.CalledProcessError)):
                    install(LocalDevice(device,mode),assets,"localhost",11002,13001,PIN)
                self.assertNotIn("KOS_REFERENCE_CONTENT_INSTALLED",log.getvalue())
                if mode=="rollback_no_ack":
                    self.assertTrue((device/INSTALL_LOCK).is_dir())
                    stages=list((device/"files").glob("kos-stage-*"))
                    self.assertEqual(len(stages),1)
                    self.assertTrue((stages[0]/"commit-started").is_file())
                    self.assertTrue((device/"files/launch.json").is_file())
                else:
                    self.assertFalse((device/"files/assets").exists())
                    self.assertFalse((device/"files/launch.json").exists())
                    self.assertFalse((device/INSTALL_LOCK).exists())
                    self.assertFalse(any((device/"files").glob("kos-stage-*")))

    def test_existing_install_lock_refuses_second_installer(self):
        class LocalDevice:
            def __init__(self,root): self.root=root
            def run(self,*args): raise AssertionError("must not stop app")
            def app(self,*args):
                return subprocess.check_output(args,cwd=self.root,text=True).strip()
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); assets=self.assets(root)
            device=root/"app"; device.mkdir()
            (device/INSTALL_LOCK).mkdir(parents=True)
            (device/"files/launch.json").write_text("existing")
            with self.assertRaises(subprocess.CalledProcessError):
                install(LocalDevice(device),assets,"localhost",11002,13001,PIN)
            self.assertTrue((device/INSTALL_LOCK).is_dir())
            self.assertEqual((device/"files/launch.json").read_text(),"existing")


if __name__=="__main__":
    unittest.main()
