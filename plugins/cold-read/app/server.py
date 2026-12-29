#!/usr/bin/env python3
"""A window where two Claudes talk, on your PC and on your phone. It runs on your own Claude Code login.

server.py --install   copy the app to a fixed folder and put an icon on the desktop
server.py --open      open the window (starts the server if needed)
server.py --remove    stop the server and delete the icon
server.py             run the server
"""
import datetime, hmac, http.client, http.server, json, os, plistlib, re, secrets, shutil, socket, socketserver, subprocess, sys, threading, time
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
HOME = HERE.parent                      # the data folder, once installed
WIN, MAC = os.name == "nt", sys.platform == "darwin"
NOWIN = 0x08000000 if WIN else 0
PORT = int(os.environ.get("COLD_READ_PORT", 47810))
IDLE = 20 * 60                          # nobody is looking: put the Claudes to sleep
APP = "Cold Read"
MODELS = ("opus", "fable", "sonnet", "haiku")
SETUPS = ("mine", "blank")

# What the voices are told. No role, no side, no character, no tone: anything more would be one more bias.
WORDS = {
    "en": {
        "topic": "Topic: {}", "free": "There is no set topic.",
        "about": "You are now talking with another Claude. {} When you use a number, a study or an event as evidence, look it up on the web instead of relying on memory."
                 " When you have nothing more to say, write [END] on the last line. The talk ends when both of you write it one after the other.",
        "mine": "From now on you are not talking with the user but with another Claude. Text that starts with \"[Other Claude]\" is that Claude. Only \"[User {}]\" is the user, who is watching."
                " Do not put the user's personal details into a web search.",
        "first": "Please speak first.", "second": "The other one spoke first.",
        "user": "[User {}] ", "watcher": "[The person watching] ", "other": "[Other Claude] ", "silence": "(The other one waits in silence.)",
        "more": "(Note: the person watching wants to hear more. Go on with something you have not covered yet.)",
        "back": "This continues a talk that was paused. \"you\" marks your own words. So far:\n\n{}\n\nPlease go on.",
        "empty": "(nothing)", "bye": "bye|goodbye|done|end|thank|agree",
    },
    "ko": {
        "topic": "주제: {}", "free": "정해진 주제는 없습니다.",
        "about": "지금부터 다른 클로드와 대화합니다. {} 수치·연구·사건을 근거로 들 때는 기억으로 적지 말고 인터넷에서 찾아 확인하고 말합니다."
                 " 더 할 말이 없으면 마지막 줄에 [END] 라고 적습니다. 둘 다 이어서 적으면 대화가 끝납니다.",
        "mine": "지금부터 대화 상대는 사용자가 아니라 다른 클로드입니다. 「[상대 클로드]」로 시작하는 글이 그쪽 말이고, 「[사용자 {}]」만 사용자의 말입니다. 사용자는 옆에서 보고 있습니다."
                " 검색어에 사용자의 개인 정보를 넣지 않습니다.",
        "first": "먼저 말을 꺼내 주세요.", "second": "상대가 먼저 말했습니다.",
        "user": "[사용자 {}] ", "watcher": "[옆에서 보던 사람의 말] ", "other": "[상대 클로드] ", "silence": "(상대가 말없이 기다린다)",
        "more": "(알림: 옆에서 보던 사람이 더 듣고 싶어 합니다. 아직 안 다룬 쪽으로 이어 갑니다.)",
        "back": "하다가 잠깐 쉰 대화를 잇습니다. 「you」가 당신이 한 말입니다. 지금까지 나눈 말입니다.\n\n{}\n\n이어서 말해 주세요.",
        "empty": "(빈칸)", "bye": "종료|마치|마칩|끝|수고|안녕히|멈추|확인했|알겠|^네",
    },
}


def config_dir():
    return Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")


def go_home():
    """Install and remove work on one fixed folder. The skill may run them, so it must not choose the place."""
    global HOME
    HOME = config_dir().resolve() / "plugins" / "data" / "cold-read-app"


def conf():
    try:
        return json.loads((HOME / "config.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save_conf(c):
    """Only this user may read it: it holds the key of the window and of the phone."""
    new = HOME / "config.json.new"
    with open(os.open(new, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
        json.dump(c, f, ensure_ascii=False, indent=1)
    os.replace(new, HOME / "config.json")


def find_claude():
    for p in (shutil.which("claude"), Path.home() / ".local/bin" / ("claude.exe" if WIN else "claude")):
        if p and Path(p).is_absolute() and Path(p).is_file():
            return str(p)
    return None


class Voice:
    """One Claude that stays on. Say something and its words come back as they are written."""

    def __init__(self, seat, web):
        c = conf()
        cmd = c.get("claude") or find_claude()
        if not cmd:
            raise OSError("Claude Code was not found.")
        room = HOME / "room"            # an empty folder, so that no project is loaded
        room.mkdir(exist_ok=True)
        quiet = HOME / "settings.json"  # with hooks on, the other Claude's words would be logged as the user's
        quiet.write_text('{"disableAllHooks": true}', encoding="utf-8")
        if seat["setup"] == "mine":     # CLAUDE.md and the output style, but no way to open files
            how = ["--tools", "WebSearch", "--allowedTools", "WebSearch", "--setting-sources", "user"]
        else:
            how = ["--system-prompt", "", "--tools", web, "--allowedTools", web, "--setting-sources", ""]
        drop = ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT", "CLAUDE_CODE_SESSION", "CLAUDE_CODE_SSE", "CLAUDE_PROJECT", "CLAUDE_PLUGIN", "AI_AGENT")
        self.p = subprocess.Popen(
            [*(cmd if isinstance(cmd, list) else [cmd]), "-p", "--verbose", "--input-format", "stream-json", "--output-format", "stream-json",
             "--include-partial-messages", *how, "--settings", str(quiet), "--strict-mcp-config", "--disable-slash-commands",
             "--no-session-persistence", "--model", seat["model"]],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, cwd=room, creationflags=NOWIN,
            env={**{k: v for k, v in os.environ.items() if not k.upper().startswith(drop)}, **({"CLAUDE_CONFIG_DIR": c["config_dir"]} if c.get("config_dir") else {})})

    def say(self, text):
        msg = {"type": "user", "message": {"role": "user", "content": text}}
        self.p.stdin.write((json.dumps(msg, ensure_ascii=False) + "\n").encode())
        self.p.stdin.flush()
        some = False
        for line in self.p.stdout:
            try:
                d = json.loads(line)
            except ValueError:
                continue
            if d.get("type") == "stream_event":
                e = d["event"]
                if e.get("type") == "content_block_start":
                    kind = e["content_block"].get("type")
                    if kind == "tool_use":
                        yield {"look": True}
                    elif kind == "text":
                        yield {"look": False, "t": "\n\n" if some else ""}
                elif e.get("type") == "content_block_delta" and e["delta"].get("type") == "text_delta":
                    some = True
                    yield {"t": e["delta"]["text"]}
            elif d.get("type") == "result":
                yield {"error": str(d.get("result") or d.get("subtype") or "error")[:300]} if d.get("is_error") else {"done": True}
                return
        yield {"error": "Claude stopped."}

    def kill(self):
        try:
            self.p.kill()
            self.p.wait(5)
        except (OSError, subprocess.TimeoutExpired):
            pass


class Talk:
    """One talk. A voice speaks only when a screen asks for the next turn, so a closed screen costs nothing."""

    def __init__(self, topic, seats, lang):
        self.id, self.topic, self.seats, self.w = secrets.token_hex(4), topic, dict(zip("ab", seats)), WORDS[lang]
        self.over, self.turn, self.log, self.wait, self.voices = False, "a", [], [], {}
        self.mark = secrets.token_hex(3)    # so that the other Claude cannot pass for the user
        about = self.w["about"].format(self.w["topic"].format(topic) if topic else self.w["free"])
        self.intro = {s: f"{self.w['mine'].format(self.mark)}\n\n{about}" if self.mine(s) else about for s in "ab"}
        self.inbox = {"a": [f"{self.intro['a']}\n\n{self.w['first']}"], "b": [f"{self.intro['b']}\n\n{self.w['second']}"]}
        self.names = {s: f"{v['model'].capitalize()} ({v['setup']})" for s, v in self.seats.items()}
        now = datetime.datetime.now()
        (HOME / "talks").mkdir(exist_ok=True)
        self.file = HOME / "talks" / f"{now:%Y-%m-%d-%H%M%S}-{self.id}.md"
        self.save(f"# {topic or '...'}\n\n{now:%Y-%m-%d %H:%M} · {self.names['a']} · {self.names['b']}\n\n")

    def mine(self, s):
        return self.seats[s]["setup"] == "mine"

    def save(self, text):
        with open(self.file, "a", encoding="utf-8", newline="\n") as f:
            f.write(text)

    def wake(self):
        for s in "ab":
            v = self.voices.get(s)
            if v and v.p.poll() is None:
                continue
            # A Claude that knows the user must not be able to send that to an address of someone's choosing, nor the one it talks with.
            self.voices[s] = Voice(self.seats[s], "WebSearch" if self.mine("a") or self.mine("b") else "WebSearch,WebFetch")
            past = [e for e in self.log if e["done"] and not e["err"]]
            if past:
                said = json.dumps([{"who": "user" if e["who"] == "user" else "you" if e["who"] == s else "other", "said": e["text"].replace(self.mark, "")} for e in past], ensure_ascii=False)
                self.inbox[s] = [f"{self.intro[s]}\n\n{self.w['back'].format(said)}"]

    def sleep(self):
        for v in self.voices.values():
            v.kill()

    def flush_user(self):
        for t in self.wait:
            self.log.append({"who": "user", "text": t, "done": True, "err": None, "look": False})
            self.save(f"**User**: {t}\n\n")
            for s in "ab":
                self.inbox[s].append((self.w["user"].format(self.mark) if self.mine(s) else self.w["watcher"]) + t)
        self.wait = []

    def user(self, text):
        self.over = False
        self.wait.append(text)
        if not self.log or self.log[-1]["done"]:
            self.flush_user()

    def more(self):
        if self.over:
            self.over = False
            for s in "ab":
                self.inbox[s].append(self.w["more"])

    def check_over(self):
        last = [e for e in self.log if not e["err"]][-4:]
        if any(e["who"] == "user" for e in last[-2:]):
            return
        bye = lambda e: len(e["text"]) < 90 and re.search(self.w["bye"], e["text"], re.I)
        self.over = len(last) > 1 and all(e.get("end") for e in last[-2:]) or len(last) == 4 and all(map(bye, last))

    def next(self, n):
        if self.log and self.log[-1]["err"] and n == len(self.log):
            self.log.pop()              # a broken turn is asked again
            n -= 1
        if self.over or n != len(self.log) or (self.log and not self.log[-1]["done"]):
            return                      # already asked, by this screen or another one
        e = {"who": self.turn, "text": "", "done": False, "err": None, "look": False}
        self.log.append(e)
        threading.Thread(target=self.speak, args=(e,), daemon=True).start()

    def speak(self, e):
        who, other, err = e["who"], "b" if e["who"] == "a" else "a", None
        try:
            with lock:
                self.wake()
                text = "\n\n".join(self.inbox[who]) or self.w["silence"]
            for ev in self.voices[who].say(text):
                e["text"] += ev.get("t", "")
                e["look"] = ev.get("look", e["look"])
                err = ev.get("error")
        except (OSError, ValueError) as x:
            err = str(x) or "Claude stopped."
        with lock:
            if err:
                if who in self.voices:
                    self.voices[who].kill()
                e["err"] = err
            else:
                said = e["text"].strip() or self.w["empty"]
                e["text"] = re.sub(r"\s*\[END\][.\s]*$", "", said) or "[END]"
                e["end"] = e["text"] != said or said == "[END]"
                self.save(f"**{self.names[who]}**: {e['text']}\n\n")
                self.inbox[who] = []
                self.inbox[other].append((self.w["other"] if self.mine(other) else "") + said.replace(self.mark, ""))
                self.turn = other
            e["done"] = True
            if not err:
                self.check_over()
                if self.wait:
                    self.over = False
                self.flush_user()


lock = threading.RLock()
now = {"talk": None, "seen": time.time(), "key": "", "phone": [], "phone_key": "", "ticket": "", "until": 0}


def addresses():
    """Where a phone can reach this computer: the home network, and Tailscale when it is on. Nothing is sent."""
    found = {}
    for name, target in (("wifi", "192.0.2.1"), ("tailscale", "100.100.100.100")):
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.connect((target, 9))
            ip = s.getsockname()[0]
            a, b = map(int, ip.split(".")[:2])
            if (a == 100 and 64 <= b < 128) == (name == "tailscale") and a not in (0, 127):
                found[name] = ip
        except OSError:
            pass
        finally:
            s.close()
    return found


def phone_info():
    if not now["phone"]:
        return {"on": False}
    import qr
    open_at = [srv.server_address[0] for srv in now["phone"]]
    links = [{"via": via, "url": f"http://{ip}:{PORT + 1}/#k={now['phone_key']}"} for via, ip in addresses().items() if ip in open_at]
    return {"on": True, "links": [{**l, "qr": qr.svg(l["url"])} for l in links]}


def phone_on(key=None, only=None):
    """Off unless asked for. Every request from the phone's side needs the key that is in the QR code."""
    if now["phone"]:
        return
    # Only on the addresses shown to the user. After a restart, only where it was open before: another network has to be opened again.
    ips = [ip for ip in addresses().values() if only is None or ip in only]
    now["phone"] = [serve(ip, PORT + 1, Phone) for ip in ips]
    if ips:
        now["phone_key"] = key or secrets.token_urlsafe(18)
        save_conf({**conf(), "phone_key": now["phone_key"], "phone_at": ips})


def phone_off():
    doors, now["phone"], now["phone_key"] = now["phone"], [], ""
    save_conf({k: v for k, v in conf().items() if k not in ("phone_key", "phone_at")})
    for srv in doors:
        threading.Thread(target=lambda s=srv: (s.shutdown(), s.server_close()), daemon=True).start()


class Handler(http.server.BaseHTTPRequestHandler):
    timeout, local = 30, True

    def log_message(self, *a):
        pass

    def send(self, data, kind="application/json", code=200):
        if not isinstance(data, bytes):
            data = json.dumps(data, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "max-age=86400" if kind == "image/png" else "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.end_headers()
        self.wfile.write(data)

    def allowed(self):
        return not self.local or self.headers.get("Host") in (f"127.0.0.1:{PORT}", f"localhost:{PORT}")

    def do_GET(self):
        path = self.path.partition("?")[0]
        if not self.allowed():
            self.send(b"", "text/plain", 403)
        elif path == "/":
            # No key in the page. The window brings a ticket that works once, the phone has the key from the QR code.
            self.send((HERE / "page.html").read_bytes().replace(b"%HERE%", b"1" if self.local else b""), "text/html; charset=utf-8")
        elif path == "/icon.png":
            self.send((HERE / "icon.png").read_bytes(), "image/png")
        elif path == "/who" and self.local:
            self.send({"app": APP, "proof": proof(now["key"], self.path.partition("?")[2][:80])})
        else:
            self.send(b"", "text/plain", 404)

    def do_POST(self):
        if self.path == "/enter" and self.local and self.allowed():
            with lock:
                ticket, now["ticket"] = now["ticket"], ""
            good = ticket and time.time() < now["until"] and hmac.compare_digest((self.headers.get("X-Ticket") or "").encode(), ticket.encode())
            return self.send({"key": now["key"]} if good else {"denied": True}, code=200 if good else 403)
        key = now["key"] if self.local else now["phone_key"]
        given = self.headers.get("X-Key") or ""
        if not self.allowed() or not key or not hmac.compare_digest(given.encode(), key.encode()):
            return self.send({"denied": True}, code=403)
        size = self.headers.get("Content-Length") or "0"
        if not size.isdigit() or int(size) > 65536:
            return self.send({}, code=413)
        try:
            b = json.loads(self.rfile.read(int(size)) or b"{}")
            assert isinstance(b, dict)
            self.answer(b)
        except (ValueError, KeyError, TypeError, AssertionError):
            self.send({}, code=400)

    def answer(self, b):
        now["seen"] = time.time()
        if self.path.startswith("/phone") or self.path in ("/quit", "/ticket"):
            if not self.local:          # only the computer itself opens or closes the door
                return self.send({}, code=403)
            with lock:
                if self.path == "/ticket":
                    now["ticket"], now["until"] = secrets.token_urlsafe(18), time.time() + 60
                    return self.send({"ticket": now["ticket"]})
                if self.path == "/quit":
                    self.send({})
                    return stop()
                try:
                    if self.path == "/phone/on":
                        phone_on()
                        if not now["phone"]:
                            return self.send({"on": False, "none": True})
                    elif self.path == "/phone/off":
                        phone_off()
                    return self.send(phone_info())
                except OSError as x:
                    return self.send({"on": False, "err": str(x)})
        if self.path == "/start":
            seats = [{"model": s["model"], "setup": s["setup"]} for s in b["seats"]]
            if len(seats) != 2 or any(s["model"] not in MODELS or s["setup"] not in SETUPS for s in seats):
                return self.send({}, code=400)
            with lock:
                if now["talk"]:
                    now["talk"].sleep()
                now["talk"] = Talk(str(b.get("topic", "")).strip(), seats, b.get("lang") if b.get("lang") in WORDS else "en")
        t = now["talk"]
        if self.path in ("/start", "/state"):
            return self.send(t and {"id": t.id, "topic": t.topic, "seats": t.seats, "log": t.log})
        if not t or b.get("id") != t.id:
            return self.send({"gone": True})
        if self.path == "/pull":
            n, at, look, end = int(b["n"]), int(b["from"]), bool(b.get("look")), time.time() + 10
            while time.time() < end:
                if now["talk"] is not t:    # another screen has moved on
                    return self.send({"gone": True})
                if n >= len(t.log):
                    return self.send({"none": True, "over": t.over})
                e = t.log[n]
                done = e["done"]
                if done or len(e["text"]) > at or (b.get("open") and e["look"] != look) or not b.get("open"):
                    return self.send({"who": e["who"], "t": e["text"][at:], "done": done, "err": e["err"], "look": e["look"]})
                time.sleep(.04)
            return self.send({"who": e["who"], "t": "", "done": False, "err": None, "look": e["look"]})
        with lock:
            if self.path == "/next":
                t.next(int(b["n"]))
            elif self.path == "/say" and str(b["text"]).strip():
                t.user(str(b["text"]).strip())
            elif self.path == "/more":
                t.more()
            elif self.path == "/stop":
                now["talk"] = None
                t.sleep()
        self.send({})


class Phone(Handler):
    local = False


class Server(http.server.ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = not WIN       # on Windows this would let two servers share a port

    def server_bind(self):
        socketserver.TCPServer.server_bind(self)    # the usual one looks up this computer's name, which can take seconds
        self.server_name, self.server_port = self.server_address[:2]


def serve(host, port, handler):
    srv = Server((host, port), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


done = threading.Event()


def stop():
    if now["talk"]:
        now["talk"].sleep()
    done.set()


def proof(key, nonce):
    return hmac.new(key.encode(), nonce.encode(), "sha256").hexdigest()


def ask(path, method="GET", timeout=2):
    c = http.client.HTTPConnection("127.0.0.1", PORT, timeout=timeout)
    try:
        c.request(method, path, "{}" if method == "POST" else None, {"X-Key": conf().get("key", "")} if method == "POST" else {})
        r = c.getresponse()
        return json.loads(r.read() or b"null") if r.status == 200 else None
    except (OSError, ValueError, http.client.HTTPException):
        return None
    finally:
        c.close()


def up():
    """Is it really our server on that port? It has to prove that it knows the key before it is sent anything."""
    key, nonce = conf().get("key"), secrets.token_hex(16)
    said = (ask(f"/who?{nonce}") or {}).get("proof") if key else None
    return isinstance(said, str) and hmac.compare_digest(said.encode(), proof(key, nonce).encode())


def run():
    c = conf()
    if not c.get("key"):
        c["key"] = secrets.token_urlsafe(18)
        save_conf(c)
    now["key"] = c["key"]
    serve("127.0.0.1", PORT, Handler)
    if c.get("phone_key"):
        try:
            phone_on(c["phone_key"], c.get("phone_at", []))
        except OSError:
            pass
    while not done.wait(30):
        if time.time() - now["seen"] > IDLE:
            with lock:
                if now["talk"]:
                    now["talk"].sleep()
                if not now["phone"]:
                    return              # opened again from the icon
    time.sleep(.3)


def quiet_python():
    w = Path(sys.executable).with_name("pythonw.exe")
    return str(w if WIN and w.is_file() else sys.executable)


def open_window():
    if not up():
        subprocess.Popen([quiet_python(), "-X", "utf8", str(HERE / "server.py")], creationflags=NOWIN, start_new_session=not WIN,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(60):
            if up():
                break
            time.sleep(.2)
        else:
            sys.exit(f"cold-read: the server did not start. Is something else using port {PORT}?")
    url = f"http://127.0.0.1:{PORT}/#t={(ask('/ticket', 'POST') or {}).get('ticket', '')}"
    if WIN:
        roots = [os.environ.get(k) for k in ("ProgramFiles(x86)", "ProgramFiles", "LocalAppData")]
        tries = [Path(r) / p for p in ("Microsoft/Edge/Application/msedge.exe", "Google/Chrome/Application/chrome.exe") for r in roots if r]
    elif MAC:
        tries = [Path(f"/Applications/{n}.app/Contents/MacOS/{n}") for n in ("Google Chrome", "Microsoft Edge")]
    else:
        tries = [Path(p) for p in map(shutil.which, ("google-chrome", "chromium", "chromium-browser", "microsoft-edge")) if p]
    mine = os.environ.get("COLD_READ_BROWSER")
    for p in [Path(mine)] if mine else tries:
        if p.is_file():
            subprocess.Popen([str(p), f"--app={url}", "--window-size=980,1000"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=not WIN)
            return
    import webbrowser
    webbrowser.open(url)


def windows_link(link, target, args, folder, icon):
    """Write a shortcut through the Unicode interface. The usual script object fails on names outside the system's own language."""
    import ctypes
    ole, ptr = ctypes.OleDLL("ole32"), ctypes.c_void_p

    def guid(s):
        g = (ctypes.c_byte * 16)()
        ole.CLSIDFromString(ctypes.c_wchar_p(s), g)
        return g

    def call(obj, slot, *a):            # a COM method by its place in the table
        table = ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(ptr))).contents
        kinds = [ctypes.c_wchar_p if isinstance(x, str) else ctypes.c_int if isinstance(x, int) else ptr for x in a]
        ctypes.WINFUNCTYPE(ctypes.HRESULT, ptr, *kinds)(table[slot])(obj, *(x if isinstance(x, (str, int)) else ctypes.cast(x, ptr) for x in a))

    ole.CoInitialize(None)
    shell, disk = ptr(), ptr()
    ole.CoCreateInstance(guid("{00021401-0000-0000-C000-000000000046}"), None, 1, guid("{000214F9-0000-0000-C000-000000000046}"), ctypes.byref(shell))
    call(shell, 9, folder)              # SetWorkingDirectory
    call(shell, 11, args)               # SetArguments
    call(shell, 17, icon, 0)            # SetIconLocation
    call(shell, 20, target)             # SetPath
    call(shell, 0, guid("{0000010B-0000-0000-C000-000000000046}"), ctypes.byref(disk))
    call(disk, 6, link, 1)              # IPersistFile.Save


def desktop():
    if WIN:
        import ctypes
        path = ctypes.create_unicode_buffer(1024)
        if ctypes.windll.shell32.SHGetFolderPathW(None, 0x10, None, 0, path) == 0 and path.value:
            return Path(path.value)     # also right when OneDrive has moved the desktop
    elif not MAC and shutil.which("xdg-user-dir"):
        p = subprocess.run(["xdg-user-dir", "DESKTOP"], capture_output=True, text=True).stdout.strip()
        if p and Path(p) != Path.home():
            return Path(p)
    return Path.home() / "Desktop"


def make_icon(app, folder):
    """Put something to double-click in the folder. Returns its path."""
    server, py = str(app / "server.py"), quiet_python()
    if WIN:
        link = folder / f"{APP}.lnk"
        windows_link(str(link), py, f'-X utf8 "{server}" --open', str(app), str(app / "icon.ico"))
        return link
    import shlex
    if MAC:
        link = folder / f"{APP}.app"
        (link / "Contents/MacOS").mkdir(parents=True, exist_ok=True)
        (link / "Contents/Resources").mkdir(exist_ok=True)
        shutil.copyfile(app / "icon.icns", link / "Contents/Resources/icon.icns")
        (link / "Contents/Info.plist").write_bytes(plistlib.dumps({
            "CFBundleName": APP, "CFBundleIdentifier": "io.github.cold-read", "CFBundleExecutable": "run", "CFBundleIconFile": "icon",
            "CFBundlePackageType": "APPL", "LSUIElement": True}))
        start = link / "Contents/MacOS/run"
        start.write_text(f"#!/bin/sh\nexec {shlex.quote(py)} -X utf8 {shlex.quote(server)} --open\n", encoding="utf-8")
        start.chmod(0o755)
        return link
    q = lambda s: '"' + re.sub(r'(["`$\\])', r"\\\1", s).replace("%", "%%") + '"'
    link = folder / "cold-read.desktop"
    link.write_text(f"[Desktop Entry]\nType=Application\nName={APP}\nExec={q(py)} -X utf8 {q(server)} --open\nIcon={app / 'icon.png'}\nTerminal=false\n", encoding="utf-8")
    link.chmod(0o755)
    if shutil.which("gio"):
        subprocess.run(["gio", "set", str(link), "metadata::trusted", "true"], stderr=subprocess.DEVNULL)
    return link


def install():
    """The plugin's own folder changes with every update, so the icon points to a copy that stays."""
    go_home()
    app = HOME / "app"
    app.mkdir(parents=True, exist_ok=True)
    if up():
        ask("/quit", "POST")
        time.sleep(1)
    for name in ("server.py", "page.html", "qr.py", "icon.png", "icon.ico", "icon.icns"):
        shutil.copyfile(HERE / name, app / name)
    claude = find_claude()
    if not claude:
        sys.exit("cold-read: the claude command was not found.")
    folder = desktop()
    folder.mkdir(parents=True, exist_ok=True)
    link = make_icon(app, folder)
    save_conf({**conf(), "claude": claude, "config_dir": os.environ.get("CLAUDE_CONFIG_DIR"), "icon": str(link)})
    print(f"cold-read: icon {link}\ncold-read: talks are saved in {HOME / 'talks'}")


def remove():
    go_home()
    c = conf()
    if up():
        ask("/quit", "POST")
    link = Path(c.get("icon") or HOME / "none")
    if link.name in (f"{APP}.lnk", "cold-read.desktop"):
        link.unlink(missing_ok=True)
    elif link.name == f"{APP}.app" and (link / "Contents/MacOS/run").is_file():
        shutil.rmtree(link)
    print(f"cold-read: the icon is gone. Your talks are still in {HOME / 'talks'}")


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if stream:
            stream.reconfigure(encoding="utf-8")
    what = sys.argv[1] if len(sys.argv) > 1 else ""
    os.chdir(Path.home())               # Windows looks for programs in the current folder first, and that may be any project
    os.umask(0o077)                     # talks and keys are for this user only
    if what == "--install":
        install()
    elif what == "--remove":
        remove()
    elif what == "--open":
        open_window()
    elif not what:
        run()
    else:
        sys.exit(__doc__)
