import argparse
import logging

import uvicorn
from pydantic import ValidationError

from app.core.config import Settings
from app.main import create_app


def main():
    parser = argparse.ArgumentParser(description="Run the local Lumi backend")
    parser.add_argument("--port", type=int)
    parser.add_argument("--database-url")
    parser.add_argument("--retention-days", type=int)
    args = parser.parse_args()
    try:
        config = Settings(**{k: v for k, v in vars(args).items() if v is not None})
    except ValidationError as exc:
        # Field names only; never print the submitted configuration.
        parser.error("Invalid settings: " + ", ".join(str(e["loc"][0]) for e in exc.errors()))
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")
    uvicorn.run(
        create_app(config), host=config.host, port=config.port, access_log=False, ws_max_size=4096
    )


if __name__ == "__main__":
    main()
