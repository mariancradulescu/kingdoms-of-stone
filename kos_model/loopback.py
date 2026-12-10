"""Bounded TCP experiment on loopback only; not a public game server.

Test session tokens are provisioned in-process, never sent to real users.
No TLS, production authentication, rate limiting, AOI or live deployment.
"""
import json
import socketserver
from types import MappingProxyType
from .encounter import connect
from .combat import attack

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
            if not isinstance(body,dict) or set(body)!={"session","command","target","skill"}:
                raise ValueError("invalid intent")
            if not all(isinstance(s,str) and 0<len(s)<=128 for s in body.values()):
                raise ValueError("invalid fields")
            actor=self.server.sessions.get(body["session"])
            if actor is None:
                raise ValueError("invalid session")
            db=connect(self.server.path)
            try:
                hp,reward=attack(db,actor,body["command"],body["target"],body["skill"],self.server.clock())
            finally:
                db.close()
            self.reply({"ok":True,"hp":hp,"reward":reward})
        except (ValueError,TypeError,UnicodeError,RecursionError):
            self.reply({"ok":False,"error":"rejected intent"})
        except (TimeoutError,ConnectionError):
            return
