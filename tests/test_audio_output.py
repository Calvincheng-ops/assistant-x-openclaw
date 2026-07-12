import os
import unittest
from unittest import mock

import numpy as np

import audio


class AudioOutputTest(unittest.TestCase):
    def setUp(self):
        audio._output_device = None
        audio._output_device_setting = None
        audio._output_device_resolved = False
        audio._output_sr = None
        audio._input_device = None
        audio._input_device_setting = None
        audio._input_device_resolved = False

    def test_builtin_selects_mac_microphone(self):
        devices = [
            {"name": "“阿豪的iPhone16pro”的麦克风", "max_input_channels": 1},
            {"name": "OrayVirtualAudioDevice", "max_input_channels": 2},
            {"name": "MacBook Air麦克风", "max_input_channels": 1},
        ]
        with mock.patch.dict(os.environ, {"AUDIO_INPUT_DEVICE": "builtin"}), mock.patch(
            "sounddevice.query_devices", return_value=devices
        ):
            self.assertEqual(audio.resolve_input_device(), 2)

    def test_builtin_selects_mac_speakers(self):
        devices = [
            {"name": "MacBook Air麦克风", "max_output_channels": 0},
            {"name": "JBL GO Essential", "max_output_channels": 2},
            {"name": "MacBook Air扬声器", "max_output_channels": 2},
        ]
        with mock.patch.dict(os.environ, {"AUDIO_OUTPUT_DEVICE": "builtin"}), mock.patch(
            "sounddevice.query_devices", return_value=devices
        ):
            self.assertEqual(audio._resolve_output_device(), 2)

    def test_play_array_uses_selected_device(self):
        samples = np.zeros(100, dtype=np.float32)
        with mock.patch.object(audio, "_resolve_output_device", return_value=3), mock.patch.object(
            audio, "_device_output_samplerate", return_value=44100
        ), mock.patch("sounddevice.play") as play, mock.patch("sounddevice.wait") as wait:
            self.assertTrue(audio.play_array(samples, 44100, blocking=True))
            play.assert_called_once()
            self.assertEqual(play.call_args.kwargs["device"], 3)
            wait.assert_called_once()


if __name__ == "__main__":
    unittest.main()
