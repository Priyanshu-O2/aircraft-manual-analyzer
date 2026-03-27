import json
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from app.services.llm_client import ask_llm
from app.parsers.pdf_extractor import extract_text_from_pdf
from app.parsers.ipc_parser import is_data_page, extract_figure_number
from app.services.cache_manager import load_cache, save_cache


SYSTEM_PROMPT = """You are an aircraft parts data extraction expert.
You extract structured data from IPC (Illustrated Parts Catalog) documents.

Your job is to extract parts from raw IPC table text and return ONLY a JSON array.
No explanation, no markdown, no code blocks. Just the raw JSON array.

Each part must have exactly these fields:
{
    "item_number": "the item number e.g. -1, 30, 140A",
    "part_number": "the part number e.g. AN960D10L, DSC429",
    "nomenclature": "the part name only, no brackets, no notes",
    "quantity": "number only OR RF OR NP OR AR - never include letters like A B C"
}

Rules:
- Extract ONLY explicitly stated values
- quantity RF means Reference (not a real quantity, use RF)
- quantity NP means Not Procurable (use NP)
- quantity AR means As Required (use AR)
- If quantity is missing or unclear use 0
- NEVER include effectivity letters (A B C D E F G) in quantity field
- quantity must be ONLY the number e.g. 2 not "A 2" or "G 10"
- Remove leading dots from nomenclature (. or ..)
- Remove bracket notes from nomenclature
- Each item number must be a separate entry
- Do NOT merge multiple items into one entry
"""


def clean_llm_response(response: str) -> str:
    """Cleans the LLM response to extract pure JSON."""
    response = re.sub(r"```json\s*", "", response)
    response = re.sub(r"```\s*", "", response)
    return response.strip()


def clean_quantity(qty) -> str:
    """Cleans quantity value extracted by LLM."""
    if not qty:
        return "0"
    qty = str(qty).strip()
    if " " in qty:
        qty = qty.split()[-1]
    valid = {"RF", "NP", "AR"}
    if qty in valid:
        return qty
    if qty.isdigit():
        return qty
    return "0"


def process_single_page(page: dict) -> tuple:
    """
    Processes a single IPC page — extracts figure number,
    calls LLM, returns parsed parts.

    Designed to run in parallel with other pages.

    Args:
        page: page dictionary with 'page_number' and 'text'

    Returns:
        Tuple of (page_number, list of parts)
    """
    page_number = page["page_number"]
    page_text = page["text"]

    if not is_data_page(page_text):
        return page_number, []

    figure_number = extract_figure_number(page_text)

    prompt = f"""Extract all parts from this IPC table page.
Figure number for all parts on this page: {figure_number}

RAW PAGE TEXT:
{page_text}

Return ONLY a JSON array of parts. No other text."""

    raw_response = ask_llm(prompt, SYSTEM_PROMPT)
    cleaned = clean_llm_response(raw_response)

    try:
        parts = json.loads(cleaned)

        if not isinstance(parts, list):
            return page_number, []

        cleaned_parts = []
        for part in parts:
            part["figure"] = figure_number
            part["quantity"] = clean_quantity(part.get("quantity", "0"))
            cleaned_parts.append(part)

        return page_number, cleaned_parts

    except json.JSONDecodeError as e:
        print(f"  Warning page {page_number}: Could not parse JSON: {e}")
        return page_number, []


def parse_ipc_with_llm(pdf_path: str, max_workers: int = 4) -> dict:
    """
    Full pipeline using LLM for extraction with caching and parallel processing.

    Args:
        pdf_path: path to IPC PDF file
        max_workers: number of parallel threads (default 4)

    Returns:
        Dictionary with file metadata and list of parsed parts
    """
    # Check cache first
    cached = load_cache(pdf_path, "ipc")
    if cached:
        return cached

    document = extract_text_from_pdf(pdf_path)

    # Filter to only data pages
    data_pages = [
        page for page in document["pages"]
        if is_data_page(page["text"])
    ]

    skipped = document["total_pages"] - len(data_pages)
    print(f"  Skipping {skipped} non-data pages")
    print(f"  Processing {len(data_pages)} data pages in parallel (workers={max_workers})...")

    all_parts = []

    # Process pages in parallel
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        # Submit all pages at once
        future_to_page = {
            executor.submit(process_single_page, page): page["page_number"]
            for page in data_pages
        }

        # Collect results as they complete
        page_results = {}
        for future in as_completed(future_to_page):
            page_number, parts = future.result()
            page_results[page_number] = parts
            print(f"  ✓ Page {page_number} done — {len(parts)} parts found")

    # Sort results by page number to maintain order
    for page_number in sorted(page_results.keys()):
        parts = page_results[page_number]
        for part in parts:
            part["page_number"] = page_number
            part["source_file"] = document["file_name"]
            all_parts.append(part)

    result = {
        "file_name": document["file_name"],
        "total_pages": document["total_pages"],
        "total_parts": len(all_parts),
        "parts": all_parts
    }

    # Save to cache
    save_cache(pdf_path, "ipc", result)

    return result