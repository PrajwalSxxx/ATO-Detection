import pytest
from app.core.config import Settings


def production_settings(**overrides):
    values = dict(APP_ENV="production", SECRET_KEY="a" * 48, TOTP_ENCRYPTION_KEY="t" * 48,
                  DATABASE_URL="postgresql+psycopg://db/test", SMS_PROVIDER="fast2sms",
                  FAST2SMS_API_KEY="fixture", IP_INTELLIGENCE_API_KEY="fixture")
    return Settings(_env_file=None, **(values | overrides))


@pytest.mark.parametrize("overrides", [
    {"SECRET_KEY": "short"}, {"TOTP_ENCRYPTION_KEY": "short"}, {"SMS_PROVIDER": "mock"}, {"FAST2SMS_API_KEY": ""},
    {"DATABASE_URL": "sqlite://"}, {"IP_INTELLIGENCE_API_KEY": ""},
])
def test_production_rejects_incomplete_configuration(overrides):
    with pytest.raises(ValueError):
        production_settings(**overrides).validate_production()


def test_valid_production_configuration():
    production_settings().validate_production()
