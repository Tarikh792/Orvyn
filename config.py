from pathlib import Path
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    gemini_api_key: str = Field(..., description="Google AI Studio API Key")
    gemini_model: str = Field(default="gemini-3.5-flash-lite")

    push_to_talk_key: str = Field(default="ctrl+o")
    sample_rate: int = Field(default=16000)

    biometric_enabled: bool = Field(default=True)
    biometric_threshold: float = Field(default=0.38, ge=0.0, le=1.0)
    voiceprint_path: Path = Field(default=Path("data/owner_voiceprint.npy"))

    default_cv_path: Path = Field(default=Path("data/Resume.pdf"))
    media_search_dirs: str = Field(default="Pictures,Desktop,Downloads")
    browser_profile_dir: Path = Field(default=Path("browser_data/brave_profile"))

    tts_voice: str = Field(default="en-GB-RyanNeural")

    def get_search_paths(self) -> list[Path]:
        home = Path.home()
        return [home / d.strip() for d in self.media_search_dirs.split(",") if d.strip()]


settings = Settings()
settings.voiceprint_path.parent.mkdir(parents=True, exist_ok=True)
settings.browser_profile_dir.mkdir(parents=True, exist_ok=True)