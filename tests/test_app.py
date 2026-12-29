import hmac, http.client, json, os, shutil, socket, subprocess, sys, tempfile, time, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP = ROOT / "plugins/cold-read/app"
SEATS = [{"model": "opus", "setup": "mine"}, {"model": "fable", "setup": "blank"}]


def free_port():
    while True:
        with socket.socket() as a, socket.socket() as b:
            a.bind(("127.0.0.1", 0))
            port = a.getsockname()[1]
            try:
                b.bind(("127.0.0.1", port + 1))
                return port
            except OSError:
                continue


class App(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.home = self.tmp / "한글 폴더"
        (self.home / "app").mkdir(parents=True)
        for name in ("server.py", "page.html", "qr.py", "icon.png"):
            (self.home / "app" / name).write_bytes((APP / name).read_bytes())
        self.fake = self.home / "fake.jsonl"
        (self.home / "config.json").write_text(json.dumps({"key": "KEY", "claude": [sys.executable, str(ROOT / "tests/fake_claude.py")]}), encoding="utf-8")
        self.port = free_port()
        self.start()

    def start(self):
        env = {**os.environ, "COLD_READ_PORT": str(self.port), "FAKE_LOG": str(self.fake), "CLAUDECODE": "1"}
        self.srv = subprocess.Popen([sys.executable, "-X", "utf8", str(self.home / "app/server.py")], env=env)
        self.addCleanup(self.stop, self.srv)
        for _ in range(100):
            try:
                socket.create_connection(("127.0.0.1", self.port), 1).close()
                return
            except OSError:
                time.sleep(.1)
        self.fail("the server did not start")

    @staticmethod
    def stop(p):
        p.kill()
        p.wait()

    def call(self, path, body=None, key="KEY", port=None, method="POST", ip="127.0.0.1", **headers):
        c = http.client.HTTPConnection(ip, port or self.port, timeout=15)
        c.request(method, path, json.dumps(body or {}) if method == "POST" else None, {"X-Key": key, **headers})
        r = c.getresponse()
        data = r.read()
        c.close()
        return r.status, (json.loads(data) if r.headers["Content-Type"] == "application/json" else data)

    def turn(self, t, n):
        self.call("/next", {"id": t["id"], "n": n})
        got = ""
        for _ in range(200):
            _, r = self.call("/pull", {"id": t["id"], "n": n, "from": len(got), "open": 1})
            got += r.get("t", "")
            if r.get("done") or r.get("none"):
                return got, r
        self.fail("no answer")

    def seen(self):
        return [json.loads(line) for line in self.fake.read_text(encoding="utf-8").splitlines()]

    def test_talk(self):
        _, t = self.call("/start", {"topic": "주제 하나", "seats": SEATS, "lang": "ko"})
        self.assertEqual(self.turn(t, 0)[0], "opus 말 1")
        self.call("/say", {"id": t["id"], "text": "끼어든 말"})
        self.assertEqual(self.call("/pull", {"id": t["id"], "n": 1, "from": 0, "open": 1})[1]["who"], "user")
        self.assertEqual(self.turn(t, 2)[0], "fable 말 1")
        self.turn(t, 3)
        self.turn(t, 4)
        self.assertTrue(self.call("/pull", {"id": t["id"], "n": 5, "from": 0})[1]["over"])
        started = {s["args"][s["args"].index("--model") + 1]: s for s in self.seen() if "args" in s}
        # The seat with the setup loads the user's settings; the blank one loads none. Neither can open files or leak through an address.
        self.assertIn("user", started["opus"]["args"])
        self.assertEqual(started["fable"]["args"][started["fable"]["args"].index("--setting-sources") + 1], "")
        for s in started.values():
            self.assertEqual(s["args"][s["args"].index("--tools") + 1], "WebSearch")
            self.assertFalse(s["in_session"])
            self.assertEqual(Path(s["cwd"]).name, "room")
        got = [s for s in self.seen() if "got" in s]
        second = next(s["got"] for s in got if s["model"] == "fable")
        self.assertIn("opus 말 1", second)
        self.assertIn("끼어든 말", second)
        if os.name != "nt":
            for p in (self.home / "talks").glob("*.md"):
                self.assertEqual(p.stat().st_mode & 0o77, 0)
        saved = next((self.home / "talks").glob("*.md")).read_text(encoding="utf-8")
        for w in ("주제 하나", "Opus (mine)", "Fable (blank)", "끼어든 말", "fable 말 2"):
            self.assertIn(w, saved)
        self.assertNotIn("[END]", saved)

    def test_broken_turn_can_be_asked_again(self):
        _, t = self.call("/start", {"topic": "BREAK", "seats": SEATS})
        self.assertIn("limit", self.turn(t, 0)[1]["err"])
        self.call("/next", {"id": t["id"], "n": 1})
        self.assertEqual(self.call("/state")[1]["log"][0]["err"], None)

    def test_doors(self):
        self.assertEqual(self.call("/state", key="wrong")[0], 403)
        self.assertEqual(self.call("/state", key="")[0], 403)
        self.assertEqual(self.call("/", method="GET", Host="evil.example")[0], 403)
        self.assertEqual(self.call("/state", Host="evil.example")[0], 403)
        self.assertNotIn(b"KEY'", self.call("/", method="GET")[1].replace(b"X-Key", b""))
        proof = hmac.new(b"KEY", b"abc", "sha256").hexdigest()
        self.assertEqual(self.call("/who?abc", method="GET", key="")[1]["proof"], proof)
        # The window's ticket works once, and only on this computer's own door.
        ticket = self.call("/ticket")[1]["ticket"]
        self.assertEqual(self.call("/enter", key="", **{"X-Ticket": "wrong"})[0], 403)
        self.assertEqual(self.call("/enter", key="", **{"X-Ticket": ticket})[0], 403)
        ticket = self.call("/ticket")[1]["ticket"]
        self.assertEqual(self.call("/enter", key="", **{"X-Ticket": ticket})[1], {"key": "KEY"})
        self.assertEqual(self.call("/enter", key="", **{"X-Ticket": ticket})[0], 403)
        self.assertEqual(self.call("/enter", key="", **{"X-Ticket": ""})[0], 403)
        if os.name != "nt":
            self.call("/phone/off")             # writes the settings again
            self.assertEqual((self.home / "config.json").stat().st_mode & 0o77, 0)
        self.assertEqual(self.call("/start", {"seats": [{"model": "x", "setup": "mine"}] * 2})[0], 400)
        phone = self.port + 1
        with self.assertRaises(OSError):
            self.call("/state", port=phone)
        d = self.call("/phone/on")[1]
        if d.get("none"):
            self.skipTest("this machine has no network address")
        self.assertTrue(d["on"])
        ip = json.loads((self.home / "config.json").read_text(encoding="utf-8"))["phone_at"][0]
        with self.assertRaises(OSError):
            self.call("/state", port=phone)     # open on the shown addresses only
        for link in d["links"]:
            self.assertIn("<svg", link["qr"])
        key = json.loads((self.home / "config.json").read_text(encoding="utf-8"))["phone_key"]
        page = self.call("/", port=phone, method="GET", ip=ip)[1]
        self.assertEqual(self.call("/enter", port=phone, key="", ip=ip, **{"X-Ticket": "x"})[0], 403)
        self.assertNotIn(key.encode(), page)
        self.assertEqual(self.call("/state", port=phone, ip=ip)[0], 403)
        self.assertEqual(self.call("/state", port=phone, key=key, ip=ip)[0], 200)
        for path in ("/phone", "/phone/off", "/quit", "/ticket"):
            self.assertEqual(self.call(path, port=phone, key=key, ip=ip)[0], 403)
        # It stays open for the phone after a restart, and closing it makes the old code useless.
        self.stop(self.srv)
        self.start()
        self.assertEqual(self.call("/state", port=phone, key=key, ip=ip)[0], 200)
        self.assertFalse(self.call("/phone/off")[1]["on"])
        time.sleep(.8)
        with self.assertRaises(OSError):
            self.call("/state", port=phone, key=key, ip=ip)
        self.assertTrue(self.call("/phone/on")[1]["on"])
        self.assertEqual(self.call("/state", port=phone, key=key, ip=ip)[0], 403)

    def test_another_screen_moves_on(self):
        _, t = self.call("/start", {"topic": "x", "seats": SEATS})
        self.turn(t, 0)
        self.call("/stop", {"id": t["id"]})
        self.assertTrue(self.call("/pull", {"id": t["id"], "n": 1, "from": 0})[1]["gone"])

    @unittest.skipIf(os.name == "nt", "a script cannot stand in for a browser here")
    def test_open_starts_the_server(self):
        self.stop(self.srv)
        note, stub = self.home / "opened", self.home / "browser"
        stub.write_text(f'#!/bin/sh\necho "$1" > "{note}"\n', encoding="utf-8")
        stub.chmod(0o755)
        env = {**os.environ, "COLD_READ_PORT": str(self.port), "COLD_READ_BROWSER": str(stub)}
        subprocess.run([sys.executable, "-X", "utf8", str(self.home / "app/server.py"), "--open"], env=env, check=True, timeout=30)
        time.sleep(1)
        self.assertIn(str(self.port), note.read_text(encoding="utf-8"))
        self.assertEqual(self.call("/state")[0], 200)
        self.call("/quit")

    def test_icon(self):
        sys.path.insert(0, str(APP))
        sys.dont_write_bytecode = True
        import server
        folder = self.tmp / "바탕 화면"
        folder.mkdir()
        app = self.home / "app"
        for name in ("icon.ico", "icon.icns"):
            (app / name).write_bytes((APP / name).read_bytes())
        link = server.make_icon(app, folder)
        self.assertTrue(link.exists())
        if os.name == "nt":
            raw = link.read_bytes()
            for part in (str(app / "server.py"), "--open", str(app / "icon.ico")):
                self.assertIn(part.encode("utf-16-le"), raw)
        elif sys.platform == "darwin":
            subprocess.run(["plutil", "-lint", str(link / "Contents/Info.plist")], check=True, stdout=subprocess.DEVNULL)
            subprocess.run(["sh", "-n", str(link / "Contents/MacOS/run")], check=True)
        else:
            self.assertIn(str(app / "server.py"), link.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
