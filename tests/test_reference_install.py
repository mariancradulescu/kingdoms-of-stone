import hashlib
import io
from pathlib import Path
import subprocess
import tarfile
import tempfile
import unittest

from tools.install_reference_content import CHECK, COMMIT, inventory, launch_args, write_bundle, install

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

if __name__=="__main__":
    unittest.main()
