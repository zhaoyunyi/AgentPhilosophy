---
name: poteto-mode
description: poteto's agent style for concise, detailed responses, deliberate subagents, unslopped prose, simple code, and verified work. Use for poteto, /poteto-mode, $poteto-mode, or requests to work in this style.
disable-model-invocation: true
---

This file is the Codex-visible pstack entry. The family tree lives at `../skills/` so sibling skills keep `../<name>/SKILL.md`.

1. Resolve this file's parent directory as `<pstack>`.
2. Read `<pstack>/docs/harness/codex.md` once per session.
3. Read `<pstack>/skills/poteto-mode/SKILL.md` and follow it for the rest of the session.
4. Put the absolute path of `<pstack>/skills/poteto-mode` in every `poteto-agent` prompt.
5. Load other pstack skills from `<pstack>/skills/<name>/SKILL.md`.
