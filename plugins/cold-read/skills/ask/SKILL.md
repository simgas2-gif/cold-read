---
name: ask
description: Get a fresh view from a blank Claude: a stuck bug, a decision, an idea, something you are studying, or just for fun. It is not told what this session thinks.
argument-hint: "[anything you want a fresh view on]"
disable-model-invocation: true
allowed-tools:
  - 'Bash(python3 "${CLAUDE_SKILL_DIR}/scripts/packet.py" *)'
  - 'Bash(python "${CLAUDE_SKILL_DIR}/scripts/packet.py" *)'
  - 'Bash(py -3 "${CLAUDE_SKILL_DIR}/scripts/packet.py" *)'
---

The user wants a view that is free of this session's assumptions, often because this session is stuck. Your own view is the thing to keep out.

The user's question: $ARGUMENTS

Which model answers: if the user named one (`opus`, `fable`, `sonnet` or `haiku`), use it and leave the name out of the question you pass on. Otherwise use a different model from this session's, because a different model has different blind spots: `fable` when this session runs on Opus, `opus` when it runs on anything else. Set it with the `model` parameter of the Agent tool. If that model is not available on this account, use this session's model and tell the user.

## 0. Which kind of question is it?

- **It depends on this project or this conversation**, such as a bug, a design decision or an idea about the user's work: follow every step.
- **It stands on its own**, such as a study question, a puzzle, a general idea, an opinion or something for fun: skip step 2. In step 3, send only the user's question, verbatim, with nothing about the project and no packet line. Leave out only words meant for you, such as "debate" or "show me where you two differ".

## 1. Seal your theory

Tell the user, in one or two sentences each, what you currently believe the cause (or the right decision) is and what you have ruled out. This stays in this conversation. It must not reach the blank reader in any form: not in its prompt, not in the packet, not as a hint about where to look.

## 2. Build the packet

Run the script. It copies the user's messages, the commands that were run with their output, and the code changes out of this session's transcript. It leaves out everything you wrote.

```
python3 "${CLAUDE_SKILL_DIR}/scripts/packet.py" --session ${CLAUDE_SESSION_ID}
```

If `python3` is missing, try `python`, then `py -3`. The script prints the path of the packet and what it holds. If it cannot run or cannot find the transcript, write `.cold-read/packet.md` yourself with only these, copied verbatim: the user's messages about the problem, the error output, the commands with their results, and the diff. Then tell the user the packet was written by hand.

Look at the packet once. If the facts the problem depends on are missing, such as an error message the user pasted long ago, rerun with a larger `--prompts` or `--commands`. Do not edit the packet to explain anything.

## 3. Ask

Start the `cold-read:blank` agent with exactly this prompt, filling in only the two slots:

> Read the packet at PACKET_PATH, then investigate this project.
> Question, in the owner's words: QUESTION

QUESTION is the user's question above, verbatim. If it is empty, use "What is causing the failure described in the packet?" Add nothing else. Wait for the answer.

If the answer starts with `BLANK: no`, tell the user what leaked in and stop. The result would not mean what it claims to. If it starts with `BLANK: partly`, name what leaked in one short clause and carry on. A `SubagentStart` hook is the usual source. The agent needs Claude Code 2.1.271 or later.

## 4. Bring it back

Give the user, in the language they have been using:

- **Where you two split**: one line. If you agree, say so plainly. Agreement between two Claudes is weak evidence, above all when both run on the same model, so do not present it as confirmation. Name the model that answered.
- **The next check**: the blank reader's cheapest check, and what each result would mean.
- **What it could not know**: any fact from this project that rules its answer out. Quote the source, such as the file, the log line or the user's message. Do not rule it out from your own theory.

If the check only reads or reproduces, run it now and report what happened. If it changes anything, ask first. When you two still disagree after the check, do not blend the answers. Offer the cheapest experiment that separates them.

For a question that is not about a failure, drop the headings above. Give the blank reader's answer, say where you differ and why, and point out what neither of you verified. For studying, show which points you both reached separately and which one of you missed. For fun, keep it fun.

If the user asks for a debate, send your best argument to the same agent, bring back its reply, and repeat up to three times. Then say who changed their mind and on what. Do not make up a compromise.

For a failure, ask once and stop. For a design decision, one more round is allowed: send the same agent the constraints it missed, each one quoted from its source with a date if it has one, and ask whether each constraint still has to hold.

If you built a packet, finish by deleting it:

```
python3 "${CLAUDE_SKILL_DIR}/scripts/packet.py" --clean
```
