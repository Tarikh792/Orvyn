import time
from config import settings
from audio.recorder import AudioRecorder
from audio.biometrics import VoiceBiometrics

PHRASES = [
    "Orvyn, verify my identity and initialize system controls.",
    "Open YouTube and play something relaxing in the browser.",
    "Search Google for today's latest technology headlines.",
    "Open Gmail, compose a message, and attach my resume.",
    "One two three four five six seven eight nine ten.",
]


def main() -> None:
    print("=== ORVYN VOICE BIOMETRIC ENROLLMENT ===")
    recorder = AudioRecorder(sample_rate=settings.sample_rate)
    biometrics = VoiceBiometrics(settings.voiceprint_path, settings.biometric_threshold)

    samples = []
    for idx, phrase in enumerate(PHRASES, start=1):
        print(f"\n[{idx}/{len(PHRASES)}] Read aloud: \"{phrase}\"")
        time.sleep(1.0)
        print(">>> SPEAK NOW (4.0s) <<<")
        samples.append(recorder.record_fixed(duration=4.0))

    print("\nGenerating multi-anchor ECAPA-TDNN voiceprint...")
    biometrics.enroll(samples)
    print(f"Saved voiceprint to {settings.voiceprint_path}")

    print("\n--- Verification Check ---")
    print("Say ANY random command or speak in Urdu (3 seconds):")
    time.sleep(1.0)
    print(">>> SPEAK NOW <<<")
    test_clip = recorder.record_fixed(duration=3.0)
    ok, score = biometrics.verify(test_clip)
    print(
        f"Verified: {ok} | Cosine Similarity: {score} "
        f"(Threshold: {settings.biometric_threshold})"
    )


if __name__ == "__main__":
    main()