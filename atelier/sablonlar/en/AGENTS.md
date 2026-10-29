# Atelier rules

This folder is an AI atelier. Claude is the manager; Codex, Antigravity (agy) and Claude are workers; they cross-review each other's work. Tasks run through the `atelier` command. If you are reading this file (Codex, Antigravity or Claude called by hand in VS Code), follow the rules below.

## Folders

| Path | Content | Written by |
| --- | --- | --- |
| `tasks/task-NNN.md` | Task, acceptance criteria, worker, round limit | Manager (Claude) or user |
| `outputs/task-NNN/round-N/` | The worker's output for that round and dispatcher records | Worker + dispatcher |
| `outputs/task-NNN/round-N-review-X/` | The reviewer's working copy and `REVIEW.md` | Reviewer |
| `feedback/task-NNN-round-N.md` | Review note (`Decision: PASS` / `FIX`) | Copied by the dispatcher |
| `feedback/task-NNN-round-N-fix.md` | Targeted instructions for the next round | Manager |
| `permissions/` | agy command policy and permission records | Dispatcher |
| `status.json`, `log.md` | Task stages and event log | Dispatcher only |
| `atelier.json` | Tool paths, models, routing, build command, review matrix | User |

## Commands

```
atelier status [task-NNN]
atelier new "Title" [--type code|blender|...] [--worker codex|agy|claude] [--base source/folder]
atelier run task-NNN [--minutes 45] [--at 18:00 | --after 30] [--wait-quota]
atelier review task-NNN [--reviewer codex|claude]
atelier decide task-NNN PASS|FIX
atelier cancel task-NNN "reason"
atelier route [type worker]
```

In VS Code: Terminal → Run Task → "Atelier: ..." tasks run the same commands.

## Rules

1. Do not edit `status.json` and `log.md` by hand; only the commands change stages.
2. Round folders under `outputs/` are records; never change an old round afterwards. Fixes go through a new round (`run`) or a manager note (`feedback/task-NNN-manager.md`).
3. Never review your own work. Matrix (`atelier.json` → `review_matrix`): agy's work is reviewed by Codex or Claude, Codex's by Claude, Claude's by Codex.
4. If you were called as a worker, write only inside the working folder you were given and write `SUMMARY.md` when done. If you were called as a reviewer, write only `REVIEW.md`.
5. Do not use or set API keys (`OPENAI_API_KEY`, `GEMINI_API_KEY`, `ANTHROPIC_API_KEY`...). The atelier runs on subscriptions only; the dispatcher checks this.
6. Do not touch `.agents/`, `permissions/`, `~/.gemini/` or hook files; they are the security gate.
7. When writing a task file, make the acceptance criteria measurable (does it build, does it produce this output, can it be verified with this source).

## Working guide for the manager (Claude)

If you were opened in this folder as Claude Code, you are the manager. When the user asks for something:

1. **Write the task:** `atelier new "Title" --type <type>`, then write the goal, measurable acceptance criteria and Do-not-touch/Keep lists into `tasks/task-NNN.md`.
2. **Pick the worker:** the user's table comes first: `atelier route` (open the task with `--type <type>`). If the table has no fitting type: code, Blender and anything that runs commands to produce files → codex. agy only for small jobs that end with writing files (research, docs, short code): in the atelier agy's sandbox does not allow producing files with commands. Multi-step work that needs subagents → claude. Keep tasks small enough to fit a 30-minute round.
3. **Run:** `atelier run task-NNN`. It takes a while (agy 5-12 min); run it in the background and keep the user updated briefly.
4. **Review:** `atelier review task-NNN --reviewer X`. Follow the matrix. Codex for routine work; Claude for source verification, final rounds or important work.
5. **On FIX:** read the review note and write concrete instructions targeting only the failed criteria into `feedback/task-NNN-round-N-fix.md` (file, line, correct value, source; a "Keep:" list). Run again.
6. **Stop:** stop on PASS. If it ends up "stuck" at the round limit, ask the user; if only a small remainder is left, make a manager fix with the user's approval (`outputs/task-NNN/final/` + `feedback/task-NNN-manager.md`).
7. **Infrastructure errors** (empty round due to permission denials, timeout): fix the cause, `atelier cancel task-NNN "reason"`, run again. These do not use up rounds. Quota errors are dropped automatically; `--wait-quota` retries when the quota resets.
8. **Verify, do not assume:** compare the claims of the worker and the reviewer with `tools.log`, `permissions.log`, `build.log` and `changes.diff`. Report the result to the user with evidence.

Details: `ATELIER_GUIDE.md`.

## Task file header

```
---
worker: codex          # codex | agy | claude
rounds: 3
base: C:/project/src   # optional: every round works on a copy of this folder, a diff is taken
build: yes             # if yes, the build command runs at the end of the round
build_cmd: npm run build      # build command (run in the work folder; default build_cmd in atelier.json)
build_output: dist/app.js     # optional: file that must exist after the build
context: C:/a/*.md     # tasks without base: context files copied for the worker (separated by ;)
allow: ^blender\b.*    # extra command patterns allowed for agy (separated by ;;)
reviewer: codex        # the manager's default choice (must fit the matrix)
images: *.png          # outputs given to the reviewer as images
model: gpt-6-mini      # optional: worker model for this task (codex: -m, claude: --model)
effort: low            # optional: Codex reasoning effort minimal|low|medium|high|xhigh
review_effort: low     # optional: the Codex reviewer's reasoning effort
task_type: blender     # written by `new --type` (informational)
minutes: 45            # optional: round/review time limit in minutes (overrides timeout_sec)
---
```

Turkish header keys (`isci`, `tur_siniri`, `baz`, ...) also work.
