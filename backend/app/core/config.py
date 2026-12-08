from pydantic_settings import BaseSettings
from typing import List
from pathlib import Path
import os

BASE_DIR = Path(__file__).resolve().parent.parent.parent
DEFAULT_DB = (BASE_DIR / "ato_detection.db").as_posix()


class Settings(BaseSettings):
    # Database - absolute path so it works regardless of working directory
    DATABASE_URL: str = f"sqlite:///{DEFAULT_DB}"

    # Auth
    SECRET_KEY: str = "CHANGE_ME_IN_PRODUCTION_USE_STRONG_RANDOM_KEY"
    TOTP_ENCRYPTION_KEY: str = ""
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30

    # App
    APP_ENV: str = "development"
    APP_NAME: str = "TrustLeaf"
    APP_VERSION: str = "1.0.0"

    # CORS
    CORS_ORIGINS: List[str] = ["http://localhost:5173", "http://localhost:3000"]

    # ML
    ML_MODEL_PATH: str = str(BASE_DIR / "models" / "model.joblib")
    SCALER_PATH: str = str(BASE_DIR / "models" / "scaler.joblib")
    METADATA_PATH: str = str(BASE_DIR / "models" / "model_metadata.json")

    # Risk thresholds
    RISK_LOW_THRESHOLD: int = 30
    RISK_HIGH_THRESHOLD: int = 70

    # MFA
    MFA_OTP_EXPIRE_MINUTES: int = 5
    MFA_MAX_ATTEMPTS: int = 3
    MFA_RESEND_COOLDOWN_SECONDS: int = 60

    # Rate limiting
    RATE_LIMIT_LOGIN: str = "10/minute"
    RATE_LIMIT_OTP: str = "5/minute"

    # IP Intelligence & Geolocation
    IP_INTELLIGENCE_PROVIDER: str = "ip-api"  # ip-api, ipinfo, ipdata, mock
    IP_INTELLIGENCE_API_KEY: str = ""
    IP_INTELLIGENCE_TIMEOUT_SECONDS: float = 5.0
    IP_INTELLIGENCE_CACHE_TTL_SECONDS: int = 3600  # 1 hour
    TRUSTED_PROXIES: List[str] = ["127.0.0.1", "::1"]
    DEV_PUBLIC_IP_DISCOVERY: bool = True
    PUBLIC_IP_DISCOVERY_URL: str = "https://api64.ipify.org?format=json"

    # SMS Service
    SMS_PROVIDER: str = "mock"  # mock, twilio, fast2sms
    TWILIO_ACCOUNT_SID: str = ""
    TWILIO_AUTH_TOKEN: str = ""
    TWILIO_FROM_NUMBER: str = ""
    TWILIO_MESSAGING_SERVICE_SID: str = ""
    FAST2SMS_API_KEY: str = ""
    SMS_TIMEOUT_SECONDS: float = 8.0

    def validate_production(self):
        if self.APP_ENV != "production":
            return
        if len(self.SECRET_KEY) < 32 or self.SECRET_KEY == type(self).model_fields["SECRET_KEY"].default:
            raise ValueError("Production requires an independent signing secret of at least 32 characters")
        if len(self.TOTP_ENCRYPTION_KEY) < 32:
            raise ValueError("Production requires a separate stable TOTP_ENCRYPTION_KEY of at least 32 characters")
        if not self.DATABASE_URL.startswith(("postgresql://", "postgresql+psycopg://")):
            raise ValueError("Configure a PostgreSQL production database")
        twilio = self.SMS_PROVIDER == "twilio" and self.TWILIO_ACCOUNT_SID and self.TWILIO_AUTH_TOKEN and (self.TWILIO_FROM_NUMBER or self.TWILIO_MESSAGING_SERVICE_SID)
        if not twilio and not (self.SMS_PROVIDER == "fast2sms" and self.FAST2SMS_API_KEY):
            raise ValueError("Configure a live SMS provider")
        if self.IP_INTELLIGENCE_PROVIDER != "ip-api" or not self.IP_INTELLIGENCE_API_KEY:
            raise ValueError("Configure an HTTPS IP-API Pro lookup key")

    model_config = {"env_file": ".env", "extra": "ignore"}


settings = Settings()
