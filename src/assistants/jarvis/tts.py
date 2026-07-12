#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Jarvis TTS — 基于 Piper 英音语音合成

引擎: Piper (VITS)
模型: jgkawell/jarvis (en-GB-x-rp, 22050Hz)
"""

import logging
import re
from threading import Event

import numpy as np

from assistants.tts import AssistantTTS

logger = logging.getLogger(__name__)


class JarvisTTS(AssistantTTS):

    def __init__(self, config: dict = None):
        # Jarvis deliberately uses one consistent English Piper voice.  All
        # upstream prompts and task notices are constrained to English.
        from assistants.jarvis import tts_piper
        tts_piper.configure(config or {})

    @staticmethod
    def _contains_cjk(text: str) -> bool:
        return bool(re.search(r"[\u3400-\u4dbf\u4e00-\u9fff]", text or ""))

    @classmethod
    def _is_safe_english(cls, text: str) -> bool:
        if cls._contains_cjk(text):
            logger.error(
                "Blocked CJK text from English-only Jarvis voice to avoid "
                "the phonemizer speaking 'Chinese letter'."
            )
            return False
        return True

    def is_available(self) -> bool:
        from assistants.jarvis import tts_piper
        return tts_piper.is_available()

    def synthesize(self, text: str, output_path: str = None, **kwargs) -> str | None:
        if not self._is_safe_english(text):
            return None
        from assistants.jarvis import tts_piper
        return tts_piper.synthesize(text, output_path=output_path, **kwargs)

    def synthesize_to_array(self, text: str, **kwargs) -> tuple[np.ndarray, int] | None:
        if not self._is_safe_english(text):
            return None
        from assistants.jarvis import tts_piper
        return tts_piper.synthesize_to_array(text, **kwargs)

    def synthesize_streaming(self, text: str, stop_event: Event = None,
                             volume: float = 1.5) -> bool:
        if not self._is_safe_english(text):
            return False
        from assistants.jarvis import tts_piper
        return tts_piper.synthesize_streaming(
            text, stop_event=stop_event, volume=volume,
        )
