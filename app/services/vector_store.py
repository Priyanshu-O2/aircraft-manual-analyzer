import pickle

import faiss
import numpy as np
from sentence_transformers import SentenceTransformer

from app.core.config import settings

# Where we store the FAISS index and metadata
VECTOR_DIR = settings.BASE_DIR / "data" / "vector_store"
VECTOR_DIR.mkdir(parents=True, exist_ok=True)

INDEX_PATH = VECTOR_DIR / "faiss.index"
METADATA_PATH = VECTOR_DIR / "metadata.pkl"


class VectorStore:
    """
    Manages the FAISS vector index for semantic part search.

    Workflow:
        1. Load parsed parts from cache
        2. Convert text to vectors using sentence-transformers
        3. Store vectors in FAISS index
        4. Search by query text
    """

    def __init__(self):
        """Initialize the vector store and load embedding model."""
        print("Loading embedding model...")
        self.model = SentenceTransformer(settings.EMBEDDING_MODEL)
        print("Embedding model loaded!")

        # FAISS index — will be created when we add documents
        self.index = None

        # Metadata — stores the original part data for each vector
        # So when FAISS finds a match, we can return the full part info
        self.metadata = []


    def _text_to_vector(self, text: str) -> np.ndarray:
        """
        Converts a text string to a vector using the embedding model.

        Args:
            text: input text

        Returns:
            numpy array of floats (the vector)
        """
        vector = self.model.encode(text, convert_to_numpy=True)
        return vector.astype(np.float32)


    def _build_search_text(self, part: dict) -> str:
        """
        Builds a single searchable text string from a part dictionary.
        Combines the most useful fields for search.

        For IPC parts:
            "AN960D10L WASHER FLAT"

        For ITEM tools:
            "GSB0700010 STAND TAIL SUPPORT"

        Args:
            part: dictionary of part or tool data

        Returns:
            Combined search text string
        """
        parts = []

        # Handle IPC parts
        if "part_number" in part:
            parts.append(part.get("part_number", ""))
            parts.append(part.get("nomenclature", ""))

        # Handle ITEM tools
        elif "tool_part_number" in part:
            parts.append(part.get("tool_part_number", ""))
            parts.append(part.get("vendor_part_number", ""))
            parts.append(part.get("nomenclature", ""))
            parts.append(part.get("ata_chapter", ""))

        # Join all parts and clean up
        text = " ".join(str(p) for p in parts if p)
        return text.strip()


    def add_documents(self, documents: list) -> None:
        """
        Adds a list of parsed parts/tools to the FAISS index.

        Args:
            documents: list of part or tool dictionaries
        """
        if not documents:
            print("No documents to add!")
            return

        print(f"Building vectors for {len(documents)} items...")

        # Build search texts for all documents
        texts = [self._build_search_text(doc) for doc in documents]

        # Convert all texts to vectors at once (faster than one by one)
        vectors = self.model.encode(
            texts,
            convert_to_numpy=True,
            show_progress_bar=True,
            batch_size=32
        )
        vectors = vectors.astype(np.float32)

        # Get the vector dimension (number of numbers per vector)
        dimension = vectors.shape[1]
        print(f"Vector dimension: {dimension}")

        # Create FAISS index
        # IndexFlatL2 = exact search using L2 (Euclidean) distance
        # Good for our size — fast enough and always finds exact nearest neighbors
        self.index = faiss.IndexFlatL2(dimension)

        # Add all vectors to the index
        self.index.add(vectors)

        # Store metadata (original part data)
        self.metadata = documents

        print(f"Added {self.index.ntotal} vectors to FAISS index")


    def search(self, query: str, top_k: int = 5) -> list:
        """
        Searches for parts similar to the query text.

        Args:
            query: search text e.g. "washer flat" or "AN960D10L"
            top_k: number of results to return

        Returns:
            List of matching parts with similarity scores
        """
        if self.index is None or self.index.ntotal == 0:
            print("Index is empty! Add documents first.")
            return []

        # Convert query to vector
        query_vector = self._text_to_vector(query)

        # Reshape to 2D array — FAISS expects shape (1, dimension)
        query_vector = query_vector.reshape(1, -1)

        # Search FAISS index
        # Returns distances and indices of top_k nearest neighbors
        distances, indices = self.index.search(query_vector, top_k)

        # Build results
        results = []
        for i, (distance, idx) in enumerate(zip(distances[0], indices[0])):
            if idx == -1:
                continue

            part = self.metadata[idx].copy()
            # Lower distance = more similar
            # Convert to similarity score (0 to 1, higher is better)
            part["similarity_score"] = float(1 / (1 + distance))
            part["rank"] = i + 1
            results.append(part)

        return results


    def save(self) -> None:
        """Saves the FAISS index and metadata to disk."""
        if self.index is None:
            print("Nothing to save — index is empty!")
            return

        # Save FAISS index
        faiss.write_index(self.index, str(INDEX_PATH))

        # Save metadata using pickle
        with open(METADATA_PATH, "wb") as f:
            pickle.dump(self.metadata, f)

        print(f"Saved index with {self.index.ntotal} vectors")
        print(f"Index: {INDEX_PATH}")
        print(f"Metadata: {METADATA_PATH}")


    def load(self) -> bool:
        """
        Loads the FAISS index and metadata from disk.

        Returns:
            True if loaded successfully, False if no saved index found
        """
        if not INDEX_PATH.exists() or not METADATA_PATH.exists():
            print("No saved index found")
            return False

        # Load FAISS index
        self.index = faiss.read_index(str(INDEX_PATH))

        # Load metadata
        with open(METADATA_PATH, "rb") as f:
            self.metadata = pickle.load(f)

        print(f"Loaded index with {self.index.ntotal} vectors")
        return True