"""Launcher for the D&D Sandbox v2 FastAPI server."""

import os
from pathlib import Path

import uvicorn
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env")


def main() -> None:
    host = os.getenv("DND_APP_HOST", "0.0.0.0")
    port = int(os.getenv("DND_APP_PORT", "8001"))
    uvicorn.run("api.app:app", host=host, port=port, reload=False)


if __name__ == "__main__":
    main()
