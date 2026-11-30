---
name: self-improve
description: 'Use when the user asks "where do I keep correcting you?", "what do I repeat to you?", "find my repeated corrections", "what rules am I missing in CLAUDE.md / AGENTS.md?", "self improve", "audit my sessions", or wants to turn repeated corrections into better instructions. Reads the local Claude Code and Codex CLI transcripts on this computer, read-only, and returns a report of repeated corrections with proposed rule changes. Applies nothing.'
summary: 'Finds the corrections you keep repeating to your coding agent and proposes the rules that would stop them. Read-only: reads local Claude Code and Codex transcripts, changes nothing.'
version: "1.0.0"
tags: [self-improvement, claude-code, codex, claude-md, agents-md, productivity, review]
---

# Self-Improve: repeated correction finder

## Purpose

A correction the user has to make twice is a defect in their setup (a missing or ignored rule, a missing
skill), not a one-off. This skill finds those repeats in the user's own past sessions and proposes the fix.
It is **read-only**: it reads transcripts and instruction files, prints a report, and changes nothing.

## What it reads

- Claude Code: `~/.claude/projects/*/*.jsonl` (or `$CLAUDE_CONFIG_DIR/projects`). Subagent transcripts,
  headless `claude -p` runs and temporary folders are skipped.
- Codex CLI: `~/.codex/sessions/**/*.jsonl` (or `$CODEX_HOME/sessions`). Runs started by `codex exec` or by
  another agent are skipped, because those prompts were not typed by the user.
- `CLAUDE.md` / `AGENTS.md` (global and per project), only to say whether a similar rule already exists.

Nothing leaves the computer: the script makes no network calls. Quotes in the report are shortened, and
API keys, tokens, passwords, private keys and e-mail addresses are masked.

## Instructions

1. Run `scripts/find_corrections.py` with Python 3.8 or newer, exactly as shipped (standard library only,
   no install). Options go after the script:
   - `--days N` how far back to read (default 30). Large histories can take a minute or two; offer
     `--days 7` for a quick pass.
   - `--agent claude|codex|all` (default all).
   - `--project TEXT` only sessions whose folder path contains TEXT.
   - `--top N` items per section (default 15).
   - `--out FILE` also save the report to FILE. Only when the user asks for a file; it must be inside the
     current folder, and the script refuses anything else.
2. Read the report. It has six sections:
   1. **Things you said again in different sessions**: the strongest signal.
   2. **Correction themes**: correction-like messages that look alike.
   3. **Latest single corrections**.
   4. **Tool calls you rejected, with your reason**.
   5. **Prompts you paste or script again and again**: repeated tasks or automation output.
   6. **Where the friction is**, per project.
3. Judge each item in sections 1 to 4. Keep it only if it is a real correction or a real repeated
   instruction. Drop tests ("reply only OK"), automation output, and plain questions that are not about
   the agent's behavior. When unsure, keep it and say why it is uncertain.
4. For each kept pattern, write one proposal:
   - **Rule**: one or two imperative lines the user could paste (for example "Always use the project's
     package manager (pnpm); never run npm install.").
   - **Where**: the report's "Suggested home" (global instructions when it shows up in several projects,
     else that project's `CLAUDE.md` or `AGENTS.md`), or a skill when the fix is a procedure.
   - **Evidence**: how many sessions, the date range, one short quote.
   - When the report says similar text **already exists**, the rule is written down but not followed:
     propose making it more specific, moving it near the top, or splitting it out, instead of adding a copy.
5. For section 5, list the repeated tasks worth turning into a skill or a slash command, one line each.
   Do not treat automation output as a correction.
6. Present the result in the format below. **Do not edit any file.** If the user then asks you to apply a
   proposal, that is a separate, normal request outside this skill: show the exact change first.

## Output format

```
## Repeated corrections (last N days)
1. <short name> - <sessions> sessions, <first date> to <last date>
   Rule: <text to paste>
   Where: <file or "new skill">
   Evidence: "<short quote>"
   Note: <already exists / uncertain / why>

## Worth automating
- <repeated task> -> <skill or command idea>

## Friction hot spots
- <project>: <what the numbers suggest>

Nothing was changed. You decide what to apply.
```

## Privacy

The report quotes the user's own messages. Keep it in this conversation; do not send it to any other
service, and do not save it unless the user asks (then use `--out`).
