#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Jarvis TTS — 基于 Piper 英音语音合成

引擎: Piper (VITS)
模型: jgkawell/jarvis (en-GB-x-rp, 22050Hz)
"""

import re
from threading import Event

import numpy as np

from assistants.tts import AssistantTTS

class JarvisTTS(AssistantTTS):

    def __init__(self, config: dict = None):
        self._piper().configure(config or {})

    @staticmethod
    def _piper():
        from assistants.jarvis import tts_piper

        return tts_piper

    @staticmethod
    def _multilingual():
        # The bundled MeloTTS model handles Chinese and mixed Chinese/English.
        # Keeping it as a lazy import avoids loading a second model until a
        # Chinese response actually needs to be spoken.
        import tts_vits

        return tts_vits

    @staticmethod
    def _contains_cjk(text: str) -> bool:
        return bool(re.search(r"[\u3400-\u4dbf\u4e00-\u9fff]", text or ""))

    def is_available(self) -> bool:
        return self._piper().is_available() or self._multilingual().is_available()

    def synthesize(self, text: str, output_path: str = None, **kwargs) -> str | None:
        engine = self._multilingual() if self._contains_cjk(text) else self._piper()
        return engine.synthesize(text, output_path=output_path, **kwargs)

    def synthesize_to_array(self, text: str, **kwargs) -> tuple[np.ndarray, int] | None:
        engine = self._multilingual() if self._contains_cjk(text) else self._piper()
        return engine.synthesize_to_array(text, **kwargs)

    def synthesize_streaming(self, text: str, stop_event: Event = None,
                             volume: float = 1.5) -> bool:
        engine = self._multilingual() if self._contains_cjk(text) else self._piper()
        return engine.synthesize_streaming(
            text, stop_event=stop_event, volume=volume,
        )
