#!/usr/bin/env python3
"""Hook of the duo skill: show what the voices said, word for word, in the main window. Off unless the session asked for it."""
import json, re, sys

sys.dont_write_bytecode = True
ROOM = 9000  # Claude Code cuts a hook message at 10,000 characters


def main():
    for stream in (sys.stdin, sys.stdout):
        stream.reconfigure(encoding="utf-8")
    event = json.load(sys.stdin)
    session = str(event.get("session_id", ""))
    if event.get("agent_id") or not re.fullmatch(r"[A-Za-z0-9-]{8,80}", session):
        return
    import packet, talk
    flag = talk.flag(session)
    if not flag.is_file():
        return
    state = json.loads(flag.read_text(encoding="utf-8") or "{}")
    since, shown = state.get("since", ""), state.setdefault("shown", {})
    new = []
    for log in (packet.find(session).with_suffix("") / "subagents").glob("agent-*.jsonl"):
        if talk.kind(log) not in talk.NAMES:
            continue
        label, said, _ = talk.seat(log)
        if label.startswith("Claude"):
            continue
        for n, (when, text) in enumerate(said):
            if n >= shown.get(log.name, 0) and when > since:
                new.append((when, log.name, n, f"── {label} ──\n{packet.hide(text.strip())}"))
    out = ""
    for when, name, n, text in sorted(new):
        if len(text) > ROOM:
            text = text[:ROOM - 80] + "\n[...] The rest is in the saved conversation."
        if out and len(out) + len(text) + 2 > ROOM:
            break  # the next event shows it
        out += ("\n\n" if out else "") + text
        shown[name] = n + 1
    if out:
        flag.write_text(json.dumps(state), encoding="utf-8")
        print(json.dumps({"systemMessage": "\n" + out}, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except (Exception, SystemExit):
        pass  # a view must never disturb the conversation
