# cold-read

[한국어](README.ko.md)

Your Claude Code knows your project, your rules and your habits. A blank Claude knows none of that, so it is almost a different tool. This plugin lets the first one ask the second, right inside Claude Code, without telling it what the first one thinks.

## What to use it for

| | Try |
|---|---|
| **Getting unstuck** | `/cold-read:ask why does the second customer get the first customer's items?` |
| **Solving problems** | `/cold-read:ask find the flaw in this plan before I start` |
| **Insight** | `/cold-read:ask what would an outsider find strange about this project?` |
| **Studying** | `/cold-read:ask why is the sky blue, and not violet?` |
| **Fun** | `/cold-read:ask debate: is a hot dog a sandwich?` |

Start it when you take a break and read the answer when you come back. Say "debate" and the two go back and forth up to three times.

We measured only the bug use. The results are [below](#does-it-work). The rest is for you to try.

## Why

When you ask a stuck session to brief a helper, you depend on its summary. It can leave out the line that matters or build its theory into the question. For questions about your project, a script picks what to pass on, not the stuck session:

| Passed on | Kept back |
|---|---|
| Your messages, word for word | Everything the assistant wrote |
| Commands and their output | Its reasoning and command descriptions |
| Failed tool calls | The list of files it chose to read |
| The code diff since the session began | Changed `.md` files, which often hold notes |

A question that stands on its own, such as a study question or a debate, is sent alone. Nothing from your project goes with it.

The second Claude is a subagent with `omitClaudeMd: true`, so your `CLAUDE.md` is not loaded for it. It starts by reporting what reached it besides the question. If project instructions leaked in, the run stops.

For a bug, you get back where the two disagree, the cheapest check that would settle it, and any project fact that rules the new answer out.

## Install

```
/plugin marketplace add simgas2-gif/cold-read
/plugin install cold-read@cold-read
```

You need Claude Code 2.1.271 or later and Python 3.9 or later. It runs on your own Claude Code login. There is no server and no extra key.

## Does it work?

We tried it on ten real bugs from our own projects. Each one had already cost at least one wrong diagnosis or failed fix (seven had two or more), and each had a known cause from the fix that finally worked. The helper got the code as it was just before that fix, plus the symptom and what had been tried. It could only read. One attempt each, Claude Opus 5.6, graded blind against the known cause.

| Helper | Told the old wrong theory? | Right cause named first |
|---|---|---|
| This plugin | no | 9 of 10 |
| Plain helper, same facts | no | 9 of 10 |
| Plain helper, same facts | yes | 9 of 10 |

The tenth was half right in all three rows. A run took about a minute.

What this shows: a fresh reader with the raw facts found old bugs quickly.

What it does not show:

- **Hiding the theory made no difference here.** We expected it to and it did not. The bugs may have been too easy for the current model to tell.
- It does not show that this beats letting your session continue. We did not test that.
- An AI picked the bugs from our history, and older models had been stuck on most of them. The facts were written up afterwards from records, not captured by the script.
- Ten bugs, one run each, is a small test.

So the useful part is probably the fresh start and the facts copied without a retelling. After the test we changed one sentence in the helper's self-check, because it sometimes stopped when a theory appeared inside the facts.

## Limits

- It is the same model twice. When both agree, that is weak evidence.
- Your own words are passed on as they are. If you named a cause in the chat, the second Claude sees it. It is told to treat that as a claim to check.
- Comments in the changed code can carry the old theory too.
- A `SubagentStart` hook still adds its text to the second Claude. The report line shows it.
- The script hides common shapes of keys and passwords before it writes the packet. It cannot catch every secret.
- The packet is written to `.cold-read/` in your project, ignored by git, and deleted at the end. If a run is cut short, delete the folder yourself.
- It reads Claude Code's transcript files, whose format can change between versions. If that breaks, the skill falls back to a packet written by hand and says so.

## Habits that helped

These come from our own use, not from a benchmark.

- Do not give the second Claude a personality or a side. Give it facts and a question.
- Ask for the one check that would prove it wrong, not for a list of ideas.
- For a bug, ask once. For a design decision, allow one more round, and bring each constraint with its source.
- When the two still disagree, run the cheapest experiment. Do not blend the answers.

## Tests

```
python tests/test_packet.py
```

MIT license. This is an independent project and is not affiliated with Anthropic.
