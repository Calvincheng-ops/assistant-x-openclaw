import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from assistants.jarvis.tts import JarvisTTS


class JarvisTTSRoutingTest(unittest.TestCase):
    def test_cjk_is_blocked_from_english_only_voice(self):
        self.assertTrue(JarvisTTS._contains_cjk("你好，sir"))
        self.assertFalse(JarvisTTS._is_safe_english("收到。"))

    def test_english_uses_piper_voice(self):
        self.assertFalse(JarvisTTS._contains_cjk("At your service, sir."))
        self.assertTrue(JarvisTTS._is_safe_english("At your service, sir."))


if __name__ == "__main__":
    unittest.main()
