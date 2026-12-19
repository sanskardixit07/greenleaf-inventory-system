"""Application configuration settings for GreenLeaf Grocers."""

from pathlib import Path
import os


BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "instance"


class Config:
    """Base configuration."""

    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-greenleaf-secret-key-change-me")
    DATABASE_PATH = str(
        Path(os.environ.get("GREENLEAF_DB_PATH", DATA_DIR / "greenleaf.db"))
    )
    SCHEMA_PATH = str(BASE_DIR / "database" / "schema.sql")
    LOW_STOCK_DEFAULT_THRESHOLD = 10
    EXPIRY_ALERT_DAYS = 15


class TestConfig(Config):
    """Configuration used during automated testing."""

    TESTING = True
    DATABASE_PATH = str(BASE_DIR / "instance" / "test_greenleaf.db")
