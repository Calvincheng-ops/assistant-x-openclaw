"""Local voice-command intent helpers.

These checks run before a transcript is sent to the LLM.  They deliberately
favour fast, deterministic handling for lifecycle commands such as stand-down,
while rejecting common phrases that merely discuss the command itself.
"""

from __future__ import annotations

import re
from collections.abc import Iterable

_ASR_TRAILING_NOISE_RE = re.compile(r"(?:\s+[NnLl])+$")
_PUNCT_RE = re.compile(r"[\s,，。.!！?？;；:：、~～…'\"“”‘’]+")

# If one of these follows an exit word, the user is probably asking about the
# feature rather than issuing the command ("退出是什么意思", "退出逻辑").
_DISCUSSION_SUFFIXES = (
    "是什么意思",
    "什么意思",
    "怎么说",
    "怎么用",
    "怎么设置",
    "如何设置",
    "逻辑",
    "功能",
    "指令",
    "命令",
    "关键词",
    "测试",
    "问题",
)
_NEGATED_EXIT_MARKERS = ("不要退下", "别退下", "不要退出", "别退出", "不能退出")
_DEFAULT_EXIT_VARIANTS = (
    "退下",
    "退下吧",
    "退一下",
    "退一退",
    "推一下",  # common ASR confusion
    "推一推",  # common ASR confusion
    "退出",
    "退出吧",
    "结束",
    "结束吧",
    "standdown",
    "exit",
    "quit",
)


def normalize_voice_command(text: str) -> str:
    """Normalize punctuation and the Qwen-ASR trailing ``N/L`` artefact."""
    value = (text or "").strip()
    value = _ASR_TRAILING_NOISE_RE.sub("", value).strip()
    return _PUNCT_RE.sub("", value).lower()


def is_exit_intent(
    text: str,
    exit_keywords: Iterable[str] = (),
    fuzzy_keywords: Iterable[str] = (),
) -> bool:
    """Return True when *text* is a clear local stand-down command.

    Exact configured phrases always match.  Noisy speech is also accepted when
    an exit phrase is at the beginning/end, or occurs repeatedly.  This handles
    transcripts such as ``所以想退下退一下 N退一下退下`` without treating
    ``我在检查退出逻辑`` as a lifecycle command.
    """
    command = normalize_voice_command(text)
    if not command:
        return False

    if any(marker in command for marker in _NEGATED_EXIT_MARKERS):
        return False

    variants = {
        normalize_voice_command(item)
        for item in (*_DEFAULT_EXIT_VARIANTS, *tuple(exit_keywords), *tuple(fuzzy_keywords))
        if item
    }
    variants.discard("")

    if command in variants:
        return True

    for variant in sorted(variants, key=len, reverse=True):
        if not variant or variant not in command:
            continue

        # Reject obvious meta-discussion immediately following the matched word.
        idx = command.find(variant)
        suffix = command[idx + len(variant):]
        if any(suffix.startswith(item) for item in _DISCUSSION_SUFFIXES):
            continue

        # Strong noisy-command signals: starts/ends with the lifecycle phrase,
        # or the recognizer produced the phrase more than once.
        if command.startswith(variant) or command.endswith(variant):
            return True
        if command.count(variant) >= 2:
            return True

    return False
