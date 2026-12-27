"""Export a Kakapo book (or standalone chapter MP3) as a YouTube-ready publishing package.

Standalone module (no edits to upstream CLI or server files, so future upstream syncs stay conflict-free).
Requires only Python stdlib plus ``ffmpeg`` / ``ffprobe`` (already required by Kakapo).

Outputs written to ``--out``:
- ``<slug>.mp4``             H.264 (yuv420p) + AAC 192k 44.1 kHz stereo video with blurred 16:9 backdrop,
                             centered cover art (never stretched/cropped), optional gentle zoom, and optional
                             burned-in read-along captions.
- ``<slug>_thumb.jpg``       1280x720 (16:9) thumbnail frame generated from the cover image.
- ``<slug>.srt``             SubRip captions (for YouTube Studio closed-caption upload).
- ``<slug>.vtt``             WebVTT captions (for web players / read-along previews).
- ``<slug>.chapters.txt``    Copy-paste YouTube description chapter timestamps (starts at 00:00).
- ``<slug>.description.txt`` Ready-to-edit YouTube description with title, author, timestamps, AI-disclosure
                             note (when detected), and upload reminder checklist.

Examples:
    python -m kakapo.youtube_export --book studio/books/<id> --out deliverables/youtube
    python -m kakapo.youtube_export --book studio/books/<id> --chapter 1 --burn-subs --out deliverables/youtube
    python -m kakapo.youtube_export --audio story.mp3 --image cover.jpg --title "My Story" --out out/
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap
from pathlib import Path

from kakapo import exports, marking

CHAPTER_RE = re.compile(r"^(\d{3}) (.*)\.mp3$")
DEFAULT_MIN_CUE_S = 1.0
DEFAULT_LINE_WIDTH = 42
DEFAULT_MAX_LINES = 2


class ExportError(RuntimeError):
    """Raised when inputs or external media tools are missing or invalid."""


def format_srt_time(seconds: float) -> str:
    ms = max(0, int(round(seconds * 1000)))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def format_vtt_time(seconds: float) -> str:
    return format_srt_time(seconds).replace(",", ".")


def format_chapter_time(seconds: float, force_hours: bool = False) -> str:
    total = max(0, int(seconds))
    h, rem = divmod(total, 3600)
    m, s = divmod(rem, 60)
    if h or force_hours:
        return f"{h}:{m:02d}:{s:02d}"
    return f"{m:02d}:{s:02d}"


def wrap_caption(text: str, width: int = DEFAULT_LINE_WIDTH, max_lines: int = DEFAULT_MAX_LINES) -> str:
    """Wrap a spoken line into compact subtitle lines suitable for children's read-along playback."""
    cleaned = " ".join((text or "").split())
    if not cleaned:
        return ""
    # For CJK text without spaces, slice by character count instead of word-wrapping.
    if " " not in cleaned and len(cleaned) > width:
        chunks = [cleaned[i:i + width] for i in range(0, len(cleaned), width)]
        return "\n".join(chunks[:max_lines]) if len(chunks) <= max_lines else "\n".join(
            chunks[:max_lines - 1] + ["".join(chunks[max_lines - 1:])]
        )
    lines = textwrap.wrap(cleaned, width=width, break_long_words=False, break_on_hyphens=False)
    if len(lines) <= max_lines:
        return "\n".join(lines)
    return "\n".join(lines[:max_lines - 1] + [" ".join(lines[max_lines - 1:])])


def split_long_cue(start: float, end: float, text: str, max_chars: int = DEFAULT_LINE_WIDTH * DEFAULT_MAX_LINES) -> list[tuple[float, float, str]]:
    """Split a long narration line proportionally by character length so captions stay readable."""
    cleaned = " ".join((text or "").split())
    if not cleaned or len(cleaned) <= max_chars or end <= start:
        return [(start, end, cleaned)] if cleaned else []
    words = cleaned.split(" ")
    if len(words) == 1:
        parts = [cleaned[i:i + max_chars] for i in range(0, len(cleaned), max_chars)]
    else:
        parts, cur = [], ""
        for w in words:
            candidate = f"{cur} {w}".strip()
            if cur and len(candidate) > max_chars:
                parts.append(cur)
                cur = w
            else:
                cur = candidate
        if cur:
            parts.append(cur)
    total_chars = sum(len(p) for p in parts) or 1
    dur = end - start
    out, t = [], start
    for i, part in enumerate(parts):
        piece_end = end if i == len(parts) - 1 else t + dur * (len(part) / total_chars)
        out.append((t, piece_end, part))
        t = piece_end
    return out


def build_cues(lines: list[dict], total_duration: float, offset_s: float = 0.0, *, min_cue_s: float = DEFAULT_MIN_CUE_S,
               show_speaker: bool = False) -> list[tuple[float, float, str]]:
    """Convert Kakapo ``.<n>.json`` ``lines`` ([{start, voice, text}]) into timestamped caption cues."""
    valid = [x for x in lines if (x.get("text") or "").strip()]
    if not valid:
        return []
    cues: list[tuple[float, float, str]] = []
    for i, item in enumerate(valid):
        start = max(0.0, float(item.get("start") or 0.0))
        if i + 1 < len(valid):
            next_start = float(valid[i + 1].get("start") or 0.0)
            end = next_start if next_start > start else start + min_cue_s
            if total_duration > 0:
                end = min(end, total_duration)
        else:
            end = max(start + min_cue_s, total_duration) if total_duration > 0 else start + max(min_cue_s, 3.0)
        if end <= start:
            continue
        raw_text = " ".join((item.get("text") or "").split())
        voice = (item.get("voice") or "").strip()
        if show_speaker and voice and voice.upper() != "NARRATOR":
            raw_text = f"{voice}: {raw_text}"
        for s, e, chunk in split_long_cue(start, end, raw_text):
            cues.append((offset_s + s, offset_s + e, chunk))
    return cues


def render_srt(cues: list[tuple[float, float, str]]) -> str:
    blocks = []
    for i, (start, end, text) in enumerate(cues, 1):
        wrapped = wrap_caption(text)
        if wrapped:
            blocks.append(f"{i}\n{format_srt_time(start)} --> {format_srt_time(end)}\n{wrapped}")
    return "\n\n".join(blocks) + ("\n" if blocks else "")


def render_vtt(cues: list[tuple[float, float, str]]) -> str:
    blocks = ["WEBVTT"]
    for start, end, text in cues:
        wrapped = wrap_caption(text)
        if wrapped:
            blocks.append(f"{format_vtt_time(start)} --> {format_vtt_time(end)}\n{wrapped}")
    return "\n\n".join(blocks) + "\n"


def render_chapters(chapters: list[tuple[float, str]]) -> str:
    """Format YouTube description timestamps. Always anchors the first chapter at 00:00."""
    if not chapters:
        return ""
    force_hours = max(start for start, _ in chapters) >= 3600
    rows = []
    for idx, (start, title) in enumerate(chapters):
        ts = 0.0 if idx == 0 else start
        label = " ".join((title or f"Chapter {idx + 1}").split())
        rows.append(f"{format_chapter_time(ts, force_hours=force_hours)} {label}")
    return "\n".join(rows) + "\n"


def render_description(title: str, author: str, chapters_txt: str, *, ai_models: list[str] | None = None,
                       composite: bool = False) -> str:
    """Build an editable YouTube description draft with timestamps and transparent disclosure notes."""
    lines = [title.strip()]
    if author.strip():
        lines.append(f"By {author.strip()}")
    lines.append("")
    if chapters_txt.strip():
        lines.append("Chapters:")
        lines.append(chapters_txt.strip())
        lines.append("")
    if ai_models:
        kind = "partly AI-generated audio" if composite else "AI-generated narration"
        lines.append(f"Audio note: This story uses {kind} (Kakapo; models: {', '.join(ai_models)}).")
        lines.append("")
    lines += [
        "---",
        "Upload checklist (remove before publishing):",
        "- Audience: Set 'Made for Kids' accurately in YouTube Studio (COPPA).",
        "- AI use: Review YouTube's altered/synthetic content disclosure toggle.",
        "- Originality: Add your own story intro, retelling, visuals, and branding.",
        "- Captions: Upload the generated .srt file under Subtitles in YouTube Studio.",
        "",
    ]
    return "\n".join(lines)


def slugify(name: str, fallback: str = "story") -> str:
    safe = exports.safe_title(name) or fallback
    return re.sub(r"\s+", "_", safe)


def require_tool(name: str) -> str:
    path = shutil.which(name)
    if not path:
        raise ExportError(f"{name} is required on PATH. Install ffmpeg (Ubuntu/WSL2: sudo apt-get install -y ffmpeg; macOS: brew install ffmpeg).")
    return path


def probe_duration(path: str | Path) -> float:
    ffprobe = require_tool("ffprobe")
    r = subprocess.run(
        [ffprobe, "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
        capture_output=True, text=True, check=True,
    )
    try:
        return max(0.0, float(r.stdout.strip()))
    except ValueError as ex:
        raise ExportError(f"Could not read duration of {path}") from ex


def load_book_chapters(book_dir: str | Path, chapter: int | None = None) -> tuple[dict, list[dict]]:
    """Read book.json and exported chapter MP3s (+ optional .<n>.json line timestamps)."""
    root = Path(book_dir)
    book_json = root / "book.json"
    if not book_json.is_file():
        raise ExportError(f"No book.json found in {root}")
    book = json.loads(book_json.read_text(encoding="utf-8"))
    export_dir = root / "export"
    if not export_dir.is_dir():
        raise ExportError(f"No exported chapters found in {export_dir}. Export at least one chapter first.")
    titles = {int(c["n"]): c.get("title") or f"Chapter {c['n']}" for c in book.get("chapters") or []}
    found = []
    for name in sorted(os.listdir(export_dir)):
        m = CHAPTER_RE.fullmatch(name)
        if not m:
            continue
        n = int(m.group(1))
        if chapter is not None and n != chapter:
            continue
        note_path = export_dir / f".{n}.json"
        lines = []
        if note_path.is_file():
            try:
                lines = list(json.loads(note_path.read_text(encoding="utf-8")).get("lines") or [])
            except (OSError, ValueError):
                lines = []
        found.append({"n": n, "title": titles.get(n, m.group(2)), "audio": export_dir / name, "lines": lines})
    if not found:
        target = f"chapter {chapter}" if chapter is not None else "any chapter"
        raise ExportError(f"No exported MP3 found for {target} in {export_dir}")
    cover = None
    if book.get("cover") and (root / book["cover"]).is_file():
        cover = root / book["cover"]
    elif (root / "cover_square.jpg").is_file():
        cover = root / "cover_square.jpg"
    book["_cover_path"] = cover
    return book, found


def _escape_sub_path(path: str | Path) -> str:
    """Escape a filesystem path for FFmpeg's libass/subtitles filter."""
    s = str(Path(path).resolve()).replace("\\", "/")
    return s.replace(":", "\\:").replace("'", "\\'").replace("[", "\\[").replace("]", "\\]")


def backdrop_filter(width: int, height: int, *, zoom: bool = False, fps: int = 24, srt_path: Path | None = None) -> str:
    """FFmpeg filter_complex that fills a 16:9 frame with a blurred backdrop and centers the cover art cleanly."""
    # Split source image: background fills frame + blurs + darkens; foreground fits inside with margin.
    fg_h = int(height * 0.88)
    base = (
        f"[0:v]split=2[bg][fg];"
        f"[bg]scale={width}:{height}:force_original_aspect_ratio=increase,"
        f"crop={width}:{height},boxblur=24:2,eq=brightness=-0.22:saturation=0.85[bg2];"
        f"[fg]scale=-2:{fg_h}:force_original_aspect_ratio=decrease[fg2];"
        f"[bg2][fg2]overlay=(W-w)/2:(H-h)/2,format=yuv420p"
    )
    if zoom:
        # Subtle slow zoom-in/out across the composed frame (keeps picture-book art alive without motion sickness).
        base += f",zoompan=z='min(1.06,1+0.00015*on)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=1:s={width}x{height}:fps={fps}"
    if srt_path is not None:
        style = "FontSize=20,PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,BackColour=&H80000000,BorderStyle=3,Outline=1,MarginV=36"
        base += f",subtitles='{_escape_sub_path(srt_path)}':force_style='{style}'"
    return base + "[vout]"


def build_thumbnail_command(image: Path, out_jpg: Path, width: int = 1280, height: int = 720, ffmpeg: str = "ffmpeg") -> list[str]:
    vf = backdrop_filter(width, height, zoom=False)
    return [ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-i", str(image),
            "-filter_complex", vf, "-map", "[vout]", "-frames:v", "1", "-q:v", "2", str(out_jpg)]


def build_video_command(image: Path, audio: Path, out_mp4: Path, *, width: int = 1920, height: int = 1080, fps: int = 24,
                        zoom: bool = True, srt_path: Path | None = None, ffmpeg: str = "ffmpeg") -> list[str]:
    vf = backdrop_filter(width, height, zoom=zoom, fps=fps, srt_path=srt_path)
    return [
        ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
        "-loop", "1", "-framerate", str(fps), "-i", str(image),
        "-i", str(audio),
        "-filter_complex", vf,
        "-map", "[vout]", "-map", "1:a",
        "-c:v", "libx264", "-preset", "medium", "-tune", "stillimage", "-crf", "20", "-pix_fmt", "yuv420p",
        "-r", str(fps),
        "-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-ac", "2",
        "-movflags", "+faststart",
        "-shortest",
        str(out_mp4),
    ]


def concat_audio(audio_files: list[Path], out_wav: Path, ffmpeg: str = "ffmpeg") -> Path:
    """Normalize every chapter to 44.1 kHz stereo PCM WAV before concatenating (Kakapo chapters can mix mono and stereo)."""
    if len(audio_files) == 1:
        subprocess.run([ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-i", str(audio_files[0]),
                        "-ar", "44100", "-ac", "2", "-c:a", "pcm_s16le", str(out_wav)], check=True)
        return out_wav
    norm_files: list[Path] = []
    work_dir = out_wav.parent
    for idx, src in enumerate(audio_files):
        wav = work_dir / f"part_{idx:04d}.wav"
        subprocess.run([ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-i", str(src),
                        "-ar", "44100", "-ac", "2", "-c:a", "pcm_s16le", str(wav)], check=True)
        norm_files.append(wav)
    list_path = work_dir / "concat.txt"
    with list_path.open("w", encoding="utf-8") as lst:
        for f in norm_files:
            escaped = str(f.resolve()).replace("'", "'\\''")
            lst.write(f"file '{escaped}'\n")
    subprocess.run([ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0",
                    "-i", str(list_path), "-c", "copy", str(out_wav)], check=True)
    return out_wav


def _collect_ai_marks(audio_files: list[Path]) -> tuple[list[str], bool]:
    models, composite = set(), False
    for f in audio_files:
        try:
            mark = marking.read(str(f))
        except Exception:
            mark = None
        if mark:
            models.update(mark.get("models") or [])
            composite = composite or bool(mark.get("composite"))
    return sorted(models), composite


def export_youtube(
    *,
    title: str,
    author: str = "",
    chapters: list[dict],
    image: Path | None,
    out_dir: Path,
    width: int = 1920,
    height: int = 1080,
    fps: int = 24,
    zoom: bool = True,
    burn_subs: bool = False,
    show_speaker: bool = False,
    make_video: bool = True,
) -> dict:
    """Create the YouTube publishing package in ``out_dir`` and return written file paths."""
    if not chapters:
        raise ExportError("At least one audio chapter is required.")
    if make_video and (width <= 0 or height <= 0 or width % 2 or height % 2 or fps <= 0):
        raise ExportError("Video width and height must be positive even numbers, and fps must be positive.")
    out_dir.mkdir(parents=True, exist_ok=True)
    slug = slugify(title)
    cues: list[tuple[float, float, str]] = []
    chap_marks: list[tuple[float, str]] = []
    offset = 0.0
    audio_files: list[Path] = []
    for ch in chapters:
        audio = Path(ch["audio"])
        audio_files.append(audio)
        dur = float(ch["duration"]) if ch.get("duration") is not None else probe_duration(audio)
        chap_marks.append((offset, ch.get("title") or f"Chapter {len(chap_marks) + 1}"))
        cues.extend(build_cues(ch.get("lines") or [], dur, offset_s=offset, show_speaker=show_speaker))
        offset += dur

    chapters_txt = render_chapters(chap_marks)
    ai_models, composite = _collect_ai_marks(audio_files)

    written: dict[str, str] = {}
    srt_path = out_dir / f"{slug}.srt"
    vtt_path = out_dir / f"{slug}.vtt"
    chap_path = out_dir / f"{slug}.chapters.txt"
    desc_path = out_dir / f"{slug}.description.txt"

    srt_path.write_text(render_srt(cues), encoding="utf-8")
    vtt_path.write_text(render_vtt(cues), encoding="utf-8")
    chap_path.write_text(chapters_txt, encoding="utf-8")
    desc_path.write_text(render_description(title, author, chapters_txt, ai_models=ai_models, composite=composite), encoding="utf-8")
    written.update(srt=str(srt_path), vtt=str(vtt_path), chapters=str(chap_path), description=str(desc_path))

    if make_video:
        if image is None or not Path(image).is_file():
            raise ExportError("A cover image (--image) is required to render the YouTube thumbnail and MP4.")
        ffmpeg = require_tool("ffmpeg")
        thumb_path = out_dir / f"{slug}_thumb.jpg"
        subprocess.run(build_thumbnail_command(Path(image), thumb_path, ffmpeg=ffmpeg), check=True)
        written["thumbnail"] = str(thumb_path)

        mp4_path = out_dir / f"{slug}.mp4"
        with tempfile.TemporaryDirectory() as tmp:
            joined = concat_audio(audio_files, Path(tmp) / "audio.wav", ffmpeg=ffmpeg)
            sub_for_burn = None
            if burn_subs and cues:
                # Copy into a clean temp directory so apostrophes/colons/brackets in out_dir never break libass filter parsing.
                sub_for_burn = Path(tmp) / "subs.srt"
                shutil.copyfile(srt_path, sub_for_burn)
            cmd = build_video_command(Path(image), joined, mp4_path, width=width, height=height, fps=fps,
                                      zoom=zoom, srt_path=sub_for_burn, ffmpeg=ffmpeg)
            subprocess.run(cmd, check=True)
        written["video"] = str(mp4_path)

    return written


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m kakapo.youtube_export", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--book", help="Path to a Kakapo book folder (studio/books/<id>)")
    src.add_argument("--audio", help="Standalone MP3/WAV file (outside a book folder)")
    ap.add_argument("--chapter", type=int, default=None, help="Export only one chapter number (with --book)")
    ap.add_argument("--image", default=None, help="Cover image path (defaults to the book's cover)")
    ap.add_argument("--title", default=None, help="Video title (defaults to the book title or audio filename)")
    ap.add_argument("--author", default=None, help="Author name (defaults to book.json author)")
    ap.add_argument("--out", required=True, help="Output folder for the YouTube package")
    ap.add_argument("--width", type=int, default=1920, help="Video width (default: 1920)")
    ap.add_argument("--height", type=int, default=1080, help="Video height (default: 1080)")
    ap.add_argument("--fps", type=int, default=24, help="Video FPS (default: 24)")
    ap.add_argument("--no-zoom", action="store_true", help="Disable subtle Ken Burns zoom on the backdrop")
    ap.add_argument("--burn-subs", action="store_true", help="Burn captions into the MP4 for read-along playback")
    ap.add_argument("--show-speaker", action="store_true", help="Prefix non-narrator dialogue captions with speaker name")
    ap.add_argument("--no-video", action="store_true", help="Only write .srt, .vtt, .chapters.txt, and .description.txt")
    args = ap.parse_args(argv)

    try:
        if args.book:
            book, chapters = load_book_chapters(args.book, chapter=args.chapter)
            title = args.title or book.get("title") or Path(args.book).name
            if args.chapter is not None and not args.title:
                title = f"{title} - {chapters[0]['title']}"
            author = args.author if args.author is not None else (book.get("author") or "")
            image = Path(args.image) if args.image else book.get("_cover_path")
        else:
            audio = Path(args.audio)
            if not audio.is_file():
                raise ExportError(f"Audio file not found: {audio}")
            title = args.title or audio.stem
            author = args.author or ""
            image = Path(args.image) if args.image else None
            chapters = [{"n": 1, "title": title, "audio": audio, "lines": []}]

        written = export_youtube(
            title=title,
            author=author,
            chapters=chapters,
            image=image,
            out_dir=Path(args.out),
            width=args.width,
            height=args.height,
            fps=args.fps,
            zoom=not args.no_zoom,
            burn_subs=args.burn_subs,
            show_speaker=args.show_speaker,
            make_video=not args.no_video,
        )
    except (ExportError, subprocess.CalledProcessError) as ex:
        print(f"error: {ex}", file=sys.stderr)
        return 2

    for kind, path in written.items():
        print(f"{kind:12s}: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
