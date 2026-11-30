#!/usr/bin/env python3
"""Read-only report of the corrections you keep repeating to your coding agent.

Reads local transcripts (Claude Code: ~/.claude/projects/*/*.jsonl; Codex CLI: ~/.codex/sessions/**/*.jsonl),
finds instructions you gave more than once, messages that look like corrections, interrupts and rejected
tool calls, and prints a Markdown report. Standard library only, no network, changes nothing.
The only file it can write is the one you name with --out, and only inside the current folder.

  python3 find_corrections.py [--days 30] [--agent all|claude|codex] [--project TEXT] [--top 15] [--out FILE]
"""
import argparse
import glob
import json
import os
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone

HOME = os.path.expanduser("~")
CLAUDE = os.path.expanduser(os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(HOME, ".claude"))
CODEX = os.path.expanduser(os.environ.get("CODEX_HOME") or os.path.join(HOME, ".codex"))

# Hints only (the agent reading the report decides). English, Spanish, Portuguese; accents are stripped first.
HINT = re.compile(
    r"\b(i said|i told you|i asked( you)?|again|wrong|don'?t|do not|stop|not what|you forgot|you ignored|"
    r"why did you|that'?s not|never|always|already (said|told|asked)|did you (check|verify|test)|instead|"
    r"te dije|otra vez|de nuevo|no hagas|nunca|siempre|por que (hiciste|no)|olvidaste|esta mal|"
    r"eu (disse|falei|pedi)|ja (te )?(disse|falei|pedi)|de novo|outra vez|errad\w*|nao (faz|faca|quero|era)|"
    r"voce (esqueceu|ignorou)|para de|pare de|ta errado|esta errado)\b")

TAGS = re.compile(r"<(system-reminder|local-command-caveat|local-command-stdout|local-command-stderr|bash-stdout|"
                  r"bash-stderr|task-notification|environment_context|user_instructions|"
                  r"context_window_protection)\b.*?</\1>", re.S)
CMD = re.compile(r"<command-name>/?([^<]+)</command-name>")
REJECT = "doesn't want to proceed with this tool use"
NO_REASON = ("The user wants to clarify", "Denied by user")

SECRETS = [
    (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(-----END [A-Z ]*PRIVATE KEY-----|\Z)", re.S), "[private-key]"),
    (re.compile(r"\b(sk-[A-Za-z0-9_\-]{16,}|gh[pousr]_[A-Za-z0-9]{20,}|github_pat_\w{20,}|xox[abprs]-[\w\-]{10,}|"
                r"AKIA[0-9A-Z]{16}|AIza[\w\-]{30,}|glpat-[\w\-]{20,}|ya29\.[\w\-]{20,}|"
                r"eyJ[\w\-]{10,}\.[\w\-]{10,}\.[\w\-]{5,})"), "[secret]"),
    (re.compile(r"(?i)\b(bearer)\s+[\w\-.~+/]{8,}=*"), r"\1 [secret]"),
    (re.compile(r"(?i)\b([\w-]*(?:token|api[_-]?key|secret|password|passwd|pwd|passphrase|senha|contrasena)[\w-]*)"
                r"(\s*[:=]\s*)(['\"]?)[^\s'\"]{4,}"), r"\1\2\3[secret]"),
    (re.compile(r"(://[^/\s:@]+:)[^@\s/]+@"), r"\1[secret]@"),
    (re.compile(r"[\w.+-]+@[\w-]+(\.[\w-]+)+"), "[email]"),
    (re.compile(r"\b[A-Fa-f0-9]{32,}\b"), "[hex]"),
    (re.compile(r"\b(?=[\w+\-]*\d)(?=[\w+\-]*[A-Za-z])[\w+\-]{40,}={0,2}"), "[token]"),
]


def redact(s):
    s = s.replace(HOME, "~")
    for rx, rep in SECRETS:
        s = rx.sub(rep, s)
    return s


def norm(s):
    s = unicodedata.normalize("NFKD", s.lower())
    return "".join(c for c in s if not unicodedata.combining(c))


def ts_of(s):
    try:
        d = datetime.fromisoformat(str(s).replace("Z", "+00:00"))
        return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def text_of(content):
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(b.get("text", "") for b in content if isinstance(b, dict) and b.get("type") in
                         ("text", "input_text"))
    return ""


def clean(t):
    t = TAGS.sub("", t)
    m = CMD.search(t)
    if m:  # slash command: keep its arguments and any text after it; a bare command carries no instruction
        a = re.search(r"<command-args>(.*?)</command-args>", t, re.S)
        rest = re.sub(r"<command-(name|message|args)>.*?</command-\1>", "", t, flags=re.S).strip()
        t = ((f"/{m.group(1).strip()} {a.group(1).strip()}" if a and a.group(1).strip() else "") + "\n" + rest)
    return t.strip()


def project_name(cwd):
    return redact(cwd).rstrip("/") or "?"


def mtime(f):
    try:
        return os.path.getmtime(f), f
    except OSError:
        return 0, f


def label(p):
    parts = re.split(r"[\\/]", p)
    return "/".join(parts[-2:]) if len(parts) > 2 else p


class Scan:
    def __init__(self, since, proj):
        self.since, self.proj = since, (proj or "").lower()
        self.msgs, self.rejects = [], []
        self.stats = defaultdict(Counter)
        self.sessions = defaultdict(set)
        self.seen = set()  # resumed or forked sessions copy earlier messages into a new file

    def keep(self, cwd):
        return not self.proj or self.proj in cwd.lower()

    def add_msg(self, agent, sid, ts, cwd, text, after_interrupt):
        text = clean(text)
        if not text or text.startswith(("[Request interrupted", "Caveat:", "<")):
            return
        if (ts, text) in self.seen:
            return
        self.seen.add((ts, text))
        self.sessions[agent].add(sid)
        p = project_name(cwd)
        hint = bool(HINT.search(norm(text))) or after_interrupt
        self.msgs.append({"agent": agent, "sid": sid, "ts": ts, "proj": p, "text": text, "hint": hint})
        self.stats[p]["messages"] += 1

    def claude(self):
        base = os.path.join(CLAUDE, "projects")
        # first level only (subagent files are not you); oldest first, so a resumed copy is the duplicate
        for f in sorted(glob.glob(os.path.join(base, "*", "*.jsonl")), key=mtime):
            slug = os.path.basename(os.path.dirname(f))
            if "scratchpad" in slug or "-private-tmp-" in slug or slug.startswith("-tmp-"):
                continue
            try:
                if os.path.getmtime(f) < self.since.timestamp():
                    continue
                fh = open(f, "rb")
            except OSError:
                continue
            sid, interrupted = os.path.basename(f)[:-6], False
            with fh:
                for line in fh:
                    if b'"type":"user"' not in line or (len(line) > 300000 and REJECT.encode() not in line):
                        continue
                    try:
                        d = json.loads(line.decode("utf-8", "ignore"))
                    except ValueError:
                        continue
                    if (d.get("type") != "user" or d.get("isSidechain") or d.get("isCompactSummary")
                            or d.get("entrypoint") == "sdk-cli"):
                        continue
                    ts = ts_of(d.get("timestamp"))
                    cwd = d.get("cwd") or ""
                    if not ts or ts < self.since or not self.keep(cwd):
                        continue
                    p = project_name(cwd)
                    content = (d.get("message") or {}).get("content")
                    for b in content if isinstance(content, list) else []:
                        if not isinstance(b, dict):
                            continue
                        if b.get("type") == "tool_result":
                            s = text_of(b.get("content")) if not isinstance(b.get("content"), str) else b["content"]
                            if REJECT in s:
                                why = s.split("the user said:", 1)[1].strip() if "the user said:" in s else ""
                                self.stats[p]["rejected tool calls"] += 1
                                if why and not why.startswith(NO_REASON):
                                    self.rejects.append({"ts": ts, "proj": p, "text": why})
                        elif b.get("type") == "text" and "[Request interrupted by user" in b.get("text", ""):
                            self.stats[p]["interrupts"] += 1
                            interrupted = True
                    if d.get("isMeta") or (d.get("origin") or {}).get("kind", "human") != "human":
                        continue
                    t = text_of(content)
                    if t and "[Request interrupted" not in t:
                        self.add_msg("claude", sid, ts, cwd, t, interrupted)
                        interrupted = False

    def codex(self):
        for f in sorted(glob.glob(os.path.join(CODEX, "sessions", "**", "*.jsonl"), recursive=True), key=mtime):
            try:
                if os.path.getmtime(f) < self.since.timestamp():
                    continue
                fh = open(f, encoding="utf-8", errors="ignore")
            except OSError:
                continue
            cwd, ok, ev = "", True, []
            with fh:
                for line in fh:
                    try:
                        d = json.loads(line)
                    except ValueError:
                        continue
                    p = d.get("payload") if isinstance(d.get("payload"), dict) else {}
                    if d.get("type") == "session_meta":
                        cwd = p.get("cwd") or ""
                        src, orig = p.get("source"), str(p.get("originator") or "")
                        # skip runs started by scripts or by another agent: their prompts are not yours
                        ok = not isinstance(src, dict) and orig not in ("codex_exec", "Claude Code") \
                            and self.keep(cwd)
                        if not ok:
                            break
                        continue
                    ts = ts_of(d.get("timestamp"))
                    if not ts or ts < self.since:
                        continue
                    kind = (d.get("type"), p.get("type"))
                    if kind == ("event_msg", "turn_aborted"):
                        ev.append(("abort", ts, ""))
                    elif kind == ("event_msg", "user_message") and isinstance(p.get("message"), str):
                        ev.append(("event", ts, p["message"]))
                    elif kind == ("response_item", "message") and p.get("role") == "user":
                        t = text_of(p.get("content"))
                        if not t.lstrip().startswith(("<", "# AGENTS.md")):  # injected context, not typed
                            ev.append(("item", ts, t))
            if not ok:
                continue
            # newer Codex files log a typed message twice (event and item); older ones only one of them
            use = "event" if any(e[0] == "event" for e in ev) else "item"
            sid, interrupted = os.path.basename(f)[:-6], False
            for k, ts, t in ev:
                if k == "abort":
                    self.stats[project_name(cwd)]["interrupts"] += 1
                    interrupted = True
                elif k == use:
                    self.add_msg("codex", sid, ts, cwd, t, interrupted)
                    interrupted = False


def shingles(text):
    w = re.findall(r"[a-z0-9]+", norm(re.sub(r"(https?://\S+|[~/]\S+)", " ", text)))
    return {" ".join(w[i:i + 2]) for i in range(len(w) - 1)} if len(w) >= 4 else set()


def clusters(msgs, threshold):
    """Groups of near-identical messages (Jaccard of word bigrams), via an inverted index."""
    sh = [shingles(m["text"]) for m in msgs]
    index = defaultdict(list)
    for i, s in enumerate(sh):
        for g in s:
            index[g].append(i)
    parent = list(range(len(msgs)))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    for i, s in enumerate(sh):
        cand = Counter()
        for g in s:
            if len(index[g]) <= 200:  # very common word pairs say nothing
                cand.update(j for j in index[g] if j > i)
        for j, inter in cand.items():
            if inter / len(s | sh[j]) >= threshold:
                parent[find(i)] = find(j)
    groups = defaultdict(list)
    for i, s in enumerate(sh):
        if s:
            groups[find(i)].append(msgs[i])
    out = []
    for g in groups.values():
        g.sort(key=lambda m: m["ts"])
        # the same text re-sent in one session within 2 minutes is an edit or a retry, not a repeat
        kept = [m for k, m in enumerate(g) if not (k and m["sid"] == g[k - 1]["sid"] and
                (m["ts"] - g[k - 1]["ts"]).total_seconds() < 120)]
        if len({m["sid"] for m in kept}) >= 2:
            out.append(kept)
    return sorted(out, key=lambda g: (len({m["sid"] for m in g}), len(g)), reverse=True)


def instruction_files(projects):
    files = [os.path.join(CLAUDE, "CLAUDE.md"), os.path.join(CODEX, "AGENTS.md")]
    for p in projects:
        d = p.replace("~", HOME, 1)
        files += [os.path.join(d, n) for n in ("CLAUDE.md", "AGENTS.md", ".claude/CLAUDE.md")]
    out = {}
    for f in files:
        try:
            if os.path.isfile(f) and os.path.getsize(f) < 2_000_000:
                out[f] = [shingles(par) for par in re.split(r"\n\s*\n|\n(?=[-*] )", open(f, encoding="utf-8",
                                                                                     errors="ignore").read())]
        except OSError:
            pass
    return out


def covered(group, files):
    """The instruction file whose paragraph best overlaps the repeated message, if the overlap is real."""
    s = set().union(*(shingles(m["text"]) for m in group[:5]))
    best, where = 0.0, ""
    for f, pars in files.items():
        for ps in pars:
            if ps and s:
                c = len(s & ps) / min(len(s), len(ps))
                if c > best:
                    best, where = c, f
    return (redact(where), best) if best >= 0.35 else ("", best)


def quote(t, n=240):
    t = re.sub(r"\s+", " ", redact(t)).strip()
    return (t[:n] + "...") if len(t) > n else t


def opening(t):
    return re.sub(r"\s+", " ", norm(t)).strip()[:40]


def sessions_of(g):
    return len({m["sid"] for m in g})


def span(g):
    return f"{sessions_of(g)} sessions, {len(g)} times, {g[0]['ts']:%Y-%m-%d} to {g[-1]['ts']:%Y-%m-%d}"


def report(sc, args, since):
    o = []
    msgs = [m for m in sc.msgs if not (m["text"].startswith("/") and "\n" not in m["text"])]  # plain commands
    # The same 40-character opening in 3+ sessions is a pasted or scripted prompt, not words typed anew.
    by_open = defaultdict(list)
    for m in msgs:
        if len(m["text"]) >= 40:
            by_open[opening(m["text"])].append(m)
    templ = sorted((g for g in by_open.values() if sessions_of(g) >= 3), key=sessions_of, reverse=True)
    tids = {id(m) for g in templ for m in g}
    typed = [m for m in msgs if id(m) not in tids]
    hints = [m for m in typed if m["hint"]]
    o.append("# Correction report (read-only)\n")
    o.append(f"Window: last {args.days} days (since {since:%Y-%m-%d}). Sessions read: "
             + (", ".join(f"{k} {len(v)}" for k, v in sc.sessions.items()) or "none")
             + f". Your messages: {len(sc.msgs)}. Messages that look like corrections: {len(hints)}.")
    o.append("Nothing was changed. Quotes are shortened; secrets, e-mails and long tokens are masked.\n")
    if not sc.msgs:
        o.append("No messages found. Check --days, --agent, --project, or CLAUDE_CONFIG_DIR / CODEX_HOME.")
        return "\n".join(o) + "\n"
    files = instruction_files({m["proj"] for m in typed})
    o.append("## 1. Things you said again in different sessions\n")
    o.append("Strongest signal: the same request in 2+ sessions means a rule or skill is missing or ignored.\n")
    reps = clusters(typed, 0.5)[:args.top]
    for i, g in enumerate(reps, 1):
        projs = sorted({m["proj"] for m in g})
        where, score = covered(g, files)
        o.append(f"### R{i}. {span(g)}")
        o.append("- Suggested home for a rule: " + (f"global instructions (seen in {len(projs)} projects)"
                 if len(projs) > 1 else f"project instructions for {projs[0]}"))
        o.append(f"- Similar text already in {where} (overlap {score:.0%}): written down but not followed"
                 if where else "- Not found in your CLAUDE.md / AGENTS.md files")
        o += [f"  - `{m['ts']:%m-%d}` {quote(m['text'])}" for m in g[:3]] + [""]
    o.append("" if reps else "_None found._\n")
    o.append("## 2. Correction themes\n")
    o.append("Messages with correction words (or sent right after you interrupted), grouped when alike.\n")
    seen = {id(m) for g in reps for m in g}
    themes = clusters([m for m in hints if id(m) not in seen], 0.3)[:args.top]
    for i, g in enumerate(themes, 1):
        o.append(f"### C{i}. {span(g)} ({', '.join(sorted({label(m['proj']) for m in g})[:3])})")
        o += [f"  - `{m['ts']:%m-%d}` {quote(m['text'])}" for m in g[:3]] + [""]
    o.append("" if themes else "_None found._\n")
    o.append("## 3. Latest single corrections\n")
    grouped = seen | {id(m) for g in themes for m in g}
    single = sorted((m for m in hints if id(m) not in grouped), key=lambda m: m["ts"], reverse=True)
    o += [f"- `{m['ts']:%m-%d}` [{label(m['proj'])}] {quote(m['text'], 200)}" for m in single[:args.top]]
    o.append("" if single else "_None found._\n")
    o.append("## 4. Tool calls you rejected, with your reason\n")
    o += [f"- `{r['ts']:%m-%d}` [{label(r['proj'])}] {quote(r['text'], 200)}"
          for r in sorted(sc.rejects, key=lambda r: r["ts"], reverse=True)[:args.top]]
    o.append("" if sc.rejects else "_None found._\n")
    o.append("## 5. Prompts you paste or script again and again\n")
    o.append("Same opening text in 3+ sessions: a repeated task (candidate for a skill or command) or the output "
             "of an automation you set up. Not corrections by themselves.\n")
    o += [f"- {span(sorted(g, key=lambda m: m['ts']))}: {quote(g[-1]['text'], 160)}" for g in templ[:args.top]]
    o.append("" if templ else "_None found._\n")
    o.append("## 6. Where the friction is (per project)\n")
    o.append("| Project | Messages | Correction hints | Interrupts | Rejected tool calls |\n|---|---|---|---|---|")
    typed_hints = Counter(m["proj"] for m in hints)
    rank = sorted(sc.stats.items(), key=lambda kv: (typed_hints[kv[0]] + kv[1]["interrupts"]
                                                    + kv[1]["rejected tool calls"]), reverse=True)
    o += [f"| {label(p)} | {c['messages']} | {typed_hints[p]} | {c['interrupts']} | "
          f"{c['rejected tool calls']} |" for p, c in rank[:args.top]]
    return "\n".join(o) + "\n"


def main():
    ap = argparse.ArgumentParser(description="Read-only report of repeated corrections in local agent sessions.")
    ap.add_argument("--days", type=int, default=30, help="how far back to read (default 30)")
    ap.add_argument("--agent", choices=("all", "claude", "codex"), default="all")
    ap.add_argument("--project", default="", help="only sessions whose folder path contains this text")
    ap.add_argument("--top", type=int, default=15, help="items per section (default 15)")
    ap.add_argument("--out", default="", help="also save the report to this file, inside the current folder")
    args = ap.parse_args()
    since = datetime.now(timezone.utc) - timedelta(days=max(args.days, 1))
    sc = Scan(since, args.project)
    if args.agent in ("all", "claude"):
        sc.claude()
    if args.agent in ("all", "codex"):
        sc.codex()
    text = report(sc, args, since)
    sys.stdout.write(text)
    if args.out:
        cwd = os.path.realpath(os.getcwd())
        dest = os.path.realpath(os.path.join(cwd, args.out))
        if not dest.startswith(cwd + os.sep):
            sys.exit("--out must be a file inside the current folder; nothing was saved")
        with open(dest, "w", encoding="utf-8") as f:
            f.write(text)
        print(f"\nSaved to {dest}", file=sys.stderr)


if __name__ == "__main__":
    main()
