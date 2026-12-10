import concurrent.futures
import json
import socket
import tempfile
import threading
import unittest
from pathlib import Path
from kos_model.encounter import connect
from kos_model.combat import initialize_combat
from kos_model.loopback import LocalServer


class NetworkTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)/"net.db"
        self.db=connect(self.path)
        self.addCleanup(self.db.close)
        initialize_combat(self.db)
        self.db.executemany("INSERT INTO wallets VALUES (?,0)",[("a",),("b",)])
        self.db.executemany("INSERT INTO combat_actors(id,x,z) VALUES (?,0,0)",[("a",),("b",)])
        self.db.execute("INSERT INTO stones VALUES ('s',25,100)")
        self.db.execute("INSERT INTO combat_targets VALUES ('s',0,0)")
        self.server=LocalServer(self.path,{"test-session-a":"a","test-session-b":"b"},lambda: 10)
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True,kwargs={"poll_interval":0.01})
        self.thread.start()
        self.addCleanup(self.stop_server)

    def stop_server(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=3)

    def raw(self, payload):
        with socket.create_connection(self.server.server_address,timeout=3) as sock:
            sock.settimeout(3)
            sock.sendall(payload)
            with sock.makefile("rb") as stream:
                return json.loads(stream.readline(2048))

    def request(self, session, command="one", **extra):
        payload={"session":session,"command":command,"target":"s","skill":"strike"}
        payload.update(extra)
        return self.raw(json.dumps(payload).encode()+b"\n")

    def test_two_real_tcp_clients_one_reward(self):
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            results=list(pool.map(self.request,["test-session-a","test-session-b"]))
        self.assertEqual(sum(r["ok"] for r in results),1)
        self.assertEqual(sum(r.get("reward",0) for r in results),100)
        self.assertEqual(self.db.execute("SELECT sum(balance) FROM wallets").fetchone(),(100,))

    def test_reconnect_returns_same_receipt(self):
        first=self.request("test-session-a")
        self.assertEqual(first,{"ok":True,"hp":0,"reward":100})
        self.assertEqual(self.request("test-session-a"),first)
        self.assertEqual(self.db.execute("SELECT balance FROM wallets WHERE id='a'").fetchone(),(100,))
        self.assertFalse(self.request("test-session-a",skill="bolt")["ok"])

    def test_reject_spoofing_and_client_authority(self):
        for session,extra in [("invalid",{}),("test-session-a",{"actor":"b"}),("test-session-a",{"damage":1000}),("test-session-a",{"tick":1000})]:
            self.assertFalse(self.request(session,**extra)["ok"])
        self.assertEqual(self.db.execute("SELECT hp FROM stones").fetchone(),(25,))
        self.assertEqual(self.db.execute("SELECT sum(balance) FROM wallets").fetchone(),(0,))

    def test_malformed_and_oversize_frames(self):
        for payload in [b"not json\n",b"[]\n",b"x"*1025+b"\n",b'{"session":null}\n']:
            self.assertFalse(self.raw(payload)["ok"])
        self.assertEqual(self.db.execute("SELECT hp FROM stones").fetchone(),(25,))
