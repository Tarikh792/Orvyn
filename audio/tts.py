import asyncio
import socket
import tempfile
import threading
import urllib.request
from pathlib import Path
import aiohttp
import edge_tts
import pygame
import soundfile as sf


class TextToSpeech:
    """Microsoft Edge-TTS (en-GB-RyanNeural) with atomic-downloaded Kokoro British neural fallback."""

    MODEL_URL = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.onnx"
    VOICES_URL = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin"

    def __init__(self, voice: str = "en-GB-RyanNeural") -> None:
        self.voice = voice
        if not pygame.mixer.get_init():
            pygame.mixer.init()

        self._loop = asyncio.new_event_loop()
        self._thread = threading.Thread(target=self._run_loop, daemon=True)
        self._thread.start()
        self._kokoro = None

    def _run_loop(self) -> None:
        asyncio.set_event_loop(self._loop)
        self._loop.run_forever()

    async def _synthesize_edge(self, text: str, output_path: Path) -> None:
        connector = aiohttp.TCPConnector(family=socket.AF_INET)
        communicate = edge_tts.Communicate(text, self.voice, connector=connector)
        await communicate.save(str(output_path))

    def _atomic_download(self, url: str, dest: Path) -> None:
        tmp_dest = dest.with_suffix(dest.suffix + ".part")
        urllib.request.urlretrieve(url, tmp_dest)
        tmp_dest.replace(dest)

    def _get_kokoro(self):
        if self._kokoro is None:
            from kokoro_onnx import Kokoro

            model_dir = Path("models/kokoro")
            model_dir.mkdir(parents=True, exist_ok=True)
            model_path = model_dir / "kokoro-v1.0.onnx"
            voices_path = model_dir / "voices-v1.0.bin"

            if not model_path.exists() or model_path.stat().st_size < 10_000_000:
                print("[Downloading offline British neural voice once (~80MB)...]")
                self._atomic_download(self.MODEL_URL, model_path)
            if not voices_path.exists() or voices_path.stat().st_size < 100_000:
                self._atomic_download(self.VOICES_URL, voices_path)

            self._kokoro = Kokoro(str(model_path), str(voices_path))
        return self._kokoro

    def _synthesize_offline_neural(self, text: str, output_path: Path) -> None:
        kokoro = self._get_kokoro()
        samples, sample_rate = kokoro.create(text, voice="bm_george", speed=1.05, lang="en-gb")
        sf.write(str(output_path), samples, sample_rate)

    def speak(self, text: str) -> None:
        if not text:
            return
        print(f"Orvyn: {text}")

        with tempfile.NamedTemporaryFile(delete=False, suffix=".mp3") as tmp_mp3:
            mp3_path = Path(tmp_mp3.name)
        with tempfile.NamedTemporaryFile(delete=False, suffix=".wav") as tmp_wav:
            wav_path = Path(tmp_wav.name)

        play_path = mp3_path
        try:
            try:
                future = asyncio.run_coroutine_threadsafe(
                    self._synthesize_edge(text, mp3_path), self._loop
                )
                future.result(timeout=8.0)
            except Exception:
                self._synthesize_offline_neural(text, wav_path)
                play_path = wav_path

            pygame.mixer.music.load(str(play_path))
            pygame.mixer.music.play()
            while pygame.mixer.music.get_busy():
                pygame.time.Clock().tick(20)
        except KeyboardInterrupt:
            pygame.mixer.music.stop()
            raise
        except Exception as exc:
            print(f"[TTS Error] {exc}")
        finally:
            try:
                pygame.mixer.music.stop()
                pygame.mixer.music.unload()
            except Exception:
                pass
            mp3_path.unlink(missing_ok=True)
            wav_path.unlink(missing_ok=True)