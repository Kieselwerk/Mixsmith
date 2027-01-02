# A store for updates as on updates.kieselwerk.com, signed with a key that only the tests know. Used by test_update.py and update_package.py.
import base64, hashlib, http.server, json, threading
import update as U
SEED = hashlib.sha256(b"Testschluessel").digest()          # signing exists only here, the program can only check
def enc(p): z = pow(p[2], U._P-2, U._P); return ((p[1]*z % U._P) | ((p[0]*z % U._P) & 1) << 255).to_bytes(32, "little")
H_ = hashlib.sha512(SEED).digest(); SEC = (int.from_bytes(H_[:32], "little") & ((1 << 254)-8)) | 1 << 254; PUB = enc(U._mul(SEC, U._B))
num = lambda *b: int.from_bytes(hashlib.sha512(b"".join(b)).digest(), "little") % U._L
def sign(m): r = num(H_[32:], m); R = enc(U._mul(r, U._B)); return base64.b64encode(R+((r+num(R, PUB, m)*SEC) % U._L).to_bytes(32, "little")).decode()
STORE = {}; SEEN = []; DROP = [0]          # DROP: so many answers break off in the middle
def publish(name, version, file, body, /, size=300000, **more):
    """Puts one version into the store. Returns its description."""
    cut = [body[i:i+size] for i in range(0, len(body), size)]
    d = dict(dict(format=1, programm=name, version=version, datum="2027-01-02", notizen=["Neu: etwas"], datei=file, groesse=len(body), sha512=hashlib.sha512(body).hexdigest(),
                  teile=[dict(pfad="%s/%s.%03d" % (version, file, i), groesse=len(c), sha256=hashlib.sha256(c).hexdigest()) for i, c in enumerate(cut, 1)]), **more); raw = json.dumps(d).encode()
    STORE.clear(); STORE.update({"/%s/neueste.json" % name: raw, "/%s/neueste.json.sig" % name: sign(raw).encode()}, **{"/%s/%s/%s.%03d" % (name, version, file, i): c for i, c in enumerate(cut, 1)}); return d
class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        SEEN.append(self.path); d = STORE.get(self.path); r = self.headers.get("Range"); a = int(r[6:-1]) if r else 0
        self.send_response(404 if d is None else 206 if a else 200); d = (d or b"")[a:]; self.send_header("Content-Length", str(len(d))); self.end_headers()
        if DROP[0] and len(d) > 10000: DROP[0] -= 1; d = d[:len(d)//2]
        self.wfile.write(d)
def serve():
    """Starts the store on this computer and returns its address."""
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start(); return "http://127.0.0.1:%d" % srv.server_port
