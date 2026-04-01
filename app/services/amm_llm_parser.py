import json
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from app.services.llm_client import ask_llm
from app.parsers.pdf_extractor import extract_text_from_pdf
from app.services.cache_manager import load_cache, save_cache


SYSTEM_PROMPT = """You are an aircraft maintenance manual (AMM) data extraction expert.
You extract tool and equipment references from AMM procedural text.

AMM documents contain maintenance procedures with equipment lists like:
  "Adapter − Jack, Front Fuselage − GSB0700007 − Qty. 1"
  "Jack − Wing − GSB0700008 − Qty. 2"
  "1 Axle Jack GSB0700016"
  "1 Castor Lock Pin GSB1000026"

Your job is to find ALL part/tool references and return ONLY a JSON array.
No explanation, no markdown, no code blocks. Just the raw JSON array.

Each item must have exactly these fields:
{
    "part_number": "the part number e.g. GSB0700007, GSB0700008",
    "nomenclature": "the tool or part name e.g. Adapter Jack Front Fuselage",
    "quantity": "the quantity as a number e.g. 1, 2, or AR if as required"
}

Rules:
- ONLY extract lines that explicitly mention a part number AND quantity
- Part numbers follow patterns like: GSB0700007, GSB1000026, NAS6204-7D
- If quantity is not stated, use 1 as default
- AR means As Required
- Ignore: warnings, cautions, notes, step numbers, aircraft effectivity lists
- Ignore: figure references, page numbers, dates
- Each part number is a separate entry
- Return ONLY the JSON array, nothing else
"""


def is_amm_data_page(text: str) -> bool:
    """
    Checks if a page contains AMM equipment/tool references.
    """
    if not text or len(text.strip()) < 50:
        return False

    if "THIS PAGE INTENTIONALLY LEFT BLANK" in text.upper():
        return False

    # Pattern 1: dash-separated format "− GSB0700007"
    if re.search(r"−\s*(GSB|NAS|MS|AN|AT|PWC|AGE|DAPT)\w+", text):
        return True

    # Pattern 2: explicit qty pattern "Qty. 1"
    if re.search(r"Qty\.\s*\d+", text, re.IGNORECASE):
        return True

    # Pattern 3: number then part number "1 Axle Jack GSB0700016"
    if re.search(r"\d+\s+\w+.*?(GSB|NAS|MS|AN)\w+", text):
        return True

    # Pattern 4: any GSB/tool part number present on page
    if re.search(r"\b(GSB|AGE|PWC|DAPT|ACS)\d+", text):
        return True

    return False

def process_single_page(page: dict) -> tuple:
    """
    Processes a single AMM page — calls LLM, returns parsed tools.
    Designed to run in parallel with other pages.

    Args:
        page: page dictionary with 'page_number' and 'text'

    Returns:
        Tuple of (page_number, list of tools)
    """
    page_number = page["page_number"]
    page_text = page["text"]

    if not is_amm_data_page(page_text):
        return page_number, []

    prompt = f"""Extract all tool and equipment references from this AMM page.

RAW PAGE TEXT:
{page_text}

Return ONLY a JSON array. No other text."""

    raw_response = ask_llm(prompt, SYSTEM_PROMPT)

    # Clean markdown if present
    raw_response = re.sub(r"```json\s*", "", raw_response)
    raw_response = re.sub(r"```\s*", "", raw_response)
    raw_response = raw_response.strip()

    try:
        tools = json.loads(raw_response)

        if not isinstance(tools, list):
            return page_number, []

        # Clean and validate each entry
        cleaned = []
        for tool in tools:
            pn = str(tool.get("part_number", "")).strip()
            name = str(tool.get("nomenclature", "")).strip()
            qty = str(tool.get("quantity", "1")).strip()

            # Skip entries without part numbers
            if not pn:
                continue

            # Normalize quantity
            if qty.upper() == "AR":
                qty = "AR"
            elif qty.isdigit():
                qty = qty
            else:
                qty = "1"

            cleaned.append({
                "part_number": pn,
                "nomenclature": name,
                "quantity": qty,
                "doc_type": "AMM"
            })

        return page_number, cleaned

    except json.JSONDecodeError as e:
        print(f"  Warning page {page_number}: {e}")
        return page_number, []


def parse_amm_with_llm(pdf_path: str, max_workers: int = 4) -> dict:
    """
    Full pipeline for AMM document:
    PDF → extract text → parallel LLM → structured JSON → cache

    Args:
        pdf_path: path to AMM PDF file
        max_workers: number of parallel threads

    Returns:
        Dictionary with file metadata and list of parsed tools
    """
    # Check cache first
    cached = load_cache(pdf_path, "amm")
    if cached:
        return cached

    document = extract_text_from_pdf(pdf_path)

    # Filter to only data pages
    data_pages = [
        page for page in document["pages"]
        if is_amm_data_page(page["text"])
    ]

    skipped = document["total_pages"] - len(data_pages)
    print(f"  Skipping {skipped} non-data pages")
    print(f"  Processing {len(data_pages)} data pages in parallel (workers={max_workers})...")

    all_tools = []

    # Process pages in parallel
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        future_to_page = {
            executor.submit(process_single_page, page): page["page_number"]
            for page in data_pages
        }

        page_results = {}
        for future in as_completed(future_to_page):
            page_number, tools = future.result()
            page_results[page_number] = tools
            print(f"  ✓ Page {page_number} done — {len(tools)} tools found")

    # Sort by page number and collect
    for page_number in sorted(page_results.keys()):
        tools = page_results[page_number]
        for tool in tools:
            tool["page_number"] = page_number
            tool["source_file"] = document["file_name"]
            all_tools.append(tool)

    # Deduplicate — same part number can appear multiple times
    # Keep all occurrences for quantity aggregation later
    result = {
        "file_name": document["file_name"],
        "total_pages": document["total_pages"],
        "total_tools": len(all_tools),
        "tools": all_tools
    }

    save_cache(pdf_path, "amm", result)
    return result