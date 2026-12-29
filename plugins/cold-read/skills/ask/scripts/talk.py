#!/usr/bin/env python3
"""Write a duo conversation to a file, copied from the voices' own logs so that nobody retells it."""
import argparse, json, os, re, sys
from datetime import datetime, timezone
from pathlib import Path

sys.dont_write_bytecode = True
import packet

NAMES = {"insider": "mine", "outsider": "blank"}


MID = re.compile(r"\AThe coordinator sent a message while you were working:\n(.*?)(?:\n\nAddress this before completing your current task\.)?\Z", re.S)


def incoming(r):
    """The text of a message sent to this voice, also when it came in the middle of its work."""
    if r.get("type") == "attachment":
        a = r.get("attachment") or {}
        return packet.plain(a.get("prompt")).strip() if a.get("type") == "queued_command" else ""
    if r.get("type") != "user":
        return ""
    if r.get("isMeta") and (r.get("origin") or {}).get("kind") != "coordinator":
        return ""
    text = packet.plain((r.get("message") or {}).get("content")).strip()
    m = MID.match(text)
    return m.group(1).strip() if m else text


def rows(path):
    for line in path.open(encoding="utf-8", errors="replace"):
        try:
            yield json.loads(line)
        except ValueError:
            continue


def store(name):
    # Fixed here on purpose: the skill may run this script without asking, so it must not choose where to write.
    # (A skill's hook is not told the plugin's data folder either.)
    return Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude") / "plugins" / "data" / f"cold-read-{name}"


def flag(session):
    return store("live") / session


def kind(path):
    meta = path.with_suffix(".meta.json")
    return str(json.loads(meta.read_text(encoding="utf-8")).get("agentType", "")).split(":")[-1] if meta.is_file() else ""


def seat(path):
    """Return (label, what it said, what it was given). Each entry is (time, text)."""
    said, given, model, last = [], [], "", None
    for r in rows(path):
        m = r.get("message") or {}
        content = m.get("content")
        if r.get("type") == "assistant":
            model = m.get("model") or model
            for b in content if isinstance(content, list) else []:
                if b.get("type") == "text" and b["text"].strip():
                    last = (r.get("timestamp", ""), b["text"])
                elif b.get("type") == "tool_use" and b.get("name") == "SubagentHandback":
                    said.append((r.get("timestamp", ""), str((b.get("input") or {}).get("message", ""))))
                    last = None
        else:
            text = incoming(r)
            if text:
                if last:
                    said.append(last)
                last = None
                given.append((r.get("timestamp", ""), text))
    if last:
        said.append(last)
    who = kind(path)
    family = next((f.capitalize() for f in ("opus", "fable", "sonnet", "haiku") if f in model), model or "Claude")
    return f"{family} ({NAMES.get(who, who or '?')})", said, given


def main():
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    os.umask(0o077)  # what is said here is for this user only
    ap = argparse.ArgumentParser()
    ap.add_argument("--session", required=True)
    ap.add_argument("--agents", nargs="+", default=[], help="agent ids of the seats")
    ap.add_argument("--live", choices=("on", "off"), help="show each answer in the Claude Code window as it comes")
    a = ap.parse_args()
    if a.live:
        if not re.fullmatch(r"[A-Za-z0-9-]{8,80}", a.session):
            sys.exit("talk: that is not a session id")
        switch = flag(a.session)
        if a.live == "on":
            switch.parent.mkdir(parents=True, exist_ok=True)
            switch.write_text(json.dumps({"since": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")}), encoding="utf-8")
        else:
            switch.unlink(missing_ok=True)
        print(f"talk: live view {a.live}")
        return
    if not a.agents:
        sys.exit("talk: --agents is missing")
    if not all(re.fullmatch(r"[A-Za-z0-9_-]{4,80}", i) for i in a.agents):
        sys.exit("talk: that is not an agent id")
    folder = packet.find(a.session).with_suffix("") / "subagents"
    logs = [folder / f"agent-{i}.jsonl" for i in a.agents]
    missing = [p.name for p in logs if not p.is_file()]
    if missing:
        sys.exit(f"talk: no log for {', '.join(missing)} in {folder}")
    seats = [seat(p) for p in logs]
    labels = [s[0] for s in seats]
    labels = [f"{l} {labels[:i + 1].count(l)}" if labels.count(l) > 1 else l for i, l in enumerate(labels)]
    lines = sorted((t, l, text) for l, (_, said, _) in zip(labels, seats) for t, text in said)
    # A later message that every voice got word for word, such as the user stepping in, belongs in the talk too.
    later = [{text: t for t, text in reversed(given[1:])} for _, _, given in seats]
    shared = [(min(g[text] for g in later), "Sent to everyone", text) for text in later[0] if all(text in g for g in later)]
    turns = len(lines)
    lines = sorted(lines + shared)
    parts = [f"# {' · '.join(labels)}", "", "Copied by a script from each voice's own log.", ""]
    for _, label, text in lines:
        parts += [f"## {label}", "", text.strip(), ""]
    parts += ["---", "", "# What each voice was given", "", "Here you can see whether anything was added besides the question, the facts and the others' words.", ""]
    for label, (_, _, given) in zip(labels, seats):
        for n, (_, text) in enumerate(given, 1):
            parts += [f"## {label}, message {n}", "", *("> " + l for l in text.splitlines()), ""]
    out = store("talks")
    out.mkdir(parents=True, exist_ok=True)
    file = out / f"talk-{a.agents[0]}.md"
    packet.write_new(file, packet.hide("\n".join(parts)))
    print(f"talk: {file}\n{turns} turns, {len(seats)} voices")


if __name__ == "__main__":
    main()
