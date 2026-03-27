import shutil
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

def get_parser_type(filename: str) -> str:
    """
    Determines document type from filename.

    Args:
        filename: name of the uploaded file

    Returns:
        'ipc', 'item', or 'unknown'
    """
    filename_upper = filename.upper()

    if "AIPC" in filename_upper or "IPC" in filename_upper:
        return "ipc"
    elif "ITEM" in filename_upper:
        return "item"
    else:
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
    """
    Upload a PDF document, parse it and add to search index.

    Accepts: PDF files (IPC or ITEM documents)
    Returns: parsing summary with number of parts found
    """
    # Validate file type
    if not file.filename.endswith(".pdf"):
        raise HTTPException(
            status_code=400,
            detail="Only PDF files are accepted"
        )

    # Save uploaded file to documents directory
    save_path = settings.DOCUMENTS_DIR / file.filename

    with open(save_path, "wb") as f:
        shutil.copyfileobj(file.file, f)

    print(f"Saved uploaded file: {save_path}")

    # Determine document type
    doc_type = get_parser_type(file.filename)

    if doc_type == "unknown":
        raise HTTPException(
            status_code=400,
            detail="Could not determine document type. Filename must contain 'AIPC', 'IPC' or 'ITEM'"
        )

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

    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to parse document: {str(e)}"
        )

    # Add to vector store
    store.add_documents(documents)
    store.save()

    return {
        "status": "success",
        "file_name": file.filename,
        "document_type": doc_type,
        "items_parsed": count,
        "total_indexed": store.index.ntotal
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

    result = resolve_quantity(request.part_number, store)

    return result