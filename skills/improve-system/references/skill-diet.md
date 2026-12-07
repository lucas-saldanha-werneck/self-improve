# Skill diet: same result, fewer tokens

Use when the bloat check finds a SKILL.md over about 5,000 characters. The item is always SIGN-OFF (the user approves before any change), never AUTO.

Method (used on 29 skills on 2026-12-06: 285k to 171k characters, -40%):

1. Delete repetition: sections that restate the steps (Purpose, Prerequisites, Limitations, Troubleshooting, Examples) are merged into the steps or removed.
2. Move fixed command sequences and wait loops into scripts the skill calls.
3. Move rarely needed detail (legacy paths, server mode, incident history) into `references/` files that load only when needed.
4. Never cut: stops, confirmations, user gates, safety rules, criteria, and phrases that tests check.
5. Measure the character count before and after, and put both numbers in the item.
6. One PR per skill repo. Plugin skills go through the repo flow. Private skills (no CI) go through a worktree and a PR.
7. Optional: a second-model review (Codex or Opus) of the slimmed skill before merge. On 2026-12-06 it caught 2 real gaps in one skill.

Skip: skills under about 5,000 characters, a gain under about 10%, and manuals of third-party tools.
