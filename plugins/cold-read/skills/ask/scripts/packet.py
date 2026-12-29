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
    r"|eyJ[\w-]{10,}\.[\w-]{10,}\.[\w-]{5,}|-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----)")
NAMED = re.compile(r"(?i)((?:api[_-]?key|secret|token|passw(?:or)?d|authorization)[\"']?\s*[:=]\s*(?:bearer\s+)?[\"']?)([^\s\"',;]{8,})")
NOISE = re.compile(r"^\s*<(?:system-reminder|task-notification|local-command|command-name|command-message|bash-|cross-session)")


def hide(text):
    return NAMED.sub(r"\1[hidden]", SECRET.sub("[hidden]", text))


def cut(text, limit):
    text = text.strip()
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


def git(*args):
    r = subprocess.run(["git", *args], capture_output=True, text=True, encoding="utf-8", errors="replace")
    return r.stdout if r.returncode == 0 else ""


def changes(start):
    if not git("rev-parse", "--is-inside-work-tree").strip():
        return "(not a git repository)"
    base = (git("rev-list", "-1", f"--before={start}", "HEAD").strip() if start else "") or "HEAD"
    diff = git("diff", base, "--", ".", ":(exclude)*.md", ":(exclude)*.lock", ":(exclude)package-lock.json")
    new = git("ls-files", "--others", "--exclude-standard").strip()
    return "\n\n".join(x for x in (f"```diff\n{cut(diff, 30000)}\n```" if diff.strip() else "(no changes to tracked files)",
                                   f"New files not in git:\n{cut(new, 2000)}" if new else "") if x)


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
        shown = strip_comments(str(c["input"].get("command", ""))) if c["tool"] in SHELLS else json.dumps(c["input"], ensure_ascii=False)
        parts += [f"### {c['tool']}{' (failed)' if c['bad'] else ''}", "````", cut(shown, 1500), "````", "Output:", "````",
                  cut(c["out"], 2500) or "(no output)", "````", ""]
    parts += ["## Code changed since the session began", "", changes(start), ""]
    folder.mkdir(exist_ok=True)
    (folder / ".gitignore").write_text("*\n", encoding="utf-8")
    out = folder / "packet.md"
    out.write_text(hide("\n".join(parts)), encoding="utf-8")
    print(f"packet: {out}\n{len(kept_p)}/{len(prompts)} user messages, {len(kept_c)}/{len(runs)} commands, {out.stat().st_size // 1024} KB")


if __name__ == "__main__":
    main()
