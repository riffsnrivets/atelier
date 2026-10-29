# Atelier Guide

Atelier is a task dispatcher that makes several AI tools work together through one folder. **Claude is the manager**: it writes the task, picks the worker, runs the review and decides. **Codex, Antigravity (agy) and Claude are workers**: they write code, research and run programs. Work is **cross-reviewed**: nobody grades their own work. Each tool runs on its own **subscription**; no API keys are used. It works for any kind of project: software, games, documents, research, 3D models...

This guide ships with the package and is copied into every English atelier as `ATELIER_GUIDE.md` by `atelier init`. Turkish version: `KILAVUZ.md`.

The command is installed under two names: `atelier` and `atolye` (the same program). Subcommands work in both languages: `atelier new` = `atolye yeni`.

---

## 1. Flow

```
 Manager (Claude)                  Dispatcher (atelier)                     Worker / Reviewer
 ────────────────                  ────────────────────                     ─────────────────
 writes tasks/task-NNN.md     ──►  atelier run task-NNN
                                     • work copy: outputs/.../round-N/
                                     • subscription check, permission gate ──►  worker runs, writes SUMMARY.md
                                     • build, diff, tool record            ◄──
                                   atelier review task-NNN --reviewer X
                                     • copy of the output + task           ──►  reviewer writes REVIEW.md
                                     • reads the "Decision:" line          ◄──
          PASS ─────────────────►    task closes
          FIX ── fix notes ─────►    next round (at most `rounds`)
          not passed in 3 rounds ►   "stuck": the user decides
```

Stages: `waiting → working → in_review → closed | stuck`.

---

## 2. Setup

### New computer

**Easy way: double-click `kurulum.bat`** (the setup launcher). If Python is missing it asks permission and installs it, then opens the setup wizard window:

1. **Language**: Türkçe / English.
2. **Tools**: which of Claude Code, Codex and Antigravity you will use. It shows whether each one is installed and signed in.
3. **Task routing**: which task type goes to which tool (§10b).
4. **Atelier folder** (optional): turns a folder into an atelier right away. A build command and a project profile can be given too.
5. **Install**: shows the missing parts, installs the ones you approve (`winget`, `npm`), writes the `atelier` command and saves the routing. Sign-in steps (codex login, claude, agy) need a browser; the wizard tells you which command to type.

If you prefer the terminal: `kurulum.bat --console` (or `py -3 kurulum.py --lang en`). It asks the same questions; with options like `--tools claude,codex --routing blender=codex --atelier C:/Project --apply` it runs without questions. At the end it writes `SETUP_INSTRUCTIONS.md` for you. To let an AI do the setup, give it `SETUP_AGENT.md`; if Claude is selected, setup also adds it to Claude Code as the `atolye-kurulum` subagent.

For project-specific steps (compiler, source repository, data files) use a **project profile**: `--project profile.json`. The format is described at the top of `kurulum.py`; the placeholders `{PROFIL}`, `{ATOLYE}` and `{PYTHON}` can be used.

Manual way: put the folder somewhere permanent, run `kur.bat` (checks Python and git, reports the tools' sign-in state, installs the `atelier`/`atolye` command into `~/.local/bin`), then `atelier check`.

Prerequisites:

| Tool | Install | Sign in |
| --- | --- | --- |
| Python 3.10+ | python.org or `winget install Python.Python.3.12` | — |
| git | git-scm.com | `git config --global user.name/user.email` (for the setup commit) |
| Codex CLI | `npm i -g @openai/codex` | `codex login` → ChatGPT account |
| Antigravity CLI (`agy`) | Antigravity installer | Google account |
| Claude Code (`claude`) | claude.com/claude-code | `claude` → claude.ai account |

You do not have to install workers you will not use. Note that Claude is also used as Antigravity's permission referee.

### New atelier folder

```
cd C:\Project
atelier init [--atelier-lang en|tr] [--build-cmd "npm run build"] [--no-commit]
```

Creates: `tasks/`, `outputs/`, `feedback/`, `atelier.json`, `.gitignore`, `AGENTS.md` (+ `CLAUDE.md`, `GEMINI.md` pointers), `ATELIER_GUIDE.md`, `.vscode/tasks.json`. In a Turkish atelier the names are Turkish (§12). Existing files are not touched. At the end only these files are committed: if the folder is not a repository it runs `git init`; your other changes are left alone; `--no-commit` turns it off.

If you move the tool itself, run `kur.bat` again. Atelier folders can be moved freely.

---

## 3. First task: step by step

```
atelier new "Add a password reset link to the login page" --type code --base "C:/Project/web"
```

Edit the `tasks/task-001.md` skeleton: goal, **measurable** acceptance criteria, scope (Do not touch / Keep). Then:

```
atelier run task-001                     # the worker runs (Codex ~2-10 min, agy ~5-12 min)
atelier review task-001 --reviewer claude  # review + decision recorded automatically
atelier status
```

On FIX, read `feedback/task-001-round-1.md`. If you like, write a short instruction targeting the failed criteria into `feedback/task-001-round-1-fix.md` (if present, this is what the worker gets). Then `atelier run task-001` again.

---

## 4. Task file

```
---
worker: codex          # codex | agy | claude
rounds: 3
base: C:/Project/src   # if set, every round works on a copy of this folder (.git excluded), a diff is taken
build: yes             # the build command runs at the end of the round
build_cmd: npm run build      # runs in the work copy; else atelier.json → build_cmd
build_output: dist/app.js     # optional: file that must exist after the build
context: C:/a/*.md; C:/b/note.md   # tasks without base: files copied in for the worker to read
allow: ^blender\b.* ;; ^python\s+render\.py$   # extra command patterns allowed for agy (regex, separated by ";;")
reviewer: claude       # default reviewer (must fit the matrix)
images: *.png          # outputs given to the reviewer as images
model: gpt-6-mini      # optional: worker model for this task (codex: -m, claude: --model)
effort: low            # optional: Codex reasoning effort minimal|low|medium|high|xhigh
review_effort: low     # optional: the Codex reviewer's reasoning effort
task_type: code        # written by `new --type` (informational)
minutes: 45            # optional: round/review time limit in minutes (overrides timeout_sec)
---

# Title
## Goal
## Acceptance criteria
1. ...   (each one checkable: does it build, does it produce this output, can it be verified with this source)
## Scope
- Do not touch: ...
- Keep: ...
```

Turkish header keys also work in every atelier (`isci`, `tur_siniri`, `baz`, `derleme`...).

**Build**: with `build: yes` the dispatcher runs the build command as a shell command in the work copy and writes the output to `build.log`. If the exit code is 0 (and the `build_output` file exists, when given) it records `built: true`. Warning/error lines are counted. QuakeC preset: if `fteqcc` (setting) or `compiler:` (task) is given, FTEQCC is run with the `progs.src` at the root of the work copy and the output file is checked.

Good acceptance criteria: "`npm test` passes with 0 failures", "the same record is never added twice", "every claim has the URL of a page that was opened", "at most 1500 words".

Tip: in headless mode Antigravity **cannot read** outside its working folder. Give it the files it needs with `context:`. It may not be able to list folders; name files one by one in fix instructions.

---

## 5. Commands

| Command (English \| Turkish) | What it does |
| --- | --- |
| `init` \| `kur` `[--atelier-lang en\|tr] [--build-cmd C] [--fteqcc path] [--no-commit]` | Turns the current folder into an atelier |
| `check` \| `sina` | Checks subscriptions and the agy permission gate |
| `new` \| `yeni` `"Title" [--type T] [--worker X] [--base path] [--rounds N]` | Creates a task skeleton; worker from `--worker`, else `--type`'s routing, else `default_worker` |
| `route` \| `yonlendirme` `[type [worker]]` | Shows / changes the task type → worker table (§10b) |
| `run` \| `calistir` `task-NNN [--minutes M] [--at HH:MM \| --after M] [--wait-quota [N]]` | Runs the next round with the worker; timers §11b |
| `review` \| `incele` `task-NNN [--reviewer X] [--minutes M]` | Has the work reviewed, records the decision |
| `decide` \| `karar` `task-NNN PASS\|FIX [--by name]` | Records a decision by hand (a review note must exist; GECTI/DUZELT also work) |
| `cancel` \| `iptal` `task-NNN "reason"` | Drops a round lost to an infrastructure error |
| `status` \| `durum` `[task-NNN] [--json]` | Task table (stage, round, worker); `--json` raw record |
| `--root path <command>` | Run in another atelier (or the `ATELIER_ROOT` environment variable) |
| `--lang en\|tr <command>` | Interface language for this command (or `ATELIER_LANG`) |

The atelier root is found by searching upwards from the current folder for `atelier.json` or `ayarlar.json`. It works from subfolders too.

---

## 6. Review matrix

| Worker ↓ / Reviewer → | Codex | Claude | Antigravity |
| --- | --- | --- | --- |
| Antigravity | ✓ | ✓ | — |
| Codex | — | ✓ | — |
| Claude | ✓ | — | — |

`atelier.json` → `review_matrix`. The dispatcher rejects pairs outside the matrix. The manager decides which reviewer to use. Rule of thumb: Codex for routine and code work (saves Claude quota); Claude for work that needs source verification, final rounds or important work (`review_model`, default opus).

---

## 7. Security and permissions

**Subscription guard**: `OPENAI_API_KEY`, `CODEX_API_KEY`, `GEMINI_API_KEY`, `GOOGLE_API_KEY`, `ANTHROPIC_API_KEY` and the Vertex variables are removed from the environment passed to workers.
- Codex: before starting, "ChatGPT" must appear in `codex login status`.
- Claude: `claude auth status` → `authMethod: claude.ai`.
- Antigravity: while it runs, `authMethod=consumer` is watched in its log; any other value closes the process, no value at all makes the round "stuck".

**Worker limits**:

| Worker | Writing | Commands |
| --- | --- | --- |
| Codex | `--sandbox workspace-write`: round folder only | Free inside the sandbox |
| Claude | `--permission-mode auto`: Claude Code's classifier approves/denies every tool | Full agent including Bash, subagents, skills |
| Antigravity | Its own permission layer: workspace only | **Permission gate** (below) |

**Antigravity permission gate** (`izin_denetci.py`, a `.agents/hooks.json` hook). Every command goes through these steps in order:
1. Touches `.agents/`, hooks or security files → deny.
2. A deny pattern matches (deleting, registry, downloading, `git push`...) → deny.
3. An allow pattern matches (`echo`, `dir`, `blender -b`... and the task's `allow:` field) → allow.
4. Unknown command → a **referee** (`claude -p --model haiku`) sees the task and the command and decides. Decisions are cached; at most 15 questions per round.
5. No referee, timeout or error → deny.

For an allowed command a temporary rule for exactly that command is written to `~/.gemini/config/config.json` and removed when the round ends. The denial reason goes back to the worker in the atelier's language; the worker tries another way without ending its session. The policy lives under `permissions/`, out of the worker's reach. The record is in `permissions.log`, also copied into the round folder.

**Watchdog**: after the worker writes `SUMMARY.md` (the reviewer `REVIEW.md`), if the folder does not change for 90 s the work is considered done and the process is closed (`finish_silence_sec`). The hard limit is 30 min (`timeout_sec`).

---

## 8. Folder layout

```
atelier/
  tasks/task-NNN.md                    task
  outputs/task-NNN/round-N/            worker output + prompt.txt, worker.log, tools.log|permissions.log, build.log, changes.diff
  outputs/task-NNN/round-N-review-X/   the reviewer's copy and REVIEW.md
  outputs/task-NNN/round-N-cancelled-K/  a cancelled (uncounted) round; quota drops are round-N-quota-K
  feedback/task-NNN-round-N.md         review note
  feedback/task-NNN-round-N-fix.md     the manager's targeted instructions (if present, the worker gets these)
  permissions/task-NNN/round-N/        agy policy, permissions.log, referee decisions
  status.json, log.md                  written by the dispatcher only
  atelier.json                         atelier settings
```

Rules: `status.json` and `log.md` are never edited by hand. Old round folders are never changed. The manager's final touch is recorded separately as `outputs/task-NNN/final/` and `feedback/task-NNN-manager.md`.

---

## 9. With VS Code

- Terminal → Run Task → "Atelier: status / new task / run / review / decide / routing".
- The Codex extension, Antigravity and Claude Code read `AGENTS.md` in this folder (Claude via `CLAUDE.md`). That is where they learn the rules: who writes which file, the matrix, the subscription requirement and the security files.

---

## 10. Settings (`atelier.json`)

Every key you leave out comes from the tool's defaults. Turkish keys (`yonlendirme`, `derleme_komutu`...) are read too.

| Key | Default | Meaning |
| --- | --- | --- |
| `lang` | system language | Interface language: `en` \| `tr` |
| `codex`, `agy`, `claude` | from PATH | Tool paths |
| `build_cmd` | — | Default build command (§4) |
| `fteqcc` | — | QuakeC preset: path to FTEQCC |
| `claude_model` | `sonnet` | Model of the Claude worker |
| `codex_model` | — | Codex worker/reviewer model; empty = Codex's own setting (`~/.codex/config.toml`) |
| `codex_effort` | — | Codex worker reasoning effort (`minimal`…`xhigh`); empty = Codex setting |
| `codex_review_effort` | `low` | Codex reviewer reasoning effort |
| `review_model` | `opus` | Model of the Claude reviewer |
| `review_matrix` | §6 | Worker → allowed reviewers |
| `inceleme_haric` | `[]` | Large folders not copied for the reviewer (glob), e.g. `["game_data"]` |
| `routing` | §10b | Task type → worker |
| `default_worker` | `codex` | When neither `--type` nor `--worker` is given |
| `timeout_sec` | 1800 | Round time limit (task `minutes:` and `--minutes` override it) |
| `finish_silence_sec` | 90 | Watchdog's finishing silence |
| `permissions` | built in | agy allow/deny patterns and the referee (`hakem.komut`, `zaman_asimi_sn`, `tur_basina_en_fazla`) |

### 10b. Task routing

**The user chooses** which task goes to which tool. The setup wizard asks for every type (console: `kurulum.py --routing blender=codex,docs=claude`); afterwards, any time:

```
atelier route                    # show the table
atelier route docs claude        # docs now go to Claude
atelier route sound codex        # add a new type
atelier new "Holster sound" --type sound   # → codex
```

Default: code, blender, build, test → codex; research, docs → agy; multi_step → claude. In the atelier agy cannot produce files with commands, so do not give it types that need commands. Use `--worker` for a one-off exception.

---

## 11. Troubleshooting

| Symptom | Cause | Fix |
| --- | --- | --- |
| agy round ends in seconds with no output, "headless mode cannot prompt" in `worker.log` | The permission gate is not active or agy changed | `atelier check`; if it persists, look at `permissions/.../permissions.log` |
| agy fails with "invalid UTF-8" | Non-ASCII characters in the hook output | The gatekeeper output must be ASCII only (it is in the tool); check any custom referee command |
| Worker says "file not found" but it exists | agy cannot list folders | Name the files one by one in the instructions |
| Round "stuck: did not write SUMMARY.md" | The worker could not finish or fell over on permission denials | Look at `worker.log`; for infrastructure errors `atelier cancel` + `run` again |
| Build "succeeded" but no output | Some compilers return 0 even on failure | Set `build_output:` in the task; the dispatcher then checks the file exists |
| `atelier` / `atolye` not found | `~/.local/bin` is not on PATH or the tool was moved | Run `kur.bat` again |
| Setup commit skipped | No git identity | `git config --global user.name/user.email`, then `atelier init` |
| "X cannot review Y's work" | Pair outside the matrix | Pick another reviewer or change `review_matrix` |
| The wizard does not open | Python without tkinter | Select "tcl/tk" in the python.org installer, or use `kurulum.bat --console` |

### 11b. Quota, timers and concurrency

- **Model/effort**: if the quota runs out quickly, lower `codex_effort` in `atelier.json` or set `effort:`/`model:` per task. Simple jobs and reviews are fine with `low`; hard jobs `medium`/`high`.
- **Quota**: if Codex reports a "usage limit", the round is **dropped from the count automatically** (`round-N-quota-K` folder, `cancelled_rounds` record, reset time in `reason`) and the task goes back to `waiting`. If a review fails on quota the dispatcher says so; run `review` again later.
- **Timers**: `run --minutes 45` sets the round limit to 45 min (permanent in the task: `minutes: 45`). `--at 03:30` starts at that time, `--after 90` in 90 minutes (keep the terminal open). `--wait-quota` retries a round dropped for quota 2 minutes after the reset time in the message (`--wait-quota 3`: at most 3 times). Together: `atelier run task-009 --at 18:00 --wait-quota`.
- **Concurrency**: the status file is locked on every write (`status.lock`) and only the affected task's record is updated; parallel commands do not erase each other's records. New task numbers continue from the largest existing number.

---

## 12. Languages

There are two separate languages:

- **Interface language** (what is printed, help): `--lang` > `ATELIER_LANG` > `lang` in the atelier settings > system language.
- **Atelier language** (folder and file names, task template, prompts for workers and reviewers, log): chosen when the atelier is set up (`init --atelier-lang tr`, default: the interface language) and recognised from the settings file in the root.

| English atelier | Turkish atelier |
| --- | --- |
| `atelier.json`, `status.json`, `log.md` | `ayarlar.json`, `durum.json`, `gunluk.md` |
| `tasks/task-001.md` | `gorevler/gorev-001.md` |
| `outputs/task-001/round-1/` | `ciktilar/gorev-001/tur-1/` |
| `feedback/task-001-round-1-fix.md` | `geribildirim/gorev-001-tur-1-duzeltme.md` |
| `SUMMARY.md`, `REVIEW.md` (`Decision: PASS\|FIX`) | `OZET.md`, `INCELEME.md` (`Karar: GECTI\|DUZELT`) |
| `ATELIER_GUIDE.md` | `ATOLYE_KILAVUZU.md` |

Older (1.0/1.1) ateliers keep working as Turkish ateliers.

---

## 13. Limits

- Developed and tested on Windows. There are fallbacks for Linux/macOS but they are untested. Deny patterns target PowerShell/cmd commands.
- The Antigravity integration relies on agy 1.4.7 behaviour: hook file location, exact-match permissions, permission store location. Run `atelier check` after updates. If the gate breaks it fails safe: commands are denied.
- Codex's sign-in type is checked only at start; since no API key is left in the environment it cannot switch to the API while running.
- Absolute paths in task files (`base`, `context`, `compiler`) are machine-specific; relative paths are resolved against the atelier root.
