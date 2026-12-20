# Claude Code skills for TutorTrack

Project skills that Claude Code loads when it works in this repo. Each folder is one skill (a `SKILL.md` plus any reference files). They are plain instructions: none of them runs a script when it loads, and none adds hooks.

## Where they come from

| Skills | Source | Licence |
|---|---|---|
| `karpathy-guidelines` | github.com/multica-ai/andrej-karpathy-skills, commit 2c60614 | MIT |
| `ask-matt`, `code-review`, `codebase-design`, `diagnosing-bugs`, `domain-modeling`, `grill-with-docs`, `implement`, `implement-spec`, `improve-codebase-architecture`, `pr`, `prototype`, `research`, `retro`, `setup-matt-pocock-skills`, `tdd`, `to-spec`, `to-tickets`, `triage`, `wayfinder`, `grill-me`, `grilling`, `handoff`, `wait-what`, `writing-for-agents` | github.com/mattpocock/skills, commit 6634aff | MIT |
| `impeccable` | github.com/pbakaus/impeccable, commit ba1ff6f | Apache 2.0 |
| `unslop` | github.com/heydamir/unslop, commit 7b01aa9 (by Damir Sokolovsky, @heydamir) | CC BY 4.0 |
| `design-taste-frontend`, `taste-copywriting` | github.com/Leonxlnx/taste-skill, commit bada7b7 | MIT |
| `ui-ux-pro-max` | github.com/nextlevelbuilder/ui-ux-pro-max-skill, commit 1be577a | MIT |

Copied unchanged, except that each skill's `agents/openai.yaml` (Codex-only metadata) was left out. Full licence text: `THIRD_PARTY_LICENSES.md`.

## Design skills: what was copied and what was changed

- `impeccable`: `SKILL.md` and `reference/` only. Its `scripts/` folder (a launcher that downloads and runs a compiled "engine" binary) and its `.claude/settings.json` hooks (run that engine after every edit and at the end of every turn) were left out. The skill has its own fallback for this ("Launcher unavailable") and works from the reference files.
- `unslop`: `SKILL.md` and `references/` (including its example pictures). Its `scripts/` (page-snapshot and video helpers that need Playwright and ffmpeg installed) and `agents/openai.yaml` were left out.
- `design-taste-frontend`: `SKILL.md`, `references/` and the `subskills/` Markdown. The `Stop` hook in its `SKILL.md` front matter (runs `node gate.mjs` at the end of every turn) was removed; that is the only edit to any copied file. Its `scripts/`, `tools/`, `library/` and 112 MB `assets/` folder (Node helpers that spawn processes and fetch from the web, plus bundled fonts and photos) were left out, so the commands it mentions will not be found.
- `taste-copywriting`: copied unchanged.
- `ui-ux-pro-max`: `SKILL.md`, `references/`, `data/` (CSV design data) and the four `scripts/` it searches with (`search.py`, `core.py`, `design_system.py`, `reasoning_contract.py`: Python standard library only, read the CSVs, no network). Its tests, preview and data-refresh scripts were left out, and so were the repo's other skills (`design`, `brand`, `banner-design`, `slides`, `ui-styling`, `design-system`), which are about logos, slides and Tailwind/shadcn, and some of which send prompts to outside image APIs.

## Left out on purpose

- From mattpocock/skills: `wizard` (generates scripts that write secrets to `.env` and GitHub), `teach` and `to-questionnaire` (not about code), and everything under `in-progress/`, `misc/` and `deprecated/`.
- github.com/garrytan/gstack: its skills run gstack's own shell tools the moment they load, and need gstack's `./setup` (installs Bun, builds binaries, adds global hooks to `~/.claude/settings.json`, optional usage telemetry). Install it per machine if wanted, not inside this repo.
- github.com/garrytan/gbrain: a personal knowledge-base product; its skills drive the gbrain CLI and database, not application code.

## Before first use

- Run `/setup-matt-pocock-skills` once. The issue-tracker skills (`to-spec`, `to-tickets`, `triage`, `wayfinder`, `code-review`) need to know whether issues live in GitHub Issues or in local files.
- `code-review` here is Matt Pocock's two-axis review (standards + spec). It has the same name as Claude Code's built-in `/code-review` and may be picked instead of it in this repo.

## Updating

Re-copy the folders from the source repos at a newer commit and update the commit hashes above. Read the diff before committing: these files steer the agent.
