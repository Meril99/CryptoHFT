import asyncio
import sys

from src.app import Application
from src.infrastructure.config import load_config
from src.infrastructure.logger import setup_logging


async def main() -> None:
    mode = sys.argv[1] if len(sys.argv) > 1 else "paper"
    config = load_config(mode=mode)

    setup_logging(
        log_dir=config.logging.log_dir,
        level=config.logging.level,
        json_output=config.logging.json_output,
    )

    app = Application(config)
    await app.run()


if __name__ == "__main__":
    asyncio.run(main())
