# AI Game Studio — exercise idea & theory

**What you build in one sentence:** a tiny fictional *game studio* made of AI
agents — you type one sentence describing a game, and three "employees"
(Architect, Developer, Tester) work in sequence to produce a real, runnable,
tested game project.

Running it looks like magic:

```
/new-game "Pong — two paddle rectangles bat a circular ball across the field; first to 11 wins. All graphics are colored shapes — no bitmap assets."
```

…and a few minutes later the studio has written the **game design spec**, the
**working code**, and the **tests**. The trick worth studying is not the game —
it's the *way several AI agents are split by role and orchestrated* to make
this reliable.

> This exercise is a capstone for multi-agent systems. It uses
> **Claude Code** (the AI coding tool) as the stage, but the pattern it teaches
> — *split work by role, give each role its own agent, orchestrate them from
> outside* — applies to any agent framework.

---

## The idea of the exercise

**The scenario.** Imagine a real game studio. A producer takes an idea, an
architect turns it into a blueprint, developers write the code, and testers try
to break it before release. Nobody is good at *all* of those jobs, and you
wouldn't want one person doing them all in one sitting anyway.

This exercise rebuilds that studio using AI agents. The three "employees" are
separate copies of a coding agent, each with a **different job and different
instructions**:

| Employee   | Job                                                                 | Hands over…                          |
|------------|---------------------------------------------------------------------|--------------------------------------|
| **Architect** | Turns your one-line game idea into a full technical **specification** — screens, game rules, data model, file list, balance numbers, "done" criteria. Never writes game code. | a spec file (`ai-specs/<game>-spec.md`) |
| **Developer** | Reads the spec and **implements** it — real code in the chosen platform's language. | working code in the right folder       |
| **Tester**   | Reads the spec + code, writes **automated tests**, and a manual play-test plan that checks every "done" criterion. | tests + a test plan                    |

The **producer** — a slash command named `/new-game` — is the boss who hands
out the work in order and checks each stage before the next one starts.

**Why games?** A small 2D game is a *complete software project* that fits in a
small demo: it has requirements, architecture, code, tests, and a visible
"it works!" payoff. The studio is genre-neutral — the same three agents can
build Pong, a match-3, or a runner from a single sentence. **Games are the
vehicle; the lesson is the multi-agent pipeline.**

**The problem this solves.** Why not just ask one AI in one big conversation:
*"build me a game"?* Because a single agent has real limits:

1. **One conversation can't hold a whole project.** Code, spec, and tests
   together are too much for one context window, and an agent gets worse as its
   history grows. It's like a worker with a tiny desk — the blueprints fall off
   the edge.
2. **Different jobs need different minds.** "Design something fun" and "find
   what can break" are opposite mindsets. Squeezing both into one prompt gives
   you timid code *and* lazy tests.
3. **Quality gates need a gap between steps.** You can't insert a "must compile
   before testing" checkpoint *inside* one monolithic prompt — but you can
   easily insert it *between* two agents.
4. **A fresh start is a feature.** A Tester who starts clean doesn't carry the
   Developer's failed attempts in its memory. Yesterday's confusion can't
   poison today's review.

So instead of one super-agent doing everything, we build a small **team** and a
conductor.

### The studio pipeline at a glance

```
You type:  /new-game "Pong — first to 11 …"
                │
                ▼
  /new-game  ── the PRODUCER (a slash command)
                │  picks the platform, derives the game name,
                │  then runs each employee in turn:
                ▼
   ┌────────────┐     spec      ┌────────────┐     code      ┌────────────┐
   │  Architect  │ ───────────▶ │  Developer  │ ───────────▶ │   Tester    │
   │ (planner)   │    ai-specs/ │ (builder)   │   src/       │ (evaluator) │
   └────────────┘              └────────────┘               └────────────┘
        │ quality gate               │ quality gate               │ test gate
        │ "spec has all 10 sections" │ "build / import passes"    │ "all tests pass"
        └──────────────▶ stop & retry (max 3) & abort ◀────────────┘
```

If a stage fails its quality gate, the producer sends the work **back up to 3
times**. If it still fails, it **stops and asks a human** — it never quietly
hands a broken build to the next stage.

---

## The theory in simple words

Read these in order. Each one explains a piece you'll meet in the folder.

### 1. What an "agent" already is (quick recap)

You already know that an agent = an LLM that can **use tools** and **loop**
(think → act → look at the result → repeat) until it finishes a task. Each agent
here is exactly that — the new idea in this exercise is *several agents working
as a team with different roles*, not a single smarter loop.

### 2. Multi-agent = split the work by role

The core design rule of the whole exercise:

> **Give each role its own agent with its own instructions, its own fresh
> context, and its own tools. Then orchestrate the roles from the outside.**

This is the same reason real companies have separate designers, developers, and
QA — not because people can't do two jobs, but because *specialisation makes
each job better and lets you check quality between jobs*. A role card for the
Tester doesn't just say "test the code"; it instills the *tester mindset* —
"What could go wrong?" — opposite to the Developer's "make it work".

### 3. Claude Code's three building blocks

Everything is plain Markdown files in three folders. Learn to read them and you
can read any Claude Code project.

| File            | What it is                                            | Where it lives    |
|-----------------|-------------------------------------------------------|-------------------|
| **Subagent card** | A ~10-line "business card" that *registers* an employee: name, one-line description of when to call them. | `agents/`         |
| **Role card**   | The long "employee handbook": full instructions, inputs/outputs, rules, quality gate, report format. | `role-cards/`     |
| **Slash command** | The *producer*: what to do when you type `/<name>`, including calling the employees in order. | `commands/`       |

Why split "business card" from "handbook"? **Discovery vs. loading.** Claude
Code loads every subagent card into memory at startup (so they must be tiny),
but the heavy role card is only read when that employee is actually hired for a
job (so it can be long without slowing anything down).

### 4. The shared knowledge base trick (prompts are code)

There is a fourth kind of file: `PROJECT_CONTEXT_PYTHON.md` and
`PROJECT_CONTEXT_ANDROID.md`. These hold everything *platform-specific* — which
language (Python/pygame or Kotlin/Android), the folder layout, the coding
conventions, and the exact **quality-gate commands**.

Why a separate file instead of putting that knowledge into each role card?
Because then one fact (say, "the game folder is `src/aigamestudio/<slug>/`")
would exist in three places, and the three copies would **drift** apart the
moment the stack changes. Shared context lives once; the three role cards stay
platform-neutral and simply *read* the context file for the chosen platform.

This is the **DRY principle** ("don't repeat yourself") — usually taught for
code, here applied to prompts. The bigger lesson: **treat prompts like code** —
version them, refactor them, keep them DRY. A prompt you repeat in two files is
a bug waiting to happen, exactly like duplicated code.

### 5. How the roles pass work to each other (files, not talk)

The employees **do not talk to each other**. The Developer never meets the
Tester. Instead, each role writes a **file to disk**, and the next role reads
that file:

- Architect writes the spec → Developer reads the *file*.
- Developer writes code → Tester reads the *files*.
- The handoff is even a fixed **report format** at the end of each step, so the
  producer can check the result and the next role can rely on it instead of
  guessing.

Why files and not "pass the text along in conversation"? Two reasons. First,
**context** — the Tester doesn't need the Architect's whole spec in its memory;
it reads the spec from disk when it needs it. Second, **a defined interface**.
A report with a fixed shape is a *contract* between agents: "the Developer's
report is the Tester's input." Design these well and the team works; let the
handoffs be loose prose and the next agent has to guess. **Prompt engineering
is API design.**

### 6. Quality gates and stopping (the boring parts that make it work)

The most important code in this project is not game code at all — it's the
rules that **stop the machine from running away**:

- **Quality gates are literal commands.** The Python gate really runs
  `python -c "import aigamestudio.<game>"` and launches the game for 3 seconds
  to check it doesn't crash; the test gate really runs `pytest`. A gate is not
  "make sure it works" — it's a shell command the agent must run and pass.
- **Retry with a limit.** A failed stage can be retried **max 3 times**, feeding
  the error back into the next attempt. Three is not an accident: each attempt
  costs money (API calls), and if three tries didn't fix it, a human needs to
  look.
- **Abort loudly.** After 3 failures the pipeline prints
  `❌ PIPELINE ABORTED` and asks a human — it does not fake success.
- **Escalate, don't patch.** If the Tester finds a bug caused by the spec, its
  role card says *return to the Architect* rather than quietly working around
  it. (A system that hides its own bugs never improves.)
- **Least privilege.** The `/new-game` command declares `allowed-tools`, so even
  if a prompt goes weird the producer can only Read/Write/Edit/Bash — it can't
  do something destructive.

These "boring" rules — bounded loops, honest failure, safe tools — are exactly
the guardrail ideas you have already seen, applied at the *system* level
instead of the single-message level.

### 7. Why the producer orchestrates from outside

Notice the agents don't coordinate themselves — the **slash command is the
conductor**. It parses your sentence, decides the platform, runs Step 1, checks
the gate, runs Step 2, and so on. The quality gates are just `if` statements in
that command. This mirrors a real studio: employees don't manage each other; a
producer does.

It also connects to the **reflection pattern**:
- Architect ≈ the *planner*,
- Developer ≈ the *tool-using worker*,
- Tester ≈ the *evaluator*,
- a failed gate bouncing back ≈ the *replanner*.

Same general shape as a reflection agent, just running across separate agents
instead of inside one loop. If you recognise that shape, you can build this kind
of pipeline for *any* domain — not just games and not just Claude Code.

### 8. The mindset shift this week is really about

Here is the take-home point:

> **Multi-agent orchestration is not a framework you install. It's a folder of
> Markdown files that tell the model to call itself with different roles.**

- Adding an employee = adding a file. There is no `install`, no registration —
  the subagent card appears in `agents/` and it exists.
- The engineering craft is in the **prompts, shared context, and quality gates**
  — not in code you write.
- Every constraint you don't write down is a constraint the model won't enforce.
  If the Step 2 prompt only said "implement the spec", the Developer might skip
  the quality gate — so the prompt spells out: read the role card, read the
  spec, write the code, run the gate, report in this format.

That's the real arc of this exercise: you are moving from **prompt engineer** to
**system designer**. The game studio is just the fun way to feel it.

---

## Check your understanding

1. Why is one big prompt worse than three role-scoped agents for a whole
   project? Name at least two reasons.
2. What's the difference between a subagent card and a role card, and why are
   they in separate files?
3. Why does the platform knowledge (Python vs Android) live in its own context
   file instead of being copied into each role card?
4. Why do the roles pass work as *files with a fixed report format* rather than
   talking to each other directly?
5. What happens if a stage fails its quality gate? Why retry only 3 times
   instead of 10?
6. How is this game studio actually a reflection loop (planner → worker →
   evaluator → replanner)? Where does each role fit?

Answers are in this folder's README and role cards if you get stuck.

---

## Related files in this folder

| File                        | Tells you…                                        |
|-----------------------------|---------------------------------------------------|
| `README.md`                 | What the studio is and how to run `/new-game`     |
| `agents/`                   | The three thin "business cards" (read all three)  |
| `role-cards/`               | The three "employee handbooks" + platform context |
| `commands/new-game.md`      | The producer — the most instructive file to read  |
| `ai-specs/`                 | The studio's outputs (specs, results, test plans) |
