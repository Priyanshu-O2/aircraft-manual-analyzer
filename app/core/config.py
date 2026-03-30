from pathlib import Path
from dotenv import load_dotenv
import os

BASE_DIR = Path(__file__).parent.parent.parent
load_dotenv(dotenv_path=BASE_DIR / ".env")

class Settings:
    BASE_DIR = BASE_DIR  # reuse the module-level one

    PROJECT_NAME: str = os.getenv("PROJECT_NAME", "Aircraft Manual Analyzer")
    VERSION: str = os.getenv("VERSION", "1.0.0")
    DOCUMENTS_DIR: Path = BASE_DIR / "data" / "documents"
    SUPPORTED_DOC_TYPES: list = ["IPC", "AMM", "ITEM"]
    EMBEDDING_MODEL: str = os.getenv("EMBEDDING_MODEL", "all-MiniLM-L6-v2")
    LLM_MODEL_NAME: str = os.getenv("LLM_MODEL_NAME", "meta-llama/Meta-Llama-3.1-8B-Instruct")
    LLM_BASE_URL: str = os.getenv("LLM_BASE_URL", "http://localhost:8000/v1")
    LLM_API_KEY: str = os.getenv("LLM_API_KEY", "EMPTY")

settings = Settings()