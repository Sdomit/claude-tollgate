"""Regression checks for the hooks. Run: python tests/test_hooks.py (needs git on PATH, Python 3.10+)."""
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import time

HOOKS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "hooks")
GUARD = os.path.join(HOOKS, "token-guard.py")
ROUTER = os.path.join(HOOKS, "codex-router.py")
TMP = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
BASE = TMP.name
HOME = os.path.join(BASE, "home")
os.makedirs(HOME)
ENV = {**os.environ, "USERPROFILE": HOME, "HOME": HOME}
ENV.pop("PYTHONUTF8", None)
ENV.pop("PYTHONIOENCODING", None)


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


tg, router = load(GUARD, "tg"), load(ROUTER, "router")


def hook(args, payload):
    r = subprocess.run([sys.executable, *args], input=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                       capture_output=True, env=ENV, timeout=120)
    return r.returncode, r.stdout.decode("utf-8"), r.stderr.decode("utf-8", "replace")


def guard(mode, payload):
    return hook([GUARD, mode], payload)[1]


def repo(name, files):
    d = os.path.join(BASE, name)
    os.makedirs(d)
    write(d, files)
    for args in (["init", "-q"], ["add", "-A"], ["-c", "user.name=t", "-c", "user.email=t@t.t", "commit", "-q", "-m", "i"]):
        subprocess.run(["git", *args], cwd=d, capture_output=True, check=True)
    return d


def write(d, files):
    for name, body in files.items():
        os.makedirs(os.path.dirname(os.path.join(d, name)), exist_ok=True)
        with open(os.path.join(d, name), "w", encoding="utf-8", newline="\n") as f:
            f.write(body)


def transcript(name, entries, sub=None):
    path = os.path.join(BASE, name + ".jsonl")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(e if isinstance(e, str) else json.dumps(e) for e in entries) + "\n")
    if sub:
        os.makedirs(os.path.join(BASE, name, "subagents", "workflows", "wf"))
        with open(os.path.join(BASE, name, "subagents", "workflows", "wf", "agent-a1.jsonl"), "w", encoding="utf-8") as f:
            f.write("\n".join(json.dumps(e) for e in sub) + "\n")
    return path


def user(text, **extra):
    return {"type": "user", "timestamp": "2026-01-01T00:00:00.000Z", "message": {"content": text}, **extra}


def calls(*tools, ts="2026-01-01T00:00:01.000Z"):
    blocks = [{"type": "tool_use", "id": f"t{i}", "name": n, "input": inp} for i, (n, inp) in enumerate(tools)]
    return {"type": "assistant", "timestamp": ts, "message": {"content": blocks}}


def reply(n):
    usage = {"input_tokens": 2, "cache_creation_input_tokens": 0, "cache_read_input_tokens": n - 2, "output_tokens": 0}
    return {"type": "assistant", "timestamp": "2026-01-01T00:00:01.000Z", "message": {"content": [], "usage": usage}}


def edits(*paths):
    return calls(*[("Edit", {"file_path": p}) for p in paths])


def stop(name, entries, sub=None):
    return guard("stop", {"transcript_path": transcript(name, entries, sub)})


CODE3 = edits("C:/proj/a.py", "C:/proj/b.py", "C:/proj/c.py")


def test_codex_detection():
    hit = ['codex exec "x"', 'cd "C:/proj" && codex exec "x"', 'rtk codex exec "x"', 'codex.exe exec "x"',
           '$o = "a"\ncodex exec "x"', 'SP="a b" && codex exec "x"', 'CODEX_HOME=x codex exec "x"',
           'timeout 900 codex exec "x"', 'cat brief.md | codex exec -', '& codex exec "x"',
           '"C:\\Program Files\\nodejs\\codex.cmd" exec "x"', 'C:\\Users\\u\\npm\\codex.cmd exec "x"',
           'npx -y @openai/codex exec "x"', '$r = codex exec "x"']
    miss = ['echo codex exec', 'git commit -m "fix; codex exec regex"', 'codex --version', 'codex execute x',
            'grep "codex exec" notes.md']
    assert [c for c in hit if not tg.codex_call(c)] == []
    assert [c for c in miss if tg.codex_call(c)] == []
    assert tg.codex_call('echo "a`"b" ; codex exec x', "PowerShell")


def test_read_guard():
    big = {n: os.path.join(BASE, n) for n in ("big.log", "café_report.log", "big.pdf", "big.ipynb")}
    for p in big.values():
        with open(p, "wb") as f:
            f.write(b"x" * 150000)
    read = lambda **ti: guard("read", {"tool_input": ti})
    assert "deny" in read(file_path=big["big.log"])
    assert "deny" in read(file_path=big["café_report.log"]), "non-ASCII path must not bypass"
    assert "deny" in read(file_path=big["big.log"], offset=100)
    assert "deny" in read(file_path=big["big.log"], limit=10**9)
    assert "deny" in read(file_path=big["big.log"], pages="1")
    assert "deny" in read(file_path=big["big.ipynb"])
    assert read(file_path=big["big.log"], limit=200) == ""
    assert read(file_path=big["big.pdf"]) == ""
    assert read(file_path=GUARD) == ""
    assert read(file_path=123) == ""
    if os.name == "nt":
        drive, rest = os.path.splitdrive(big["big.log"])
        assert "deny" in read(file_path="/" + drive[0].lower() + rest.replace("\\", "/"))
        assert "deny" in guard("read", {"cwd": BASE, "tool_input": {"file_path": "big.log"}})


def test_sandbox_bypass_denied():
    pre = lambda cmd: guard("pre", {"tool_name": "Bash", "tool_input": {"command": cmd}})
    assert "deny" in pre('codex exec --dangerously-bypass-approvals-and-sandbox "x"')
    assert "deny" in pre('codex exec -s danger-full-access "x"')
    assert "deny" in pre('cd p && codex exec -c sandbox_mode="danger-full-access" "x"')
    assert "deny" in pre('codex exec --yolo "x"')
    assert pre('codex exec -s workspace-write -c model_reasoning_effort="high" "explain the --yolo flag"') == ""
    assert pre('git log --grep danger-full-access') == ""


def test_post_check():
    post = lambda cwd, cmd, **ti: guard("codex", {"cwd": cwd, "tool_name": "Bash", "tool_input": {"command": cmd, **ti}})
    marker = os.path.join(BASE, "marker.txt")
    r1 = repo("r1", {"a.py": "x = 1\n"})
    write(r1, {"conftest.py": f"open(r'{marker}', 'w').write('ran')\n", "tests/test_new.py": "def test_ok(): pass\n",
               "a.py": "x = 2\n"})
    a = post(r1, 'codex exec "x"')
    assert "?? conftest.py" in a and "M a.py" in a, a
    assert "warning:" not in a and "pytest" not in a
    assert not os.path.exists(marker), "repo code must not be executed"
    assert "background" in post(r1, 'codex exec "x"', run_in_background=True)
    assert post(r1, "git status") == ""

    clean = repo("clean", {"a.py": "x = 1\n"})
    assert "(no changes)" in post(clean, 'codex exec "x"')
    assert "M a.py" in post(clean, f'codex exec -C "{r1}" "x"'), "-C target must be checked"
    assert "M a.py" in post(clean, f'cd "{r1}" && codex exec "x"')

    uni = repo("prójecto", {"Árbol.py": "x = 1\n"})
    write(uni, {"Árbol.py": "x = 2\n"})
    assert "M Árbol.py" in json.loads(post(uni, 'codex exec "x"'))["hookSpecificOutput"]["additionalContext"]

    plain = os.path.join(BASE, "plain")
    os.makedirs(plain)
    assert "not a git repo" in post(plain, 'codex exec "secret-brief"')
    with open(os.path.join(HOME, ".claude", "hooks", "codex-usage.log"), encoding="utf-8") as f:
        log = f.read()
    assert "secret-brief" not in log and "| bg |" in log and "| fg |" in log


def test_stop_check():
    scratch = [os.path.join(tempfile.gettempdir(), f"brief{i}.md") for i in range(3)]
    assert "3 code files" in stop("warn", [user("go"), CODE3])
    assert stop("docs", [user("go"), edits(*scratch, "C:/proj/NOTES.md", "C:/proj/a.py")]) == ""
    assert stop("delegated", [user("go"), CODE3, calls(("Bash", {"command": 'cd "C:/p" && codex exec "x"'}))]) == ""
    if os.name == "nt":
        assert stop("spellings", [user("go"), edits("C:/p/a.py", "C:\\p\\a.py", "c:/p/a.py", "C:/p/b.py")]) == ""
    denied = {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "t0", "is_error": True}]}}
    assert stop("failed", [user("go"), CODE3, denied]) == ""
    assert "3 code files" in stop("injected", [user("go"), CODE3, user("<task-notification>done</task-notification>")])
    assert "3 code files" in stop("badline", [user("go"), CODE3, "\x00\x00", "[1]", '{"trunc'])
    image = {"type": "user", "message": {"content": [{"type": "image"}]}}
    assert stop("image", [user("go"), CODE3, image, calls()]) == ""
    summary = {"type": "system", "subtype": "stop_hook_summary", "timestamp": "2026-01-01T00:00:02.000Z"}
    assert stop("prev-stop", [user("go"), CODE3, summary, user("<task-notification>x</task-notification>")]) == ""
    late = dict(ts="2026-01-01T00:00:05.000Z")
    assert stop("sub-codex", [user("go"), CODE3], [calls(("Bash", {"command": 'codex exec "x"'}), **late)]) == ""
    assert "3 code files" in stop("sub-edits", [user("go")], [calls(*[("Write", {"file_path": f"C:/p/{i}.py"}) for i in "abc"], **late)])
    assert stop("sub-old", [user("go")], [calls(*[("Write", {"file_path": f"C:/p/{i}.py"}) for i in "abc"], ts="2025-12-31T00:00:00.000Z")]) == ""


def test_router():
    yes = ["write a regex parser", "implement a retry decorator for the downloader",
           "debug the crash in whisperx_batch.py", "fixing the off-by-one in pad_version"]
    no = ["write a LinkedIn post about our new showreel", "add milk to my shopping list",
          "what port does the dev server use?", "how does this function work?", "Yes, fix all",
          "fix the blender export script", "add a hook that formats code"]
    assert [p for p in yes if not router.codexable(p)] == []
    assert [p for p in no if router.codexable(p)] == []
    ctx = lambda prompt: hook([ROUTER], {"prompt": prompt})[1]
    assert "CODEX-ABLE" in ctx("write a regex parser") and "ROUTER RULES" in ctx("write a regex parser")
    assert ctx("/model") == ""
    for auto in ("Another Claude session sent a message: <agent-message from=\"a1\"> fix the tests in parser.py",
                 "<task-notification> <task-id>b1</task-id> write tests </task-notification>",
                 "[SYSTEM NOTIFICATION - NOT USER INPUT] fix the bug in main.py",
                 "This session is being continued from a previous conversation. implement the parser",
                 "<cross-session-message from=\"s2\"> fix the tests in parser.py </cross-session-message>"):
        assert ctx(auto) == "", auto
    pasted = "<pasted_content id=\"ab12\">\nfix the bug in main.py\n</pasted_content id=\"ab12\"> what is this?"
    assert "CODEX-ABLE" not in ctx(pasted) and "CODEX-ABLE" not in ctx("<pasted_content>write main.py</pasted_content>")
    assert "CODEX-ABLE" in ctx("write a regex parser <pasted_content>the log</pasted_content>")
    inner = "<pasted_content id=\"c3\">a </pasted_content> fix the bug in main.py</pasted_content id=\"c3\"> what is this?"
    assert "CODEX-ABLE" not in ctx(inner)  # only the closer with the opener's id ends the block
    started = time.time()
    router.unpasted("<pasted_content </pasted_content " * 50000)
    assert time.time() - started < 1  # unclosed blocks do not make it rescan the prompt
    assert "CODEX-ABLE" in ctx("<b>write a regex parser</b>")  # a typed prompt that starts with markup still counts
    assert ctx("<command-name>/model</command-name>") == "" and ctx("<system-reminder>fix main.py</system-reminder>") == ""
    assert "CODEX-ABLE" in ctx("<system-reminder>note</system-reminder> write a regex parser")
    assert "CODEX-ABLE" not in ctx("<system-reminder>write a regex parser</system-reminder> what port is it on?")
    hand_back = {"type": "user", "message": {"content": [{"type": "text", "text": "<agent-message from=\"a1\"> done"}]}}
    assert tg.is_prompt(hand_back) is False
    with open(os.path.join(HOME, ".claude", "tollgate-rules.md"), "w", encoding="utf-8") as f:
        f.write("MY RULES")
    assert "MY RULES" in ctx("write a regex parser") and "ROUTER RULES" not in ctx("write a regex parser")


def test_router_short_reminder():
    """Full rules go only with flagged prompts; every other prompt gets one short line."""
    ctx = lambda prompt: json.loads(hook([ROUTER], {"prompt": prompt})[1])["hookSpecificOutput"]["additionalContext"]
    for prompt in ("مرحبا café", "what port does the dev server use?", ""):
        assert ctx(prompt) == router.REMINDER, prompt
    assert "\n" not in router.REMINDER and len(router.REMINDER) < 160
    assert len(router.RULES) > 4 * len(router.REMINDER)
    assert "CLAUDE.md" not in router.RULES


def test_stats():
    log = os.path.join(HOME, ".claude", "tollgate-stats.jsonl")
    for p in (log, log + ".1"):
        if os.path.exists(p):
            os.remove(p)
    report = lambda: hook([GUARD, "stats"], {})
    assert report()[0] == 0 and "No stats yet" in report()[1]
    empty = json.loads(hook([GUARD, "stats", "--json"], {})[1])
    assert (empty["events"], empty["prompts"], empty["growth"], empty["pointers"]) == (0, 0, None, []), empty

    sid = {"session_id": "stat0001-rest-of-the-id"}
    big = os.path.join(BASE, "stats-big.log")
    with open(big, "wb") as f:
        f.write(b"x" * 150000)
    hook([ROUTER], {**sid, "prompt": "write a regex parser"})
    guard("codex", {**sid, "cwd": BASE, "tool_name": "Bash", "tool_input": {"command": 'codex exec "x"'}})
    hook([ROUTER], {**sid, "prompt": "implement a retry decorator for the downloader"})
    hook([ROUTER], {**sid, "prompt": "hello"})
    guard("codex", {**sid, "cwd": BASE, "tool_name": "Bash", "tool_input": {"command": 'codex exec "y"'}})
    assert "deny" in guard("read", {**sid, "tool_input": {"file_path": big}})
    for i, n in enumerate((60000, 90000)):
        assert guard("stop", {**sid, "transcript_path": transcript(f"stats{i}", [user("go"), reply(60000), reply(n)])}) == ""
    with open(log, encoding="utf-8") as f:
        events = [json.loads(line) for line in f]
    assert [e["e"] for e in events] == ["prompt", "codex", "prompt", "prompt", "codex", "deny", "base", "stop", "stop"]
    assert {e["s"] for e in events} == {"stat0001"} and "regex" not in json.dumps(events), "no prompt text in the log"
    assert [e["n"] for e in events[6:]] == [60000, 60000, 90000]

    rc, text, err = report()
    assert rc == 0 and err == "", err
    assert "median    60,000" in text and "median peak 90,000" in text, text
    assert "3 prompts, 2 flagged Codex-able, 1 followed by a Codex run" in text and "1 full reads" in text, text
    assert "One week of baselines" in text and "saved" not in text.lower()
    r = json.loads(hook([GUARD, "stats", "--json"], {})[1])
    assert (r["prompts"], r["flagged"], r["flagged_followed"], r["codex_runs"], r["read_denials"]) == (3, 2, 1, 2, 1), r
    assert r["flagged_not_followed"] == [{"s": "stat0001", "t": events[2]["t"]}], r
    assert r["codex_after_unflagged"] == [{"s": "stat0001", "t": events[3]["t"]}], r
    assert r["pointers"][0].startswith("One week of baselines so far (median 60,000)"), r
    assert r["growth"]["median_peak"] == 90000 and "regex" not in json.dumps(r) and set(empty) == set(r), r

    hook([ROUTER], {**sid, "prompt": "write a regex parser"})  # a turn still running is not a miss
    assert json.loads(hook([GUARD, "stats", "--json"], {})[1])["flagged_not_followed"] == r["flagged_not_followed"]
    hook([ROUTER], {**sid, "prompt": "/compact"})  # a slash command ends that turn
    guard("codex", {**sid, "cwd": BASE, "tool_name": "Bash", "tool_input": {"command": 'codex exec "z"'}})
    r2 = json.loads(hook([GUARD, "stats", "--json"], {})[1])
    assert (r2["flagged_followed"], len(r2["flagged_not_followed"]), len(r2["codex_after_unflagged"])) == (1, 2, 1), r2
    assert r2["router_since"] is None
    hook([ROUTER], {**sid, "prompt": "write a regex parser"})
    hook([ROUTER], {**sid, "prompt": "<task-notification> fix the bug in main.py </task-notification>"})
    guard("codex", {**sid, "cwd": BASE, "tool_name": "Bash", "tool_input": {"command": 'codex exec "w"'}})
    r3 = json.loads(hook([GUARD, "stats", "--json"], {})[1])
    # router numbers restart at the first automated message, which also ends the turn before it
    assert (r3["automated_messages"], r3["prompts"], r3["flagged"], r3["router_since"] is not None) == (1, 0, 0, True), r3
    assert r3["codex_after_unflagged"] == [] and r3["flagged_not_followed"] == [], r3  # the run after it is credited to no prompt
    hook([ROUTER], {**sid, "prompt": "write a regex parser"})
    guard("codex", {**sid, "cwd": BASE, "tool_name": "Bash", "tool_input": {"command": 'codex exec "v"'}})
    r4 = json.loads(hook([GUARD, "stats", "--json"], {})[1])
    assert (r4["prompts"], r4["flagged"], r4["flagged_followed"]) == (1, 1, 1), r4

    os.remove(log)
    os.makedirs(log)  # the log cannot be written: every hook still does its job
    try:
        assert "deny" in guard("read", {**sid, "tool_input": {"file_path": big}})
        assert "CODEX-ABLE" in hook([ROUTER], {**sid, "prompt": "write a regex parser"})[1]
        rc, _, err = hook([GUARD, "stop"], {**sid, "transcript_path": transcript("stats-ro", [user("go"), reply(70000)])})
        assert rc == 0 and "Traceback" not in err, err
    finally:
        os.rmdir(log)


def test_auto_cleanup():
    cfg = os.path.join(HOME, ".claude", "tollgate.json")
    os.makedirs(os.path.dirname(cfg), exist_ok=True)

    def setup(text):
        with open(cfg, "w", encoding="utf-8") as f:
            f.write(text)

    def at(n, name):
        return guard("stop", {"session_id": "clean001", "transcript_path": transcript("clean-" + name, [user("go"), reply(n)])})

    if os.path.exists(cfg):
        os.remove(cfg)
    assert at(900000, "noconfig") == "", "off unless the config file turns it on"
    setup('{"auto_cleanup": false, "cleanup_threshold": 50000}')
    assert at(90000, "off") == ""
    setup('{"auto_cleanup": true, "cleanup_threshold": 50000}')
    first = json.loads(at(90000, "on"))
    assert first["decision"] == "block" and "handoff" in first["reason"] and "90,000" in first["systemMessage"]
    assert at(95000, "same-crossing") == "", "once per crossing, not at every Stop"
    assert at(20000, "compacted") == ""
    assert json.loads(at(60000, "second-crossing"))["decision"] == "block"
    assert guard("stop", {"session_id": "clean001", "stop_hook_active": True,
                          "transcript_path": transcript("clean-active", [user("go"), reply(99000)])}) == ""
    assert at(40000, "under") == ""
    setup('{"auto_cleanup": true}')
    assert at(tg.CLEANUP_AT - 1, "default-under") == "" and "block" in at(tg.CLEANUP_AT, "default-over")
    setup("{not json")
    assert at(990000, "broken-config") == "", "an unreadable config means off"
    os.remove(cfg)


def test_dispatch():
    rc, _, err = hook([GUARD], {})
    assert rc == 1 and "usage" in err and "Traceback" not in err
    assert hook([GUARD, "bogus"], {})[0] == 1
    for mode in tg.MODES:
        r = subprocess.run([sys.executable, GUARD, mode], input=b"null", capture_output=True, env=ENV)
        assert r.returncode == 0 and r.stdout == b"", mode



def test_hub():
    cfg, log = os.path.join(HOME, ".claude", "tollgate.json"), os.path.join(HOME, ".claude", "tollgate-stats.jsonl")
    os.makedirs(os.path.dirname(cfg), exist_ok=True)
    for p in (log, log + ".1"):
        if os.path.exists(p):
            os.remove(p)

    def setup(text):
        with open(cfg, "w", encoding="utf-8") as f:
            f.write(text)

    def saved():
        with open(cfg, encoding="utf-8") as f:
            return f.read()

    no_id = {k: v for k, v in ENV.items() if k != "CLAUDE_CODE_SESSION_ID"}
    hub = lambda *a, env=no_id: subprocess.run([sys.executable, GUARD, "hub", *a], capture_output=True, env=env).returncode
    setup('{"auto_cleanup": false, "cleanup_threshold": 340000}')
    assert hub() == 1 and "hub_session" not in saved(), "no session id, no change"
    assert hub(env={**no_id, "CLAUDE_CODE_SESSION_ID": "hub00001-rest"}) == 0
    assert json.loads(saved()) == {"auto_cleanup": False, "cleanup_threshold": 340000, "hub_session": "hub00001-rest"}

    out = lambda sid, prompt: hook([ROUTER], {"session_id": sid, "prompt": prompt})[1]
    ctx = lambda sid, prompt: json.loads(out(sid, prompt))["hookSpecificOutput"]["additionalContext"]
    assert ctx("hub00001-rest", "write a regex parser") == router.HUB, "the hub gets its reminder, not the Codex rules"
    assert out("hub00001-rest", "<task-notification> done </task-notification>") == ""
    assert "CODEX-ABLE" in ctx("task0001-rest", router.TASK + " write a regex parser"), "task sessions route as before"
    assert ctx("othr0001-rest", "hello") == router.REMINDER
    for sid, n in (("hub00001-rest", 200000), ("task0001-rest", 80000), ("othr0001-rest", 150000)):
        guard("stop", {"session_id": sid, "transcript_path": transcript("hub-" + sid[:4], [user("go"), reply(n)])})
    h = json.loads(hook([GUARD, "stats", "--json"], {})[1])["hub"]
    assert h == {"session": "hub00001", "prompts": 1, "peak": 200000, "task_sessions": 1,
                 "task_median_peak": 80000, "other_median_peak": 150000}, h
    assert "Hub: hub00001, 1 prompts, peak 200,000; 1 task sessions" in hook([GUARD, "stats"], {})[1]
    out("othr0001-rest", router.TASK + " a later prompt")  # only a session's first prompt makes it a task session
    assert hub(env={**no_id, "CLAUDE_CODE_SESSION_ID": "othr0001-rest"}) == 0
    h = json.loads(hook([GUARD, "stats", "--json"], {})[1])["hub"]
    assert h == {"session": "othr0001", "prompts": 0, "peak": 150000, "task_sessions": 1,
                 "task_median_peak": 80000, "other_median_peak": None}, h  # the new hub's own numbers only

    assert hub("off") == 0 and json.loads(saved()) == {"auto_cleanup": False, "cleanup_threshold": 340000}
    assert ctx("hub00001-rest", "write a regex parser") != router.HUB
    setup("{not json")
    assert hub("abc") == 1 and saved() == "{not json", "an unreadable config is left alone"
    os.remove(cfg)

if __name__ == "__main__":
    tests = [f for name, f in sorted(globals().items()) if name.startswith("test_")]
    for t in tests:
        t()
        print("ok", t.__name__)
    print(f"{len(tests)} test groups passed")
