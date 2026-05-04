from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    APP_NAME: str = "GN-Connect"
    APP_VERSION: str = "1.0.0"
    API_PREFIX: str = "/api/v1"
    ORANGE_API_URL: str = "http://localhost:8000/orange"
    MTN_API_URL: str = "http://localhost:8000/mtn"
    CACHE_TTL_SECONDS: int = 300
    MIN_CREDIT_SCORE: int = 0
    MAX_CREDIT_SCORE: int = 100

settings = Settings()
