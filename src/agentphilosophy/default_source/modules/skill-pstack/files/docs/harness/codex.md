# pstack on Codex, Grok, and AgentPhilosophy hosts

pstack skills use Cursor names. Read this file once per session, then map each
Cursor name with the tables below. `<pstack>` is the folder that holds
`skills/`, `agents/`, and `docs/`. If a Cursor field has no row, drop it and
say so. Never pass a field or value the tool schema rejects.

## Tools

| Cursor | AgentPhilosophy host |
| --- | --- |
| `Task` | Codex: spawn a collaborator. Grok: `spawn_subagent`. Claude Code: `Agent`. |
| `AskQuestion` | Ask the user in the host's question tool, or in plain text. |
| Open a todolist | Use the host todo tool if present. Otherwise keep the list in your reply. |
| Run another pstack skill (`/name`) | `Read` `<pstack>/skills/<name>/SKILL.md`. Tell the user `$name` or `/name`. |
| `Grep`, `Glob` | Host grep/glob tools, or `rg` in the shell. |

## Subagent fields

| Cursor | AgentPhilosophy host |
| --- | --- |
| `subagent_type: "poteto-agent"` | Host `pstack:poteto-agent` if offered. Otherwise spawn a general subagent whose first line is `Read <abs>/worker.md before anything else.`, with `<abs>` the absolute path of `poteto-mode`. |
| `subagent_type: "comment-sicko"` | Host `pstack:comment-sicko` if offered. Otherwise `Read` `<pstack>/agents/comment-sicko.md`. |
| `subagent_type: generalPurpose` | Host general-purpose / default subagent. |
| The `model:` line in `poteto-agent` | A Cursor slug. If the host rejects it, omit `model`. |
| `readonly: true` | Tell the child not to edit files, then check `jj status` or `git status`. |
| `environment: "cloud"` | Grok: `isolation: "worktree"`. Codex: isolated worktree when offered. |
| `environment: "local"` | Omit. |
| `run_in_background: true` | Omit when the host already backgrounds subagents. |
| `resume` | Spawn a fresh agent and paste the earlier result into its brief. |
| `file_attachments` | List the paths in the brief. |

## Models

Role lines from `/setup-pstack` override the skill defaults. A line of
`inherit-parent` or `auto` runs the role on the parent model: omit `model`. If
the host rejects a Cursor slug, omit `model` and say so. Do not write role
lines into `AGENTS.md` or `CLAUDE.md`.

## setup-pstack

Follow `setup-pstack` to pick models and a budget. Cursor writes
`~/.cursor/rules/pstack-models.mdc`. Claude Code writes
`~/.claude/rules/pstack-models.md`. Codex and Grok keep role lines in
user-level always-on rules when the host has them; otherwise keep honoring the
skill defaults and this mapping.

## Paths

| Cursor | AgentPhilosophy host |
| --- | --- |
| `.cursor/skills/` | Project `skills/pstack/skills/` and `.agents/skills/pstack/skills/` |
| plugin.json | This tree is the project snapshot. Do not require `plugin.json`. |
| `.cursor/rules/*.mdc` | Host always-on user rules. Never put pstack role lines in project `AGENTS.md`. |
| GitHub `pstack/<path>` URL | `<pstack>/<path>` when that file exists. Read the local copy. |
| Cursor transcripts | The current host's session log for this workspace. |

## Host-only features

When a step needs Cursor Automations, Bugbot, Cursor cloud agents, or a
built-in PR tool the host lacks, put one line in your reply:

`Skipped on this host: <step>. <reason>.`

then go on. Use the forge CLI, such as `gh pr create`, when the step needs a
pull request.
