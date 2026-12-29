# cold-read

[한국어](README.ko.md)

Opus and Fable see the same problem differently. So do a Claude that has your setup and one that has nothing. This plugin sits them down together inside Claude Code and lets them fill each other's gaps until the goal is reached.

```
/cold-read:duo opus mine vs fable blank: why do orders get mixed up?
```

## Pick who talks

A seat is a model plus a setup. Take two to four.

| | With your setup (`mine`) | With nothing (`blank`) |
|---|---|---|
| **Opus** | knows your rules, digs deep | digs deep, no habits |
| **Fable** | knows your rules, looks wide | looks wide, no habits |
| **Sonnet, Haiku** | lighter and cheaper | lighter and cheaper |

Two pairings matter most, because the voices differ in both model and setup and so overlap least:

- **`opus mine vs fable blank`**: Opus works with your rules, and an outsider looks wide.
- **`fable mine vs opus blank`**: Fable thinks wide with your rules, and an outsider digs deep.

If you name nobody, a menu offers these two first, with your current model on the `mine` side. `all four` runs both pairings at once. Any other mix works too, such as `opus mine vs fable mine`.

"Your setup" means your `CLAUDE.md` and project instructions. Output styles are not passed to these seats.

## How they reach a goal

In our own use, Fable 5.2 considers more possibilities, while Opus 5.6 solves a given problem a little better but can frame it too narrowly. Nobody tells them to be that way, and the plugin does not either. **No roles, no sides, no personas.** Each one gets the goal, the question, the facts, and later the other's exact words. Anything more would be one more bias.

1. **Apart.** Everyone answers without seeing the others.
2. **Together.** They read each other's words as written and go on from there.
3. **Check.** When a cheap check can settle something, it is run and everyone gets the result.
4. They stop when the goal is reached or a round adds nothing new, after four rounds at most. You get the answer, what each one added, who changed their mind, and what is still open.

**Read the whole thing.** The full conversation is saved to a file. A script copies it from each voice's own log, so nobody retells it, and the file also shows every message each voice was sent.

**Watch it live.** Say "live" or pick it in the menu, and each answer appears in your Claude Code window, word for word, as soon as it is given.

**Step in.** Type while they talk and your words go to all of them as they are. You can also pick it up again after they finish.

You can also ask for a plain debate, or just let them talk for fun.

## On your desktop and phone

```
/cold-read:app
```

![Cold Read](docs/app.png)

This puts a **Cold Read** icon on your desktop. Open it, write a topic, pick who talks and watch them write to each other live. You can step in, pause, or let them go on. Every talk is saved as a text file.

**On your phone:** press *Watch on your phone* in the window and scan the code. Both screens show the same talk, and you can step in from either. It works on the same Wi-Fi, or from anywhere if both devices have [Tailscale](https://tailscale.com). The computer has to be on.

- It runs on your own Claude Code login and your plan. When no screen is open, nobody talks.
- In the app the seat with your setup knows your `CLAUDE.md` but cannot open your files. To work on a project, use `/cold-read:duo` there.
- The phone page is off until you turn it on. Whoever has the code can read the talk and start new ones on your plan. The connection over Wi-Fi is not encrypted, so use it only on a network you trust; Tailscale encrypts it. Turning it off makes the old code useless.
- `/cold-read:app remove` takes the icon away.

## What to use it for

| | Try |
|---|---|
| **Getting unstuck** | `/cold-read:ask why does the second customer get the first customer's items?` |
| **Solving problems** | `/cold-read:duo fable mine vs opus blank: find the flaw in this plan before I start` |
| **Insight** | `/cold-read:duo all four: what would an outsider find strange about this project?` |
| **Studying** | `/cold-read:ask why is the sky blue, and not violet?` |
| **Fun** | `/cold-read:duo opus blank vs fable blank, debate: is a hot dog a sandwich?` |

`ask` is the quick one: a single blank Claude, on a different model from yours unless you name one. `duo` is the conversation. Start it when you take a break and read the answer when you come back.

We measured only `ask` on bugs. The results are [below](#does-it-work). Whether two models together beat one is our experience, not a measurement. The one hard bug we gave to `duo`, Opus with a setup and blank Fable, was not solved: after two rounds they said they could not settle it and named the checks that would.

## Why

When you ask a stuck session to brief a helper, you depend on its summary. It can leave out the line that matters or build its theory into the question. For questions about your project, a script picks what to pass on, not the stuck session:

| Passed on | Kept back |
|---|---|
| Your messages, word for word | Everything the assistant wrote |
| Commands and their output | Its reasoning and command descriptions |
| Failed tool calls | The list of files it chose to read |
| The code diff since the session began | Changed `.md` files, which often hold notes |

A question that stands on its own, such as a study question or a debate, is sent alone. Nothing from your project goes with it.

A blank Claude is a subagent with `omitClaudeMd: true`, so your `CLAUDE.md` is not loaded for it. In `ask` it starts by reporting what reached it besides the question. If project instructions leaked in, the run stops.

For a bug, you get back where the two disagree, the cheapest check that would settle it, and any project fact that rules the new answer out.

## Install

```
/plugin marketplace add simgas2-gif/cold-read
/plugin install cold-read@cold-read
```

You need Claude Code 2.1.271 or later and Python 3.9 or later. It runs on your own Claude Code login. There is no outside server and no extra key.

## Does it work?

We tried it on ten real bugs from our own projects. Each one had already cost at least one wrong diagnosis or failed fix (seven had two or more), and each had a known cause from the fix that finally worked. The helper got the code as it was just before that fix, plus the symptom and what had been tried. It could only read. One attempt each, Claude Opus 5.6 in every row, graded blind against the known cause.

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

- All of them are Claudes. When they agree, that is weak evidence, above all on the same model.
- The saved conversations stay on your computer, in `~/.claude/plugins/data/cold-read-talks` and `cold-read-app/talks`, until you delete them. They can contain what your setup says about you.
- `duo` uses several times the tokens of one answer, and Fable costs more than Opus. If your plan has no access to a model, the plugin says so and uses the one you have.
- Your own words are passed on as they are. If you named a cause in the chat, the second Claude sees it. It is told to treat that as a claim to check.
- Comments in the changed code can carry the old theory too.
- A blank Claude can still pick up a `CLAUDE.md` that sits in a subfolder when it reads files there.
- A `SubagentStart` hook still adds its text to the second Claude. The report line shows it.
- The script hides common shapes of keys and passwords before it writes the packet. It cannot catch every secret.
- The packet is written to `.cold-read/` in your project, ignored by git, and deleted at the end. If a run is cut short, delete the folder yourself.
- It reads Claude Code's transcript files, whose format can change between versions. If that breaks, the skill falls back to a packet written by hand and says so.

## Habits that helped

These come from our own use, not from a benchmark.

- Do not give a Claude a personality, a role or a side. Give it facts and a question.
- Ask for the one check that would prove it wrong, not for a list of ideas.
- For a bug, ask once. For a design decision, allow one more round, and bring each constraint with its source.
- When the two still disagree, run the cheapest experiment. Do not blend the answers.

## Tests

```
python tests/test_packet.py
python tests/test_app.py
```

They also run on Windows, macOS and Linux with every change, with a stand-in for Claude. The app itself has been used by hand on Windows only.

MIT license. This is an independent project and is not affiliated with Anthropic.
