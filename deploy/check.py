"""Is this Kuhu server safe to open on a phone?  Uses only Python itself.

    python deploy/check.py https://kuhu.example.org

It makes one test person, tries what a stranger might try, and deletes the person again.
"""
import argparse
import http.client
import io
import json
import ssl
import sys
import urllib.parse
import wave

results = []


def check(what, good, seen=""):
    results.append(bool(good))
    print(f"{'ok ' if good else 'NO '} {what}" + ("" if good else f"   ({seen})"))


class Server:
    def __init__(self, address, ca=None, connect=None):
        self.url = urllib.parse.urlsplit(address)
        self.connect = connect  # another place to connect to, for a test on this computer
        self.context = ssl.create_default_context(cafile=ca)

    def ask(self, method, path, body=None, plain=False, **headers):
        host, port = self.url.hostname, self.url.port or 443
        to = self.connect or (host, port)
        if plain:
            link = http.client.HTTPConnection(to[0], (80 if not self.connect else self.connect[2]), timeout=20)
        else:
            link = http.client.HTTPSConnection(host, port, timeout=20, context=self.context)
            if self.connect:
                import socket

                link.sock = self.context.wrap_socket(socket.create_connection(to[:2], 20), server_hostname=host)
        headers = {"Host": self.url.netloc} | {k.replace("_", "-"): v for k, v in headers.items()}
        if isinstance(body, dict):
            body, headers["Content-Type"] = json.dumps(body).encode(), "application/json"
        try:
            link.request(method, path, body, headers)
            answer = link.getresponse()
            return answer.status, answer.headers, answer.read()
        finally:
            link.close()


def sound(seconds):
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(16000)
        w.writeframes(bytes(int(seconds * 32000)))
    return out.getvalue()


def main():
    options = argparse.ArgumentParser()
    options.add_argument("address")
    options.add_argument("--ca", help="certificate authority to trust, for a test on this computer")
    options.add_argument("--connect", help="host:port:http-port to connect to instead, for a test on this computer")
    options.add_argument("--no-proxy-chain", action="store_true", help="skip the check of http, for tunnels that have no http side")
    options = options.parse_args()
    if not options.address.startswith("https://"):
        sys.exit("The address must begin with https://. Browsers give a page the microphone only over https.")
    connect = options.connect and (lambda a: (a[0], int(a[1]), int(a[2])))(options.connect.split(":"))
    server = Server(options.address, options.ca, connect)

    try:
        status, headers, _ = server.ask("GET", "/")
    except ssl.SSLError as error:
        sys.exit(f"NO  the certificate is not trusted: {error}")
    check("the certificate is trusted and the page opens", status == 200, status)
    policy = headers.get("content-security-policy", "")
    check("only Kuhu's own scripts may run", "script-src 'self'" in policy and "unsafe" not in policy, policy)
    check("browsers are told to stay on https", "max-age" in (headers.get("strict-transport-security") or ""), "is KUHU_BEHIND_PROXY=1 set?")
    check("other sites cannot frame the page", "frame-ancestors 'none'" in policy)
    check("the server's software is not named", not headers.get("server") or "cloudflare" in headers["server"], headers.get("server"))
    if not options.no_proxy_chain:
        status, headers, _ = server.ask("GET", "/", plain=True)
        check("http leads to https", status in (301, 302, 307, 308) and headers.get("location", "").startswith("https://"), status)
    check("it says that it is well", server.ask("GET", "/api/health")[0] == 200)
    for path in ("/.env", "/data/kuhu.db", "/../.env", "/%2e%2e/.env", "/app/config.py", "/docs", "/openapi.json"):
        status = server.ask("GET", path)[0]
        check(f"{path} is not given out", status in (400, 403, 404), status)
    check("records need a sign-in", server.ask("GET", "/api/me")[0] == 401)

    person = {"role": "person", "name": "Server check", "lang": "en", "agree": True}
    check("another site cannot send requests", server.ask("POST", "/api/accounts", person, Origin="https://elsewhere.example", X_Kuhu="1")[0] == 403)
    check("a request without Kuhu's own mark is refused", server.ask("POST", "/api/accounts", person)[0] == 403)
    status, headers, _ = server.ask("POST", "/api/accounts", person, Origin=options.address.rstrip("/"), X_Kuhu="1")
    cookie = headers.get("set-cookie", "")
    check("a person can start", status == 201, status)
    check("the sign-in cookie is locked (Secure, HttpOnly, SameSite=Strict)", all(word in cookie.lower() for word in ("secure", "httponly", "samesite=strict")), cookie.split(";", 1)[-1])
    signed = {"Cookie": cookie.split(";")[0], "X_Kuhu": "1"}
    try:
        _, _, body = server.ask("POST", "/api/visits", {"comfort": "fine"}, **signed)
        visit = json.loads(body)
        path = f"/api/visits/{visit['id']}/recordings?step=reading&processing=off"
        status = server.ask("POST", path + "&take=checkcheck1", sound(55), Content_Type="audio/wav", **signed)[0]
        check("a long recording gets through", status == 201, status)
        status = server.ask("POST", path + "&take=checkcheck2", sound(75), Content_Type="audio/wav", **signed)[0]
        check("one that is too long is refused", status == 413, status)
        forged = [server.ask("POST", "/api/session", {"key": "wrong"}, X_Kuhu="1", X_Forwarded_For=f"10.0.0.{i}")[0] for i in range(12)]
        check("a made-up sender address does not help guessing keys", forged[-1] == 429, forged)
    finally:
        check("the test person is deleted", server.ask("DELETE", "/api/me", **signed)[0] == 204)
    check("and can no longer sign in", server.ask("GET", "/api/me", **signed)[0] == 401)
    print(f"\n{sum(results)} of {len(results)} are fine")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
