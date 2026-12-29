---
name: app
description: Put a desktop app on this computer where two Claudes talk live, with a page for the phone.
argument-hint: "[remove]"
disable-model-invocation: true
allowed-tools:
  - 'Bash(python3 "${CLAUDE_PLUGIN_ROOT}/app/server.py" --install)'
  - 'Bash(python "${CLAUDE_PLUGIN_ROOT}/app/server.py" --install)'
  - 'Bash(py -3 "${CLAUDE_PLUGIN_ROOT}/app/server.py" --install)'
  - 'Bash(python3 "${CLAUDE_PLUGIN_ROOT}/app/server.py" --remove)'
  - 'Bash(python "${CLAUDE_PLUGIN_ROOT}/app/server.py" --remove)'
  - 'Bash(py -3 "${CLAUDE_PLUGIN_ROOT}/app/server.py" --remove)'
---

The user wants the desktop app. What they typed: $ARGUMENTS

If they asked to remove it, run this and report what it printed:

```
python3 "${CLAUDE_PLUGIN_ROOT}/app/server.py" --remove
```

Otherwise put it on the desktop:

```
python3 "${CLAUDE_PLUGIN_ROOT}/app/server.py" --install
```

If `python3` is missing, try `python`, then `py -3`. Running it again updates the app and keeps the talks.

Then tell the user, in their language and in a few short lines:

- Where the icon is, as printed. Double-click it and the window opens. It runs on their own Claude Code login and uses their plan, and only while the window or the phone page is being watched.
- For the phone: press the phone button in the window and scan the code with the phone's camera. The phone has to be on the same Wi-Fi. With Tailscale on both devices it also works from anywhere. The computer has to be on.
- The phone page is off until they press that button. The first time, the system may ask whether to let Python accept connections: allow it for private networks only.

Do not open the window or turn on the phone page yourself.
