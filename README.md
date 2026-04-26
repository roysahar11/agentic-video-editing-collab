# agentic-video-editing-collab

A suite of agent skills for **collaborating with human editors on professional editing software**. Built around the workflow where an AI agent prepares structure (cuts, ordering, timing, transitions) via ffmpeg, hands off to a human editor in a professional NLE (Adobe Premiere Pro, DaVinci Resolve, etc.) via FCP 7 XML, then iterates round-trip — instead of trying to do all the editing autonomously.

## Why this exists

Most "AI video editing" tools target full automation — the agent watches the footage and produces a final cut. Real editing isn't like that: it's a creative back-and-forth, color and motion are tactile decisions made in pro tools, and clients want to review in software they already use. This suite is for that real workflow:

- **The agent does** structural work that's tedious for humans: cataloging footage with frames + transcripts, proposing cut lists, generating preview renders, packaging the timeline as importable FCP XML.
- **The human does** the creative refinement: visual choices, color grading, fine motion, audio mix — inside their professional NLE.
- **They round-trip** through FCP 7 XML when structure changes are needed.

## Skills in this repo

| Skill | Purpose |
|-------|---------|
| **`/video-editing`** | Umbrella workflow skill — entry point. Source content analysis, planning, choosing the right tool, platform output specs. |
| **`/fcp-xml`** | Generate and parse FCP 7 XML (xmeml v5) timelines. The bridge between agent-side structure and the NLE. Built on OpenTimelineIO with Premiere-compatible post-processing fixes. |
| **`/ffmpeg-editing`** | ffmpeg editing operations — trim, concat, speed, fade, scale, pad. Used for fast preview rendering during structural iteration. |
| **`/video-rotation-fix`** | Detect and bake rotation metadata into pixels. Required preprocessing for phone/WhatsApp footage that NLEs ignore. |
| **`/ffmpeg-gif`** | Standalone GIF generation with palette optimization. Helper, not part of the editing workflow. |

## Required companion: a transcription skill

The `/video-editing` workflow relies on transcription for content analysis — identifying quotable moments by timecode, understanding dialogue, planning cuts around speech boundaries. You need **a skill installed at `/transcribe`** that produces text with timestamps from media files.

**Recommended:** [`transcribe-skill`](https://github.com/roysahar11/transcribe-skill) — my whisper-cpp-based companion repo. Strong Hebrew support via ivrit-ai models, all Whisper-supported languages, runs locally. Install instructions in the [SETUP.md here](SETUP.md#step-4--install-the-transcription-skill).

If you prefer a different transcription tool (cloud Whisper, AssemblyAI, etc.), you can write your own skill and install it at the `/transcribe` path. The `/video-editing` skill just calls `/transcribe` and expects timestamped output.

## Installation

See **[SETUP.md](SETUP.md)** for the full guide. **Quick start:**

```bash
git clone https://github.com/roysahar11/agentic-video-editing-collab.git ~/skill-repository/agentic-video-editing-collab

# Symlink each skill into your agent's skills folder (Claude Code path shown)
for skill in video-editing fcp-xml ffmpeg-editing ffmpeg-gif video-rotation-fix; do
  ln -s ~/skill-repository/agentic-video-editing-collab/$skill ~/.claude/skills/$skill
done
```

Then install the prerequisites (ffmpeg, ffmpeg-full, Python with OpenTimelineIO, an NLE) — see SETUP.md.

## Compatibility

**Tested NLE:** Adobe Premiere Pro. The FCP 7 XML format is also imported by:
- DaVinci Resolve
- Final Cut Pro 7 (discontinued)
- Avid Media Composer (with caveats)
- Other apps that accept xmeml v5

The round-trip workflow should work with any of these — but it has not been verified outside Premiere. Specific quirks documented in `/fcp-xml` (e.g., "Premiere imports clips at native resolution, so we inject a Basic Motion scale filter") are based on observed Premiere behavior and may differ in other apps.

**Tested agent platform:** Claude Code. The skill format used here (YAML frontmatter + markdown body, slash command invocation) is the [Anthropic skill spec](https://docs.anthropic.com/en/docs/claude-code/skills), which other agent platforms supporting skills should be able to use — but compatibility with them hasn't been verified. Some Claude Code-specific frontmatter fields (`user-invocable`, `argument-hint`) may be ignored by other platforms.

## How it works (high level)

1. **Inspect** — agent probes source files, extracts representative frames, transcribes audio (via the separately-installed `/transcribe`), builds a per-clip catalog of what's visually and audibly happening.
2. **Plan** — agent proposes a cut structure as a table; user redirects before any rendering happens.
3. **Iterate via ffmpeg previews** — fast renders for structural decisions in chat.
4. **Hand off via FCP XML** — once structure is approved, generate xmeml v5 and the user imports into their NLE.
5. **Refine in the NLE** — color, motion, effects, audio mix.
6. **Round-trip if needed** — user exports FCP XML back from the NLE; agent parses with OpenTimelineIO; iterate structure; regenerate XML; user re-imports.

## License

MIT
