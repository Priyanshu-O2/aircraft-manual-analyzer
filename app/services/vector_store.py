import json
import pickle
import numpy as np
import faiss
from pathlib import Path
from datetime import datetime
from sentence_transformers import SentenceTransformer
from app.core.config import settings


VECTOR_DIR = settings.BASE_DIR / "data" / "vector_store"
VECTOR_DIR.mkdir(parents=True, exist_ok=True)

INDEX_PATH = VECTOR_DIR / "faiss.index"
METADATA_PATH = VECTOR_DIR / "metadata.pkl"
INDEXED_FILES_PATH = VECTOR_DIR / "indexed_files.json"


class VectorStore:
    """
    Manages the FAISS vector index for semantic part search.
    Tracks indexed files to prevent duplicate indexing.
    """

    def __init__(self):
        print("Loading embedding model...")
        self.model = SentenceTransformer(settings.EMBEDDING_MODEL)
        print("Embedding model loaded!")
        self.index = None
        self.metadata = []
        self.indexed_files = self._load_indexed_files()

    def _load_indexed_files(self) -> dict:
        """Loads the dictionary of already indexed files with metadata."""
        if INDEXED_FILES_PATH.exists():
            with open(INDEXED_FILES_PATH, "r") as f:
                data = json.load(f)
                # Handle old format (list) vs new format (dict)
                if isinstance(data, list):
                    # Migrate old format to new format
                    return {name: {} for name in data}
                return data
        return {}

    def _save_indexed_files(self) -> None:
        """Saves the dictionary of indexed files to disk."""
        with open(INDEXED_FILES_PATH, "w") as f:
            json.dump(self.indexed_files, f, indent=2)

    def is_already_indexed(self, file_name: str) -> bool:
        """Checks if a file has already been indexed."""
        return file_name in self.indexed_files

    def register_file(self, file_name: str, doc_type: str, item_count: int) -> None:
        """
        Registers a file as indexed with metadata.

        Args:
            file_name: name of the PDF file
            doc_type: 'ipc', 'item', or 'amm'
            item_count: number of parts/tools extracted
        """
        from datetime import datetime
        self.indexed_files[file_name] = {
            "doc_type": doc_type,
            "item_count": item_count,
            "indexed_at": datetime.now().isoformat()
        }

    def get_indexed_files(self) -> list:
        """
        Returns list of all indexed files with metadata.

        Returns:
            List of dicts with file info
        """
        result = []
        for file_name, meta in self.indexed_files.items():
            result.append({
                "file_name": file_name,
                "doc_type": meta.get("doc_type", "unknown"),
                "item_count": meta.get("item_count", 0),
                "indexed_at": meta.get("indexed_at", "unknown")
            })
        # Sort by indexed_at newest first
        result.sort(key=lambda x: x["indexed_at"], reverse=True)
        return result

    def _build_search_text(self, part: dict) -> str:
        """Builds searchable text from a part or tool dictionary."""
        parts = []
        if "tool_part_number" in part:
            parts.append(part.get("tool_part_number", ""))
            parts.append(part.get("vendor_part_number", ""))
            parts.append(part.get("nomenclature", ""))
            parts.append(part.get("ata_chapter", ""))
        elif "part_number" in part:
            parts.append(part.get("part_number", ""))
            parts.append(part.get("nomenclature", ""))
        text = " ".join(str(p) for p in parts if p)
        return text.strip()

    def _text_to_vector(self, text: str) -> np.ndarray:
        """Converts text to vector."""
        vector = self.model.encode(text, convert_to_numpy=True)
        return vector.astype(np.float32)

    def add_documents(self, documents: list, source_file: str = "") -> None:
        """
        Adds documents to the FAISS index.
        """
        if not documents:
            print("No documents to add!")
            return

        # Duplicate check is now handled in routes.py
        print(f"Building vectors for {len(documents)} items...")

        texts = [self._build_search_text(doc) for doc in documents]

        vectors = self.model.encode(
            texts,
            convert_to_numpy=True,
            show_progress_bar=True,
            batch_size=32
        )
        vectors = vectors.astype(np.float32)
        dimension = vectors.shape[1]

        if self.index is None:
            print(f"Creating new index with dimension {dimension}")
            self.index = faiss.IndexFlatL2(dimension)
            self.metadata = []

        self.index.add(vectors)
        self.metadata.extend(documents)

        print(f"Index now has {self.index.ntotal} vectors total")

    def search(self, query: str, top_k: int = 5) -> list:
        """Searches for parts similar to the query."""
        if self.index is None or self.index.ntotal == 0:
            return []

        query_vector = self._text_to_vector(query)
        query_vector = query_vector.reshape(1, -1)

        distances, indices = self.index.search(query_vector, top_k)

        results = []
        for i, (distance, idx) in enumerate(zip(distances[0], indices[0])):
            if idx == -1:
                continue
            part = self.metadata[idx].copy()
            part["similarity_score"] = float(1 / (1 + distance))
            part["rank"] = i + 1
            results.append(part)

        return results

    def save(self) -> None:
        """Saves index, metadata and file registry to disk."""
        if self.index is None:
            return

        faiss.write_index(self.index, str(INDEX_PATH))

        with open(METADATA_PATH, "wb") as f:
            pickle.dump(self.metadata, f)

        self._save_indexed_files()
        print(f"Saved index with {self.index.ntotal} vectors")

    def load(self) -> bool:
        """Loads index and metadata from disk."""
        if not INDEX_PATH.exists() or not METADATA_PATH.exists():
            print("No saved index found")
            return False

        self.index = faiss.read_index(str(INDEX_PATH))

        with open(METADATA_PATH, "rb") as f:
            self.metadata = pickle.load(f)

        self.indexed_files = self._load_indexed_files()

        print(f"Loaded index with {self.index.ntotal} vectors")
        print(f"Indexed files: {list(self.indexed_files.keys())}")
        return True