"""Offline unit tests for translator_core and supporting modules.

Run with::

    python -m unittest discover -s tests -v

Network-dependent (live) tests are skipped unless ``SKIP_LIVE=0`` is set::

    SKIP_LIVE=0 python -m unittest discover -s tests -v
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

# Ensure the workspace root is on sys.path so ``import translator_core`` works
# regardless of where the tests are launched from.
WORKSPACE = Path(__file__).resolve().parent.parent
if str(WORKSPACE) not in sys.path:
    sys.path.insert(0, str(WORKSPACE))


class TestDataLoader(unittest.TestCase):
    """Tests for dataObject and translator_core loaders."""

    def test_load_utilities_returns_three_dicts(self):
        import translator_core as core

        lang, dom, trans = core.load_utilities()
        self.assertIsInstance(lang, dict)
        self.assertIsInstance(dom, dict)
        self.assertIsInstance(trans, dict)
        self.assertGreater(len(lang), 50)
        self.assertGreater(len(dom), 10)
        self.assertGreater(len(trans), 50)

    def test_language_dict_contains_expected_keys(self):
        import translator_core as core

        lang, _, _ = core.load_utilities()
        self.assertIn("en", lang)
        self.assertIn("id", lang)
        self.assertEqual(lang["en"], "English")

    def test_domain_dict_uses_tld_as_key(self):
        import translator_core as core

        _, dom, _ = core.load_utilities()
        self.assertIn("com", dom)
        self.assertIn("co.id", dom)

    def test_domain_lowercased(self):
        import translator_core as core

        _, dom, _ = core.load_utilities()
        for tld in dom:
            self.assertEqual(tld, tld.lower())

    def test_dataObject_compat(self):
        import dataObject

        self.assertEqual(dataObject.count_language, len(dataObject.language_dict))
        self.assertEqual(dataObject.count_domain, len(dataObject.domain_dict))
        self.assertEqual(dataObject.count_trans, len(dataObject.trans_dict))
        # pattern must not be empty
        self.assertTrue(dataObject.pattern_language)
        self.assertTrue(dataObject.pattern_domain)


class TestChunkSpliter(unittest.TestCase):
    def test_chunk_basic(self):
        import chuckSpliter as chuck

        self.assertEqual(chuck.chunk([1, 2, 3, 4, 5], 2), [[1, 2], [3, 4], [5]])

    def test_chunk_single(self):
        import chuckSpliter as chuck

        self.assertEqual(chuck.chunk([1, 2, 3], 5), [[1, 2, 3]])

    def test_chunk_empty(self):
        import chuckSpliter as chuck

        self.assertEqual(chuck.chunk([], 3), [])

    def test_chunk_result_is_reusable(self):
        """The old iterator-based version exhausted on second use; lists don't."""
        import chuckSpliter as chuck

        result = chuck.chunk([1, 2, 3, 4], 2)
        first = [list(r) for r in result]
        second = [list(r) for r in result]
        self.assertEqual(first, second)


class TestPageLangDom(unittest.TestCase):
    def test_language_page_first(self):
        import pageLangDom

        import dataObject as data

        page = pageLangDom.language_page(1, data.language_dict)
        self.assertIsInstance(page, list)
        self.assertGreater(len(page), 0)

    def test_language_page_last(self):
        import pageLangDom

        import dataObject as data

        # Should not raise for any page index
        page = pageLangDom.language_page(999, data.language_dict)
        self.assertIsInstance(page, list)

    def test_domain_page(self):
        import pageLangDom

        import dataObject as data

        page = pageLangDom.domainPage(1, data.domain_dict)
        self.assertIsInstance(page, list)
        self.assertGreater(len(page), 0)


class TestSettings(unittest.TestCase):
    def test_default_settings(self):
        import translator_core as core

        settings = core.Settings()
        self.assertEqual(settings.language, "en")
        self.assertEqual(settings.output, "translate+voice")
        self.assertFalse(settings.voice_play)
        self.assertTrue(settings.voice_path.is_dir())

    def test_from_mapping(self):
        import translator_core as core

        data = {
            "Language": "id",
            "Domain": "co.id",
            "VoiceSpeed": "slow",
            "Output": "voice",
            "VoicePlay": True,
        }
        settings = core.Settings.from_mapping(data)
        self.assertEqual(settings.language, "id")
        self.assertEqual(settings.domain, "co.id")
        self.assertTrue(settings.slow)
        self.assertTrue(settings.voice_play)

    def test_invalid_values_fall_back(self):
        import translator_core as core

        data = {"Language": "xx", "Domain": "ZZ", "VoiceSpeed": "medium", "Output": "all"}
        settings = core.Settings.from_mapping(data)
        self.assertEqual(settings.language, "en")  # default
        self.assertEqual(settings.domain, "com")  # default
        self.assertEqual(settings.voice_speed, "slow")  # default
        self.assertEqual(settings.output, "translate+voice")  # default

    def test_save_and_load(self):
        import translator_core as core

        with tempfile.TemporaryDirectory() as tmp:
            cfg = Path(tmp) / "test_config.json"
            settings = core.Settings(language="ja", domain="co.jp", output="voice")
            settings.save(cfg)

            loaded = core.Settings.load(cfg)
            self.assertEqual(loaded.language, "ja")
            self.assertEqual(loaded.domain, "co.jp")
            self.assertEqual(loaded.output, "voice")

    def test_voice_path_fallback(self):
        import translator_core as core

        data = {"VoicePath": "C:/this/does/not/exist/"}
        settings = core.Settings.from_mapping(data)
        self.assertTrue(settings.voice_path.is_dir())
        self.assertTrue(settings.voice_path_fallback)


class TestUtilities(unittest.TestCase):
    def test_build_pattern(self):
        import translator_core as core

        pattern = core.build_pattern(["en", "id", "zh-cn"])
        self.assertIn("en", pattern)
        self.assertIn("id", pattern)
        self.assertIn("zh", pattern)

    def test_build_pattern_escapes_special(self):
        import translator_core as core
        import re

        pattern = core.build_pattern(["co.id"])
        # The dot should be escaped
        self.assertNotEqual(pattern, "co.id")  # would be "co\\.id"
        self.assertTrue(re.fullmatch(pattern, "co.id"))


class TestResolveSourceLanguage(unittest.TestCase):
    def test_known(self):
        import translator_core as core

        self.assertEqual(core.resolve_source_language("en", "id"), "en")

    def test_unknown_fallback(self):
        import translator_core as core

        self.assertEqual(core.resolve_source_language("xyz", "id"), "id")


class TestRunCoroutine(unittest.TestCase):
    def test_run_coroutine_no_running_loop(self):
        import translator_core as core

        async def _coro():
            return 42

        self.assertEqual(core.run_coroutine(_coro()), 42)


class TestTranslatePayload(unittest.TestCase):
    def test_parse_payload(self):
        import translator_core as core

        # Simulated Google response
        payload = [
            [["halo dunia", "hello world", None, None, 3]],
            None,
            "en",
        ]
        result = core._parse_translate_payload(payload)
        self.assertEqual(result.text, "halo dunia")
        self.assertEqual(result.source_language, "en")

    def test_parse_empty(self):
        import translator_core as core

        with self.assertRaises(ValueError):
            core._parse_translate_payload([])


# --------------------------------------------------------------------------- #
# Live tests (require network) — skipped by default
# --------------------------------------------------------------------------- #
SKIP_LIVE = os.environ.get("SKIP_LIVE", "1") == "1"


@unittest.skipUnless(not SKIP_LIVE, "Set SKIP_LIVE=0 to run live translation tests")
class TestLiveTranslation(unittest.TestCase):
    def test_translate_to_id(self):
        import translator_core as core

        result = core.translate_text("hello world", "id", "com")
        self.assertIn("halo", result.text.lower())
        self.assertEqual(result.target_language, "id")


@unittest.skipUnless(not SKIP_LIVE, "Set SKIP_LIVE=0 to run live TTS tests")
class TestLiveTTS(unittest.TestCase):
    def test_synthesize_voice(self):
        import translator_core as core

        with tempfile.TemporaryDirectory() as tmp:
            path = core.synthesize_voice("halo dunia", "id", "co.id", False, tmp)
            self.assertTrue(path.exists())
            self.assertGreater(path.stat().st_size, 0)


if __name__ == "__main__":
    unittest.main()
