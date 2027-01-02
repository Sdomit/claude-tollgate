import json
import os
import re
import sys
import time

# A prompt is flagged only when it has a coding verb AND a code noun, so "add milk to my
# list" and "how does this function work?" stay unflagged.
CODE_VERB = re.compile(
    r"\b(?:writ|add|creat|generat|implement|build|mak|fix|debug|refactor|renam|convert|port|migrat|"
    r"format|lint|updat|remov|optimi[sz]|bump|upgrad|scaffold|rewrit)\w*",
    re.I,
)
CODE_NOUN = re.compile(
    r"\b(?:scripts?|functions?|methods?|class(?:es)?|modules?|decorators?|parsers?|regex(?:es)?|cli|api|"
    r"endpoints?|tests?|bugs?|crash(?:es)?|tracebacks?|exceptions?|code|boilerplate|type hints?|"
    r"docstrings?|imports?)\b"
    r"|\w\.(?:py|pyw|js|jsx|ts|tsx|json|ya?ml|toml|ps1|sh|bat|cpp|hpp|h|cs|go|rs|sql|html|css)\b"
    r"|\b[a-z][a-z0-9]*_[a-z0-9_]+\b",
    re.I,
)
CLAUDE_ONLY = re.compile(
    r"\b(?:plan|design|architect\w*|review|research|compare|decide|hooks?|skills?|plugins?|mcp|"
    r"artifacts?|browser|blender|unreal|ue5?|claude)\b",
    re.I,
)
# Messages the app sends as a prompt: subagent reports, task and CI notices, slash-command output, compaction
# summaries. They are not typed by the user, so they get no context and are not counted as prompts.
AUTOMATED = ("Another Claude session sent a message", "<cross-session-message", "<task-notification", "<agent-message", "<ci-monitor-event",
             "<side-sessions-event", "<local-command", "<command-name", "<command-message", "[SYSTEM NOTIFICATION",
             "This session is being continued from a previous conversation", "Base directory for this skill:")
# Reminder blocks the app may put before a message; what follows them decides what the message is.
REMINDERS = re.compile(r"^(?:\s*<system-reminder>.*?</system-reminder>)+", re.S)
PASTED = "<pasted_content"


def unpasted(text):
    """Text the user pasted is not what they asked for, so it does not decide the flag.
    A block ends at the closing tag that repeats its opener's id; one scan, no rescans."""
    kept, i = [], 0
    while (start := text.find(PASTED, i)) >= 0:
        head = text.find(">", start)
        if head < 0:
            break
        closer = "</" + text[start + 1:head + 1]
        end = text.find(closer, head)
        if end < 0:
            break
        kept.append(text[i:start])
        i = end + len(closer)
    kept.append(text[i:])
    return " ".join(kept)

STATS = os.path.expanduser("~/.claude/tollgate-stats.jsonl")
CONFIG = os.path.expanduser("~/.claude/tollgate.json")  # "hub_session": the management session's id
# Sent in the hub instead of REMINDER. Task sessions start with TASK so stats can tell them apart.
TASK = "Hub task:"
HUB = ("Tollgate hub: this is the management session. Start each new task the user names as its own linked session "
       f"with fresh context (a fork copies this conversation), its brief beginning \"{TASK}\". Answer questions and "
       "quick checks here, and keep these turns short.")
# Sent with every prompt that is not flagged; the full rules cost about ten times as much.
REMINDER = ("Tollgate: hand self-contained coding jobs to Codex (`codex exec -s workspace-write`), "
            "never with sandbox-bypass flags.")
RULES = (
    "ROUTER RULES (Codex-first):\n"
    "1. Any self-contained coding job (new script/function, tests, mechanical "
    "refactor, bug fix with clear repro, boilerplate, format/lint fixes) goes to Codex, not "
    "your own tokens. Run:\n"
    '   codex exec --skip-git-repo-check -s workspace-write -C "<project dir>" '
    '-c model_reasoning_effort="high" -o "<scratchpad>/codex-out.md" "<self-contained brief>"\n'
    "   Then read ONLY codex-out.md + `git status --short` (it lists new files too); review "
    "`git diff`, run the project's tests, do not re-do the work. Never add sandbox-bypass flags.\n"
    "2. Keep for yourself: planning, design, review of Codex output, cross-file judgment, "
    "anything needing this chat's context, work done through MCP tools or the browser.\n"
    "3. Brief Codex with paths, acceptance check, and 'no explanations'. One codex call per "
    "task; batch small fixes."
)


def codexable(prompt):
    return bool(CODE_VERB.search(prompt) and CODE_NOUN.search(prompt) and not CLAUDE_ONLY.search(prompt))


def hub():
    try:
        with open(CONFIG, encoding="utf-8") as f:
            h = json.load(f).get("hub_session")
    except (OSError, ValueError, AttributeError):
        return ""
    return h if isinstance(h, str) else ""


def log(event):
    try:  # never fail a prompt over the stats log
        os.makedirs(os.path.dirname(STATS), exist_ok=True)
        with open(STATS, "a", encoding="utf-8") as f:
            f.write(json.dumps({"t": time.strftime("%Y-%m-%dT%H:%M:%S"), **event}) + "\n")
    except OSError:
        pass


def main():
    try:
        data = json.load(sys.stdin.buffer)  # bytes: Windows would decode piped text as cp1252
    except ValueError:
        data = {}
    prompt = data.get("prompt") if isinstance(data, dict) else ""
    prompt = prompt.strip() if isinstance(prompt, str) else ""
    sid = data.get("session_id") if isinstance(data, dict) else ""
    if prompt.startswith("/"):
        log({"s": str(sid or "")[:8], "e": "slash"})  # only a turn boundary for stats
        return
    typed = REMINDERS.sub("", prompt).strip()
    if (prompt and not typed) or typed.startswith(AUTOMATED):  # an empty prompt (an image alone) is typed
        log({"s": str(sid or "")[:8], "e": "auto"})
        return

    in_hub = bool(sid) and sid == hub()
    flagged = not in_hub and codexable(unpasted(typed))
    event = {"s": str(sid or "")[:8], "e": "prompt", "flag": flagged}
    if in_hub:
        event["hub"] = True
    elif typed.startswith(TASK):
        event["task"] = True
    log(event)
    ctx = HUB if in_hub else REMINDER
    if flagged:
        try:  # your own rules replace the defaults
            with open(os.path.expanduser("~/.claude/tollgate-rules.md"), encoding="utf-8") as f:
                ctx = f.read().strip() or RULES
        except OSError:
            ctx = RULES
        ctx += "\n>> THIS PROMPT LOOKS CODEX-ABLE: delegate it to Codex unless it clearly is not."

    print(json.dumps({
        "hookSpecificOutput": {
            "hookEventName": "UserPromptSubmit",
            "additionalContext": ctx,
        }
    }))


if __name__ == "__main__":
    main()
