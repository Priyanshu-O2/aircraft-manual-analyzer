import shutil
import logging
from pathlib import Path
from fastapi import FastAPI, UploadFile, File, HTTPException
from pydantic import BaseModel
from app.core.config import settings
from app.services.vector_store import VectorStore
from app.services.ipc_llm_parser import parse_ipc_with_llm
from app.services.item_llm_parser import parse_item_with_llm
from app.services.quantity_resolver import resolve_quantity
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from app.services.amm_llm_parser import parse_amm_with_llm


logger = logging.getLogger(__name__)

# Initialize FastAPI app
app = FastAPI(
    title=settings.PROJECT_NAME,
    version=settings.VERSION,
    description="Aircraft Manual Analyzer API"
)

app.mount("/static", StaticFiles(directory="static"), name="static")

@app.get("/ui")
def serve_ui():
    return FileResponse("static/index.html")

# Initialize vector store — loaded once when server starts
store = VectorStore()
store.load()


# --- Request/Response Models ---

class SearchRequest(BaseModel):
    """Request body for search endpoint."""
    query: str
    top_k: int = 5


class ResolveRequest(BaseModel):
    """Request body for resolve endpoint."""
    part_number: str


# --- Helper Functions ---

def get_parser_type(filename: str, content_sample: str = "") -> str:
    """
    Determines document type from filename AND content.
    """
    filename_upper = filename.upper()

    # Filename-based detection first
    if "AIPC" in filename_upper or "IPC" in filename_upper:
        return "ipc"
    if "ITEM" in filename_upper:
        return "item"
    if "AMM" in filename_upper:
        return "amm"

    # Content-based detection as fallback
    if content_sample:
        content_upper = content_sample.upper()

        # ITEM documents have Q100/Q200/Q300/Q400 columns
        if "Q300" in content_upper and "Q400" in content_upper:
            return "item"

        # AMM indicators
        amm_indicators = [
            "AIRCRAFT MAINTENANCE MANUAL",
            "EQUIPMENT AND MATERIALS",
            "CAUTION:",
            "WARNING:",
            "QTY.",
        ]
        amm_matches = sum(1 for ind in amm_indicators if ind in content_upper)
        if amm_matches >= 2:
            return "amm"

        # IPC indicators
        ipc_indicators = [
            "ILLUSTRATED PARTS CATALOG",
            "UNITS PER ASSY",
            "ATTACHING PARTS",
            "FIGURE",
            "PART NUMBER",
            "NOMENCLATURE",
        ]
        ipc_matches = sum(1 for ind in ipc_indicators if ind in content_upper)
        if ipc_matches >= 2:
            return "ipc"

    return "unknown"


# --- API Endpoints ---

@app.get("/")
def root():
    """Health check endpoint."""
    return {
        "status": "running",
        "project": settings.PROJECT_NAME,
        "version": settings.VERSION,
        "indexed_documents": store.index.ntotal if store.index else 0
    }


@app.post("/upload")
async def upload_document(file: UploadFile = File(...)):
    if not file.filename.endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are accepted")

    save_path = settings.DOCUMENTS_DIR / file.filename

    with open(save_path, "wb") as f:
        shutil.copyfileobj(file.file, f)

    logger.info(f"Saved uploaded file: {save_path}")

    # Extract text for content-based detection
    from app.parsers.pdf_extractor import extract_text_from_pdf
    try:
        doc_data = extract_text_from_pdf(str(save_path))
        content_sample = " ".join(
            page["text"] for page in doc_data["pages"]
        )
    except Exception:
        content_sample = ""

    doc_type = get_parser_type(file.filename, content_sample)

    if doc_type == "unknown":
        logger.warning(f"Could not determine document type for '{file.filename}'")
        raise HTTPException(
            status_code=400,
            detail=f"Could not determine document type for '{file.filename}'. "
                   f"Please ensure it is an IPC or ITEM manual."
        )

    logger.info(f"Detected document type: {doc_type} for file: {file.filename}")

    # Parse the document
    try:
        if doc_type == "ipc":
            result = parse_ipc_with_llm(str(save_path))
            documents = result["parts"]
            count = result["total_parts"]
        elif doc_type == "item":
            result = parse_item_with_llm(str(save_path))
            documents = result["tools"]
            count = result["total_tools"]
        elif doc_type == "amm":
            result = parse_amm_with_llm(str(save_path))
            documents = result["tools"]
            count = result["total_tools"]
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to parse: {str(e)}")

    # Always add to index — VectorStore handles duplicate prevention
    # but we always need to index on fresh server start
    if store.is_already_indexed(file.filename) and store.index is not None:
        print(f"  Already indexed and index exists — skipping vector build")
    else:
        if store.is_already_indexed(file.filename):
            print(f"  Server restarted — re-indexing {file.filename}")
        store.add_documents(documents, source_file=file.filename)

        # Register file with metadata (always update)
    store.register_file(file.filename, doc_type, count)
    store.save()

    total = store.index.ntotal if store.index else 0

    return {
        "status": "success",
        "file_name": file.filename,
        "document_type": doc_type,
        "items_parsed": count,
        "total_indexed": total
    }


@app.post("/search")
def search_parts(request: SearchRequest):
    """
    Search for parts by name or part number.

    Body: { "query": "washer flat", "top_k": 5 }
    Returns: list of matching parts with similarity scores
    """
    if not store.index or store.index.ntotal == 0:
        raise HTTPException(
            status_code=404,
            detail="No documents indexed yet. Upload documents first."
        )

    logger.info(f"API Search request: query='{request.query}', top_k={request.top_k}")
    results = store.search(request.query, top_k=request.top_k)

    if not results:
        return {
            "query": request.query,
            "total_results": 0,
            "results": []
        }

    return {
        "query": request.query,
        "total_results": len(results),
        "results": results
    }


@app.post("/resolve")
def resolve_part_quantity(request: ResolveRequest):
    """
    Resolve final quantity for a specific part number.
    Applies priority: ITEM Q300 → IPC aggregated → 0

    Body: { "part_number": "AN960D10L" }
    Returns: resolved quantity with source and breakdown
    """
    if not store.index or store.index.ntotal == 0:
        raise HTTPException(
            status_code=404,
            detail="No documents indexed yet. Upload documents first."
        )

    logger.info(f"API Resolve request: part_number='{request.part_number}'")
    result = resolve_quantity(request.part_number, store)

    return result

@app.get("/documents")
def list_documents():
    """
    Returns a list of all indexed documents with metadata.

    Returns:
        List of indexed files with doc type, item count, and indexed date
    """
    files = store.get_indexed_files()

    return {
        "total_documents": len(files),
        "total_vectors": store.index.ntotal if store.index else 0,
        "documents": files
    }

@app.get("/documents")
def list_documents():
    """
    Returns a list of all indexed documents with metadata.

    Returns:
        List of indexed files with doc_type, item_count, indexed_at
    """
    documents = store.get_indexed_files()

    return {
        "total_documents": len(documents),
        "total_vectors": store.index.ntotal if store.index else 0,
        "documents": documents
    }