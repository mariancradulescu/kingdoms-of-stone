import concurrent.futures
import json
import socket
import tempfile
import threading
import unittest
from pathlib import Path
from kos_model.encounter import connect
from kos_model.movement import initialize_movement
from kos_model.clock import DurableClock
from kos_model.loopback import LocalServer


class WorldNetworkTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)/"world.db"
        self.db=connect(self.path)
        self.addCleanup(self.db.close)
        initialize_movement(self.db)
        self.db.executemany("INSERT INTO wallets VALUES (?,0)",[("a",),("b",)])
        self.db.executemany("INSERT INTO combat_actors(id,x,z) VALUES (?,?,0)",[("a",0),("b",500)])
        self.db.execute("INSERT INTO stones VALUES ('s',25,100)")
        self.db.execute("INSERT INTO combat_targets VALUES ('s',3500,0)")
        self.clock=DurableClock(self.path)
        self.start_server()
        self.addCleanup(self.stop_server)

    def start_server(self):
        self.server=LocalServer(self.path,{"fixture-a":"a","fixture-b":"b"},self.clock)
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True,kwargs={"poll_interval":0.01})
        self.thread.start()

    def stop_server(self):
        if self.server is not None:
            self.server.shutdown()
            self.server.server_close()
            self.thread.join(timeout=3)
            self.server=None

    def request(self,session,command,**fields):
        body=dict(session=session,command=command,**fields)
        with socket.create_connection(self.server.server_address,timeout=3) as sock:
            sock.settimeout(3)
            sock.sendall(json.dumps(body).encode()+b"\n")
            with sock.makefile("rb") as stream:
                return json.loads(stream.readline(2048))

    def test_move_attack_and_shared_reward(self):
        self.assertFalse(self.request("fixture-a","attack",target="s",skill="strike")["ok"])
        self.assertEqual(self.request("fixture-a","move",dx=500,dz=0),{"ok":True,"x":500,"z":0})
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            outcomes=list(pool.map(lambda token:self.request(token,"attack",target="s",skill="strike"),["fixture-a","fixture-b"]))
        self.assertEqual(sum(r["ok"] for r in outcomes),1)
        self.assertEqual(sum(r.get("reward",0) for r in outcomes),100)
        self.assertEqual(self.db.execute("SELECT sum(balance) FROM wallets").fetchone(),(100,))

    def test_restart_persists_position_tick_and_receipt(self):
        self.clock.advance()
        first=self.request("fixture-a","move",dx=500,dz=0)
        self.stop_server()
        self.clock=DurableClock(self.path)
        self.assertEqual(self.clock(),1)
        self.start_server()
        self.assertEqual(self.request("fixture-a","move",dx=500,dz=0),first)
        self.assertFalse(self.request("fixture-a","move2",dx=500,dz=0)["ok"])
        self.clock.advance()
        self.assertEqual(self.request("fixture-a","move2",dx=500,dz=0),{"ok":True,"x":1000,"z":0})

    def test_reject_client_tick_and_excess_speed(self):
        for fields in [dict(dx=501,dz=0),dict(dx=1,dz=0,tick=100),dict(dx=True,dz=0),dict(dx=1,dz=0,actor="b")]:
            self.assertFalse(self.request("fixture-a","move",**fields)["ok"])
        self.assertEqual(self.db.execute("SELECT x FROM combat_actors WHERE id='a'").fetchone(),(0,))

    def test_concurrent_clock_advancement(self):
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            values=list(pool.map(lambda _:self.clock.advance(),range(20)))
        self.assertEqual(sorted(values),list(range(1,21)))
        self.assertEqual(DurableClock(self.path)(),20)
