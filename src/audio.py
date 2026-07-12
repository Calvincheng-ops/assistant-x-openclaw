import os
import platform
import subprocess
import sys
import threading
import time

_is_windows = sys.platform.startswith("win") or platform.system() == "Windows"
_is_macos = platform.system() == "Darwin"

# 输出设备和采样率缓存。AUDIO_OUTPUT_DEVICE 支持设备编号、完整/部分名称，
# 以及 macOS 的特殊值 "builtin"（内置扬声器）。
_output_device = None
_output_device_setting = None
_output_device_resolved = False
_output_sr = None
_input_device = None
_input_device_setting = None
_input_device_resolved = False
_playback_lock = threading.RLock()


def resolve_input_device():
    """Resolve AUDIO_INPUT_DEVICE to a PortAudio input device index.

    Supported values mirror AUDIO_OUTPUT_DEVICE: numeric index, exact/partial
    device name, or ``builtin`` for the Mac's built-in microphone.  Returning
    None deliberately keeps PortAudio's system default behavior.
    """
    global _input_device, _input_device_setting, _input_device_resolved

    setting = os.environ.get("AUDIO_INPUT_DEVICE", "").strip()
    if _input_device_resolved and setting == _input_device_setting:
        return _input_device

    _input_device_setting = setting
    _input_device_resolved = True
    _input_device = None
    if not setting:
        return None

    try:
        import sounddevice as sd

        devices = sd.query_devices()
        if setting.isdigit():
            index = int(setting)
            if 0 <= index < len(devices) and devices[index]["max_input_channels"] > 0:
                _input_device = index
        else:
            normalized = setting.casefold()
            candidates = []
            for index, device in enumerate(devices):
                if device["max_input_channels"] <= 0:
                    continue
                name = str(device["name"])
                folded = name.casefold()
                if normalized == "builtin":
                    if (
                        ("microphone" in folded or "mic" in folded or "麦克风" in name)
                        and (
                            "macbook" in folded
                            or "imac" in folded
                            or "built-in" in folded
                        )
                    ):
                        candidates.append((0, index, name))
                elif folded == normalized:
                    candidates.append((0, index, name))
                elif normalized in folded:
                    candidates.append((1, index, name))
            if candidates:
                candidates.sort()
                _input_device = candidates[0][1]

        if _input_device is None:
            print(f"[音频] 未找到输入设备 {setting!r}，回退系统默认输入")
        else:
            print(f"[音频] 固定输入设备: {devices[_input_device]['name']}")
    except Exception as exc:
        print(f"[音频] 解析输入设备失败，回退系统默认输入: {type(exc).__name__}")
        _input_device = None

    return _input_device


def _resolve_output_device():
    """解析显式输出设备；未配置或找不到时返回 None（使用系统默认）。"""
    global _output_device, _output_device_setting, _output_device_resolved, _output_sr

    setting = os.environ.get("AUDIO_OUTPUT_DEVICE", "").strip()
    if _output_device_resolved and setting == _output_device_setting:
        return _output_device

    _output_device_setting = setting
    _output_device_resolved = True
    _output_device = None
    _output_sr = None
    if not setting:
        return None

    try:
        import sounddevice as sd

        devices = sd.query_devices()
        if setting.isdigit():
            index = int(setting)
            if 0 <= index < len(devices) and devices[index]["max_output_channels"] > 0:
                _output_device = index
        else:
            normalized = setting.casefold()
            candidates = []
            for index, device in enumerate(devices):
                if device["max_output_channels"] <= 0:
                    continue
                name = str(device["name"])
                folded = name.casefold()
                if normalized == "builtin":
                    if (
                        ("speaker" in folded or "扬声器" in name)
                        and ("macbook" in folded or "imac" in folded or "built-in" in folded)
                    ):
                        candidates.append((0, index, name))
                elif folded == normalized:
                    candidates.append((0, index, name))
                elif normalized in folded:
                    candidates.append((1, index, name))
            if candidates:
                candidates.sort()
                _output_device = candidates[0][1]

        if _output_device is None:
            print(f"[音频] 未找到输出设备 {setting!r}，回退系统默认输出")
        else:
            print(f"[音频] 固定输出设备: {devices[_output_device]['name']}")
    except Exception as exc:
        print(f"[音频] 解析输出设备失败，回退系统默认输出: {type(exc).__name__}")
        _output_device = None

    return _output_device


def _device_output_samplerate() -> int:
    """查询并缓存目标输出设备的原生采样率，失败返回 0。"""
    global _output_sr
    if _output_sr is None:
        try:
            import sounddevice as sd

            device = _resolve_output_device()
            info = sd.query_devices(device=device, kind="output")
            _output_sr = int(info["default_samplerate"])
        except Exception:
            _output_sr = 0
    return _output_sr


def play_array(audio, sr, volume: float = 1.0, blocking: bool = True, stop_check=None):
    """播放 float32 音频数组（统一播放出口）。

    1. 先重采样到输出设备原生采样率，避免实时变采样引入电流杂音；
    2. 增益后做硬限幅兜底，杜绝越界削波；
    3. blocking 且提供 stop_check（可调用，返回 True 表示请求打断）时，可中断等待。
    """
    import numpy as np
    import sounddevice as sd

    if audio is None or len(audio) == 0:
        return False

    audio = np.ascontiguousarray(audio, dtype=np.float32)

    dev_sr = _device_output_samplerate()
    if dev_sr and dev_sr != sr:
        try:
            import soxr

            audio = soxr.resample(audio, sr, dev_sr).astype(np.float32)
            sr = dev_sr
        except Exception:
            pass  # 没装 soxr 时退回原采样率播放

    if volume != 1.0:
        audio = audio * np.float32(volume)
    np.clip(audio, -1.0, 1.0, out=audio)  # 兜底防削波

    # PortAudio/CoreAudio can crash the whole process when two convenience
    # output streams overlap (for example wake.wav followed immediately by the
    # spoken wake acknowledgement). Keep each blocking playback transaction
    # exclusive while leaving the independent microphone InputStream running.
    with _playback_lock:
        sd.play(audio, samplerate=sr, device=_resolve_output_device())
        if blocking:
            if stop_check is None:
                sd.wait()
            else:
                deadline = time.time() + len(audio) / float(sr) + 0.1
                while time.time() < deadline:
                    if stop_check():
                        sd.stop()
                        break
                    time.sleep(0.05)
    return True


def play_audio_file(file_path: str, volume: float = 0.5, blocking: bool = False):
    if not os.path.exists(file_path):
        return False
    try:
        # 显式设备只能通过 sounddevice 选择；afplay 永远跟随 macOS 系统默认。
        # 因此配置 AUDIO_OUTPUT_DEVICE 后，提示音和 TTS 统一走同一播放出口。
        if _is_windows or (_is_macos and _resolve_output_device() is not None):
            import soundfile as sf

            data, sr = sf.read(file_path, dtype="float32")
            play_array(data, sr, volume=volume, blocking=blocking)
        elif _is_macos:
            cmd = ["afplay", "-v", str(volume), file_path]
            if blocking:
                subprocess.run(cmd, check=True, capture_output=True, timeout=10)
            else:
                subprocess.Popen(cmd)
        else:
            for player in ["aplay", "paplay", "ffplay"]:
                try:
                    subprocess.run(
                        [player, file_path], check=True, capture_output=True, timeout=10
                    )
                    break
                except (FileNotFoundError, subprocess.CalledProcessError):
                    continue
        return True
    except Exception as exc:
        print(f"[音频] 播放失败: {type(exc).__name__}: {exc}")
        return False


def stop_audio():
    try:
        # TTS/显式设备播放使用 PortAudio；始终先停止它。
        try:
            import sounddevice as sd

            sd.stop()
        except Exception:
            pass

        if _is_macos:
            subprocess.run(["pkill", "-f", "afplay"], capture_output=True)
        elif not _is_windows:
            for player in ["pkill", "killall"]:
                try:
                    subprocess.run([player, "-f", "aplay"], capture_output=True)
                    subprocess.run([player, "-f", "paplay"], capture_output=True)
                    break
                except FileNotFoundError:
                    pass
    except Exception:
        pass
