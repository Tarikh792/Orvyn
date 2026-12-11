import os
import subprocess
import sys
import time
from pathlib import Path
import keyboard

# Prevent pythonw.exe (no console) from crashing when print() or libraries write to stdout/stderr
if sys.stdout is None or sys.stderr is None:
    log_dir = Path("data")
    log_dir.mkdir(parents=True, exist_ok=True)
    _log_file = open(log_dir / "orvyn.log", "a", encoding="utf-8", buffering=1)
    if sys.stdout is None:
        sys.stdout = _log_file
    if sys.stderr is None:
        sys.stderr = _log_file

from config import settings
from audio import AudioRecorder, VoiceBiometrics, TextToSpeech
from agent import OrvynBrain
from agent.tools import AssistantControlState
from enroll_voice import main as run_enrollment


class OrvynAssistant:
    def __init__(self) -> None:
        self.recorder = AudioRecorder(sample_rate=settings.sample_rate)
        self.biometrics = VoiceBiometrics(
            settings.voiceprint_path, settings.biometric_threshold
        )
        self.tts = TextToSpeech(settings.tts_voice)
        self.brain = OrvynBrain(settings.gemini_api_key, settings.gemini_model)
        self.has_activated = False

    def _apply_pending_lifecycle_action(self) -> None:
        action = AssistantControlState.pending_action
        if not action:
            return

        if action == "exit":
            sys.exit(0)

        if action == "restart":
            subprocess.Popen([sys.executable, *sys.argv], cwd=os.getcwd())
            sys.exit(0)

    def handle_push_to_talk(self) -> None:
        is_first_wake = not self.has_activated
        if is_first_wake:
            self.has_activated = True

        print(f"\n[Listening while holding {settings.push_to_talk_key.upper()}...]")
        audio_pcm = self.recorder.record_while_held(hotkey=settings.push_to_talk_key)

        if audio_pcm is None or len(audio_pcm) < int(settings.sample_rate * 0.5):
            if is_first_wake:
                self.tts.speak("Hi Tarikh, Orvyn ready.")
            else:
                print("[Ignored short tap]")
            return

        if settings.biometric_enabled:
            verified, score = self.biometrics.verify(audio_pcm)
            print(f"[Biometrics] Score={score} | Verified={verified}")
            if not verified:
                self.tts.speak("Voice authentication failed. Access denied.")
                return

        if is_first_wake:
            self.tts.speak("Hi Tarikh, Orvyn ready.")

        print("[Processing command...]")
        wav_bytes = self.recorder.to_wav_bytes(audio_pcm)
        try:
            reply = self.brain.run_voice_command(wav_bytes)
            self.tts.speak(reply)
            self._apply_pending_lifecycle_action()
        except SystemExit:
            raise
        except Exception as exc:
            print(f"[Agent Error] {exc}")
            self.tts.speak("I ran into an error executing that command.")

    def start(self) -> None:
        if settings.biometric_enabled:
            if not settings.voiceprint_path.exists():
                self.tts.speak("No voiceprint found. Starting one-time voice enrollment.")
                run_enrollment()
            self.biometrics.load_voiceprint()
            # Pre-warm ECAPA-TDNN model silently at boot so first Ctrl+O is instant
            _ = self.biometrics.classifier

        keys = [k.strip() for k in settings.push_to_talk_key.lower().split("+")]
        print(f"Orvyn standing by silently. Press {settings.push_to_talk_key} to wake.")

        try:
            while True:
                if all(keyboard.is_pressed(k) for k in keys):
                    self.handle_push_to_talk()
                    while all(keyboard.is_pressed(k) for k in keys):
                        time.sleep(0.05)
                time.sleep(0.03)
        except KeyboardInterrupt:
            self.tts.speak("Orvyn shutting down.")


if __name__ == "__main__":
    OrvynAssistant().start()