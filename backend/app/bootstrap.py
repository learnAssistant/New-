"""Create local configuration without storing secrets in Git."""

from pathlib import Path
from secrets import token_urlsafe

from dotenv import dotenv_values, set_key

from app.core.config import BASE_DIR


def bootstrap(path: Path = BASE_DIR / ".env") -> None:
    if not path.exists():
        path.write_text((BASE_DIR / ".env.example").read_text(encoding="utf-8"), encoding="utf-8")
    if not dotenv_values(path).get("API_TOKEN"):
        set_key(str(path), "API_TOKEN", token_urlsafe(32))
    print("Local configuration ready. Open backend/.env privately to copy your API_TOKEN.")


if __name__ == "__main__":
    bootstrap()
