import json
import pickle
import numpy as np
import faiss
from pathlib import Path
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
        # Track which files have been indexed
        self.indexed_files = self._load_indexed_files()

    def _load_indexed_files(self) -> set:
        """Loads the set of already indexed file names."""
        if INDEXED_FILES_PATH.exists():
            with open(INDEXED_FILES_PATH, "r") as f:
                return set(json.load(f))
        return set()

    def _save_indexed_files(self) -> None:
        """Saves the set of indexed file names to disk."""
        with open(INDEXED_FILES_PATH, "w") as f:
            json.dump(list(self.indexed_files), f)

    def is_already_indexed(self, file_name: str) -> bool:
        """
        Checks if a file has already been indexed.

        Args:
            file_name: name of the PDF file

        Returns:
            True if already indexed
        """
        return file_name in self.indexed_files

    def _build_search_text(self, part: dict) -> str:
        """Builds searchable text from a part or tool dictionary."""
        parts = []
        if "part_number" in part:
            parts.append(part.get("part_number", ""))
            parts.append(part.get("nomenclature", ""))
        elif "tool_part_number" in part:
            parts.append(part.get("tool_part_number", ""))
            parts.append(part.get("vendor_part_number", ""))
            parts.append(part.get("nomenclature", ""))
            parts.append(part.get("ata_chapter", ""))
        text = " ".join(str(p) for p in parts if p)
        return text.strip()

    def _text_to_vector(self, text: str) -> np.ndarray:
        """Converts text to vector."""
        vector = self.model.encode(text, convert_to_numpy=True)
        return vector.astype(np.float32)

    def add_documents(self, documents: list, source_file: str = "") -> None:
        """
        Adds documents to the FAISS index.
        Skips if this file was already indexed.

        Args:
            documents: list of part or tool dictionaries
            source_file: filename of the source PDF
        """
        if not documents:
            print("No documents to add!")
            return

        # Check for duplicates
        if source_file and self.is_already_indexed(source_file):
            print(f"  Skipping — {source_file} is already indexed!")
            return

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

        # Append to existing index
        self.index.add(vectors)
        self.metadata.extend(documents)

        # Mark this file as indexed
        if source_file:
            self.indexed_files.add(source_file)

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
        """Saves index, metadata and indexed files list to disk."""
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

        # Reload indexed files list
        self.indexed_files = self._load_indexed_files()

        print(f"Loaded index with {self.index.ntotal} vectors")
        print(f"Already indexed files: {self.indexed_files}")
        return True