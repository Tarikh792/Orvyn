import io
import time
import wave
from collections import deque
import keyboard
import numpy as np
import sounddevice as sd


class AudioRecorder:
    """Captures 16kHz mono PCM audio with automatic Windows driver/sample-rate fallback."""

    def __init__(self, sample_rate: int = 16000) -> None:
        self.sample_rate = sample_rate

    def _keys_held(self, keys: list[str]) -> bool:
        return all(keyboard.is_pressed(k) for k in keys)

    def _resample_to_target(self, audio: np.ndarray, src_rate: int) -> np.ndarray:
        if src_rate == self.sample_rate or audio.size == 0:
            return audio
        duration = audio.size / float(src_rate)
        target_len = int(round(duration * self.sample_rate))
        if target_len <= 1:
            return audio
        x_old = np.linspace(0.0, duration, num=audio.size, endpoint=False)
        x_new = np.linspace(0.0, duration, num=target_len, endpoint=False)
        return np.interp(x_new, x_old, audio).astype(np.float32)

    def _pick_working_stream_config(self) -> tuple[int | None, int]:
        """Find a working (device_index, sample_rate) pair, bypassing broken MME 16kHz."""
        default_in = sd.default.device[0]
        candidates: list[tuple[int | None, int]] = [(None, self.sample_rate)]

        try:
            dev_info = sd.query_devices(default_in, kind="input")
            native_rate = int(dev_info.get("default_samplerate", 44100))
            candidates.append((None, native_rate))
            candidates.append((default_in, native_rate))
        except Exception:
            pass

        # Scan non-MME host APIs (WASAPI / WDM-KS / DirectSound) as fallback
        try:
            hostapis = sd.query_hostapis()
            devices = sd.query_devices()
            for idx, dev in enumerate(devices):
                if dev.get("max_input_channels", 0) > 0:
                    api_name = hostapis[dev["hostapi"]]["name"]
                    if "WASAPI" in api_name or "DirectSound" in api_name:
                        native_rate = int(dev.get("default_samplerate", 44100))
                        candidates.append((idx, self.sample_rate))
                        candidates.append((idx, native_rate))
        except Exception:
            pass

        for dev_id, rate in candidates:
            try:
                sd.check_input_settings(device=dev_id, channels=1, dtype="float32", samplerate=rate)
                return dev_id, rate
            except Exception:
                continue

        return None, self.sample_rate

    def record_while_held(self, hotkey: str = "ctrl+o") -> np.ndarray | None:
        keys = [k.strip().lower() for k in hotkey.split("+") if k.strip()]
        dev_id, active_rate = self._pick_working_stream_config()
        blocksize = max(1600, int(active_rate * 0.1))

        pre_buffer: deque[np.ndarray] = deque(maxlen=3)
        frames: list[np.ndarray] = []
        is_recording = False

        def callback(
            indata: np.ndarray,
            frame_count: int,
            time_info: dict,
            status: sd.CallbackFlags,
        ) -> None:
            chunk = indata.copy().flatten()
            if not is_recording:
                pre_buffer.append(chunk)
            else:
                frames.append(chunk)

        with sd.InputStream(
            device=dev_id,
            samplerate=active_rate,
            channels=1,
            dtype="float32",
            blocksize=blocksize,
            callback=callback,
        ):
            frames.extend(pre_buffer)
            is_recording = True
            release_started: float | None = None

            while True:
                if self._keys_held(keys):
                    release_started = None
                else:
                    if release_started is None:
                        release_started = time.monotonic()
                    elif time.monotonic() - release_started >= 0.18:
                        break
                time.sleep(0.02)

            time.sleep(0.25)
            is_recording = False

        if not frames:
            return None
        raw_audio = np.concatenate(frames, axis=0)
        return self._resample_to_target(raw_audio, active_rate)

    def record_fixed(self, duration: float = 3.0) -> np.ndarray:
        dev_id, active_rate = self._pick_working_stream_config()
        recording = sd.rec(
            int(duration * active_rate),
            device=dev_id,
            samplerate=active_rate,
            channels=1,
            dtype="float32",
        )
        sd.wait()
        return self._resample_to_target(recording.flatten(), active_rate)

    def to_wav_bytes(self, audio_pcm: np.ndarray) -> bytes:
        clipped = np.clip(audio_pcm, -1.0, 1.0)
        pcm_int16 = (clipped * 32767).astype(np.int16)

        buffer = io.BytesIO()
        with wave.open(buffer, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(self.sample_rate)
            wf.writeframes(pcm_int16.tobytes())
        return buffer.getvalue()