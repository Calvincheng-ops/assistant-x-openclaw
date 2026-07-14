import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from command_intents import (
    is_exit_intent,
    is_playback_interrupt,
    normalize_voice_command,
    should_protect_microphone,
)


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

    def test_tts_playback_protects_microphone_even_when_request_is_idle(self):
        self.assertTrue(should_protect_microphone(False, True))
        self.assertTrue(should_protect_microphone(True, False))
        self.assertFalse(should_protect_microphone(False, False))

    def test_explicit_exit_still_interrupts_during_playback(self):
        self.assertTrue(is_playback_interrupt("退下", "正在查询上海天气"))

    def test_assistant_saying_exit_word_is_treated_as_echo(self):
        self.assertFalse(
            is_playback_interrupt("退下", "如果您想停止，可以说退下。")
        )
        self.assertFalse(
            is_playback_interrupt("推一下", "如果您想停止，可以说退下。")
        )


if __name__ == "__main__":
    unittest.main()
