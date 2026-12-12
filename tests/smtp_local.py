"""خادم SMTP محلي للاختبار فقط (127.0.0.1، منفذ عشوائي). لا يرسل شيئاً إلى أي مكان: يحفظ الرسائل في الذاكرة.

يدعم EHLO وSTARTTLS (بشهادة ذاتية التوقيع) وAUTH PLAIN وMAIL/RCPT/DATA، ويمكن أن:
- لا يعلن STARTTLS (لاختبار رفض الإرسال بلا تشفير)،
- يرفض مستلمين بعينهم (لاختبار استكمال ما فشل).
يسجل البايتات المتبادلة قبل التشفير، للتحقق من أن كلمة المرور لا تمر مكشوفة.
"""
import base64
import socket
import ssl
import subprocess
import threading
from pathlib import Path


def self_signed(d):
    """شهادة ذاتية التوقيع لـ 127.0.0.1 وlocalhost، صالحة يوماً واحداً."""
    d = Path(d)
    key, crt = d / "key.pem", d / "cert.pem"
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", str(key), "-out", str(crt),
                    "-days", "1", "-subj", "/CN=localhost", "-addext", "subjectAltName=DNS:localhost,IP:127.0.0.1"],
                   check=True, capture_output=True)
    return crt, key


class LocalSMTP:
    def __init__(self, cert=None, key=None, starttls=True, refuse=()):
        self.tls = None
        if starttls and cert:
            self.tls = ssl.create_default_context(ssl.Purpose.CLIENT_AUTH)
            self.tls.load_cert_chain(cert, key)
        self.refuse = {a.lower() for a in refuse}
        self.messages, self.plain_bytes, self.auth, self.errors = [], bytearray(), [], []
        self.sock = socket.socket()
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen(5)
        self.port = self.sock.getsockname()[1]
        self.alive = True
        threading.Thread(target=self._serve, daemon=True).start()

    def close(self):
        self.alive = False
        self.sock.close()

    def _serve(self):
        while self.alive:
            try:
                conn, _ = self.sock.accept()
            except OSError:
                return
            threading.Thread(target=self._session, args=(conn,), daemon=True).start()

    def _session(self, conn):
        secure, rfile = False, conn.makefile("rb")

        def say(line):
            data = (line + "\r\n").encode()
            if not secure:
                self.plain_bytes.extend(data)
            conn.sendall(data)

        try:
            say("220 localhost ESMTP iq-agews-test")
            env = {}
            while True:
                raw = rfile.readline()
                if not raw:
                    return
                if not secure:
                    self.plain_bytes.extend(raw)
                line = raw.decode("utf-8", "replace").rstrip("\r\n")
                cmd = line.split(" ", 1)[0].upper()
                if cmd in ("EHLO", "HELO"):
                    caps = ["localhost"] + (["STARTTLS"] if self.tls and not secure else []) + (["AUTH PLAIN"] if secure else []) + ["8BITMIME", "SMTPUTF8"]
                    for c in caps[:-1]:
                        say("250-" + c)
                    say("250 " + caps[-1])
                elif cmd == "STARTTLS" and self.tls and not secure:
                    say("220 ready")
                    try:
                        conn = self.tls.wrap_socket(conn, server_side=True)
                    except (ssl.SSLError, OSError) as e:      # العميل رفض الشهادة
                        self.errors.append(type(e).__name__)
                        return
                    secure, rfile, env = True, conn.makefile("rb"), {}
                elif cmd == "AUTH" and secure:
                    _, mech, b64 = (line.split(" ") + ["", ""])[:3]
                    parts = base64.b64decode(b64).split(b"\0")
                    self.auth.append((parts[1].decode(), parts[2].decode()))
                    say("235 ok")
                elif cmd == "MAIL":
                    env = {"from": line.split(":", 1)[1].split()[0].strip("<>"), "to": []}
                    say("250 ok")
                elif cmd == "RCPT":
                    to = line.split(":", 1)[1].split()[0].strip("<>")
                    if to.lower() in self.refuse:
                        say("550 no such user")
                    else:
                        env["to"].append(to)
                        say("250 ok")
                elif cmd == "DATA":
                    say("354 end with .")
                    body = bytearray()
                    while True:
                        l2 = rfile.readline()
                        if l2 in (b".\r\n", b".\n", b""):
                            break
                        body.extend(l2[1:] if l2.startswith(b"..") else l2)
                    self.messages.append({**env, "data": bytes(body), "secure": secure})
                    say("250 queued")
                elif cmd == "RSET":
                    env = {}
                    say("250 ok")
                elif cmd == "NOOP":
                    say("250 ok")
                elif cmd == "QUIT":
                    say("221 bye")
                    return
                else:
                    say("502 not implemented")
        except OSError:
            return
        finally:
            try:
                conn.close()
            except OSError:
                pass
