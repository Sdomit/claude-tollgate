# Tollgate

**Send the coding to Codex. Keep Claude for the thinking.**

Tollgate is a small set of Claude Code hooks. It reminds Claude to hand self-contained coding jobs to the Codex CLI, checks what Codex changed, blocks the most common ways a session burns tokens for nothing, and keeps a small log so you can see over time whether any of it is working.

Two Python files and one skill, standard library only, no background service.

![Tollgate hooks reacting to a prompt, a Codex run, a sandbox bypass, a large read and unrouted edits](docs/demo.gif)

<details>
<summary>Same thing as a still image</summary>

![Output of all five Tollgate hooks](docs/screenshot.png)
</details>

Both images are the hooks' real output, rendered by `docs/demo.py` (recorded with version 1.0; the router line reads slightly differently now).

## What it does

| When | Hook | Effect |
|------|------|--------|
| You send a prompt | Router | Flags prompts that look like pure coding work as "Codex-able" and adds three routing rules to those. Every other prompt gets one short reminder line. |
| Claude reads a file | Read guard | Blocks a full read of any text file over 100KB. Claude has to grep, or read a window of up to 2000 lines. |
| Claude runs a shell command | Sandbox guard | Blocks a Codex command that switches off the sandbox or approvals (`--dangerously-*`, `--yolo`, `danger-full-access`). |
| A `codex exec` finishes | Post-check | Gives Claude `git status --short` for the folder Codex worked in, so it reviews the change instead of redoing it. Logs each run. |
| Claude finishes a turn | Stop check | Warns you when Claude edited three or more code files itself without calling Codex. Logs the session's context size. Runs auto-cleanup if you turned it on. |
| You ask for it | Stats | `token-guard.py stats` prints what the hooks measured, with pointers on what to change next. |

## Install

Requirements: Claude Code, the [Codex CLI](https://github.com/openai/codex), git, and Python 3.10+ available as `python`.

In Claude Code:

```
/plugin marketplace add Sdomit/claude-tollgate
/plugin install tollgate@tollgate
```

This also installs and turns on the bundled Token Optimizer (below), which `tollgate` declares as a dependency. Start a new session. That is all.

To update later (third-party marketplaces do not update on their own):

```
claude plugin marketplace update tollgate
claude plugin update tollgate@tollgate
```

The plugin also adds the `/tollgate:token-setup` skill: a step-by-step token-saving setup for Claude Code on Windows that uses the stats below to check its own results.

## Token Optimizer (bundled)

[Token Optimizer](https://github.com/alexgreensh/token-optimizer) by Alex Greenshpun is bundled in `vendor/token-optimizer/` (based on version 5.13.87) as Tollgate's monitoring and interface: the bar above the message box and the dashboard. Both show the name Tollgate. Installing `tollgate@tollgate` installs it as `token-optimizer@tollgate`; to install it alone:

```
/plugin install token-optimizer@tollgate
```

Claude Code refreshes an installed plugin only when its version string changes. After any change under `vendor/token-optimizer/`, raise the patch number in `vendor/token-optimizer/.claude-plugin/plugin.json` (Tollgate's copy is 5.13.89); after a subtree pull, keep whichever version is higher and raise it if they are equal.

Install it from one marketplace only. If you already have `token-optimizer@alexgreensh-token-optimizer`, uninstall that first, or both copies run their hooks.

It is not MIT. It keeps its own license, PolyForm Noncommercial 1.0.0 plus a small-business permission: see `vendor/token-optimizer/LICENSE` and `vendor/token-optimizer/LICENSE-SMALL-BUSINESS.md`. In short, it allows noncommercial use, and internal business use by organizations with fewer than 5 people and under US$20,000 a month in revenue. Any other use needs a commercial license from its author.

Required Notice: Copyright Alex Greenshpun (https://linkedin.com/in/alexgreensh)

To pull a newer upstream version:

```
git subtree pull --prefix=vendor/token-optimizer https://github.com/alexgreensh/token-optimizer main --squash
```

<details>
<summary>Manual install, without the plugin system</summary>

Copy `hooks/*.py` to `~/.claude/hooks/` and merge this into `~/.claude/settings.json`, replacing `<HOOKS>` with the full path to that folder:

```json
{
  "hooks": {
    "UserPromptSubmit": [
      { "hooks": [{ "type": "command", "command": "python", "args": ["<HOOKS>/codex-router.py"], "timeout": 5 }] }
    ],
    "PreToolUse": [
      { "matcher": "Read", "hooks": [{ "type": "command", "command": "python", "args": ["<HOOKS>/token-guard.py", "read"], "timeout": 5 }] },
      { "matcher": "Bash|PowerShell", "hooks": [{ "type": "command", "command": "python", "args": ["<HOOKS>/token-guard.py", "pre"], "timeout": 5 }] }
    ],
    "PostToolUse": [
      { "matcher": "Bash|PowerShell", "hooks": [{ "type": "command", "command": "python", "args": ["<HOOKS>/token-guard.py", "codex"], "timeout": 60 }] }
    ],
    "Stop": [
      { "hooks": [{ "type": "command", "command": "python", "args": ["<HOOKS>/token-guard.py", "stop"], "timeout": 10 }] }
    ]
  }
}
```

Use one install method, not both, or every hook runs twice. To update a manual install, copy the two files again.
</details>

## How a delegated task flows

1. You ask for something like "add retry logic to downloader.py".
2. The router marks the prompt as Codex-able. Claude writes a brief and runs `codex exec -s workspace-write -C <project> ...`.
3. The sandbox guard lets the command through because it keeps Codex sandboxed.
4. When Codex returns, the post-check lists the changed and new files. Claude reviews the diff and runs your tests.
5. If Claude skips Codex and edits several files itself, the Stop check tells you.

## Configure

**Your own routing rules.** Create `~/.claude/tollgate-rules.md`. Its text replaces the built-in rules. Keep it short: it is added to every prompt the router flags.

**Run Codex without a permission prompt (optional).** Add this to `~/.claude/settings.json`. Sandboxed runs are then pre-approved, in any folder Claude passes with `-C`; the sandbox guard still blocks the bypass flags.

```json
{ "permissions": { "allow": ["Bash(codex exec *)", "PowerShell(codex exec *)"] } }
```

**Usage log.** Each Codex run adds a line (time, foreground or background, folder) to `~/.claude/hooks/codex-usage.log`. No prompt text is stored.

## Stats

The hooks append one JSON line per event to `~/.claude/tollgate-stats.jsonl`: time, the first 8 characters of the session id, the event and a number. No prompt text and no file paths. The file rolls over at 1MB. Messages the app sends as a prompt (subagent reports, messages from other sessions, task and CI notices, compaction summaries) are logged as `auto` events: the router adds nothing to them and they do not count as prompts. Text the user pasted into a prompt does not count toward the Codex flag. Router numbers start at the first `auto` event (`router_since` in `--json`), because earlier versions logged those messages as prompts.

```
python ~/.claude/hooks/token-guard.py stats
```

With the plugin install, ask Claude for "Tollgate stats": the `token-setup` skill knows where the script is.

`stats --json` prints the same numbers as one JSON object for a scheduled review, plus the session prefix and time of each flagged prompt that no Codex run followed and of each unflagged prompt that one did. The review looks the prompt text up in the local transcripts, so the log still holds no prompt text.

**Weekly review.** A scheduled Claude task can run `stats --json` and Token Optimizer's `measure.py quick` once a week, compare them with the previous week's report and write a new one to `~/.claude/tollgate-reports/`, with proposed changes. It proposes only: code changes still go through a pull request.

Example layout, with made-up numbers:

```
Tollgate stats, 2026-12-14 to 2026-12-21, 23 sessions

Baseline: input tokens of each session's first model call, by week (Monday date)
  2026-12-14  sessions  14  median    98,400  min    61,200  max   104,100
  2026-12-21  sessions   9  median    91,700  min    58,900  max    96,300

Context growth per session (baseline to largest context seen at a Stop)
  sessions 23  median start 93,100  median peak 148,200  largest peak 311,500

Read guard: 6 full reads of files over 100KB denied
Router: 212 prompts, 31 flagged Codex-able, 12 followed by a Codex run; 15 Codex runs in total
Auto-cleanup: off, threshold 160,000 tokens, 0 triggers

Pointers
  - Baseline fell 6,700 tokens since the week of 2026-12-14 (weekly medians).
  - Only 12 of 31 flagged prompts were followed by a Codex run. If the flags are wrong, tighten the router patterns; if they are right, tighten your rules.
  - 4 sessions grew past 160,000 tokens with auto-cleanup off. Turn it on in ~/.claude/tollgate.json.
```

Everything in a real report is measured. There is no "tokens saved" figure, because a hook sees what happened, not what would have happened without it. The baseline is the number to watch: it is what your plugins, skills, MCP servers and CLAUDE.md cost before you type anything. It differs between projects, so compare weeks with a similar mix of work.

## Auto-cleanup

Off by default. Create `~/.claude/tollgate.json`:

```json
{ "auto_cleanup": true, "cleanup_threshold": 160000 }
```

When a turn ends with the session's context at or above `cleanup_threshold` tokens, the Stop hook has Claude write a handoff file before it stops, and tells you to run `/compact` or start a new session. It does this once per crossing and re-arms only after the context has been below the threshold again. The file is read on every run, so a change applies at the next turn. The [AI Usage Widget](https://github.com/Sdomit/claude-usage-widget) has an on/off switch for it, and so does the bundled Token Optimizer bar: open its details row with the arrow and press `Auto-cleanup: on` or `off`. The bar's switch keeps `cleanup_threshold` and any other key in the file.

What it cannot do: no hook can run `/compact` or clear a conversation. Claude Code's own setting does the real compaction. In `~/.claude/settings.json`:

```json
{ "autoCompactWindow": 200000 }
```

That is a token count of at least 100000; Claude Code compacts by itself as the context approaches it. Set it above `cleanup_threshold` so the handoff is written first.

## Hub session

Keep one conversation for managing work and start each task as its own linked session under it. In the conversation you want as the hub, run:

```
python ~/.claude/hooks/token-guard.py hub
```

With the plugin install, ask Claude to "make this the Tollgate hub": the `token-setup` skill knows where the script is. Run it from the hub's own Bash tool: it reads the session id from `CLAUDE_CODE_SESSION_ID` and stores it as `hub_session` in `~/.claude/tollgate.json`, keeping the other keys. `hub off` clears it; `hub <session id>` sets another session.

In the hub, the router sends a hub reminder instead of the Codex one: start each new task you name as its own linked session with fresh context, its brief beginning `Hub task:`, and answer questions and quick checks in the hub. Automated messages, task-session reports included, still get nothing. A hook cannot open a session, so this is a reminder to Claude, not a rule it cannot break. Task sessions route to Codex as before.

Stats show the hub's prompts and largest context, the number of task sessions (counted by their `Hub task:` brief) and their median peak context against all other sessions. Whether the hub saves tokens is not measured yet: compare those medians after a few weeks.

## Limits

- These hooks are nudges, not a security boundary. They fail open: if a script crashes, the tool call goes ahead. The Read guard does not cover shell reads such as `cat`.
- The sandbox guard only stops bypass flags written literally in the command.
- The post-check does not run tests. Running a repo's tests automatically would execute code nobody has reviewed.
- `codex exec` is detected after `&&`, `;`, `|`, a newline, wrappers such as `timeout`, env assignments or a path. It is not detected with global flags before `exec`, or nested in a quoted string (`bash -c "codex exec ..."`).
- The Stop check reads the session transcript, which Claude Code writes asynchronously, so the last tool calls of a turn can be missing, and the logged context size can lag by one model call. It finds subagent transcripts through an undocumented folder layout.
- Context size comes from the `usage` numbers in the transcript, an undocumented format. If it changes, stats and auto-cleanup stop quietly; the other hooks keep working.
- Auto-cleanup costs one extra turn, at the point where the context is largest.
- Each shell command pays for two short Python starts, about 0.15s each on Windows.
- Developed and used on Windows 11. CI also runs the tests on Linux.

## Develop

```
python tests/test_hooks.py
```

The tests build throwaway git repos in the temp folder and never call the real `codex`. Issues and pull requests are welcome.

## Uninstall

```
/plugin uninstall tollgate@tollgate
```

## License

MIT, for everything except `vendor/token-optimizer/`, which keeps its own license (see Token Optimizer above).
