"""Stands in for Claude Code in the tests: writes down how it was started and answers in stream-json."""
import json, os, sys

sys.stdin.reconfigure(encoding="utf-8")
sys.stdout.reconfigure(encoding="utf-8")
with open(os.environ["FAKE_LOG"], "a", encoding="utf-8") as f:
    f.write(json.dumps({"args": sys.argv[1:], "cwd": os.getcwd(), "in_session": "CLAUDECODE" in os.environ}) + "\n")
model, turn = sys.argv[sys.argv.index("--model") + 1], 0
for line in sys.stdin:
    text = json.loads(line)["message"]["content"]
    with open(os.environ["FAKE_LOG"], "a", encoding="utf-8") as f:
        f.write(json.dumps({"model": model, "got": text}) + "\n")
    turn += 1
    say = lambda e: print(json.dumps({"type": "stream_event", "event": e}), flush=True)
    if "BREAK" in text and turn == 1:
        print(json.dumps({"type": "result", "is_error": True, "result": "usage limit reached"}), flush=True)
        continue
    say({"type": "content_block_start", "content_block": {"type": "tool_use", "name": "WebSearch"}})
    say({"type": "content_block_start", "content_block": {"type": "text"}})
    for part in (f"{model} ", f"말 {turn}", "\n[END]" if turn == 2 else ""):
        say({"type": "content_block_delta", "delta": {"type": "text_delta", "text": part}})
    print(json.dumps({"type": "result", "is_error": False, "result": ""}), flush=True)
