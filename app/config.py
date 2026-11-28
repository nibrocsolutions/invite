from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "Invite"
    data_dir: Path = Path("./data")
    port: int = 8060
    tz: str = "America/New_York"
    secret_key: str = "dev-secret-change-me"
    admin_password: str = "changeme"
    public_base_url: str | None = None

    # Seeded event for the first ship
    event_title: str = "Gingerbread House Decorating Party"
    event_date_label: str = "Saturday, December 13, 2026"
    event_time_label: str = "1:30 PM"
    event_address: str = "6008 Sweet Gum Drive, Wilmington, NC 28509"
    event_tagline: str = (
        "Frosted roofs, gumdrop trails, and a table full of candy for decorating. "
        "Paper invites already went out — this is the candy sign-up."
    )

    @property
    def database_url(self) -> str:
        db_path = (self.data_dir / "invite.db").resolve()
        return f"sqlite:///{db_path}"


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
