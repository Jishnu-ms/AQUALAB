import os
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    APP_NAME: str = "AI Water Pollution Monitoring"
    APP_ENV: str = "development"
    AQUA_AI_DAILY_LIMIT: int = 12
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-3.5-flash-lite"
    DEBUG: bool = True
    DEMO: bool = False
    LLM_URL: str = "http://127.0.0.1:11434/v1/chat/completions"
    LLM_MODEL: str = ""
    LLM_KEY: str = ""
    STATION_KEY: str = ""

    FIREBASE_PROJECT_ID: str = "aqua-b0d9e"
    GOOGLE_APPLICATION_CREDENTIALS: str = ""

    YOLO_API_URL: str = "http://127.0.0.1:8001"

    SUPABASE_URL: str = ""
    SUPABASE_SERVICE_KEY: str = ""
    SUPABASE_BUCKET: str = "survey-images"

    ROBOFLOW_API_KEY: str = ""
    ROBOFLOW_WORKSPACE: str = "jishnus-workspace-slmba"
    ROBOFLOW_WORKFLOW_ID: str = "floating-waste-detection-1797489910804"
    ROBOFLOW_MODEL: str = ""  # Optional display label. The workflow chooses the model.

    model_config = SettingsConfigDict(
        env_file=(
            Path(__file__).resolve().parents[2] / ".env",
            os.environ.get("AQUALAB_ENV", ".env"),
            Path.home() / ".config" / "aqualab" / "storage.env",
            Path.home() / ".config" / "aqualab" / "roboflow.env",
        ),
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
