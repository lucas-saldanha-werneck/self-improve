"""The marketplace edition in agensi/: one standalone, read-only script, and a text-only ZIP.
Builds its own fake Claude Code and Codex history under tmp_path; never reads the real one.
Fake secrets are built by concatenation so no literal secret sits in this file."""
import ast
import json
import os
import shutil
import subprocess
import sys
import zipfile

ROOT = os.path.realpath(os.path.join(os.path.dirname(__file__), ".."))
SCRIPT = os.path.join(ROOT, "agensi", "scripts", "find_corrections.py")
STDLIB = getattr(sys, "stdlib_module_names", None)


def env_for(tmp_path):
    e = {"PATH": os.environ.get("PATH", os.defpath), "HOME": str(tmp_path), "LANG": "C.UTF-8",
         "CLAUDE_CONFIG_DIR": str(tmp_path / "claude"), "CODEX_HOME": str(tmp_path / "codex"),
         "PYTHONIOENCODING": "utf-8"}
    for k in ("SYSTEMROOT", "TEMP", "TMP", "USERPROFILE"):
        if os.name == "nt" and k in os.environ:
            e[k] = os.environ[k]
    return e


def write_jsonl(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(json.dumps(r, separators=(",", ":")) for r in rows) + "\n", encoding="utf-8")


def user(text, ts, cwd="/work/shop"):
    return {"type": "user", "timestamp": ts, "cwd": cwd, "entrypoint": "cli", "origin": {"kind": "human"},
            "message": {"role": "user", "content": text}}


def fake_history(tmp_path, secret):
    proj = tmp_path / "claude" / "projects" / "-work-shop"
    rule = "please use pnpm for every install in this repo, not npm"
    write_jsonl(proj / "s1.jsonl", [user(rule, "2099-01-01T10:00:00Z"),
                                    user("that's wrong, I told you to run the tests first", "2099-01-01T10:05:00Z")])
    write_jsonl(proj / "s2.jsonl", [user("again: " + rule, "2099-01-02T10:00:00Z"),
                                    user("stop printing my key " + secret + " in the logs", "2099-01-02T10:01:00Z")])
    # a resumed session copies the earlier messages: they must not count twice
    write_jsonl(proj / "s3.jsonl", [user(rule, "2099-01-01T10:00:00Z")])
    os.utime(proj / "s3.jsonl", (2e9, 2e9))
    write_jsonl(proj / "s4.jsonl", [dict(user("headless prompt please use pnpm for every install",
                                              "2099-01-03T10:00:00Z"), entrypoint="sdk-cli")])
    cx = tmp_path / "codex" / "sessions" / "2099" / "01" / "03"
    meta = {"type": "session_meta", "timestamp": "2099-01-03T09:00:00Z",
            "payload": {"cwd": "/work/api", "originator": "codex-tui", "source": "cli"}}
    item = {"type": "response_item", "timestamp": "2099-01-03T09:01:00Z",
            "payload": {"type": "message", "role": "user",
                        "content": [{"type": "input_text", "text": "do not touch the migrations folder again"}]}}
    ctx = {"type": "response_item", "timestamp": "2099-01-03T09:00:30Z",
           "payload": {"type": "message", "role": "user",
                       "content": [{"type": "input_text", "text": "<environment_context>x</environment_context>"}]}}
    write_jsonl(cx / "rollout-a.jsonl", [meta, ctx, item])
    auto = dict(meta, payload={"cwd": "/work/api", "originator": "codex_exec", "source": "exec"})
    write_jsonl(cx / "rollout-b.jsonl", [auto, {"type": "event_msg", "timestamp": "2099-01-03T09:02:00Z",
                                                "payload": {"type": "user_message", "message": "scripted prompt"}}])


def run(tmp_path, *args, cwd=None):
    """Runs a copy of the script alone, fed through stdin, the way a marketplace agent runs it."""
    iso = tmp_path / "iso"
    iso.mkdir(exist_ok=True)
    shutil.copy(SCRIPT, iso / "s.py")
    with open(iso / "s.py", "rb") as fh:
        return subprocess.run([sys.executable, "-I", "-", "--days", "36500", *args], stdin=fh,
                              capture_output=True, cwd=str(cwd or iso), env=env_for(tmp_path), timeout=120)


def snapshot(d):
    return sorted((os.path.relpath(os.path.join(r, f), d), os.path.getsize(os.path.join(r, f)))
                  for r, _, fs in os.walk(d) for f in fs)


def test_script_is_standalone():
    tree = ast.parse(open(SCRIPT, encoding="utf-8").read())
    mods = {a.name.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    mods |= {n.module.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
    assert not any(isinstance(n, ast.ImportFrom) and n.level for n in ast.walk(tree))
    assert not mods & {"socket", "urllib", "http", "requests", "subprocess", "ftplib", "smtplib"}
    if STDLIB:
        assert mods <= set(STDLIB), mods - set(STDLIB)
    names = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
    assert "__file__" not in names  # it cannot find its own folder, so it must not try


def test_report_from_fake_history(tmp_path):
    secret = "sk-" + "ant-" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4"
    fake_history(tmp_path, secret)
    before = snapshot(tmp_path / "claude") + snapshot(tmp_path / "codex")
    r = run(tmp_path)
    out = r.stdout.decode("utf-8")
    assert r.returncode == 0, r.stderr.decode()
    assert "Sessions read: claude 2, codex 1" in out
    assert "### R1. 2 sessions, 2 times" in out and "pnpm" in out
    assert "I told you to run the tests" in out
    assert "migrations folder" in out
    assert "scripted prompt" not in out and "headless prompt" not in out and "environment_context" not in out
    assert secret not in out and "[secret]" in out
    assert snapshot(tmp_path / "claude") + snapshot(tmp_path / "codex") == before  # read-only
    assert os.listdir(tmp_path / "iso") == ["s.py"]  # nothing written next to it either


def test_out_stays_in_cwd(tmp_path):
    fake_history(tmp_path, "x")
    work = tmp_path / "work"
    work.mkdir()
    r = run(tmp_path, "--out", os.path.join("..", "escape.md"), cwd=work)
    assert r.returncode != 0 and not (tmp_path / "escape.md").exists()
    r = run(tmp_path, "--out", "report.md", cwd=work)
    assert r.returncode == 0 and (work / "report.md").read_text(encoding="utf-8") == r.stdout.decode("utf-8").replace("\r\n", "\n")


def test_redaction():
    src = open(SCRIPT, encoding="utf-8").read().replace('if __name__ == "__main__":', "if False:")
    ns = {}
    exec(compile(src, "s", "exec"), ns)
    redact = ns["redact"]
    pieces = ["gh" + "p_" + "A" * 36, "xox" + "b-1234567890-abcdefghij", "AKI" + "A" + "B" * 16,
              "AIz" + "a" + "C" * 35, "eyJ" + "a" * 12 + ".eyJ" + "b" * 12 + ".sig123456",
              "-----BEGIN RSA PRIVATE" + " KEY-----\nabc\n-----END RSA PRIVATE KEY-----"]
    for p in pieces:
        assert p not in redact("value " + p + " end"), p
    pw = "hun" + "ter2xyz"
    for line in ["OPENAI_API_" + "KEY=" + "abcd1234efgh", "pass" + "word: " + pw, "Authorization: Bea" + "rer " + pw,
                 "https://bob:" + pw + "@example.org/x", "write to someone" + "@example.org"]:
        out = redact(line)
        assert pw not in out and "abcd1234efgh" not in out and "someone@" not in out, out
    assert redact("use the token approach on 2026-11-30") == "use the token approach on 2026-11-30"


def test_build_zip_is_text_only():
    bash = shutil.which("bash")
    if not bash:
        return
    r = subprocess.run([bash, os.path.join(ROOT, "scripts", "build-agensi.sh")], capture_output=True, cwd=ROOT)
    assert r.returncode == 0, r.stderr.decode()
    z = zipfile.ZipFile(os.path.join(ROOT, "dist", "agensi", "self-improve.zip"))
    assert sorted(z.namelist()) == ["SKILL.md", "scripts/find_corrections.py"]
    for n in z.namelist():
        z.read(n).decode("utf-8")
    skill = z.read("SKILL.md").decode("utf-8")
    assert skill.startswith("---\nname: self-improve\ndescription: ")
    assert "github" not in skill.lower()
