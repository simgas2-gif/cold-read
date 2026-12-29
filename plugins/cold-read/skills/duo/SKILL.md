---
name: duo
description: Put two to four Claudes on one goal. Choose the model for each (Opus, Fable, Sonnet, Haiku) and whether it has your setup or is blank, and let them fill each other's gaps.
argument-hint: "[opus mine vs fable blank] [goal or question]"
disable-model-invocation: true
allowed-tools:
  - 'Bash(python3 "${CLAUDE_PLUGIN_ROOT}/skills/ask/scripts/packet.py" *)'
  - 'Bash(python "${CLAUDE_PLUGIN_ROOT}/skills/ask/scripts/packet.py" *)'
  - 'Bash(py -3 "${CLAUDE_PLUGIN_ROOT}/skills/ask/scripts/packet.py" *)'
---

The user wants several Claudes to work on one goal together. You run the conversation. You are not one of the voices, so keep your own view out of it until the end.

What the user typed: $ARGUMENTS

## 1. Fill the seats

A seat is a **model** and a **setup**.

- Model: `opus`, `fable`, `sonnet` or `haiku`.
- Setup: **mine** is the agent `cold-read:insider`, which loads the user's CLAUDE.md. **blank** is the agent `cold-read:blank`, which does not.

Read the seats from what the user typed, in any language and any order. "harness", "with my setup" and "하네스" mean mine. "bare", "naked", "raw" and "맨몸" mean blank. "all four" means Opus and Fable, each with both setups. The same seat may appear twice. Two to four seats are allowed.

The two pairings that matter most cross both the model and the setup, so the two voices overlap least:

- **Opus mine vs Fable blank**
- **Fable mine vs Opus blank**

If the user did not name the seats, ask with AskUserQuestion, in the user's language, before anything else:

1. Who talks: the crossed pairing that puts this session's own model on the `mine` side (first, recommended), the other crossed pairing, or both pairings at once (four seats). Say that any other mix, with Sonnet or Haiku too, can be typed under "Other".
2. How they talk: reach the goal together (recommended), debate, just for fun.

If you cannot ask, take the recommended choice for both and say that you chose it. On a session that runs neither Opus nor Fable, use Opus mine vs Fable blank.

Pass the model to the Agent tool with its `model` parameter. If a model is not available on this account, say so and use the session's own model for that seat. Never swap a model silently.

## 2. State the goal

Write one sentence for the goal and one for how you will know it is reached. Use the user's words. Show both to the user and go on.

If the question depends on this project or this conversation, build the packet:

```
python3 "${CLAUDE_PLUGIN_ROOT}/skills/ask/scripts/packet.py" --session ${CLAUDE_SESSION_ID}
```

If `python3` is missing, try `python`, then `py -3`. If the question stands on its own, skip the packet and send nothing about the project.

## 3. First round: apart

Start every seat at the same time, so that nobody sees another's answer. Give each one the goal, the question in the user's own words and language (copy it, do not translate or rephrase it), the packet path if there is one, and its job for this round. Tell it nothing about what you think.

When they work toward a goal, the jobs differ:

- **Wide**: "List the clearly different possibilities, including the one where the question itself is framed wrong. For each, say what we would see if it were true. Do not settle on one yet."
- **Deep**: "Take the possibility you find most likely and follow it all the way to evidence. Say exactly where it holds and where it could break."

Give Wide to Fable and Deep to Opus. With other pairings, give Wide to the first seat and Deep to the second. With four seats, use two of each and give each job to one seat with the setup and one without, where the seats allow it. If the user assigned the jobs, follow the user.

In a debate, give each seat a side if the user named sides, and otherwise let each pick its own. For fun, let them talk without jobs. If they all land on the same side in either one, ask one seat to take the other side and play it for real, so that there is something to talk about.

## 4. Next rounds: together

Continue the same agents with SendMessage. Pass on what the others said word for word, not in your own summary. If that tool is missing, start the seat again with the whole conversation so far.

- To Wide: "Here is what the deep look found. What does it miss by looking only there? Which of your possibilities are still alive, and what new one does this open?"
- To Deep: "Here are the other possibilities. Test each against the evidence. Drop it, or change your answer if it is better."

Between rounds, when they name a check that only reads or reproduces, run it yourself and give the result to every seat. A result settles more than another round of argument. Ask the user before any check that changes something.

After each round, show the user one short line per seat: who said what new, and who changed their mind.

Stop when one of these is true, and after four rounds at most:

- the way you said you would know the goal is reached has happened
- they give the same answer and nobody has an open objection
- a round added nothing new

## 5. Bring it back

In the user's language:

- **The answer**, or the best next step if the goal was not reached. Say plainly which of the two it is.
- **What each seat added**: what the wide look caught that the deep one missed, and the reverse. If one seat added nothing, say so.
- **Who changed their mind**, and on what.
- **What is still open**, with the cheapest check for it. Do not smooth over a disagreement.
- The seats and models you really used, and the number of rounds.

Only now add your own view, in one or two sentences marked as yours. For fun, skip the report and keep the best lines.

If you built a packet, delete it:

```
python3 "${CLAUDE_PLUGIN_ROOT}/skills/ask/scripts/packet.py" --clean
```
