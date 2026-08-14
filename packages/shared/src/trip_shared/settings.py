from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    groq_api_key: str = ""
    groq_model: str = "llama-3.3-70b-versatile"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"
    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "llama3.1"

    duffel_access_token: str = ""
    opentripmap_api_key: str = ""

    nominatim_user_agent: str = "trip-concierge/0.1 (educational)"
    overpass_url: str = "https://overpass-api.de/api/interpreter"
    overpass_mirrors: list[str] = Field(
        default_factory=lambda: ["https://overpass.kumi.systems/api/interpreter"]
    )
    nominatim_url: str = "https://nominatim.openstreetmap.org/search"
    photon_url: str = "https://photon.komoot.io/api/"

    qdrant_url: str = "http://127.0.0.1:6333"
    redis_url: str = "redis://127.0.0.1:6379/0"
    cache_similarity_threshold: float = 0.92
    cache_ttl_seconds: int = 86400

    langfuse_host: str = ""
    langfuse_public_key: str = ""
    langfuse_secret_key: str = ""

    local_experience_url: str = "http://127.0.0.1:8001"
    flights_stay_url: str = "http://127.0.0.1:8002"
    budget_reconciler_url: str = "http://127.0.0.1:8003"
    concierge_url: str = "http://127.0.0.1:8000"

    specialist_timeout_seconds: float = 45.0
    live_places: bool = True


def get_settings() -> Settings:
    return Settings()
