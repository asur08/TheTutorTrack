# Claude Code skills for TutorTrack

Project skills that Claude Code loads when it works in this repo. Each folder is one skill (a `SKILL.md` plus any reference files). They are plain instructions: none of them runs a script when it loads.

## Where they come from

| Skills | Source | Licence |
|---|---|---|
| `karpathy-guidelines` | github.com/multica-ai/andrej-karpathy-skills, commit 2c60614 | MIT |
| `ask-matt`, `code-review`, `codebase-design`, `diagnosing-bugs`, `domain-modeling`, `grill-with-docs`, `implement`, `implement-spec`, `improve-codebase-architecture`, `pr`, `prototype`, `research`, `retro`, `setup-matt-pocock-skills`, `tdd`, `to-spec`, `to-tickets`, `triage`, `wayfinder`, `grill-me`, `grilling`, `handoff`, `wait-what`, `writing-for-agents` | github.com/mattpocock/skills, commit 6634aff | MIT |

Copied unchanged, except that each skill's `agents/openai.yaml` (Codex-only metadata) was left out. Full licence text: `THIRD_PARTY_LICENSES.md`.

## Left out on purpose

- From mattpocock/skills: `wizard` (generates scripts that write secrets to `.env` and GitHub), `teach` and `to-questionnaire` (not about code), and everything under `in-progress/`, `misc/` and `deprecated/`.
- github.com/garrytan/gstack: its skills run gstack's own shell tools the moment they load, and need gstack's `./setup` (installs Bun, builds binaries, adds global hooks to `~/.claude/settings.json`, optional usage telemetry). Install it per machine if wanted, not inside this repo.
- github.com/garrytan/gbrain: a personal knowledge-base product; its skills drive the gbrain CLI and database, not application code.

## Before first use

- Run `/setup-matt-pocock-skills` once. The issue-tracker skills (`to-spec`, `to-tickets`, `triage`, `wayfinder`, `code-review`) need to know whether issues live in GitHub Issues or in local files.
- `code-review` here is Matt Pocock's two-axis review (standards + spec). It has the same name as Claude Code's built-in `/code-review` and may be picked instead of it in this repo.

## Updating

Re-copy the folders from the source repos at a newer commit and update the commit hashes above. Read the diff before committing: these files steer the agent.
