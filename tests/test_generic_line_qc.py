"""Tests for config-driven, model-agnostic multilingual line checking (steps, speech_models)."""
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from kakapo import config, speech_models
from kakapo.services import steps
from kakapo.settings import WorkspaceSettings


def fake_plugin(pid, languages):
    op = SimpleNamespace(languages=tuple(languages))
    manifest = SimpleNamespace(op=lambda name: op if name == "transcribe/1" else None)
    return SimpleNamespace(id=pid, name=pid, manifest=manifest)


class StepEnvOverrideTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.ws = self.tmp.name

    def tearDown(self):
        self.tmp.cleanup()

    def test_env_var_overrides_workspace_settings(self):
        WorkspaceSettings(self.ws).choose_step("judge", "from.settings")
        with mock.patch.object(config, "workspace", return_value=Path(self.ws)):
            with mock.patch.dict(os.environ, {}, clear=False):
                os.environ.pop("KAKAPO_STEP_JUDGE", None)
                self.assertEqual(steps.chosen("judge"), "from.settings")
            with mock.patch.dict(os.environ, {"KAKAPO_STEP_JUDGE": "from.env"}):
                self.assertEqual(steps.chosen("judge"), "from.env")
            with mock.patch.dict(os.environ, {"KAKAPO_STEP_JUDGE": "  "}):
                self.assertEqual(steps.chosen("judge"), "from.settings")


class GenericLineMetricsTest(unittest.TestCase):
    def test_line_language_detection(self):
        self.assertEqual(speech_models.line_language("你好世界！"), "zh")
        self.assertEqual(speech_models.line_language("Once upon a time, Peter ran!"), "en")
        self.assertEqual(speech_models.line_language("12345 ..."), "")

    def test_word_error_rate_and_extra_words(self):
        self.assertEqual(speech_models.word_error_rate("Stop, thief!", "stop thief"), 0.0)
        self.assertAlmostEqual(speech_models.word_error_rate("don’t go there", "don't go here"), 1 / 3)
        self.assertEqual(speech_models.extra_words_heard("hello world", "hello world ha ha ha ha"), 0)
        self.assertGreaterEqual(speech_models.extra_words_heard("hello world", "hello world and then a whole extra sentence"), 5)


class ScorerLanguageSupportTest(unittest.TestCase):
    def test_supports_checks_plugin_manifest_languages(self):
        zh_only = fake_plugin("zh.only", ["zh"])
        multi = fake_plugin("multi.asr", ["zh", "en"])
        any_lang = fake_plugin("any.asr", [])
        with mock.patch.object(steps, "plugin", return_value=zh_only):
            s = speech_models.Scorer()
            self.assertTrue(s.supports("zh"))
            self.assertFalse(s.supports("en"))
            self.assertFalse(s.supports(""))
        with mock.patch.object(steps, "plugin", return_value=multi):
            s = speech_models.Scorer()
            self.assertTrue(s.supports("en"))
            self.assertTrue(s.supports("en-GB"))
            self.assertTrue(s.supports(""))
            self.assertFalse(s.supports("fr"))
        with mock.patch.object(steps, "plugin", return_value=any_lang):
            self.assertTrue(speech_models.Scorer().supports("fr"))
        with mock.patch.object(steps, "plugin", return_value=None):
            self.assertFalse(speech_models.Scorer().supports("en"))
        with mock.patch.object(steps, "plugin", return_value=multi):
            self.assertFalse(speech_models.Scorer(asr=False).supports("en"))

    def test_transcribe_preserves_spaces_for_non_zh_and_omits_auto_lang(self):
        seen = []

        def run(step, items, **kw):
            seen.append(items[0])
            return [{"ok": True, "key": items[0]["key"], "text": "  Once upon a time  "}]

        p = fake_plugin("multi.asr", ["zh", "en"])
        with mock.patch.multiple(steps, plugin=mock.Mock(return_value=p), run=run):
            self.assertEqual(speech_models.Scorer().transcribe("/tmp/a.wav", lang="en"), "Once upon a time")
            self.assertEqual(speech_models.Scorer().transcribe("/tmp/a.wav", lang="auto"), "Once upon a time")
            self.assertEqual(speech_models.Scorer().transcribe("/tmp/a.wav", lang="zh"), "Onceuponatime")
        self.assertEqual(seen[0]["lang"], "en")
        self.assertNotIn("lang", seen[1])
        self.assertEqual(seen[2]["lang"], "zh")


class CheckLineTest(unittest.TestCase):
    def test_multilingual_checker_scores_english_with_wer(self):
        checker = mock.Mock()
        checker.supports.return_value = True
        checker.transcribe.return_value = "Once upon a thyme"
        got = speech_models.check_line(checker, "/ws/a.wav", "Once upon a time")
        checker.supports.assert_called_once_with("en")
        checker.transcribe.assert_called_once_with("/ws/a.wav", lang="en")
        self.assertEqual(got["unit"], "words")
        self.assertEqual(got["heard"], "Once upon a thyme")
        self.assertAlmostEqual(got["cer"], 0.25)
        self.assertEqual(got["extra"], 0)

    def test_single_language_checker_skips_english_and_blank_lines(self):
        checker = mock.Mock()
        checker.supports.return_value = False
        self.assertIsNone(speech_models.check_line(checker, "/ws/a.wav", "Once upon a time"))
        self.assertIsNone(speech_models.check_line(checker, "/ws/a.wav", "... !!!"))
        checker.transcribe.assert_not_called()

    def test_legacy_checker_without_supports_still_checks_zh_and_skips_en(self):
        legacy = SimpleNamespace(transcribe=mock.Mock(return_value="你好世界"))
        self.assertIsNone(speech_models.check_line(legacy, "/ws/a.wav", "Hello world"))
        legacy.transcribe.assert_not_called()
        got = speech_models.check_line(legacy, "/ws/a.wav", "你好世界")
        legacy.transcribe.assert_called_once_with("/ws/a.wav")
        self.assertEqual(got["cer"], 0.0)
        self.assertNotIn("unit", got)


if __name__ == "__main__":
    unittest.main()
