# Fork Changes Log (`AISpread-dot/kakapo`)

This document tracks every intentional divergence between this fork ([`AISpread-dot/kakapo`](https://github.com/AISpread-dot/kakapo)) and upstream ([`xiaozealer/kakapo`](https://github.com/xiaozealer/kakapo)) so upstream updates can be merged or rebased cleanly with minimal guesswork.

- **Upstream repository:** `https://github.com/xiaozealer/kakapo.git`
- **Last synced upstream commit:** `2ac90de` (*Unify local chat engine selection and sampling across MLX and PyTorch (#15)*)
- **Branch strategy:**
  - `main` — clean, unmodified mirror of `xiaozealer/kakapo:main`
  - `children-books` — long-lived fork branch holding all custom PRs and this log
- **Fork goal:** Children's audiobook storytelling (clean EPUB/PDF ingestion, expressive dialogue splitting, English QC, and RTX 5070 Ti / 32 GB RAM workflows)

---

## How to Sync With Upstream

```bash
# One-time setup
git remote add upstream https://github.com/xiaozealer/kakapo.git

# 1. Fast-forward main to match upstream cleanly
git fetch upstream
git checkout main
git merge --ff-only upstream/main
git push origin main

# 2. Bring upstream changes into children-books
git checkout children-books
git merge main   # or: git rebase main
```

After merging/rebasing, run the fork's regression checks:

```bash
PYTHONPATH=src:. python3 -m unittest tests/test_ebook.py tests/test_script_cast.py -v
ruff check src/kakapo/ebook.py src/kakapo/script.py tests/test_ebook.py tests/test_script_cast.py
```

If upstream fixes any item listed below, **prefer upstream's implementation**, remove our duplicate block, and update its status here to `Superseded by upstream (<commit>)`.

---

## Summary Matrix

| ID | PR / Commit | File(s) | Scope | Conflict Risk | Drop When Upstream… |
| --- | --- | --- | --- | --- | --- |
| FC-001 | [PR #1](https://github.com/AISpread-dot/kakapo/pull/1) (`777ffd2`) | `src/kakapo/ebook.py` | Gutenberg-specific | Low | Skips `pg-boilerplate` / `pg-header` / `pg-footer` and Gutenberg license titles |
| FC-002 | [PR #1](https://github.com/AISpread-dot/kakapo/pull/1) (`777ffd2`) | `src/kakapo/ebook.py` | General / Gutenberg / Calibre | Low | Skips inline drawing-description boxes (`figcenter`, `figleft`, `figright`) |
| FC-003 | [PR #1](https://github.com/AISpread-dot/kakapo/pull/1) (`777ffd2`) | `src/kakapo/ebook.py` | General | Low–Medium | Keeps `#fragment` scoped in EPUB `<guide>` and avoids hijacking chapters on skipped TOC anchors |
| FC-004 | [PR #1](https://github.com/AISpread-dot/kakapo/pull/1) (`777ffd2`) | `src/kakapo/ebook.py` | General | Low | Matches `NOT_READ_TITLE` against prefixed leaf titles (`"Prefix · Contents"`) |
| FC-005 | [PR #1](https://github.com/AISpread-dot/kakapo/pull/1) (`777ffd2`) | `src/kakapo/script.py` | General | Medium | Supports single-quoted dialogue fallback (e.g., British `'...'`) without breaking apostrophes |
| FC-006 | [PR #1](https://github.com/AISpread-dot/kakapo/pull/1) (`777ffd2`) | `src/kakapo/script.py` | General | Medium | Extracts spoken dialogue inside parentheses while leaving notes as narration |
| FC-007 | [PR #1](https://github.com/AISpread-dot/kakapo/pull/1) (`777ffd2`) | `src/kakapo/script.py` | General | Medium | Splits oversized spaced-language sentences (`> MAX_LINE[True]`) at clause boundaries |
| FC-008 | [PR #1](https://github.com/AISpread-dot/kakapo/pull/1) (`777ffd2`) | `src/kakapo/script.py` | General | Low | Trims stray leading `,;: ` from narration segments after quote splits |
| FC-009 | [PR #2](https://github.com/AISpread-dot/kakapo/pull/2) (`db5ee2d`) | `src/kakapo/services/steps.py`, `.env.example` | General | Low | Reads `KAKAPO_STEP_<STEP>` env overrides before `studio/custom/settings.json` |
| FC-010 | [PR #2](https://github.com/AISpread-dot/kakapo/pull/2) (`db5ee2d`) | `src/kakapo/speech_models.py` | General | Low–Medium | Adds `line_language`, `word_error_rate`, `extra_words_heard`, `check_line`, `Scorer.supports`, and `lang` arg on `Scorer.transcribe` |
| FC-011 | [PR #2](https://github.com/AISpread-dot/kakapo/pull/2) (`db5ee2d`) | `src/kakapo/studio/book_workflow.py` | General | Low | Delegates `BookWorkflow.check` to `speech_models.check_line` instead of skipping non-Han text |
| FC-012 | [PR #4](https://github.com/AISpread-dot/kakapo/pull/4) (`304a7a8`) | `src/kakapo/youtube_export.py` (new) | Fork-only | None | Standalone YouTube MP4/thumbnail/SRT/VTT/chapters/description exporter (zero upstream edits) |
| FC-013 | PR #5 (`feat/windows-native-launcher`) | `scripts/windows/start_native.ps1` (new), `docs/GETTING_STARTED.md` | Fork-only | None | Native Windows PowerShell launcher wrapping `native_editor.py` (no WSL2 required) |

---

## Detailed Changes

### PR #1 — Fix EPUB boilerplate/guide handling and English dialogue splitting for children's books

- **Branch:** `fix/children-book-parsing` → `children-books`
- **Commit:** `777ffd2`
- **Status:** Merged into `children-books`
- **Verified on:** *The Tale of Peter Rabbit*, *The Velveteen Rabbit*, *Winnie-the-Pooh*, and *Alice's Adventures in Wonderland*

#### `src/kakapo/ebook.py`

1. **FC-001 — Gutenberg boilerplate & license filtering** *(Gutenberg-specific)*
   - `NOT_READ_TITLE`: appended `|(?:the\s+full\s+)?project\s+gutenberg.*licen[cs]e` so license chapters are classified as non-body even without wrapper classes.
   - `NOT_TEXT_CLASSES`: added `"pg-boilerplate"`, `"pgheader"`, `"pg-header"`, `"pgfooter"`, `"pg-footer"`.
   - **Conflict resolution:** Keep upstream's existing entries and re-add these tokens only if still desired.
2. **FC-002 — Inline figure container filtering** *(General / Gutenberg / Calibre)*
   - `NOT_TEXT_CLASSES`: added `"figcenter"`, `"figleft"`, `"figright"` to avoid reading inline visual alt-text descriptions aloud (e.g., 113 drawing descriptions in *Winnie-the-Pooh*).
   - **Caveat:** If a non-Gutenberg illustrated EPUB puts desired captions or text inside `<div class="figcenter">`, remove these classes or narrow skipping to image-caption spans.
   - **Conflict resolution:** Merge sets manually with upstream's `NOT_TEXT_CLASSES`.
3. **FC-003 — Fragment-scoped `<guide>` & skipped TOC anchor guard** *(General)*
   - `read_epub()`: only stores document-level `<guide>` entries (no `#fragment`) in `guide`, while preserving `guide_cover` for cover fallback. Fixes EPUBs sharing an XHTML file between TOC and Chapter I (e.g., *Winnie-the-Pooh* Ch. I was previously marked `front` and skipped).
   - `read_epub()`: when a TOC entry specifies a `#fragment` that is missing (e.g., lived inside a skipped boilerplate block) and the file has other anchors, skip that TOC entry instead of falling back to document start `at.get((h, None))`.
   - **Conflict resolution:** If upstream refactors `guide` or `entries` resolution, verify a file containing `<reference type="toc" href="book.xhtml#toc"/>` followed by `<h2 id="c1">Chapter I</h2>` still marks `Chapter I` as `body`.
4. **FC-004 — Leaf-title matching in `_chapter()`** *(General)*
   - `_chapter()`: checks `NOT_READ_TITLE.match(title) or NOT_READ_TITLE.match(leaf)` where `leaf = title.rsplit(" · ", 1)[-1]`. Fixes prefixed front-matter titles like `"THE MILLENNIUM FULCRUM EDITION 3.0 · Contents"`.
   - **Conflict resolution:** Keep the `leaf` check if upstream still matches only the full `title`.

#### `src/kakapo/script.py`

5. **FC-005 — Single-quoted dialogue fallback** *(General)*
   - Added module-level `DOUBLE_QUOTE_RE` and `SINGLE_QUOTE_RE`.
   - In `segments()`: runs `SINGLE_QUOTE_RE` only when `en` is `True` and no double-quoted dialogue matches were found, so apostrophes (`don't`, `McGregor's`, `boys'`) and nested single quotes inside double quotes are not mis-split.
   - **Conflict resolution:** Keep `DOUBLE_QUOTE_RE` / `SINGLE_QUOTE_RE` as helpers; if upstream adds richer quote detection, prefer upstream's and run `test_british_single_quoted_dialogue_respects_apostrophes` + `test_double_quotes_do_not_split_nested_single_quotes`.
6. **FC-006 — Parenthetical dialogue detection** *(General)*
   - Added `_has_dialogue(span)` (true if span has 2+ quoted segments or a quote ending in `.!?。！？…`).
   - Updated `asides` filter in `segments()` so parenthetical speech (e.g., `("What does 'under the name' mean?" asked Christopher Robin.)`) is extracted while brief notes remain narration.
   - **Conflict resolution:** Preserve the `and not _has_dialogue(...)` guard on `asides`.
7. **FC-007 — Long English sentence splitting** *(General)*
   - Added `_split_long(piece, limit)` splitting lines longer than `MAX_LINE[True]` (220 chars) at `; `, `: `, `—`/`--`, `, `, or whitespace (avoiding tiny leading fragments `< max(40, limit // 3)`).
   - **Conflict resolution:** Re-apply `_split_long(raw_piece, MAX_LINE[True])` inside the `en` branch of `segments()` if upstream updates that loop.
8. **FC-008 — Stray leading punctuation cleanup** *(General)*
   - Trims leading `,;: ` from English narration chunks after quote splits and ignores chunks containing only `，,、;: `.
   - **Conflict resolution:** Check `test_long_english_sentences_split_and_trim_leading_punctuation`.

#### Tests Added

- `tests/test_ebook.py`
  - `test_guide_fragment_does_not_mark_shared_chapter_front_matter` (covers FC-001, FC-002, FC-003, FC-004)
  - `test_gutenberg_license_title_marked_non_body` (covers FC-001)
- `tests/test_script_cast.py`
  - `SegmentParsingTest.test_british_single_quoted_dialogue_respects_apostrophes` (FC-005)
  - `SegmentParsingTest.test_double_quotes_do_not_split_nested_single_quotes` (FC-005)
  - `SegmentParsingTest.test_parenthetical_dialogue_is_extracted_but_notes_stay_narration` (FC-006)
  - `SegmentParsingTest.test_long_english_sentences_split_and_trim_leading_punctuation` (FC-007, FC-008)

---

### PR #2 — Generic config-driven multilingual line QC

- **Branch:** `feat/generic-line-qc` → `children-books`
- **Commit:** `db5ee2d` (merged as `1e04b46`)
- **Status:** Merged into `children-books`

#### `src/kakapo/services/steps.py` & `.env.example`

- **FC-009 — `KAKAPO_STEP_<STEP>` env override** *(General)*
  - **What changed:** Added `step_env_name(step)` and updated `chosen(step)` to read `KAKAPO_STEP_<STEP>` (e.g. `KAKAPO_STEP_JUDGE`) before falling back to `studio/custom/settings.json` `"steps"`. Documented `KAKAPO_STEP_JUDGE` in `.env.example`.
  - **Why:** Allows choosing any `transcribe/1` listener plugin via config/env before starting the app, with no hardcoded model lock-in.
  - **Conflict resolution:** Keep the env check at the top of `chosen(step)`.

#### `src/kakapo/speech_models.py`

- **FC-010 — Language-aware `Scorer` & pure `check_line()`** *(General)*
  - **What changed:** Added `line_language()`, `_words()`, `word_error_rate()`, `extra_words_heard()`, `check_line()`, `Scorer.supports(lang)`, and optional `lang="zh"` on `Scorer.transcribe(path, lang="zh")` (preserves spaces for non-`"zh"` languages, omits `"lang"` when empty/`"auto"`).
  - **Why:** Reuses whichever `judge` plugin is configured for any language it declares in `transcribe/1`, scoring Chinese by sound and spaced languages by WER.
  - **Conflict resolution:** Keep `lang="zh"` default on `Scorer.transcribe()` so existing callers/tests stay compatible.

#### `src/kakapo/studio/book_workflow.py`

- **FC-011 — Delegate `BookWorkflow.check()` to `check_line()`** *(General)*
  - **What changed:** Replaced the hardcoded Mandarin-only guard with `speech_models.check_line()` and removed the unused `re` import.
  - **Why:** Stops silently skipping English (and other supported languages) when a multilingual or English `judge` plugin is configured.
  - **Conflict resolution:** Re-apply the `check_line()` call inside `BookWorkflow.check()`.

#### Tests Added

- `tests/test_generic_line_qc.py` (`StepEnvOverrideTest`, `GenericLineMetricsTest`, `ScorerLanguageSupportTest`, `CheckLineTest`)

---

### PR #4 — Standalone YouTube publishing exporter

- **Branch:** `feat/youtube-export` → `children-books`
- **Status:** Merged into `children-books`

#### `src/kakapo/youtube_export.py` (new)

- **FC-012 — Standalone YouTube upload package exporter** *(Fork-only)*
  - **What changed:** Added `python -m kakapo.youtube_export` (stdlib + `ffmpeg`/`ffprobe`, zero edits to upstream files). Outputs `<slug>.mp4` (H.264 `yuv420p`, AAC `192k` `44.1 kHz` stereo, blurred 16:9 backdrop with centered cover art, optional `--no-zoom` / `--burn-subs`, uniform WAV normalization before concat, safe temp SRT staging, even-dimension validation), `<slug>_thumb.jpg` (`1280×720`), `<slug>.srt`, `<slug>.vtt`, `<slug>.chapters.txt`, and `<slug>.description.txt` (with detected AI-disclosure note and COPPA/YouTube checklist).
  - **Conflict resolution:** None (fork-only new file).

#### Tests Added

- `tests/test_youtube_export.py` (`FormattingTest`, `BookExportTest`, including end-to-end FFmpeg render test with zoom + burned captions)

---

### PR #5 — Native Windows PowerShell launcher

- **Branch:** `feat/windows-native-launcher` → `children-books`
- **Status:** Open (pending review/merge)

#### `scripts/windows/start_native.ps1` (new) & `docs/GETTING_STARTED.md`

- **FC-013 — Native Windows launcher (no WSL2)** *(Fork-only)*
  - **What changed:** Added `scripts/windows/start_native.ps1` wrapping `scripts/windows/native_editor.py` (`setup`/`smoke`), setting `PYTHONUTF8=1`, loading `.env` defaults without overriding existing env vars, checking optional tools (`ffmpeg`, `ffprobe`, `pdftotext`) with `winget` hints, and launching `python.exe -X utf8 -m kakapo studio`. Updated `docs/GETTING_STARTED.md` to put Native Windows first (keeping WSL2 as an optional fallback for `indexteam.indextts2`).
  - **Conflict resolution:** None for `start_native.ps1` or `docs/GETTING_STARTED.md` (fork-only files).

---

## Planned / Not Yet Implemented

Track future children's-book/education items here as they are built:

- Storybook / bedtime pacing presets and English creature/character casting prompts in `casting/cast.py`.
- PDF OCR, multi-column layout, and PDF bookmark/TOC extraction in `ebook.py`.
- Single-file `.m4b` export with chapter markers & read-along HTML/SRT/VTT output.
- Emphasis (`<i>`/`<em>`) and poem/song stanza preservation for expressive narration / `acestep.ace-step-1.5`.
- Other dialogue punctuation styles (e.g., em-dash dialogue `— Hello!`).

---

## Template for Future Entries

```markdown
### PR #X — <Short Title>
- **Branch:** `<branch>`
- **Commit:** `<sha>`
- **Status:** Open | Merged | Superseded by upstream (`<sha>`)

#### `<path/to/file>`
- **FC-XXX — <Short Name>** *(<General | Domain-specific>)*
  - **What changed:** ...
  - **Why:** ...
  - **Conflict resolution:** ...
```
