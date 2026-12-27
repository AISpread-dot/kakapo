"""Tests for standalone YouTube publishing exporter (kakapo.youtube_export)."""
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from kakapo import youtube_export as yt


class FormattingTest(unittest.TestCase):
    def test_timestamps(self):
        self.assertEqual(yt.format_srt_time(0.0), "00:00:00,000")
        self.assertEqual(yt.format_srt_time(65.432), "00:01:05,432")
        self.assertEqual(yt.format_vtt_time(3661.5), "01:01:01.500")
        self.assertEqual(yt.format_chapter_time(0), "00:00")
        self.assertEqual(yt.format_chapter_time(75), "01:15")
        self.assertEqual(yt.format_chapter_time(3665), "1:01:05")
        self.assertEqual(yt.format_chapter_time(5, force_hours=True), "0:00:05")

    def test_wrap_caption_and_split_long_cue(self):
        wrapped = yt.wrap_caption("Once upon a time there were four little Rabbits, and their names were Flopsy, Mopsy, Cotton-tail, and Peter.")
        self.assertEqual(len(wrapped.splitlines()), 2)
        cues = yt.split_long_cue(10.0, 20.0, "word " * 30, max_chars=50)
        self.assertGreater(len(cues), 1)
        self.assertAlmostEqual(cues[0][0], 10.0)
        self.assertAlmostEqual(cues[-1][1], 20.0)
        for s, e, _ in cues:
            self.assertGreater(e, s)

    def test_cues_srt_vtt_chapters_and_description(self):
        lines = [
            {"start": 0.0, "voice": "NARRATOR", "text": "Once upon a time."},
            {"start": 3.5, "voice": "Peter", "text": "Stop thief!"},
        ]
        cues = yt.build_cues(lines, total_duration=6.0, offset_s=10.0, show_speaker=True)
        self.assertEqual(cues[0], (10.0, 13.5, "Once upon a time."))
        self.assertEqual(cues[1], (13.5, 16.0, "Peter: Stop thief!"))

        srt = yt.render_srt(cues)
        self.assertIn("1\n00:00:10,000 --> 00:00:13,500\nOnce upon a time.", srt)
        self.assertIn("2\n00:00:13,500 --> 00:00:16,000\nPeter: Stop thief!", srt)

        vtt = yt.render_vtt(cues)
        self.assertTrue(vtt.startswith("WEBVTT\n\n"))
        self.assertIn("00:00:10.000 --> 00:00:13.500", vtt)

        ch_txt = yt.render_chapters([(1.2, "Opening"), (65.0, "The Garden")])
        self.assertEqual(ch_txt, "00:00 Opening\n01:05 The Garden\n")

        desc = yt.render_description("Peter Rabbit", "Beatrix Potter", ch_txt, ai_models=["openbmb.voxcpm2"])
        self.assertIn("Peter Rabbit", desc)
        self.assertIn("By Beatrix Potter", desc)
        self.assertIn("01:05 The Garden", desc)
        self.assertIn("openbmb.voxcpm2", desc)
        self.assertIn("Made for Kids", desc)


class BookExportTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def _make_fake_book(self):
        book_dir = self.d / "book"
        export_dir = book_dir / "export"
        export_dir.mkdir(parents=True)
        (book_dir / "book.json").write_text(json.dumps({
            "id": "abc123",
            "title": "The Tale of Peter Rabbit",
            "author": "Beatrix Potter",
            "cover": "cover.png",
            "chapters": [
                {"n": 1, "title": "In the Sand-bank", "include": True},
                {"n": 2, "title": "Mr. McGregor's Garden", "include": True},
            ],
        }), encoding="utf-8")
        (book_dir / "cover.png").write_bytes(b"placeholder")
        (export_dir / "001 In the Sand-bank.mp3").write_bytes(b"fake")
        (export_dir / ".1.json").write_text(json.dumps({
            "lines": [
                {"start": 0.0, "voice": "NARRATOR", "text": "Once upon a time."},
                {"start": 2.0, "voice": "Mrs. Rabbit", "text": "Now my dears!"},
            ]
        }), encoding="utf-8")
        (export_dir / "002 Mr. McGregor's Garden.mp3").write_bytes(b"fake")
        (export_dir / ".2.json").write_text(json.dumps({
            "lines": [{"start": 0.0, "voice": "Mr. McGregor", "text": "Stop thief!"}]
        }), encoding="utf-8")
        return book_dir

    def test_load_book_and_export_text_package_without_video(self):
        book_dir = self._make_fake_book()
        book, chapters = yt.load_book_chapters(book_dir)
        self.assertEqual(len(chapters), 2)
        chapters[0]["duration"] = 4.0
        chapters[1]["duration"] = 3.0
        out = self.d / "out"
        written = yt.export_youtube(
            title=book["title"],
            author=book["author"],
            chapters=chapters,
            image=None,
            out_dir=out,
            make_video=False,
        )
        self.assertEqual(set(written), {"srt", "vtt", "chapters", "description"})
        self.assertEqual(Path(written["chapters"]).read_text(encoding="utf-8"),
                         "00:00 In the Sand-bank\n00:04 Mr. McGregor's Garden\n")
        srt = Path(written["srt"]).read_text(encoding="utf-8")
        self.assertIn("Once upon a time.", srt)
        self.assertIn("00:00:04,000 --> 00:00:07,000\nStop thief!", srt)

    def test_command_builders_include_expected_youtube_flags(self):
        cmd = yt.build_video_command(Path("c.png"), Path("a.wav"), Path("o.mp4"), zoom=True, srt_path=Path("s.srt"))
        self.assertIn("libx264", cmd)
        self.assertIn("yuv420p", cmd)
        self.assertIn("aac", cmd)
        self.assertIn("+faststart", cmd)
        fc = cmd[cmd.index("-filter_complex") + 1]
        self.assertIn("zoompan", fc)
        self.assertIn("subtitles=", fc)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "ffmpeg not installed")
    def test_end_to_end_ffmpeg_render_with_zoom_and_burned_subs(self):
        # Create a 2-second 440 Hz tone + portrait cover PNG via ffmpeg
        audio = self.d / "story.mp3"
        cover = self.d / "cover.png"
        subprocess.run(
            ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
             "-f", "lavfi", "-i", "sine=frequency=440:duration=2", "-ar", "44100", str(audio)],
            check=True,
        )
        subprocess.run(
            ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
             "-f", "lavfi", "-i", "color=c=skyblue:s=600x900:d=1", "-frames:v", "1", str(cover)],
            check=True,
        )
        out = self.d / "yt_out"
        written = yt.export_youtube(
            title="Test Bedtime Story",
            author="Storyteller",
            chapters=[{
                "n": 1, "title": "Chapter 1", "audio": audio,
                "lines": [{"start": 0.0, "voice": "NARRATOR", "text": "Hello, little rabbit!"}],
            }],
            image=cover,
            out_dir=out,
            width=640, height=360, fps=24,
            zoom=True, burn_subs=True, make_video=True,
        )
        mp4 = Path(written["video"])
        thumb = Path(written["thumbnail"])
        self.assertTrue(mp4.is_file() and mp4.stat().st_size > 1000)
        self.assertTrue(thumb.is_file() and thumb.stat().st_size > 1000)
        dur = yt.probe_duration(mp4)
        self.assertGreater(dur, 1.5)
        self.assertLess(dur, 3.0)

    def test_short_consecutive_cues_do_not_overlap(self):
        lines = [
            {"start": 0.0, "voice": "NARRATOR", "text": "Oh!"},
            {"start": 0.4, "voice": "NARRATOR", "text": "Look!"},
        ]
        cues = yt.build_cues(lines, total_duration=2.0)
        self.assertEqual(cues, [(0.0, 0.4, "Oh!"), (0.4, 2.0, "Look!")])

    def test_odd_video_dimensions_rejected(self):
        with self.assertRaisesRegex(yt.ExportError, "even"):
            yt.export_youtube(
                title="Odd", chapters=[{"n": 1, "title": "Ch", "audio": self.d / "a.mp3", "duration": 1.0}],
                image=self.d / "c.png", out_dir=self.d / "out", width=641, height=360, make_video=True,
            )

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "ffmpeg not installed")
    def test_mixed_mono_stereo_concat_and_special_out_dir_path(self):
        mono = self.d / "ch1_mono.mp3"
        stereo = self.d / "ch2_stereo.mp3"
        cover = self.d / "cover.png"
        subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi",
                        "-i", "sine=frequency=440:duration=1", "-ar", "22050", "-ac", "1", str(mono)], check=True)
        subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi",
                        "-i", "sine=frequency=660:duration=1", "-ar", "48000", "-ac", "2", str(stereo)], check=True)
        subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi",
                        "-i", "color=c=navy:s=600x900:d=1", "-frames:v", "1", str(cover)], check=True)
        out = self.d / "Alice's Story [Ch 1]"
        written = yt.export_youtube(
            title="Alice's Story",
            chapters=[
                {"n": 1, "title": "Ch 1", "audio": mono, "lines": [{"start": 0.0, "voice": "NARRATOR", "text": "Down."}]},
                {"n": 2, "title": "Ch 2", "audio": stereo, "lines": [{"start": 0.0, "voice": "NARRATOR", "text": "Up."}]},
            ],
            image=cover, out_dir=out, width=640, height=360, fps=24, zoom=False, burn_subs=True, make_video=True,
        )
        dur = yt.probe_duration(written["video"])
        self.assertGreater(dur, 1.8)
        self.assertLess(dur, 2.5)


if __name__ == "__main__":
    unittest.main()
