import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from command_intents import is_exit_intent, normalize_voice_command


class ExitIntentTest(unittest.TestCase):
    def test_exact_commands(self):
        for text in ("退下", "退出", "你可以退下了", "stand down", "quit"):
            self.assertTrue(is_exit_intent(text, {"退下", "你可以退下了"}))

    def test_noisy_asr_commands(self):
        self.assertTrue(is_exit_intent("所以想退下退一下 N退一下退下", {"退下"}, {"退一下"}))
        self.assertTrue(is_exit_intent("退出退出哎呀我后面不说了", {"退出"}))
        self.assertTrue(is_exit_intent("你先退下吧 N", {"退下吧"}))

    def test_discussion_is_not_command(self):
        for text in ("我在检查退出逻辑", "退出是什么意思", "这个退出功能有问题", "不要退出"):
            self.assertFalse(is_exit_intent(text, {"退出", "退下"}))

    def test_normalizes_asr_tail(self):
        self.assertEqual(normalize_voice_command("退下吧 N"), "退下吧")


if __name__ == "__main__":
    unittest.main()
