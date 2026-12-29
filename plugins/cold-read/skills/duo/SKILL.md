---
name: duo
description: Put two to four Claudes on one goal. Choose the model for each (Opus, Fable, Sonnet, Haiku) and whether it has your setup or is blank, and let them fill each other's gaps.
argument-hint: "[opus mine vs fable blank] [goal or question]"
disable-model-invocation: true
hooks:
  UserPromptSubmit:
    - hooks:
        - type: command
          command: 'python3 "${CLAUDE_PLUGIN_ROOT}/skills/ask/scripts/live.py" || python "${CLAUDE_PLUGIN_ROOT}/skills/ask/scripts/live.py"'
          timeout: 15
  PostToolUse:
    - matcher: 'Bash|SendMessage'
      hooks:
        - type: command
          command: 'python3 "${CLAUDE_PLUGIN_ROOT}/skills/ask/scripts/live.py" || python "${CLAUDE_PLUGIN_ROOT}/skills/ask/scripts/live.py"'
          timeout: 15
  Stop:
    - hooks:
        - type: command
          command: 'python3 "${CLAUDE_PLUGIN_ROOT}/skills/ask/scripts/live.py" || python "${CLAUDE_PLUGIN_ROOT}/skills/ask/scripts/live.py"'
          timeout: 15
allowed-tools:
  - 'Bash(python3 "${CLAUDE_PLUGIN_ROOT}/skills/ask/scripts/packet.py" *)'
  - 'Bash(python "${CLAUDE_PLUGIN_ROOT}/skills/ask/scripts/packet.py" *)'
  - 'Bash(py -3 "${CLAUDE_PLUGIN_ROOT}/skills/ask/scripts/packet.py" *)'
  - 'Bash(python3 "${CLAUDE_PLUGIN_ROOT}/skills/ask/scripts/talk.py" *)'
  - 'Bash(python "${CLAUDE_PLUGIN_ROOT}/skills/ask/scripts/talk.py" *)'
  - 'Bash(py -3 "${CLAUDE_PLUGIN_ROOT}/skills/ask/scripts/talk.py" *)'
---

The user wants several Claudes to work on one goal together. You run the conversation. You are not one of the voices, so keep your own view out of it until the end.

What the user typed: $ARGUMENTS

## 1. Fill the seats

A seat is a **model** and a **setup**.

- Model: `opus`, `fable`, `sonnet` or `haiku`.
- Setup: **mine** is the agent `cold-read:insider`, which loads the user's CLAUDE.md. **blank** is the agent `cold-read:outsider`, which does not. Their instructions are otherwise the same.

Read the seats from what the user typed, in any language and any order. "harness", "with my setup" and "하네스" mean mine. "bare", "naked", "raw" and "맨몸" mean blank. "all four" means Opus and Fable, each with both setups. The same seat may appear twice. Two to four seats are allowed.

The two pairings that matter most cross both the model and the setup, so the two voices overlap least:

- **Opus mine vs Fable blank**
- **Fable mine vs Opus blank**

If the user did not name the seats, ask with AskUserQuestion, in the user's language, before anything else:

1. Who talks: the crossed pairing that puts this session's own model on the `mine` side (first, recommended), the other crossed pairing, or both pairings at once (four seats). Say that any other mix, with Sonnet or Haiku too, can be typed under "Other".
2. How they talk: reach the goal together (recommended), debate, just for fun.

3. What to show: only the result (recommended), or every answer in this window as it comes.

Skip a question that the user already answered. "live", "show me", "watch" and "실시간" mean that every answer is shown.

If you cannot ask, take the recommended choice for all and say that you chose it. On a session that runs neither Opus nor Fable, use Opus mine vs Fable blank.

Pass the model to the Agent tool with its `model` parameter. If a model is not available on this account, say so and use the session's own model for that seat. Never swap a model silently.

## 2. State the goal

Write one sentence for the goal and one for how you will know it is reached. Use the user's words. Show both to the user and go on.

If the question depends on this project or this conversation, build the packet:

```
python3 "${CLAUDE_PLUGIN_ROOT}/skills/ask/scripts/packet.py" --session ${CLAUDE_SESSION_ID}
```

If `python3` is missing, try `python`, then `py -3`. If the question stands on its own, skip the packet and send nothing about the project.

## 3. First round: apart

If the user wants to watch, turn the live view on first:

```
python3 "${CLAUDE_PLUGIN_ROOT}/skills/ask/scripts/talk.py" --session ${CLAUDE_SESSION_ID} --live on
```

A hook then puts each answer in the window word for word, so do not repeat or sum up the answers yourself between rounds. Run it again with `--live off` when the conversation is over.

Start every seat at the same time, so that nobody sees another's answer. Give each one the same message: the goal, the question in the user's own words and language (copy it, do not translate or rephrase it), and the packet path if there is one. Nothing else.

Do not give them a role, a side, a character, an attitude, a length or a hint about what you expect. The models and setups already differ, and anything you add is your bias in their mouths. That holds for debates and for fun too. If they all agree, then they agree. The one exception is a role or side that the user asked for: pass it on in the user's words.

## 4. Next rounds: together

Continue the same agents with SendMessage. Pass on what the others said word for word, labelled only with the seat, and nothing of your own: no summary, no question that steers. If that tool is missing, start the seat again with the whole conversation so far.

Between rounds, when they name a check that only reads or reproduces, run it yourself and give the result to every seat. A result settles more than another round of argument. Ask the user before any check that changes something.

After each round, copy the conversation to a file. The script takes it from each seat's own log, so do not write or edit that file yourself:

```
python3 "${CLAUDE_PLUGIN_ROOT}/skills/ask/scripts/talk.py" --session ${CLAUDE_SESSION_ID} --out "${CLAUDE_PLUGIN_DATA}/talks" --agents AGENT_ID AGENT_ID
```

It prints where the file is. Give the user that path after the first round. Without the live view, show one short line per seat after each round: who said what new, and who changed their mind. If the script fails, say so and go on.

### When the user speaks up

The user may say something while the voices are talking. Send it to every seat right away, word for word, labelled only as the user. Do not answer in their place, soften it or explain it. If it gives a fact, it counts as one. If it is clearly for you, such as "stop" or a question about how this works, handle it yourself.

If the user says something about the topic after the conversation has ended, continue with the same seats in the same way.

Stop when one of these is true, and after four rounds at most:

- the way you said you would know the goal is reached has happened
- they give the same answer and nobody has an open objection
- a round added nothing new

## 5. Bring it back

In the user's language:

- **The answer**, or the best next step if the goal was not reached. Say plainly which of the two it is.
- **What each seat added**: what it caught that the others missed. If one seat added nothing, say so.
- **Who changed their mind**, and on what.
- **What is still open**, with the cheapest check for it. Do not smooth over a disagreement.
- The seats and models you really used, the number of rounds, and the path of the full conversation.

Only now add your own view, in one or two sentences marked as yours. For fun, skip the report, keep the best lines and give the path.

If you built a packet, delete it:

```
python3 "${CLAUDE_PLUGIN_ROOT}/skills/ask/scripts/packet.py" --clean
```
