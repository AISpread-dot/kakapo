# Getting Started with Kakapo (First-Time User Guide)

Kakapo is a local AI audio studio that turns ebooks (EPUB, PDF, DOCX, TXT, Markdown) into multi-voice audiobooks, audio dramas, and polished recordings — running directly on your own computer.

This guide walks first-time users through installing the **`children-books`** branch of [`AISpread-dot/kakapo`](https://github.com/AISpread-dot/kakapo), picking the right models for your hardware, and creating your first audiobook.

---

## 1. Requirements

| Platform | What you need |
| --- | --- |
| **Windows (Native — Recommended)** | Windows 10/11 x64 + **`uv`** + NVIDIA driver **580 or newer** (no WSL2 needed!) |
| **Windows (WSL2 — Optional fallback)** | Only needed if you specifically want Linux-only `indexteam.indextts2` or the assistant code sandbox |
| **Linux (NVIDIA GPU)** | x86-64 Ubuntu/Debian or Fedora + NVIDIA driver **580 or newer** |
| **macOS** | Apple silicon (M1 or later). Intel Macs are not supported. |

**Extra system tools (for audiobooks & YouTube):**
- **`ffmpeg` & `ffprobe`** — required for audiobook joining/export and [`youtube_export.py`](../src/kakapo/youtube_export.py) burned-in captions (`winget install Gyan.FFmpeg` on Windows).
- **`poppler` (`pdftotext` / `pdftoppm`)** — required if you want to import **PDF** books (`winget install oschwartz10612.Poppler` on Windows). EPUBs do **not** need Poppler.
- **Disk space:** Base install downloads about **2 GB on Mac** or **6 GB on Linux/WSL2**, plus space for whichever AI models you download (plan for **20–40 GB free**).

> **Using an NVIDIA RTX 5070 Ti (16 GB VRAM) + 32 GB RAM?**
> Start **natively on Windows** (Option A below). Native Windows x64 already ships CUDA wheels for `VoxCPM2`, `Kokoro 82M`, `Director 2B`/`0.8B`, `Qwen3-ASR`, `faster-whisper`, `dots.tts-edit`, `ACE-Step 1.5`, and `Stable Audio 3 SFX` (and `xgrammar` works on Windows without Triton). Keep `KAKAPO_PREVIEW_BUILDS` unset so those Windows CUDA builds stay visible.

---

## 2. Installation

### Option A: Native Windows (PowerShell — Recommended, No WSL2)

1. **Install the latest NVIDIA driver on Windows** (version 580+).
2. Open **PowerShell** and install `uv`, FFmpeg, and (if importing PDFs) Poppler:
   ```powershell
   powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
   winget install Gyan.FFmpeg
   winget install oschwartz10612.Poppler   # optional; only needed for PDF books
   ```
   *(Restart PowerShell afterward so the new tools are on `PATH`.)*
3. Clone the **`children-books`** branch and start Kakapo with the native launcher:
   ```powershell
   git clone -b children-books https://github.com/AISpread-dot/kakapo.git
   cd kakapo
   powershell -ExecutionPolicy Bypass -File scripts/windows/start_native.ps1
   ```
   - On first run, the launcher sets up the isolated native Python 3.13 environment in `%LOCALAPPDATA%\Kakapo-Native-Preview`, creates a workspace in `%LOCALAPPDATA%\Kakapo-Workspace`, loads any `.env` settings, starts Studio on **[http://localhost:8770](http://localhost:8770)**, and opens your browser.
   - Useful flags: `-Setup -Smoke` (re-sync & run smoke check), `-Port 8771`, `-JudgePlugin qwen.qwen3-asr`, `-Workspace D:\KakapoWork`, `-NoBrowser`, `-DryRun`.
   - Prefer a standalone desktop window? Install the upstream `Windows-x64-Desktop-Experimental.exe` from Releases, pick **Custom installation**, and point it at `%LOCALAPPDATA%\Kakapo-Native-Preview`.

### Option B: Windows via WSL2 + Ubuntu *(Optional — only for `indexteam.indextts2`)*

1. **Install the latest NVIDIA driver on Windows** (version 580+). Do **not** install a separate Linux NVIDIA driver inside WSL2.
2. Open **PowerShell** as Administrator and install Ubuntu on WSL2 (if you don't already have it):
   ```powershell
   wsl --install -d Ubuntu
   ```
   Restart if prompted, then open **Ubuntu** from the Start menu and finish creating your Linux username/password.
3. Inside **Ubuntu**, install system prerequisites:
   ```bash
   sudo apt-get update && sudo apt-get install -y git curl build-essential ffmpeg poppler-utils
   ```
4. **Stay inside your Linux home folder** (do **not** clone under `/mnt/c` — it is much slower). Clone the **`children-books`** branch and install:
   ```bash
   git clone -b children-books https://github.com/AISpread-dot/kakapo.git
   cd kakapo
   KAKAPO_APP=none bash scripts/install.sh
   ```

### Option C: Linux (Ubuntu/Debian or Fedora)

1. Install prerequisites:
   ```bash
   # Ubuntu or Debian
   sudo apt-get update && sudo apt-get install -y git curl build-essential ffmpeg poppler-utils
   ```
   ```bash
   # Fedora
   sudo dnf install -y git curl tar procps-ng gcc gcc-c++ make ffmpeg-free poppler-utils
   ```
2. Clone the **`children-books`** branch and install:
   ```bash
   git clone -b children-books https://github.com/AISpread-dot/kakapo.git
   cd kakapo
   KAKAPO_APP=none bash scripts/install.sh
   ```

### Option D: macOS (Apple Silicon)

```bash
git clone -b children-books https://github.com/AISpread-dot/kakapo.git
cd kakapo
KAKAPO_APP=none bash scripts/install.sh
```
*(If macOS prompts to install Command Line Developer Tools, accept and re-run the command. For PDFs, also run `brew install poppler ffmpeg`.)*

### Useful Install Options

- **Skip model downloads during setup** (try the editor first):
  ```bash
  KAKAPO_MODELS=none KAKAPO_APP=none bash scripts/install.sh
  ```
- **Add a desktop/menu launcher:** Omit `KAKAPO_APP=none`.
- **If the installer stops partway:** Just run the exact same command again — it resumes where it left off.

---

## 3. Recommended Models for Your Hardware

Models are downloaded separately inside Kakapo (**Models → Add model**) and can be swapped anytime without losing your projects.

### Best Starting Stack for **16 GB VRAM (e.g., RTX 5070 Ti)**

| Role | Recommended Model | Approx. VRAM | Notes |
| --- | --- | --- | --- |
| **Voice / Narration** | **VoxCPM2** (`openbmb.voxcpm2`) | ~5.6 GB | Apache-2.0, commercial-safe, clones voices for EN/ZH. *Tip:* it rarely follows mood text prompts strongly — use expressive reference voice clips in your Voice Bank for lively characters! |
| **Voice / Fast Lightweight** | **Kokoro 82M** (`hexgrad.kokoro-82m`) | ~1.1 GB | Apache-2.0, very fast English preset voices (no cloning). Great for quick drafts. |
| **Emotional Speech (Linux/WSL2)** | **IndexTTS 2** (`indexteam.indextts2`) | Fits 16 GB | Linux/WSL2 only; stronger mood following than VoxCPM2. Check its conditional license terms before commercial use. |
| **Script Director (LLM)** | **Director 2B** (`kakapo.director-2b`) | ~3.9 GB | Splits prose into dialogue lines, casts characters, and directs pacing/delivery. (Or `director-0.8b` at ~1.8 GB for faster, lighter runs.) |
| **Line Proofreader (QC)** | **Qwen3-ASR 1.7B** (`qwen.qwen3-asr`) or **faster-whisper** | ~5.9 GB / ~0.4 GB | Listens back to generated lines to catch skipped/garbled words. See [Section 5](#5-configuring-models-before-startup). |
| **Line Polish / Editing** | **dots.tts-edit** (`dots.tts-edit`) | ~5.7 GB | Apache-2.0; tweak tone, pace, or wording of a single line without re-recording everything. |
| **Sound Effects** | **Stable Audio 3 SFX** | ~5 GB | Experimental on CUDA; conditional commercial license (register if distributing). |
| **Music & Songs** | **ACE-Step 1.5** (`acestep.ace-step-1.5`) | ~11.9 GB | MIT; generates intro beds or sings lyrics/poems. Tight on 16 GB — close other GPU-heavy apps first. |

**Skip these on a 16 GB NVIDIA GPU:**
- **Fish Audio Drama 3** — requires ~29 GB VRAM (needs a 32 GB card like an RTX 5090).
- **Breeze TTS 2** (auto voice design), **CosyVoice 3**, **MOSS SoundEffect 2** — macOS Apple silicon (MLX) only. *(Breeze TTS 2 is also noncommercial only.)*

*(For full details and licenses, see [MODELS.md](MODELS.md) and [LICENSING.md](LICENSING.md).)*

---

## 4. Starting, Checking & Stopping the App

From inside the `kakapo` folder:

**Native Windows (PowerShell):**
```powershell
powershell -ExecutionPolicy Bypass -File scripts/windows/start_native.ps1
# Press Ctrl+C in the PowerShell window to stop.
# Custom port: pass -Port 8771 (or set KAKAPO_PORT=8771 in .env).
```

**Linux / WSL2 / macOS (Bash):**
```bash
bash scripts/launch.sh start      # Start in background and open browser
bash scripts/launch.sh status     # Check server status and loaded models
bash scripts/launch.sh log        # View recent logs (work/studio.log)
bash scripts/launch.sh restart    # Restart after changing config or updating
bash scripts/launch.sh stop       # Stop the server cleanly
```

Open **[http://localhost:8770](http://localhost:8770)** in your browser.

- **Port already in use?** Pass `-Port 8771` on Windows, or set `export KAKAPO_PORT=8771` on Linux/WSL2/macOS before starting.
- **Prefer live logs in your terminal on Linux/WSL2/macOS?** Run `.venv/bin/kakapo studio`.

---

## 5. Configuring Models Before Startup

Kakapo is not locked to any single model. You can swap plugins via config files or environment variables before launching:

### Option A: Workspace settings file (`studio/custom/settings.json`)
```json
{
  "steps": {
    "judge": "qwen.qwen3-asr"
  }
}
```
You can also set this from the CLI:
```bash
.venv/bin/kakapo steps                               # Show which plugin answers each step
.venv/bin/kakapo steps --set judge=qwen.qwen3-asr    # Switch listener/QC plugin
.venv/bin/kakapo steps --set judge=                  # Reset to default
```

### Option B: Environment variables (`.env` / shell)
See [`.env.example`](../.env.example) for all options. Common ones:

```bash
# Port and workspace folder
KAKAPO_PORT=8770
KAKAPO_WORKSPACE=/path/to/your/workspace

# Where model weights are stored
KAKAPO_MODELS=/path/to/models-folder

# Disable automatic line proofreading if you want faster drafts
KAKAPO_CHECK_LINES=0

# Select the line-checking (judge) plugin before launch
KAKAPO_STEP_JUDGE=qwen.qwen3-asr
```

> **Note:** Setting `judge` to a multilingual or English `transcribe/1` plugin (via `studio/custom/settings.json` or `KAKAPO_STEP_JUDGE`) enables automatic English word-error-rate checking on generated lines.

---

## 6. How to Use Kakapo: Your First Children's Audiobook

### Step 0 (Optional): Try the editor with zero models
Want to see how the workspace feels first? Open the included sample project [`docs/media/last-train.vsproj`](media/last-train.vsproj) via **Projects → + → New Project → Open Project File**. Solo the footsteps, raise/lower the music, and press play.

### Step 1: Prepare your Voice Bank
1. Open **Voices** in the sidebar.
2. Add one voice for your **Narrator** and one per main character (upload clean 5–15 s recordings, or record directly with your mic).
   - *Tip for children's books:* With **VoxCPM2**, the **reference clip's energy and tone** drive how the voice sounds (warm/sleepy narrator, bright/playful child, deep/grumpy bear). Choose expressive, clean clips with no background music.
   - *Consent reminder:* Only clone voices you have permission to use.

### Step 2: Import your EPUB or PDF
1. Choose **Projects → + → Open a Book**.
2. Select a DRM-free **EPUB**, **PDF** (with a text layer — scanned PDFs aren't supported), **DOCX**, **TXT**, or **Markdown** file.
3. **Review the chapter list before generating:**
   - Uncheck any front/back matter you don't want narrated (copyright page, table of contents, license).
   - If a chapter boundary looks wrong, merge adjacent chapters or inspect the titles.
   - *(This fork already skips common Gutenberg boilerplate headers/footers and inline `figcenter` drawing-caption boxes, keeps Chapter I active even when it shares an XHTML file with the TOC, handles British single-quoted dialogue like `'Stop thief!'`, extracts parenthetical dialogue, and splits overly long English sentences automatically.)*

### Step 3: Split into Narration & Dialogue
1. Open a chapter and split it into lines (uses your **Director** LLM to separate narration from dialogue and tag moods).
2. Quickly scan the speaker labels:
   - Fix any character misattributed to the narrator (or vice versa).
   - Remember: short lines sound cleaner and retry faster than giant paragraphs.

### Step 4: Cast Voices & Direct Delivery
1. Assign each character a voice from your Voice Bank (consistent across chapters!).
2. Review any director notes next to the lines. You can adjust delivery style words or per-line mood/pace.

### Step 5: Test a Short Passage First, Then Generate All
1. **Don't generate a whole book blind.** Highlight or generate the first 5–10 lines and listen critically for:
   - Voice contrast between narrator and characters
   - Pronunciation of character names
   - Pacing and pauses between lines
2. Once it sounds right, click **Generate All** (shortcut: `Ctrl+Enter` on Windows/Linux, `⌘↩` on Mac) to generate the chapter in the background.

### Step 6: Review, Fix & Score
1. Use **Next missing** to jump to ungenerated lines and **Issues** to inspect flagged lines.
2. Re-generate any line you don't like (or use **Edit** via `dots.tts-edit` to adjust tone/pace on that single line).
3. Optional: click **Enhance with AI** to add subtle sound effects (e.g., *"Place a knock before this line and soft rain underneath"*) or a gentle intro/outro music bed. Always audition **Before**, **Preview mix**, and **Backing alone** before applying.

### Step 7: Export & Back Up
1. Export each chapter as an MP3 (includes embedded cover art, title, author, track number, and loudness normalization to around `-20 LUFS`).
2. Download all chapters together as a `.zip` from **Exports**.
3. Save a portable backup of your project via **⋯ → Save Project File** (`.vsproj`).

### Step 8 (Optional): Package for YouTube
Once chapters are exported, generate a complete YouTube upload bundle (`.mp4` video, `1280×720` thumbnail, `.srt`/`.vtt` captions, copy-paste chapter timestamps, and an editable description draft with AI-disclosure and COPPA checklist reminders):

```bash
# Full book (all exported chapters stitched together)
.venv/bin/python -m kakapo.youtube_export --book studio/books/<id> --out deliverables/youtube

# Single chapter with burned-in read-along captions
.venv/bin/python -m kakapo.youtube_export --book studio/books/<id> --chapter 1 --burn-subs --out deliverables/youtube

# Subtitles, timestamps, and description only (no video render)
.venv/bin/python -m kakapo.youtube_export --book studio/books/<id> --no-video --out deliverables/youtube
```
*(Works with standalone files too via `--audio story.mp3 --image cover.jpg --title "My Story" --out out/`.)*

---

## 7. Quick Reference: Keyboard Shortcuts

| Action | Windows / Linux | Mac |
| --- | --- | --- |
| Command palette (search projects, chapters, voices) | `Ctrl+K` | `⌘K` |
| Toggle AI Kakapo assistant | `Ctrl+J` | `⌘J` |
| Generate all lines (press again to stop) | `Ctrl+Enter` | `⌘↩` |
| Stop running job | `Ctrl+.` | `⌘.` |
| Toggle sidebar | `Ctrl+B` | `⌃⌘S` |
| Toggle inspector | `Ctrl+I` | `⌃⌘I` |

### Starter Templates
To try quick mini-projects before importing a full book, choose **New → Start from a Template**:
- **Audio Drama** — narrator + two characters + bracketed sound-effect cues (great for testing a short children's scene!).
- **Podcast** — two hosts + music cues.
- **Voiceover** — 30-second single-voice explainer with music bed.
- **From a Recording or Video** — empty timeline for importing audio/video.

---

## 8. Where Your Data Lives (Backups)

Back up these folders (a `git clone` alone does **not** include your work or models):

| Folder | Contents |
| --- | --- |
| `studio/` | Books, chapters, projects, custom voices, `studio/custom/settings.json`, takes, exports |
| `work/` | Downloaded model weights, Python worker runtimes, logs (`work/studio.log`) |
| `outputs/`, `clone/bank/`, `deliverables/` | Transcripts, voice banks, and CLI-rendered chapters |

---

## 9. Updating Your Install

**Native Windows (PowerShell):**
```powershell
cd kakapo
git pull origin children-books
powershell -ExecutionPolicy Bypass -File scripts/windows/start_native.ps1 -Setup
```

**Linux / WSL2 / macOS (Bash):**
```bash
cd kakapo
git pull origin children-books
KAKAPO_APP=none bash scripts/install.sh
bash scripts/launch.sh restart
```

To sync updates from upstream `xiaozealer/kakapo` while keeping this fork's changes clean, follow [`docs/FORK_CHANGES.md`](FORK_CHANGES.md).

---

## 10. Troubleshooting

| Problem | Fix |
| --- | --- |
| `PDF books need pdftotext` | Install Poppler: `sudo apt-get install -y poppler-utils` (Linux/WSL2) or `brew install poppler` (Mac). |
| `this PDF has no text layer (a scan)` | Scanned/image-only PDFs are not supported yet. Use an EPUB or run OCR on the PDF first. |
| `this book is protected by DRM` | Only DRM-free EPUB/PDF/Kindle files can be read. |
| `ffprobe` / `ffmpeg` missing | Install `ffmpeg` (`sudo apt-get install -y ffmpeg` or `brew install ffmpeg`). |
| GPU not detected / very slow | Run `nvidia-smi` inside Linux/WSL2. Make sure driver **580+** is installed on the host and you are **not** running inside a CPU-only shell. |
| Port `8770` already in use | Start with `KAKAPO_PORT=8771 bash scripts/launch.sh start` and open `http://localhost:8771`. |
| Out of VRAM on 16 GB GPU | Close browsers/games using VRAM, avoid running `ACE-Step 1.5` at the same time as speech/LLM models, or switch to a smaller model (e.g., `Director 0.8B`, `Kokoro 82M`). |
| Something looks stuck | Check `bash scripts/launch.sh status` and `bash scripts/launch.sh log`. |

---

## More Documentation
- [Full user guide](USAGE.md)
- [Models & VRAM details](MODELS.md)
- [AI Kakapo assistant](ASSISTANT.md)
- [Fork changes & upstream sync guide](FORK_CHANGES.md)
- [Licensing guide](LICENSING.md) & [License map](LICENSING-SCOPE.md)
