# Setup Guide

One-time setup for the agentic-video-editing-collab skill suite.

## Prerequisites

- An agent platform that supports skills (e.g., [Claude Code](https://docs.anthropic.com/en/docs/claude-code))
- A professional NLE for the human-side work — **Adobe Premiere Pro recommended** (the only tested target). DaVinci Resolve, Final Cut Pro 7, and other xmeml v5 importers should also work but haven't been verified.
- Standard CLI tools:
  - [`ffmpeg`](https://ffmpeg.org/) — `brew install ffmpeg`
  - [`ffmpeg-full`](https://github.com/Homebrew/homebrew-core) — `brew install ffmpeg-full` (only required for `/ffmpeg-editing`'s text/subtitle/Hebrew RTL features)
- Python 3.9–3.13 (only required for `/fcp-xml`)
- A transcription skill installed at `/transcribe` — required for content analysis in `/video-editing`. **Recommended:** [`transcribe-skill`](https://github.com/roysahar11/transcribe-skill) (whisper-cpp, Hebrew via ivrit-ai). See Step 4 below.

## Step 1 — Install the skills

```bash
# Clone the repo
git clone https://github.com/roysahar11/agentic-video-editing-collab.git ~/skill-repository/agentic-video-editing-collab

# Symlink each skill into your agent's skills folder (Claude Code path shown)
for skill in video-editing fcp-xml ffmpeg-editing ffmpeg-gif video-rotation-fix; do
  ln -s ~/skill-repository/agentic-video-editing-collab/$skill ~/.claude/skills/$skill
done
```

If you already have any of those skill folders in `~/.claude/skills/`, back them up or remove them first — the symlink will fail otherwise.

For other agent platforms, replace the skills directory path with whatever your platform uses.

## Step 2 — Install ffmpeg (and ffmpeg-full if needed)

On macOS:

```bash
brew install ffmpeg
```

If you'll be doing text rendering, subtitles, or Hebrew RTL captions in `/ffmpeg-editing`, also install:

```bash
brew install ffmpeg-full
```

`ffmpeg-full` is keg-only (won't replace standard `ffmpeg` on PATH). The skill knows to use it at `/opt/homebrew/opt/ffmpeg-full/bin/ffmpeg` for filters that need it.

On other platforms, install ffmpeg however you normally would and verify `which ffmpeg` works.

## Step 3 — Set up the FCP XML Python venv

`/fcp-xml` uses [OpenTimelineIO](https://opentimelineio.readthedocs.io/) as its in-memory model. Create a venv inside the skill directory:

```bash
cd ~/skill-repository/agentic-video-editing-collab/fcp-xml
python3 -m venv .venv
.venv/bin/pip install OpenTimelineIO OpenTimelineIO-Plugins
```

Verify the `fcp_xml` adapter is available:

```bash
.venv/bin/python3 -c "
import opentimelineio as otio
print('fcp_xml' in otio.adapters.available_adapter_names())
"
```

Should print `True`.

> Note: the `.venv/` is gitignored. You set it up once locally; it's not part of the repo.

## Step 4 — Install the transcription skill

The `/video-editing` skill calls `/transcribe` for content analysis (speech-to-text with timestamps), which is essential for identifying quotable moments and planning cuts around speech boundaries. You need a skill installed at the `/transcribe` path.

**Recommended:** install my companion [`transcribe-skill`](https://github.com/roysahar11/transcribe-skill) — whisper-cpp-based, runs locally, strong Hebrew support via ivrit-ai:

```bash
git clone https://github.com/roysahar11/transcribe-skill.git ~/skill-repository/transcribe-skill
ln -s ~/skill-repository/transcribe-skill/transcribe ~/.claude/skills/transcribe
```

Then follow that repo's [SETUP.md](https://github.com/roysahar11/transcribe-skill/blob/main/SETUP.md) for whisper-cpp installation and model downloads.

**Alternative:** if you prefer a different transcription tool (cloud Whisper API, AssemblyAI, Deepgram, etc.), write your own skill that produces text with timestamps and install it at `/transcribe`. The `/video-editing` skill doesn't care about the implementation — only that `/transcribe` exists and produces timestamped output.

## Step 5 — Verify

```bash
# ffmpeg
ffmpeg -version | head -1

# ffmpeg-full (if installed)
/opt/homebrew/opt/ffmpeg-full/bin/ffmpeg -version | head -1

# OpenTimelineIO
~/skill-repository/agentic-video-editing-collab/fcp-xml/.venv/bin/python3 -c \
  "import opentimelineio; print('OTIO', opentimelineio.__version__)"

# Skills are symlinked
ls -la ~/.claude/skills/ | grep -E "video-editing|fcp-xml|ffmpeg|video-rotation-fix"
```

## Quick start (let your agent do it)

After installation, just ask:

> Help me edit these videos for a LinkedIn post. They're in ~/footage/.

And the agent will use `/video-editing` to drive the workflow.

## Per-project setup (optional)

For projects with consistent settings (target platform, working directory, Premiere project file location), add a section to the project's `CLAUDE.md`:

```markdown
## Video editing
- Target platform: Instagram Reels (1080x1920, ≤90s)
- NLE project file: /path/to/project.prproj
- Source media directory: ./footage/
- Output directory: ./renders/
```

The skills will pick up that context.

## Troubleshooting

**Symlink already exists:** the script tries to create a symlink at a path that already has a folder. Back up or remove the existing folder first.

**`whisper-cli` not found** (only relevant if you also installed transcribe-skill): `brew install whisper-cpp` and reload your shell.

**OTIO import errors:** ensure you're using the venv's Python: `~/skill-repository/agentic-video-editing-collab/fcp-xml/.venv/bin/python3`, not your system Python.

**FCP XML imports into Premiere with sideways clips:** you forgot to run `/video-rotation-fix` on phone footage first. See that skill.
