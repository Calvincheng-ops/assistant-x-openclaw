import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from assistants.jarvis.tts import JarvisTTS


class JarvisTTSRoutingTest(unittest.TestCase):
    def test_cjk_uses_multilingual_fallback_voice(self):
        self.assertTrue(JarvisTTS._contains_cjk("你好，sir"))
        fallback = SimpleNamespace(synthesize_to_array=mock.Mock(return_value=("audio", 44100)))
        instance = object.__new__(JarvisTTS)

        with mock.patch.dict(sys.modules, {"tts_vits": fallback}):
            self.assertEqual(instance.synthesize_to_array("收到。"), ("audio", 44100))

        fallback.synthesize_to_array.assert_called_once_with("收到。")

    def test_english_uses_piper_voice(self):
        self.assertFalse(JarvisTTS._contains_cjk("At your service, sir."))
        piper = SimpleNamespace(synthesize_to_array=mock.Mock(return_value=("audio", 22050)))
        instance = object.__new__(JarvisTTS)

        with mock.patch(
            "assistants.jarvis.tts.JarvisTTS._piper", return_value=piper
        ):
            self.assertEqual(
                instance.synthesize_to_array("At your service, sir."),
                ("audio", 22050),
            )

        piper.synthesize_to_array.assert_called_once_with("At your service, sir.")


if __name__ == "__main__":
    unittest.main()
