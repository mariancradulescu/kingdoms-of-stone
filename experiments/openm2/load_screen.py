#!/usr/bin/env python3
"""Short, isolated concurrency screening; not the V14 30-minute benchmark."""
import concurrent.futures as cf
import json
import os
from pathlib import Path
import re
import statistics
import socket
import socketserver
import threading
import select
import subprocess as sp
import sys
import time

host=Path(sys.argv[1]).resolve()
out=Path(sys.argv[2]).resolve()
n=int(sys.argv[3])
assert n in (10,50,100)
topology=sys.argv[4] if len(sys.argv)>4 else 'single-loopback'
assert topology in ('single-loopback','distributed-loopback')
relays=[]

class Relay(socketserver.ThreadingTCPServer):
    daemon_threads=True
    allow_reuse_address=True

class Forward(socketserver.BaseRequestHandler):
    def handle(self):
        # Only runner-local addresses; encrypted application traffic is not inspected.
        with socket.create_connection(('127.0.0.1',self.server.target_port), timeout=10, source_address=(self.server.origin,0)) as remote:
            remote.settimeout(30)
            self.request.settimeout(30)
            peers={self.request:remote,remote:self.request}
            active=set(peers)
            while active:
                ready,_,_=select.select(list(active),[],[],30)
                if not ready: return
                for s in ready:
                    data=s.recv(65536)
                    if data: peers[s].sendall(data)
                    else:
                        active.remove(s)
                        try: peers[s].shutdown(socket.SHUT_WR)
                        except OSError: pass

def relay(origin,port):
    obj=Relay(('127.0.0.1',0),Forward)
    obj.origin=origin
    obj.target_port=port
    threading.Thread(target=obj.serve_forever,daemon=True).start()
    relays.append(obj)
    return obj.server_address[1]

out.mkdir(parents=True,exist_ok=True)
keys=out.parent/"temporary-keys"
keys.mkdir(exist_ok=True)
server=host/"openm2-server"
client=host/"openm2"
log=(out/"server.log").open("w+")
proc=sp.Popen([str(server),"serve","--memory","--key-sign-in","--listen","127.0.0.1",
              "--auth-port","11002","--game-port","13001","--content",str(host/"content"),
              "--ready-line"],stdout=log,stderr=log)
samples=[]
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
    # Five clients per source: even with auth and game overlap, <=10 connections,
    # below the existing documented 16-per-address gate. No server patch.
    ports=[(relay(f'127.0.0.{2+g}',11002),relay(f'127.0.0.{2+g}',13001)) for g in range((n+4)//5)] if topology=='distributed-loopback' else []
    def run(i):
        auth,game=ports[i//5] if ports else (11002,13001)
        t=time.monotonic()
        name=f"KOSLoad{i:03d}"
        p=sp.run([str(client),"bot","--host","127.0.0.1","--auth-port",str(auth),"--game-port",str(game),
                  "--server-key",pin,"--provider","key","--device-key",str(keys/f"{i}.pem"),
                  "--create",name,"--empire","jinno","--walk","2,0","--walk","0,2","--stay","20"],
                  stdout=sp.PIPE,stderr=sp.STDOUT,text=True,timeout=100)
        (out/f"client-{i:03d}.log").write_text(p.stdout)
        enter=re.search(r"\[\s*(\d+\.\d+)s\] game: entered as "+name+r"\b",p.stdout)
        traffic=re.search(r"traffic: sent (\d+) bytes, received (\d+) over (\d+) connection\(s\), (\d+) resumed",p.stdout)
        return dict(i=i,ok=p.returncode==0 and bool(enter) and p.stdout.count("arrived at")>=2 and "logged out" in p.stdout and bool(traffic) and traffic[3]=="2" and traffic[4]=="1",enter_seconds=float(enter[1]) if enter else None,elapsed=time.monotonic()-t,wire_bytes=int(traffic[1])+int(traffic[2]) if traffic else None)
    with cf.ThreadPoolExecutor(max_workers=n) as pool:
        futures=[pool.submit(run,i) for i in range(n)]
        while not all(f.done() for f in futures):
            if proc.poll() is not None: raise RuntimeError("server stopped during load")
            stat=Path(f"/proc/{proc.pid}/stat").read_text().rsplit(")",1)[1].split()
            # Fields after comm start at field 3; utime/stime fields 14/15.
            status=Path(f"/proc/{proc.pid}/status").read_text()
            mem=re.search(r"^VmRSS:\s+(\d+) kB",status,re.M)
            samples.append(dict(t=time.monotonic(),cpu_ticks=int(stat[11])+int(stat[12]),rss_kib=int(mem[1]) if mem else None))
            time.sleep(.5)
        results=[f.result() for f in futures]
    valid=[r for r in results if r["ok"]]
    latency=sorted(r["enter_seconds"] for r in valid)
    import math
    report={"topology":topology,"source_groups":len(ports) if ports else 1,"scope":"short local real-client screen, includes connection/auth/creation time; not RTT or server tick latency","requested":n,"success":len(valid),"failed":n-len(valid),"enter_p95_seconds":latency[math.ceil(.95*len(latency))-1] if latency else None,"server_peak_rss_kib":max((s["rss_kib"] or 0 for s in samples),default=0),"client_wire_bytes":sum(r["wire_bytes"] or 0 for r in results),"samples":samples,"clients":results,"cpu_count":os.cpu_count(),"cpu_ticks_per_second":os.sysconf("SC_CLK_TCK")}
    (out/"result.json").write_text(json.dumps(report,indent=2))
    print(json.dumps({k:v for k,v in report.items() if k not in ("samples","clients")}),flush=True)
    assert len(valid)==n, "not all clients completed"
finally:
    for obj in relays:
        obj.shutdown()
        obj.server_close()
    proc.terminate()
    try: proc.wait(timeout=20)
    except sp.TimeoutExpired:
        proc.kill();proc.wait()
    log.close()
