from pathlib import Path
import numpy as np
import torch
from speechbrain.inference.speaker import EncoderClassifier
from speechbrain.utils.fetching import LocalStrategy


class VoiceBiometrics:
    """Language-agnostic offline speaker verification with adaptive voiceprint updates."""

    MAX_ANCHORS = 30
    ADAPT_THRESHOLD = 0.50

    def __init__(self, voiceprint_path: Path, threshold: float = 0.38) -> None:
        self.voiceprint_path = voiceprint_path
        self.threshold = threshold
        self._classifier: EncoderClassifier | None = None
        self._enrolled_matrix: np.ndarray | None = None

    @property
    def classifier(self) -> EncoderClassifier:
        if self._classifier is None:
            self._classifier = EncoderClassifier.from_hparams(
                source="speechbrain/spkrec-ecapa-voxceleb",
                savedir="models/ecapa_voxceleb",
                run_opts={"device": "cpu"},
                local_strategy=LocalStrategy.COPY,
            )
        return self._classifier

    def _preprocess_audio(self, audio_pcm: np.ndarray) -> np.ndarray:
        """Remove DC offset, trim silence via frame RMS, and normalize amplitude."""
        audio_float = audio_pcm.astype(np.float32)
        if audio_float.ndim > 1:
            audio_float = np.mean(audio_float, axis=1)

        if audio_float.size == 0:
            return audio_float

        audio_float = audio_float - float(np.mean(audio_float))
        peak = float(np.max(np.abs(audio_float)))
        if peak > 0:
            audio_float = audio_float / peak

        frame_len = 400  # 25ms at 16kHz
        if audio_float.size > frame_len * 4:
            num_frames = audio_float.size // frame_len
            frames = audio_float[: num_frames * frame_len].reshape(num_frames, frame_len)
            rms = np.sqrt(np.mean(frames**2, axis=1))
            active = np.where(rms > (0.18 * float(np.max(rms))))[0]
            if active.size > 4:
                start = max(0, int(active[0]) * frame_len - 400)
                end = min(audio_float.size, int(active[-1] + 1) * frame_len + 400)
                audio_float = audio_float[start:end]

        return audio_float

    def _embed_chunk(self, chunk: np.ndarray) -> np.ndarray:
        waveform = torch.from_numpy(chunk).unsqueeze(0)
        with torch.no_grad():
            embedding = self.classifier.encode_batch(waveform)
        vec = embedding.squeeze().cpu().numpy()
        norm = np.linalg.norm(vec)
        return vec / norm if norm > 0 else vec

    def extract_window_embeddings(self, audio_pcm: np.ndarray) -> np.ndarray:
        """Extract embeddings only from high-energy voiced windows."""
        cleaned = self._preprocess_audio(audio_pcm)
        win_size = 19200  # 1.2s at 16kHz
        hop_size = 8000   # 0.5s overlap

        if cleaned.size <= win_size:
            return self._embed_chunk(cleaned).reshape(1, -1)

        raw_chunks = []
        for start in range(0, cleaned.size - win_size + 1, hop_size):
            raw_chunks.append(cleaned[start : start + win_size])
        if (cleaned.size - win_size) % hop_size != 0:
            raw_chunks.append(cleaned[-win_size:])

        rms_vals = [float(np.sqrt(np.mean(c**2))) for c in raw_chunks]
        max_rms = max(rms_vals) if rms_vals else 0.0
        voiced_chunks = [
            c for c, r in zip(raw_chunks, rms_vals) if r >= 0.55 * max_rms
        ] or raw_chunks

        return np.vstack([self._embed_chunk(c) for c in voiced_chunks])

    def enroll(self, samples: list[np.ndarray]) -> None:
        if not samples:
            raise ValueError("At least one sample is required for enrollment.")
        matrix = np.vstack([self.extract_window_embeddings(s) for s in samples])
        self.voiceprint_path.parent.mkdir(parents=True, exist_ok=True)
        np.save(self.voiceprint_path, matrix)
        self._enrolled_matrix = matrix

    def load_voiceprint(self) -> np.ndarray:
        if self._enrolled_matrix is None:
            if not self.voiceprint_path.exists():
                raise FileNotFoundError(
                    f"Voiceprint missing at {self.voiceprint_path}. Run enroll_voice.py first."
                )
            loaded = np.load(self.voiceprint_path)
            self._enrolled_matrix = loaded.reshape(1, -1) if loaded.ndim == 1 else loaded
        return self._enrolled_matrix

    def _adapt_voiceprint(self, best_candidate: np.ndarray) -> None:
        anchors = self.load_voiceprint()
        if float(np.max(anchors @ best_candidate)) > 0.92:
            return
        updated = np.vstack([anchors, best_candidate.reshape(1, -1)])
        if len(updated) > self.MAX_ANCHORS:
            updated = np.vstack([updated[:10], updated[-(self.MAX_ANCHORS - 10) :]])
        np.save(self.voiceprint_path, updated)
        self._enrolled_matrix = updated

    def verify(self, audio_pcm: np.ndarray) -> tuple[bool, float]:
        anchors = self.load_voiceprint()
        candidates = self.extract_window_embeddings(audio_pcm)
        sim_matrix = anchors @ candidates.T
        score = float(np.max(sim_matrix))

        if score >= self.ADAPT_THRESHOLD:
            best_cand_idx = int(np.argmax(np.max(sim_matrix, axis=0)))
            self._adapt_voiceprint(candidates[best_cand_idx])

        return score >= self.threshold, round(score, 4)