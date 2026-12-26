"""Scheduled runs: `finish` never waits for an answer, `settle` releases a lock left behind, `log --remote`."""
import json

from conftest import IS, last_run_dir, py_command, run
from test_apply_only import normal_run
from test_guard import hook


def unattended(env):
    env["env"]["SELF_IMPROVE_UNATTENDED"] = "1"
    run(env, "start", "--apply-only")
    return last_run_dir(env).name


def lock(env):
    return env["state"] / "active-run.json"


def events(env):
    return [json.loads(x) for x in (env["state"] / "history.jsonl").read_text(encoding="utf-8").splitlines()]


def with_notify(env):
    log, sc = env["tmp"] / "sent.txt", env["tmp"] / "notify.py"
    sc.write_text(f"import sys\nopen({str(log)!r}, 'a').write(sys.argv[1] + '\\n')\n", encoding="utf-8")
    env["env"]["SELF_IMPROVE_NOTIFY_COMMAND"] = py_command(sc)
    return log


def test_attended_finish_still_refuses(env):
    run(env, "start", "--apply-only")
    rid = last_run_dir(env).name
    run(env, "render", rid)
    r = run(env, "finish", rid, "--no-review", ok=False)
    assert r.returncode != 0 and lock(env).exists()


def test_unattended_finish_closes_and_keeps_the_x(env):
    rid = unattended(env)
    run(env, "render", rid)
    r = run(env, "finish", rid, "--no-review")
    assert "R0/S01" in r.stdout and not lock(env).exists()
    # the approved item comes back in the next run
    run(env, "start", "--apply-only")
    approved = json.loads((last_run_dir(env) / "approved.json").read_text(encoding="utf-8"))
    assert [x["id"] for x in approved] == ["S01"]


def test_settle_closes_a_rendered_run(env):
    log = with_notify(env)
    rid = unattended(env)
    run(env, "render", rid)
    run(env, "settle", "--no-review")
    assert not lock(env).exists()
    assert events(env)[-1]["event"] == "finish" and events(env)[-1]["run_id"] == rid
    assert rid in log.read_text(encoding="utf-8")


def test_settle_aborts_a_run_without_render(env):
    rid = unattended(env)
    run(env, "settle", "--no-review")
    assert not lock(env).exists()
    assert events(env)[-1]["event"] == "abort" and events(env)[-1]["run_id"] == rid


def test_settle_leaves_a_person_run_alone(env):
    run(env, "start", "--apply-only")
    before = lock(env).read_text(encoding="utf-8")
    assert "left as it is" in run(env, "settle").stdout
    assert lock(env).read_text(encoding="utf-8") == before


def test_settle_without_lock_is_silent(env):
    log = with_notify(env)
    assert "nothing to do" in run(env, "settle").stdout
    assert not log.exists()


def test_claude_cannot_settle_a_young_run(env):
    unattended(env)
    assert hook(env, "Bash", {"command": f"python3 {IS} settle"})


def test_log_remote(env):
    run(env, "start", "--apply-only")
    rid = last_run_dir(env).name
    args = ("log", rid, "--id", "R0/S01", "--target", str(env["target"]), "--summary", "cut 5 groups")
    assert run(env, *args, "--remote", "web1", ok=False).returncode != 0  # the file is here: not remote
    env["target"].unlink()
    assert run(env, *args, ok=False).returncode != 0  # missing file without --remote still refused
    assert run(env, *args, "--remote", "a b;c", ok=False).returncode != 0
    assert "[on web1] cut 5 groups" in run(env, *args, "--remote", "web1").stdout
    run(env, "render", rid)
    run(env, "finish", rid, "--no-review")


def test_review_session_does_not_inherit_the_mark(env):
    out, hr = env["tmp"] / "mark.txt", env["tmp"] / "hr.py"
    hr.write_text(f"import os\nopen({str(out)!r}, 'w').write(os.getenv('SELF_IMPROVE_UNATTENDED', 'none'))\n",
                  encoding="utf-8")
    env["env"].update(HUMAN_REVIEW_SCRIPT=str(hr), SELF_IMPROVE_UNATTENDED="1")
    run(env, "finish", normal_run(env))
    assert out.read_text(encoding="utf-8") == "none"
