from pathlib import Path
from dotenv import load_dotenv
import os

# Define BASE_DIR at module level BEFORE load_dotenv
# so we can pass the exact path to .env
BASE_DIR = Path(__file__).parent.parent.parent

# Tell load_dotenv exactly where .env is
load_dotenv(dotenv_path=BASE_DIR / ".env")


class Settings:
    # Reuse module-level BASE_DIR
    BASE_DIR: Path = BASE_DIR

    # Project info — with defaults so app never crashes if .env missing
    PROJECT_NAME: str = os.getenv("PROJECT_NAME", "Aircraft Manual Analyzer")
    VERSION: str = os.getenv("VERSION", "1.0.0")

    # Folders
    DOCUMENTS_DIR: Path = BASE_DIR / "data" / "documents"

    # Supported document types
    SUPPORTED_DOC_TYPES: list = ["IPC", "AMM", "ITEM"]

    # Embedding model (free, runs locally)
    EMBEDDING_MODEL: str = os.getenv("EMBEDDING_MODEL", "all-MiniLM-L6-v2")

    # LLM inference settings (locally hosted LLaMA)
    LLM_MODEL_NAME: str = os.getenv("LLM_MODEL_NAME", "meta-llama/Meta-Llama-3.1-8B-Instruct")
    LLM_BASE_URL: str = os.getenv("LLM_BASE_URL", "http://192.168.0.2:8000/v1")
    LLM_API_KEY: str = os.getenv("LLM_API_KEY", "EMPTY")


# Create a single instance that the whole app will import
settings = Settings()