---
name: "token-setup"
description: "Set up global and per-project token-saving configuration for Claude Code on Windows. Use whenever the user asks to save tokens, reduce Claude token usage, set up CLAUDE.md, configure .claudeignore or file exclusions, install token tools (RTK, Caveman, Headroom, Codebase Memory MCP, Claude Code Router), or wants Claude to be less verbose. Also trigger when starting a new project, applying config to existing projects, when the user says they are running out of tokens, or when they ask for Tollgate stats, whether the token setup is working, about auto-cleanup, or to make a session the Tollgate hub. Covers VFX/CG pipeline projects using Blender, Unreal Engine, USD, ACES, and Python tooling on Windows 11."
---

# Token Setup

Token-saving setup for Claude Code on Windows 11. Measure first, apply the free fixes, add tools only where the numbers justify them.

Last verified against upstream docs: 2026-12-14. Install commands drift. If one fails, check the project's README before guessing a package name. Never install a package whose name you have not confirmed in the project's own docs.

Scope: Claude Code only. Nothing here changes claude.ai chat.

## Environment

- Windows 11, PowerShell, Python 3.12, Node.js
- Blender, Unreal Engine 5, USD, ACES, VS Code
- Pipeline tools: Folder Creator, File Renamer, Blender plugin, FileBrowser launcher, WhisperX subtitle editor
- Team of 4-5, ClickUp + Discord + Google Drive

## Mode

Ask which applies, then run only those steps:

1. Fresh global setup: steps 1 to 4, tools optional
2. New project: step 5
3. Existing project: step 5
4. Update or repair: "Migrating from the old version", then step 7, then whatever fails
5. Review: "Is it working? Tollgate stats"

## Step 1: Measure

In Claude Code run `/context` and `/usage`. Note what is largest: skills and plugins, MCP tool schemas, CLAUDE.md and memory files, or conversation and tool output. Fix the largest first. Re-run after each change.

Plugin, skill and MCP changes only show in a new session. For a number you can compare over weeks, use the baseline in "Is it working? Tollgate stats".

Optional second opinion, read-only: `npx -y claude-token-optimizer measure`

## Step 2: Trim what loads every session

Every enabled skill, plugin and MCP server adds its name, description or tool schema to every session.

- Disable plugins and skills not used weekly (`/plugin` in Claude Code, Settings in claude.ai).
- Disconnect MCP servers not needed for the current project.
- Keep CLAUDE.md files short. Only what Claude cannot infer from the code.

## Step 3: Global CLAUDE.md

Path: `$env:USERPROFILE\.claude\CLAUDE.md`. If it exists, merge by hand. Do not append blindly and do not fetch rules from remote URLs.

```markdown
# Global rules

## Style
- No preamble, no closing summary, no filler.
- Short sentences. Active voice.
- Explain only when asked or when a choice is non-obvious.

## Code
- Full working code. No placeholders.
- Comments only where logic is non-obvious. No docstrings unless asked.
- Match the project's existing conventions.

## Working
- Do not re-read files already in context.
- Read the relevant section of a file, not the whole file.
- Execute when the task is clear. Ask when it is not.
- Confirm before destructive actions and before touching an unfamiliar repo.

## Context
- Windows 11, PowerShell, Python 3.12
- Blender Python API, Unreal Engine 5, USD, ACES
- Asset naming: [project]_[type]_[name]_[version].[ext]
```

## Step 4: File exclusions

`.claudeignore` has no effect in Claude Code. Use `Read` deny rules in `$env:USERPROFILE\.claude\settings.json`.

Back up the file, then merge these entries into `permissions.deny`. Keep every existing key and rule. Never overwrite the file.

Warning: a `Read` deny rule is wider than its name. Claude Code also applies it, best effort, to Grep, Glob and the shell reads it recognizes (`cat`, `head`, `tail`), and it blocks Edit and Write on the same paths, including creating a file there. Deny only what Claude should never open or change. Leave out anything you debug or edit with Claude: logs are not in the list for that reason.

```json
{
  "permissions": {
    "deny": [
      "Read(**/node_modules/**)",
      "Read(**/__pycache__/**)",
      "Read(**/.venv/**)",
      "Read(**/renders/**)",
      "Read(**/plates/**)",
      "Read(**/footage/**)",
      "Read(**/*.exr)",
      "Read(**/*.dpx)",
      "Read(**/*.mov)",
      "Read(**/*.mxf)",
      "Read(**/*.blend)",
      "Read(**/*.uasset)",
      "Read(**/*.umap)",
      "Read(**/*.usdc)",
      "Read(**/*.abc)",
      "Read(**/*.fbx)"
    ]
  }
}
```

Notes:

- Patterns use gitignore syntax and are relative to the current directory. In user settings a leading `/` anchors at `~/.claude`, so do not use it here.
- `.usda` stays readable on purpose. It is text and often the thing being debugged.
- `cache` and `proxy` folders are not in the list on purpose. Both are common source folder names (`src/cache`, `api/proxy`), and a deny there would also block editing that code. Add them per project, in that project's settings, where they only hold media.
- `node_modules` and `.venv` are in the list, so Claude cannot open a dependency's source. Remove those two lines in a project where you debug into dependencies.
- Test once: restart Claude Code, check for startup warnings, ask it to read a denied file and confirm it is blocked.
- Project-only exclusions go in `<project>\.claude\settings.json`.

## Step 5: Per-project setup

Create a short `CLAUDE.md` in the project root. Nothing else is needed, the global rules and deny list already apply.

Folder Creator hook (new projects):

```python
from pathlib import Path

def inject_claude_md(project_path: str, project_type: str = "vfx") -> bool:
    """Create a starter CLAUDE.md. Never overwrites. Returns True if created."""
    md = Path(project_path) / "CLAUDE.md"
    if md.exists():
        return False
    md.write_text(
        f"# {Path(project_path).name}\n\n"
        f"## Type\n{project_type}\n\n"
        "## Key files\n\n"
        "## Conventions\n",
        encoding="utf-8",
    )
    return True
```

Existing projects, one folder or all at once:

```powershell
$root = "D:\Projects"   # change this
Get-ChildItem $root -Directory | ForEach-Object {
    $md = Join-Path $_.FullName "CLAUDE.md"
    if (!(Test-Path $md)) {
        "# $($_.Name)`n`n## Type`n`n## Key files`n`n## Conventions`n" | Set-Content $md -Encoding UTF8
        Write-Host "Added CLAUDE.md to $($_.Name)"
    }
}
```

Fill in Key files and Conventions. An empty CLAUDE.md saves nothing.

## Step 6: Optional tools

Add one at a time. Measure with `/usage` before and after. Remove it if the number does not move.

### Codebase Memory MCP (large codebases)

```powershell
claude plugin marketplace add DeusData/codebase-memory-mcp
claude plugin install codebase-memory@codebase-memory
```

Do not also run its `install.ps1`. That registers the server twice.

The marketplace add clones the whole repository (about 390 MB on 2026-12-14) and can hit Claude Code's 120 second git timeout. If it does, either raise the timeout for that one command or skip the plugin and register the same server directly. The plugin's own `.mcp.json` runs exactly this npx command; take the current version number from that file.

```powershell
$env:CLAUDE_CODE_PLUGIN_GIT_TIMEOUT_MS = "600000"; claude plugin marketplace add DeusData/codebase-memory-mcp
```

```powershell
claude mcp add -s user codebase-memory-mcp -- npx -y codebase-memory-mcp@0.13.0
```

Use one of the two, never both. Check with `claude mcp list` that the server shows as connected.

### Headroom (compresses tool output and history)

Needs Python 3.11+.

```powershell
py -3.12 -m pip install "headroom-ai[all]"
headroom wrap claude     # launches Claude Code through the proxy
headroom unwrap claude   # undo
```

### RTK (compresses shell output)

```powershell
winget install rtk-ai.rtk
winget install BurntSushi.ripgrep.MSVC
rtk init -g
rtk gain   # must show the savings dashboard
```

If `rtk --version` works but `rtk gain` fails, the wrong package is installed. RTK is not on npm. Third-party tests report roughly neutral cost (not measured here), so keep it only if `rtk gain` and `/usage` agree it helps.

### Caveman (terse replies)

Overlaps with the Style rules in step 3. Use one or the other. It adds input tokens every turn.

```
/plugin marketplace add JuliusBrussee/caveman
/plugin install caveman@caveman
```

### Not included

- Claude Code Router: changes which model or provider you pay, not how many tokens you use. Only worth it for routing to non-Anthropic providers. Current versions (v3.1.6 checked) are set up through its own UI (`ccr ui`), so follow its README and do not hand-write a config file from memory.
- drona23 CLAUDE.md drop-in: duplicates step 3.

## Step 7: Verify

```powershell
Test-Path "$env:USERPROFILE\.claude\CLAUDE.md"
Get-Content "$env:USERPROFILE\.claude\settings.json" -Raw | ConvertFrom-Json | Out-Null; "settings.json parses"
# only for tools you installed
rtk gain
headroom --version
claude plugin list
```

Then `/context` in Claude Code and compare against step 1.

## Migrating from the old version

The previous version of this skill used wrong package names and config paths. Check each item, show the user what you found, and confirm before removing anything.

```powershell
npm ls -g --depth=0   # look for rtk-cli (unrelated package, not RTK)
```

- `rtk-cli` present: `npm uninstall -g rtk-cli`.
- `~\.claude\ccr-config.json`, `headroom-config.json`, `config.json`: written by the old skill, read by nothing. Safe to delete after the user checks `config.json` holds nothing of their own.
- `.claudeignore` files in `~\.claude` and project roots: no effect. Delete or leave.
- Global `CLAUDE.md`: remove the "Token Efficient Rules (drona23)" block, possibly appended more than once, and the lines "Never ask clarifying questions", "Do not confirm actions unless destructive", "Use RTK for all shell/terminal output", "Use Codebase Memory MCP before reading any source file".
- `~\.claude` is a symlink into Google Drive, or a `claude-config-backup.zip` sits in Drive: credentials are in cloud storage. Tell the user. Move the folder back to local disk, delete the Drive copy and the zip, then log out and back in to Claude Code to rotate the session.

## Multi-machine sync

Sync only these two files:

- `~\.claude\CLAUDE.md`
- `~\.claude\settings.json`

Never zip, copy or symlink the whole `.claude` folder to Google Drive. It holds login credentials and session transcripts.

```powershell
$drive = "$env:USERPROFILE\Google Drive\My Drive\claude-config"
New-Item -ItemType Directory -Force $drive | Out-Null
# export
Copy-Item "$env:USERPROFILE\.claude\CLAUDE.md", "$env:USERPROFILE\.claude\settings.json" $drive
# import on the other machine (backs up first)
Copy-Item "$env:USERPROFILE\.claude\settings.json" "$env:USERPROFILE\.claude\settings.json.bak" -ErrorAction SilentlyContinue
Copy-Item "$drive\CLAUDE.md", "$drive\settings.json" "$env:USERPROFILE\.claude\"
```

Tools and plugins install per machine. Re-run `rtk init -g` after importing `settings.json`, since hook paths are machine-specific.

## Is it working? Tollgate stats

The Tollgate hooks log one line per event to `~/.claude/tollgate-stats.jsonl`: time, session, event type and a number. No prompt text and no file paths.

Run the report:

```powershell
python "$env:USERPROFILE\.claude\hooks\token-guard.py" stats
```

That path is the manual install. With the plugin install the script is `hooks/token-guard.py` in the plugin folder, two levels above this skill's own folder.

What it prints, all measured:

- Baseline: input tokens of each session's first model call, by week. This is the fixed cost of your setup (system prompt, CLAUDE.md, skills, plugins, MCP tools). It differs per project, so compare like with like.
- Context growth: baseline against the largest context seen when a turn ended.
- Read guard: full reads of files over 100KB that were denied.
- Router: prompts seen, prompts flagged Codex-able, flags followed by a Codex run.
- Auto-cleanup: on or off, threshold, times it fired.
- Pointers: what changed and what to look at next.

It prints no "tokens saved" figure. A hook sees what happened, not what would have happened without it.

Routine, weekly or after any change to plugins, skills, MCP servers or CLAUDE.md:

1. Run the report.
2. Read the pointers.
3. Change one thing (step 2 of this skill is usually where the tokens are).
4. Open a new session, work as usual, run the report again and compare the baseline.

## Hub session

When the user asks to make this session the Tollgate hub (the management conversation that starts each task as its own linked session), run the script from this session's Bash tool, same folder as the stats report:

```bash
python "<plugin folder>/hooks/token-guard.py" hub
```

It reads the session id from `CLAUDE_CODE_SESSION_ID` and stores it as `hub_session` in `~/.claude/tollgate.json`. Add `off` to clear the hub. Report the line it prints. From the next typed prompt in the hub, the router sends the hub reminder in place of the Codex one.

## Auto-cleanup

Off by default. `~/.claude/tollgate.json` controls it; the AI Usage Widget's right-click menu writes the same file:

```json
{ "auto_cleanup": true, "cleanup_threshold": 160000 }
```

When a turn ends with the session's context at or above `cleanup_threshold` tokens, the Stop hook tells Claude to write the handoff file and tells you to run `/compact` or start a new session. It fires once per crossing, and again only after the context has dropped below the threshold.

What it cannot do: no hook can run `/compact` or clear a session. The part that really compacts is Claude Code's own setting in `~/.claude/settings.json`:

```json
{ "autoCompactWindow": 200000 }
```

`autoCompactWindow` is a token count of at least 100000; Claude Code compacts on its own as the context approaches it. Set it above `cleanup_threshold` so the handoff is written first. The widget sets both: the compaction point you pick, and the handoff threshold at 80% of it.

## What to expect

No figure in the lower half of this table was measured on this setup. They are other people's numbers. Trust your own `/context`, `/usage` and Tollgate stats over them.

| Change | Claimed effect | Source | Measured here |
|--------|----------------|--------|---------------|
| Trim skills, plugins, MCP | Removes fixed per-session overhead | `/context`, Tollgate baseline | Yes, per setup |
| Short CLAUDE.md | Hundreds to thousands of tokens per session | `/context` | Yes, per setup |
| Read deny rules | Stops accidental reads of large files | varies | No |
| Codebase Memory MCP | Up to 10x fewer tokens on structural queries | author's study | No |
| Headroom | About 20% fewer input tokens for coding agents | author | No |
| Caveman | 8.5% in a third-party test, more by author's count | JetBrains, author | No |
| RTK | Between 5% cheaper and 7.6% more expensive | third-party tests | No |

One measured data point, from the author's Windows PC on 2026-12-14, input tokens of a session's first model call on the same model: 102,053 before and 89,675 after (about 12% lower). The change was Step 2 and Step 3 plus the shorter router line: 16 unused user skills moved out, one MCP server with 255 tools taken out of user scope, one unused plugin disabled, a broken SessionStart hook fixed, and CLAUDE.md cut by 484 bytes. The two sessions ran in different folders, so treat the figure as approximate. Your own numbers will differ; measure them the same way with Tollgate stats.

## Troubleshooting

| Problem | Fix |
|---------|-----|
| `.claudeignore` not working | Expected. Use step 4. |
| Deny rule not blocking | Check startup warnings. Drop any leading `/` in user settings. |
| Claude cannot grep, edit or `cat` a file | A `Read` deny rule covers it. See the warning in step 4. |
| Stats report is empty | The hooks log from the first prompt after install. Baselines appear at the end of a session's first turn. |
| `rtk gain` fails | Wrong rtk installed. Uninstall, then `winget install rtk-ai.rtk`. |
| Old RTK hook needs bash | Re-run `rtk init -g`. |
| Caveman not auto-activating | Needs Node.js 18+ on PATH. Type `/caveman` manually. |
| MCP server listed twice | Installed by both plugin and script. Remove one. |
| CLAUDE.md ignored | Restart the session. |

## Updating this skill

Say "update the token-setup skill". Re-verify every install command against the project's own README first, and update the Last verified date.