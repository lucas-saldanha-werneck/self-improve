# Changelog

All notable changes to this plugin. Versions follow `.claude-plugin/plugin.json`.

## 0.6.2 (2026-12-27)

execute-reviewed SKILL.md: an approved item that no longer fits its target is now closed with `log --superseded-by`, as in improve-system. Before, the skill closed the run with `--allow-missing`, so the old `[x]` came back in the next run next to the new item. No script changed.

## 0.6.1 (2026-12-27)

improve-system SKILL.md: when an approved item no longer fits its target (`apply-patch` exit 4), the skill now says how to close it: a new SIGN-OFF item plus `log --superseded-by`. Before, it said so only for exit 5, and `finish` refused to close the run. Step 2 is now a list, and three repeated lines are gone. No script changed.

## 0.6.0 (2026-12-26)

Scheduled runs no longer leave the lock behind.

- `SELF_IMPROVE_UNATTENDED=1` marks a run that nobody watches. Its `finish` closes even when an approved item has no log line; the `[x]` stays valid for the next run.
- New `settle` command for the scheduler: after Claude exits, it closes (or aborts) an unattended run that still holds the lock and sends one notice. Runs opened by a person are never touched, and the guard treats `settle` from Claude like `abort`.
- `log --remote HOST` records an applied change whose file is on another machine.

## 0.5.1 (2026-12-06)

improve-system: the bloat check now points to a new `references/skill-diet.md` (method to slim a SKILL.md over ~5,000 characters; always a SIGN-OFF item). SKILL.md grows by about 100 characters.

## 0.5.0 (2026-12-06)

Shorter skills, same behaviour. SKILL.md characters: improve-system 15,734 to 12,517, human-review 8,644 to 6,289, execute-reviewed 7,189 to 5,666. The sections that repeated the steps (Purpose, the short Instructions list, Prerequisites, Limitations, Troubleshooting, Examples, the script table) were merged or removed. Step numbers, gates and exit codes are unchanged. No script changes.

## 0.4.8 (2026-11-14)

- human-review and execute-reviewed: as a last step, sessions opened by `launch_command` in tmux close themselves with `claude-close-self` (skipped when the command is missing, outside tmux, or a question is still open).

## 0.4.7 (2026-11-13)

- Skills: version and tags in the frontmatter, third-person descriptions, Purpose, Prerequisites, Limitations, Troubleshooting and script tables; skill score badges.
- README: demo GIF and badges; add SECURITY.md and this CHANGELOG.

## 0.4.6 (2026-11-13)

- Skills: add author metadata, Instructions and Examples sections (docs only).

## 0.4.5 (2026-11-12)

- apply-patch refuses an item with a user note or one already applied, and keeps file mode and symlinks.
- The approved copy wins over later plan.json edits; render flattens plan text so no checkbox or id can be forged.
- Guard: closes gaps (python options, `ln` into a zone, review files, project CLAUDE.md and memory, Monitor/PowerShell).
- history.jsonl tolerates a broken line; change-log.md is written atomically.

## 0.4.4 (2026-11-11)

- Guard: judge pipes and loops as a whole; `uniq OUT` and `cp -t` count as writes.

## 0.4.3 (2026-11-11)

- Point to the catalog repo's new name, `lucas-tools`.

## 0.4.2 (2026-11-11)

- Catalog renamed to `lucas-tools`.

## 0.4.1 (2026-11-09)

- One-line description, catalog install steps, settings and license sections.

## 0.4.0 (2026-11-08)

- `labels` option: your own words for the fixed text written into the review files.
- `labels`: parse each file with the labels it was written with; stricter clash checks.

## 0.3.0 (2026-11-08)

- Config options: pre-run command, wait lock, extra lint command, language, analyst notes, claude command.
- Config in `~/.config/self-improve` (the old file is still read), created on first run from `config.example.json`.
- `start --force` no longer drops the active run on a busy answer.
- README: credit for the idea.

## 0.2.1 (2026-11-08)

- Windows: path comparison, UTF-8 files, CRLF patches; README shows Windows and Linux test status.
- CI runs the tests on Linux, macOS and Windows.

## 0.2.0 (2026-11-08)

- Bind approval to the reviewed content, block inline code during a run, validate patches.

## 0.1.0 (2026-11-08)

- First release: find repeated corrections, review them with buttons, apply only what you approved.
