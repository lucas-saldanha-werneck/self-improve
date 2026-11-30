# Agensi listing: Self-Improve

Text for the submission form. Not part of the package (`scripts/build-agensi.sh` leaves it out).

## Skill Name

Self-Improve: Repeated Correction Finder

## Summary (max 300 characters)

Finds the corrections you keep repeating to Claude Code or Codex and proposes the CLAUDE.md / AGENTS.md rules that would stop them. Read-only: it reads your local session history, masks secrets, and changes nothing.

## Description

If you have told your coding agent "use pnpm, not npm" or "don't touch the tests" more than once, your setup
has a gap: a rule that is missing, or one that is written down but not followed. Self-Improve finds those
gaps in your own history.

It reads the session transcripts that Claude Code and Codex CLI already keep on your computer, and looks for:

- things you said again in different sessions (the strongest signal),
- messages that look like corrections ("I told you", "again", "don't", "wrong", in English, Spanish and
  Portuguese), grouped by theme,
- tool calls you rejected and the reason you gave,
- prompts you paste again and again (candidates for a skill or a slash command),
- which projects have the most friction.

For each real pattern your agent proposes a short rule you can paste, says where it belongs (global or
project instructions, or a new skill), shows the evidence, and tells you when a similar rule already exists
but is being ignored.

It is a read-only analyzer. It never edits CLAUDE.md, AGENTS.md, skills or settings: you decide what to apply.
It makes no network calls, needs no account and no install (Python 3.8+, standard library only), and masks
API keys, tokens, passwords, private keys and e-mail addresses in every quote.

## The request

"Where do I keep correcting you? Look at my last 30 days of sessions and tell me which rules I should add."

## The result

A report with a numbered list of repeated corrections. Each one has the rule to paste (for example "Always
run the linter before saying a change is done"), where it goes (`~/.claude/CLAUDE.md` or the project's
`AGENTS.md`), how many sessions it came up in, the date range and one short quote. Then a short list of
repeated tasks worth turning into a skill, and the projects with the most interrupts and rejected tool calls.
Nothing is changed.

## Compatibility Note

Works with Claude Code (reads `~/.claude/projects`, or `$CLAUDE_CONFIG_DIR`) and Codex CLI (reads
`~/.codex/sessions`, or `$CODEX_HOME`) on macOS, Linux and Windows. Needs an agent that can run a Python 3.8+
script in a terminal. Other agents can run it, but it only finds history from those two tools.

## Permissions

- [ ] Nothing to install
- [x] Terminal/Shell: runs one Python script (standard library only)
- [x] Read Files: local Claude Code / Codex session transcripts and CLAUDE.md / AGENTS.md files
- [ ] Write Files: none by default (only a report file inside the current folder, if you ask for one)
- [ ] Browser
- [ ] Network Access
- [ ] Environment Variables: optional only (`CLAUDE_CONFIG_DIR`, `CODEX_HOME` to point at non-default folders)

## Pricing

Free

## Tags

self-improvement, claude-code, codex, claude-md, agents-md, productivity, code-review, prompts

## Category

Productivity (developer tools)
