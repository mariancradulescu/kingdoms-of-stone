"""Bounded TCP experiment on loopback only; not a public game server.

Test session tokens are provisioned in-process, never sent to real users.
No TLS, production authentication, rate limiting, AOI or live deployment.
"""
import json
import socketserver
from types import MappingProxyType
from .encounter import connect
from .combat import attack
from .movement import move

MAX_FRAME=1024


class LocalServer(socketserver.ThreadingTCPServer):
    daemon_threads=True

    def __init__(self, path, sessions, clock):
        self.path=path
        self.sessions=MappingProxyType(dict(sessions))
        self.clock=clock
        super().__init__(("127.0.0.1",0), Handler)


class Handler(socketserver.StreamRequestHandler):
    def setup(self):
        self.request.settimeout(2)
        super().setup()

    def reply(self, body):
        self.wfile.write(json.dumps(body,separators=(",",":")).encode("utf-8")+b"\n")

    def handle(self):
        try:
            frame=self.rfile.readline(MAX_FRAME+1)
            if not frame or len(frame)>MAX_FRAME or not frame.endswith(b"\n"):
                self.reply({"ok":False,"error":"invalid frame"})
                return
            body=json.loads(frame)
            if not isinstance(body,dict):
                raise ValueError("invalid intent")
            keys=set(body)
            is_attack=keys=={"session","command","target","skill"}
            is_move=keys=={"session","command","dx","dz"}
            if not (is_attack or is_move):
                raise ValueError("invalid intent")
            names=("session","command","target","skill") if is_attack else ("session","command")
            if not all(isinstance(body[s],str) and 0<len(body[s])<=128 for s in names):
                raise ValueError("invalid fields")
            if is_move and (type(body["dx"]) is not int or type(body["dz"]) is not int):
                raise ValueError("invalid displacement")
            actor=self.server.sessions.get(body["session"])
            if actor is None:
                raise ValueError("invalid session")
            db=connect(self.server.path)
            try:
                tick=self.server.clock()
                if is_attack:
                    hp,reward=attack(db,actor,body["command"],body["target"],body["skill"],tick)
                    result={"ok":True,"hp":hp,"reward":reward}
                else:
                    x,z=move(db,actor,body["command"],body["dx"],body["dz"],tick)
                    result={"ok":True,"x":x,"z":z}
            finally:
                db.close()
            self.reply(result)
        except (ValueError,TypeError,UnicodeError,RecursionError):
            self.reply({"ok":False,"error":"rejected intent"})
        except (TimeoutError,ConnectionError):
            return
