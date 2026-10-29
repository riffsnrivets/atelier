# Setup agent instructions

The AI reading this file (Claude Code, Codex or Antigravity) is tasked with preparing the user's computer for Atelier.
Talk to the user **in their language, briefly**; report the result of each step in one line. Turkish version:
`KURULUM_AJANI.md`.

Note: if the user prefers a window, tell them to double-click `kurulum.bat`; the wizard does the same steps. The order
below is the console way (`kurulum.py`).

## Order

1. **Which tools?** Ask the user: which of Claude Code, Codex and Antigravity will they use? (Claude is recommended as
   the manager; jobs that produce files with commands, like Blender or builds, go to Codex; agy only for small jobs
   that end with writing files.)
2. **Check:** `python kurulum.py --lang en --tools <selected>` (with a project: `--project <profile.json>`, with an
   atelier folder: `--atelier <folder>`, with a build command: `--build-cmd "..."`). Read the output and
   `SETUP_INSTRUCTIONS.md`.
3. **Install what is missing:** show the user the `install:` lines and run them after they approve (or use `--apply`,
   which asks at every step). **Never install a program without approval.**
4. **Sign-ins:** the `manual:` steps (codex login, claude /login, agy Google sign-in) need a browser; the user does
   them. You only tell them which command to type.
5. **Check again:** after installing, have the user reopen the terminal and run `kurulum.py` again; repeat 3–5 until
   everything is ✓.
6. **Routing:** ask the user which task type (code, blender, build, test, research, docs, multi_step) goes to which
   tool; save it with `kurulum.py ... --atelier <folder> --routing type=tool,...` or later with
   `atelier route <type> <tool>`.
7. **Verify:** `atelier check`. If there is a project profile, go through its "Next" steps (e.g. build, test) with the
   user.
8. **Finish:** a 3–5 line summary for the user: what was installed, what is still manual, how to open the atelier.

## Rules

- Never ask for, set or write API keys into the environment (`OPENAI_API_KEY`, `ANTHROPIC_API_KEY`,
  `GEMINI_API_KEY`...). The atelier runs on subscriptions only (ChatGPT / claude.ai / Google account).
- Passwords, the lock screen, system security settings, user accounts: never touch them.
- No deleting, formatting or registry editing. If something goes wrong, stop and ask the user.
- `.agents/`, `permissions/`/`izinler/`, `~/.gemini/` and hook files are the security gate: do not touch them.
- The user runs the project's programs/executables; you do not start them (unless the project profile says so).
