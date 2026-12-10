"""Execute real Godot client against the existing local authoritative model."""
import subprocess
import sys
import tempfile
import threading
from pathlib import Path
from kos_model.encounter import connect
from kos_model.movement import initialize_movement
from kos_model.clock import DurableClock
from kos_model.loopback import LocalServer


def main():
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)/"world.db"
        db=connect(path)
        try:
            initialize_movement(db)
            db.executemany("INSERT INTO wallets VALUES (?,0)",[("a",),("b",)])
            db.executemany("INSERT INTO combat_actors(id,x,z) VALUES (?,?,0)",[("a",0),("b",500)])
            db.execute("INSERT INTO stones VALUES ('s',25,100)")
            db.execute("INSERT INTO combat_targets VALUES ('s',3500,0)")
            clock=DurableClock(path)
            with LocalServer(path,{"fixture-a":"a","fixture-b":"b"},clock) as server:
                thread=threading.Thread(target=server.serve_forever,daemon=True,kwargs={"poll_interval":0.01})
                thread.start()
                try:
                    result=subprocess.run([sys.argv[1],"--headless","--path","experiments/godot","--script","res://network_probe.gd","--",str(server.server_address[1])],capture_output=True,text=True,timeout=30)
                    output=result.stdout+result.stderr
                    print(output)
                    if result.returncode or "KOS_GODOT_WIRE_PASS" not in output or "SCRIPT ERROR:" in output or "ERROR:" in output:
                        raise RuntimeError("Godot wire experiment failed")
                    assert db.execute("SELECT id,balance FROM wallets ORDER BY id").fetchall()==[("a",100),("b",0)]
                    assert db.execute("SELECT x,z FROM combat_actors WHERE id='a'").fetchone()==(500,0)
                    assert db.execute("SELECT hp FROM stones").fetchone()==(0,)
                    assert db.execute("SELECT count(*) FROM combat_receipts").fetchone()==(1,)
                    print("KOS_WIRE_PERSISTENCE_PASS")
                finally:
                    server.shutdown()
                    thread.join(timeout=3)
        finally:
            db.close()


if __name__=="__main__":
    main()
