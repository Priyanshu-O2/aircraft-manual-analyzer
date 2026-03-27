from pathlib import Path
from dotenv import load_dotenv
import os

load_dotenv()


class Settings:
    # Project info

    BASE_DIR = Path(__file__).parent.parent.parent

    PROJECT_NAME: str = os.getenv("PROJECT_NAME")
    VERSION: str = os.getenv("VERSION")

    # Folders
    DOCUMENTS_DIR: Path = BASE_DIR / "data" / "documents"

    # Supported document types
    SUPPORTED_DOC_TYPES: list = ["IPC", "AMM", "ITEM"]

    # Embedding model (free, runs locally)
    EMBEDDING_MODEL: str = os.getenv("EMBEDDING_MODEL")

    # LLM inference settings (locally hosted LLaMA)
    LLM_MODEL_NAME: str = os.getenv("LLM_MODEL_NAME")
    LLM_BASE_URL: str = os.getenv("LLM_BASE_URL")
    LLM_API_KEY: str = os.getenv("LLM_API_KEY")


# Create a single instance that the whole app will import
settings = Settings()

