import logging

import uvicorn

from app.core.config import get_settings

if __name__ == "__main__":
    config = get_settings()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")
    uvicorn.run(
        "app.main:create_app", factory=True, host=config.host, port=config.port, access_log=False
    )
