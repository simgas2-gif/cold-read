#!/usr/bin/env python3
"""Copy the facts of a stuck Claude Code session into a packet, and nothing the assistant wrote.

Kept: the user's messages, shell commands with their output, failures of other tools, code changes.
Left out: every assistant message, its reasoning, command descriptions, and the list of files it opened.
"""
import argparse, datetime, json, os, platform, re, shutil, subprocess, sys
from pathlib import Path

SHELLS = {"Bash", "PowerShell"}
SECRET = re.compile(
    r"(sk-[A-Za-z0-9_-]{16,}|gh[pousr]_[A-Za-z0-9]{20,}|github_pat_\w{20,}|AKIA[0-9A-Z]{16}|AIza[\w-]{30,}|xox[abprs]-[\w-]{10,}"
    r"|-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z))")
# These find where a value starts. hide() then walks to where it really ends, so length does not matter.
WORDS = r"(?:api[_-]?key|secret|token|passw(?:or)?d|pwd|credential|authorization)[\w-]{0,40}"
NAMED = re.compile(r"(?i)(?=" + WORDS + r"(?:\\?[\"'])?\s{0,200}[:=]\s{0,200}(?:(?:bearer|basic|token|digest)\s{1,200})?(?:\\?[\"'])?())")
FLAG = re.compile(r"(?i)--?" + WORDS + r"\s{1,200}[\"']?()(?!-)")
LOGIN = re.compile(r"(?i)\b[a-z][a-z0-9+.-]{0,20}://[^\s/:@]{0,200}:()")
DOTTED = re.compile(r"(?<![\w-])[\w-]+(?:\.[\w-]+){2,}")
VALUE = re.compile(r"(?:[^\s\"',;\\]|\\(?![\"']))*")
FLAG_VALUE = re.compile(r"[^\s\"']*")
PLACE = re.compile(r"[^\s/]*")
NOISE = re.compile(r"^\s*<(?:system-reminder|task-notification|local-command|command-name|command-message|bash-|cross-session)")


def hide(text):
    """Best effort: common shapes of keys and passwords, not every secret."""
    text = SECRET.sub("[hidden]", text)
    spans = []
    for m in DOTTED.finditer(text):   # signed web tokens
        at = m.group().find("eyJ")
        if at >= 0 and m.group().count(".", at) >= 2:
            spans.append((m.start() + at, m.end()))
    for rx, walk in ((NAMED, VALUE), (FLAG, FLAG_VALUE), (LOGIN, PLACE)):
        done = 0
        for m in rx.finditer(text):
            start = m.start(1)
            if start < done:   # same kind, so it would end at the same place
                continue
            stop = done = walk.match(text, start).end()
            if walk is PLACE:
                stop = text.rfind("@", start, stop)
            elif stop - start < 6:
                continue
            if stop > start:
                spans.append((start, stop))
    out, done = [], 0
    for start, stop in sorted(spans):
        if start >= done:
            out += [text[done:start], "[hidden]"]
        done = max(done, stop)
    return "".join(out) + text[done:]


def hide_all(value):
    if isinstance(value, dict):
        return {k: "[hidden]" if re.search(WORDS, str(k), re.I) and not isinstance(v, dict) else hide_all(v) for k, v in value.items()}
    if isinstance(value, list):
        return [hide_all(v) for v in value]
    return hide(value) if isinstance(value, str) else value


def cut(text, limit):
    text = hide(text).strip()   # hide first: cutting can break a key into a shape the patterns miss
    if len(text) <= limit:
        return text
    head = limit // 3
    return f"{text[:head]}\n[... {len(text) - limit} characters left out ...]\n{text[-(limit - head):]}"


def plain(content):
    if isinstance(content, str):
        return content
    return "\n".join(b.get("text", "") for b in content or [] if isinstance(b, dict) and b.get("type") == "text")


def find(session):
    if not re.fullmatch(r"[A-Za-z0-9-]{8,64}", session or ""):
        sys.exit("packet: no usable session id")
    base = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude") / "projects"
    hits = list(base.glob(f"*/{session}.jsonl"))
    if not hits:
        sys.exit(f"packet: no transcript for {session} under {base}")
    return max(hits, key=lambda p: p.stat().st_mtime)


def strip_comments(command):
    """Drop whole-line comments: they are the assistant explaining itself."""
    return "\n".join(l for l in command.splitlines() if not re.match(r"\s*#(?!!)", l)).strip()


def read(path):
    prompts, calls, order, start = [], {}, [], None
    for line in path.open(encoding="utf-8", errors="replace"):
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if row.get("isSidechain") or row.get("isMeta") or row.get("isCompactSummary"):
            continue
        content = (row.get("message") or {}).get("content")
        if row.get("type") in ("user", "assistant"):
            start = start or row.get("timestamp")
        if row.get("type") == "assistant":
            for b in content if isinstance(content, list) else []:
                if b.get("type") == "tool_use":
                    calls[b["id"]] = {"tool": b.get("name"), "input": b.get("input") or {}, "out": None, "bad": False}
                    order.append(b["id"])
        elif row.get("type") == "user":
            for b in content if isinstance(content, list) else []:
                if b.get("type") == "tool_result" and b.get("tool_use_id") in calls:
                    calls[b["tool_use_id"]].update(out=plain(b.get("content")), bad=bool(b.get("is_error")))
            text = re.sub(r"<system-reminder>[\s\S]*?</system-reminder>", "", plain(content)).strip()
            if text and not NOISE.match(text) and not text.startswith("[Request interrupted"):
                prompts.append(text)
    return prompts, [calls[i] for i in order], start


def find_git():
    """Look only in absolute PATH folders outside this project. Windows would otherwise run a git.exe the project ships."""
    here = Path.cwd().resolve()
    projects = [here] + [up for up in here.parents if (up / ".git").exists()]
    for folder in os.environ.get("PATH", "").split(os.pathsep):
        folder = Path(folder.strip('"'))
        exe = folder / ("git.exe" if os.name == "nt" else "git")
        if folder.is_absolute() and exe.is_file() and os.access(exe, os.X_OK):
            # the folder as named, the folder it leads to, and the program it leads to
            places = [Path(os.path.abspath(folder)), folder.resolve(), exe.resolve()]
            if not any(p == q or p in q.parents for p in projects for q in places):
                return str(exe)
    return None


GIT = find_git()


def git(*args):
    if not GIT:
        return ""
    r = subprocess.run([GIT, *args], capture_output=True, text=True, encoding="utf-8", errors="replace")
    return r.stdout if r.returncode == 0 else ""


def changes(start):
    if not GIT:
        return "(git was not found outside this project, so the code changes are missing here)"
    if not git("rev-parse", "--is-inside-work-tree").strip():
        return "(not a git repository)"
    base = (git("rev-list", "-1", f"--before={start}", "HEAD").strip() if start else "") or "HEAD"
    diff = git("diff", "--no-ext-diff", "--no-textconv", base, "--", ".", ":(exclude)*.md", ":(exclude)*.lock", ":(exclude)package-lock.json")
    new = git("ls-files", "--others", "--exclude-standard").strip()
    return "\n\n".join(x for x in (f"```diff\n{cut(diff, 30000)}\n```" if diff.strip() else "(no changes to tracked files)",
                                   f"New files not in git:\n{cut(new, 2000)}" if new else "") if x)


def own(folder):
    """A cloned project could ship .cold-read as a link that points somewhere else."""
    root = folder.parent.resolve()
    for p in (folder, folder / ".gitignore", folder / "packet.md"):
        if os.path.lexists(p) and p.resolve() != root / p.relative_to(folder.parent):
            sys.exit(f"packet: {p} is a link, refusing to touch it")


def write_new(path, text):
    path.unlink(missing_ok=True)
    with open(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as f:
        f.write(text)


def main():
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--session")
    ap.add_argument("--prompts", type=int, default=15, help="how many of the latest user messages to keep")
    ap.add_argument("--commands", type=int, default=40, help="how many of the latest commands to keep")
    ap.add_argument("--clean", action="store_true")
    a = ap.parse_args()
    folder = Path(git("rev-parse", "--show-toplevel").strip() or ".").resolve() / ".cold-read"
    own(folder)
    if a.clean:
        if (folder / "packet.md").is_file():
            shutil.rmtree(folder)
        print("packet: deleted")
        return
    prompts, calls, start = read(find(a.session))
    runs = [c for c in calls if c["out"] is not None and (c["tool"] in SHELLS or c["bad"]) and "packet.py" not in json.dumps(c["input"])]
    kept_p, kept_c = prompts[-a.prompts:], runs[-a.commands:]
    parts = ["# Facts from the stuck session", "",
             "Copied by a script. Nothing here was written by the assistant that is stuck, except the commands and the code changes themselves.",
             "", f"- System: {platform.platform()}", f"- Folder: {Path.cwd()}", f"- Written: {datetime.datetime.now():%Y-%m-%d %H:%M}",
             "", f"## What the owner said ({len(kept_p)} of {len(prompts)} messages, oldest first)", ""]
    for p in kept_p:
        parts += ["> " + cut(p, 4000).replace("\n", "\n> "), ""]
    parts += [f"## Commands and their output ({len(kept_c)} of {len(runs)}, oldest first)", ""]
    for c in kept_c:
        shown = strip_comments(str(c["input"].get("command", ""))) if c["tool"] in SHELLS else json.dumps(hide_all(c["input"]), ensure_ascii=False)
        parts += [f"### {c['tool']}{' (failed)' if c['bad'] else ''}", "````", cut(shown, 1500), "````", "Output:", "````",
                  cut(c["out"], 2500) or "(no output)", "````", ""]
    parts += ["## Code changed since the session began", "", changes(start), ""]
    folder.mkdir(exist_ok=True)
    write_new(folder / ".gitignore", "*\n")
    out = folder / "packet.md"
    write_new(out, hide("\n".join(parts)))
    print(f"packet: {out}\n{len(kept_p)}/{len(prompts)} user messages, {len(kept_c)}/{len(runs)} commands, {out.stat().st_size // 1024} KB")
    if not GIT:
        print("packet: WARNING git was not found outside this project, so the packet has no code changes", file=sys.stderr)


if __name__ == "__main__":
    main()
