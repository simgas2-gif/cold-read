import json, os, secrets, subprocess, sys, tempfile, time, unittest
from pathlib import Path

SCRIPT = Path(__file__).parent.parent / "plugins/cold-read/skills/ask/scripts/packet.py"
sys.path.insert(0, str(SCRIPT.parent))
sys.dont_write_bytecode = True
import packet

SID = "11111111-2222-3333-4444-555555555555"
V = "zq" + secrets.token_hex(12)   # made fresh on every run


def row(kind, content, **more):
    return json.dumps({"type": kind, "timestamp": "2026-01-01T00:00:00Z", "message": {"role": kind, "content": content}, **more})


class Hide(unittest.TestCase):
    def test_shapes(self):
        block = "RSA PRIVATE KEY"
        for shape in ("SECRET_KEY=%s", 'aws_secret_access_key = "%s"', "Authorization: Basic %s", '{\\"password\\": \\"%s\\"}',
                      "postgres://bob:%s@db/x", "tool --token %s", "ghp_%s", f"-----BEGIN {block}-----\n%s"):
            self.assertNotIn(V, packet.hide(shape % V), shape)

    def test_awkward_passwords(self):
        for shape in ("password=ab\\%s", 'password="ab\\cd\\%s"', "postgres://bob:p@ss@%s@db/x"):
            self.assertNotIn(V, packet.hide(shape % V), shape)
        for gap in ("\\n", "\\r\\n", "\n", "&", " "):
            self.assertNotIn(V, packet.hide(f"token=abcdefgh{gap}secret: {V}{gap}end"), repr(gap))
        self.assertIn("@db/x", packet.hide("postgres://bob:p@ss@db/x"))

    def test_ordinary_text_survives(self):
        for text in ("the token expired yesterday", "http://localhost:8080/path", "KeyError: 'secret'", "git log --oneline -5"):
            self.assertEqual(packet.hide(text), text)

    def test_long_values_and_wide_gaps(self):
        long = "k" * 12000 + V
        for text in (f"token={long}", f"--token {long}", f"redis://bob:{long}@host/0", "Password" + " " * 60 + ": " + V,
                     f'--token-header "Authorization: Bearer {V}"', f"--token abcdefgh password: {V}"):
            self.assertNotIn(V, packet.hide(text), text[:30])

    def test_values_that_touch(self):
        jwt = "eyJ" + "a" * 20 + "." + "b" * 20 + "." + V
        for text in (f"--password ab,cd;{V}", f"DB_SECRET=redis://bob:ab,cd;{V}@host/0", f"password =\ntoken = {V}",
                     f"\\n{jwt}", f"%3D{jwt}", f"x_{jwt}", f"v1.{jwt}", f"session.{jwt}", f"a.b.{jwt}", f"secret=short token={V}"):
            self.assertNotIn(V, packet.hide(text), text[:30])
        self.assertEqual(packet.hide("see docs.example-site-name.organization"), "see docs.example-site-name.organization")

    def test_long_lines_stay_fast(self):
        for text in ("token-" * 20000, " a=b " * 50000, "x" * 300000, "secret=" * 20000, "a://b:" * 20000, "eyJ" * 100000, "token= " * 40000, "a:b@" * 50000, "--token " * 40000, "abc." * 80000):
            begin = time.monotonic()
            packet.hide(text)
            self.assertLess(time.monotonic() - begin, 5, text[:12])

    def test_hidden_before_cut(self):
        for pad in range(60):
            self.assertNotIn(V[-8:], packet.cut("a " * (180 + pad) + "ghp_" + V + " b" * 400, 1000))

    def test_tool_input(self):
        self.assertNotIn(V, json.dumps(packet.hide_all({"password": V, "a": [{"apiKey": V}]})))
        self.assertEqual(packet.hide_all({"pwd": "ab1", "secret": 1234, "tokens": ["x"], "credentials": {"user": "u", "value": "v"}, "path": "a.py"}),
                         {"pwd": "[hidden]", "secret": "[hidden]", "tokens": "[hidden]", "credentials": "[hidden]", "path": "a.py"})


class Run(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name).resolve()
        self.repo, self.conf = base / "repo", base / "conf"
        self.repo.mkdir()
        (self.conf / "projects/x").mkdir(parents=True)
        subprocess.run(["git", "init", "-q"], cwd=self.repo, check=True)
        (self.conf / f"projects/x/{SID}.jsonl").write_text("\n".join([
            row("user", "OWNER_WORDS it prints 3"),
            row("assistant", [{"type": "text", "text": "THEORY_TEXT"}, {"type": "thinking", "thinking": "THEORY_THINKING"},
                              {"type": "tool_use", "id": "t1", "name": "Bash",
                               "input": {"command": "# THEORY_COMMENT\npython a.py", "description": "THEORY_DESCRIPTION"}}]),
            row("user", [{"type": "tool_result", "tool_use_id": "t1", "content": "OUTPUT_LINE", "is_error": False}]),
            row("user", "THEORY_SUMMARY", isCompactSummary=True)]), encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def run_it(self, *args, **env):
        return subprocess.run([sys.executable, str(SCRIPT), *args], cwd=self.repo, capture_output=True, text=True, encoding="utf-8",
                              env={**os.environ, "CLAUDE_CONFIG_DIR": str(self.conf), **env})

    def test_facts_in_theory_out(self):
        r = self.run_it("--session", SID)
        self.assertEqual(r.returncode, 0, r.stderr)
        text = (self.repo / ".cold-read/packet.md").read_text(encoding="utf-8")
        for word in ("OWNER_WORDS", "python a.py", "OUTPUT_LINE"):
            self.assertIn(word, text)
        self.assertNotIn("THEORY_", text)
        status = subprocess.run(["git", "status", "--short"], cwd=self.repo, capture_output=True, text=True).stdout
        self.assertEqual(status, "")
        self.assertEqual(self.run_it("--clean").returncode, 0)
        self.assertFalse((self.repo / ".cold-read").exists())

    def test_talk_is_copied_word_for_word(self):
        logs = self.conf / f"projects/x/{SID}/subagents"
        logs.mkdir(parents=True)
        back = lambda text: row("assistant", [{"type": "tool_use", "id": "h", "name": "SubagentHandback", "input": {"message": text}}])
        plain = json.loads(row("assistant", [{"type": "text", "text": "FABLE_ONE"}], timestamp="2026-01-01T00:00:02Z"))
        plain["message"]["model"] = "claude-fable-5-2"
        (logs / "agent-aaaa1.jsonl").write_text("\n".join([row("user", "QUESTION"), json.dumps({"type": "attachment", "attachment": {"type": "queued_command", "prompt": "USER_SAYS"}}), json.dumps(plain)]), encoding="utf-8")
        (logs / "agent-aaaa1.meta.json").write_text('{"agentType": "cold-read:outsider"}')
        (logs / "agent-bbbb2.jsonl").write_text("\n".join([row("user", "QUESTION"), back("OPUS_ONE"), row("user", "The coordinator sent a message while you were working:\nUSER_SAYS\n\nAddress this before completing your current task.", isMeta=True, origin={"kind": "coordinator"}), row("user", "HIDDEN_NOTE", isMeta=True), row("user", "FABLE_ONE"), back(f"OPUS_TWO token={V}")]), encoding="utf-8")
        out = self.repo.parent / "talks"
        run = lambda *ids: subprocess.run([sys.executable, str(SCRIPT.parent / "talk.py"), "--session", SID, "--out", str(out), "--agents", *ids],
                                          cwd=self.repo, capture_output=True, text=True, encoding="utf-8", env={**os.environ, "CLAUDE_CONFIG_DIR": str(self.conf)})
        for _ in range(2):
            self.assertEqual(run("aaaa1", "bbbb2").returncode, 0)
        text = (out / "talk-aaaa1.md").read_text(encoding="utf-8")
        said, given = text.split("# What each voice was given")
        for word in ("OPUS_ONE", "OPUS_TWO", "FABLE_ONE", "Fable (blank)"):
            self.assertEqual(said.count(word), 1 if word[-1] != ")" else 2, word)
        self.assertEqual((given.count("QUESTION"), said.count("USER_SAYS"), given.count("USER_SAYS")), (2, 1, 2))
        self.assertNotIn("HIDDEN_NOTE", text)
        self.assertNotIn(V, text)
        # The live view shows each answer once, in the main window only, and only after it was turned on.
        env = {**os.environ, "CLAUDE_CONFIG_DIR": str(self.conf)}
        tool = lambda name, *args, **event: subprocess.run([sys.executable, str(SCRIPT.parent / name), *args], input=json.dumps(event), env=env, capture_output=True, text=True, encoding="utf-8").stdout
        self.assertEqual(tool("live.py", session_id=SID), "")
        tool("talk.py", "--session", SID, "--live", "on")
        switch = self.conf / "plugins/data/cold-read-live" / SID
        self.assertIn("since", switch.read_text())
        switch.write_text("{}")
        self.assertEqual(tool("live.py", session_id=SID, agent_id="x"), "")
        seen = json.loads(tool("live.py", session_id=SID))["systemMessage"]
        self.assertTrue(all(w in seen for w in ("Fable (blank)", "FABLE_ONE")))
        self.assertNotIn(V, seen)
        self.assertEqual(tool("live.py", session_id=SID), "")
        tool("talk.py", "--session", SID, "--live", "off")
        self.assertFalse(switch.exists())
        self.assertNotEqual(run("../aaaa1").returncode, 0)
        self.assertNotEqual(run("cccc3").returncode, 0)

    def test_refuses_link(self):
        target = self.repo.parent / "elsewhere"
        target.mkdir()
        (target / "packet.md").write_text("keep me")
        link = self.repo / ".cold-read"
        if os.name == "nt":
            subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(target)], check=True, capture_output=True)
        else:
            link.symlink_to(target)
        for args in (("--session", SID), ("--clean",)):
            self.assertNotEqual(self.run_it(*args).returncode, 0)
        self.assertEqual((target / "packet.md").read_text(), "keep me")

    def test_ignores_link_inside_the_project(self):
        real = Path(packet.GIT).parent
        link = self.repo / "tools"
        if os.name == "nt":
            subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(real)], check=True, capture_output=True)
        else:
            link.symlink_to(real)
        code = "import sys; sys.dont_write_bytecode = True; sys.path.insert(0, sys.argv[1]); import packet; print(packet.GIT)"
        r = subprocess.run([sys.executable, "-c", code, str(SCRIPT.parent)], cwd=self.repo, capture_output=True, text=True,
                           env={**os.environ, "PATH": str(link)})
        self.assertEqual(r.stdout.strip(), "None", r.stderr)

    def test_says_when_git_is_missing(self):
        r = self.run_it("--session", SID, PATH=str(self.conf))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("WARNING", r.stderr)
        self.assertIn("code changes are missing", (self.repo / ".cold-read/packet.md").read_text(encoding="utf-8"))

    def test_ignores_git_inside_the_project(self):
        (self.repo / "note.txt").write_text("x")
        fake = self.repo / ("git.exe" if os.name == "nt" else "git")
        fake.write_bytes(b"not a program")
        fake.chmod(0o755)
        r = self.run_it("--session", SID, PATH=os.pathsep.join([".", str(self.repo), os.environ["PATH"]]))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("note.txt", (self.repo / ".cold-read/packet.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
