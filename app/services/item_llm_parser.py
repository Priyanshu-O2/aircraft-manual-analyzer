import json
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from app.services.llm_client import ask_llm
from app.parsers.pdf_extractor import extract_text_from_pdf
from app.services.cache_manager import load_cache, save_cache


SYSTEM_PROMPT = """You are an aircraft tool and equipment data extraction expert.
You extract structured data from ITEM (Illustrated Tool and Equipment Manual) documents.

The document has a NUMERICAL INDEX table with these columns:
TOOL PART NUMBER | VENDOR PART NUMBER | NOMENCLATURE | ATA | VENDOR | Q100 | Q200 | Q300 | Q400

Q100, Q200, Q300, Q400 each have two sub-columns: MIN QTY and PRI (priority code)

Your job is to extract tools from raw ITEM table text and return ONLY a JSON array.
No explanation, no markdown, no code blocks. Just the raw JSON array.

Each tool must have exactly these fields:
{
    "tool_part_number": "the tool part number e.g. GSB0700010",
    "vendor_part_number": "the vendor part number e.g. 03-5819-0000",
    "nomenclature": "the tool name e.g. STAND-TAIL SUPPORT",
    "ata_chapter": "ATA chapter e.g. 07-00-00",
    "q300_qty": "Q300 minimum quantity as number, AR if as required, 0 if blank",
    "q300_pri": "Q300 priority code e.g. M, O, C or empty string if blank"
}

Rules:
- Extract ONLY Q300 quantity and priority, ignore Q100, Q200, Q400
- AR means As Required — use AR for quantity
- If Q300 columns are blank, use 0 for qty and empty string for pri
- Do NOT order equipment → use qty 0
- Deleted equipment → use qty 0
- Each tool part number is a separate entry
- Return ONLY the JSON array, nothing else
"""


def clean_llm_response(response: str) -> str:
    """Cleans the LLM response to extract pure JSON."""
    response = re.sub(r"```json\s*", "", response)
    response = re.sub(r"```\s*", "", response)
    return response.strip()


def is_numerical_index_page(text: str) -> bool:
    """
    Checks if a page is a NUMERICAL INDEX page containing tool data.
    """
    if "Q300" in text and "Q400" in text:
        return True

    tool_patterns = [
        r"GSB\d{4}",
        r"AGE\d{4,}",
        r"AT\d{5,}",
        r"PWC\d{5,}",
        r"DAPT\d{2,}",
        r"ACS\d{5,}",
        r"14−\d{4}",
    ]

    match_count = sum(
        1 for pattern in tool_patterns
        if re.search(pattern, text)
    )
    return match_count >= 2


def process_single_page(page: dict) -> tuple:
    """
    Processes a single ITEM page — calls LLM, returns parsed tools.
    Designed to run in parallel with other pages.

    Args:
        page: page dictionary with 'page_number' and 'text'

    Returns:
        Tuple of (page_number, list of tools)
    """
    page_number = page["page_number"]
    page_text = page["text"]

    if not is_numerical_index_page(page_text):
        return page_number, []

    prompt = f"""Extract all tools from this ITEM Numerical Index page.
Focus ONLY on Q300 quantity and priority columns.

RAW PAGE TEXT:
{page_text}

Return ONLY a JSON array of tools. No other text."""

    raw_response = ask_llm(prompt, SYSTEM_PROMPT)
    cleaned = clean_llm_response(raw_response)

    try:
        tools = json.loads(cleaned)

        if not isinstance(tools, list):
            return page_number, []

        cleaned_tools = []
        for tool in tools:
            qty = str(tool.get("q300_qty", "0")).strip()
            if qty.upper() == "AR":
                qty = "AR"
            elif qty.isdigit():
                qty = qty
            else:
                qty = "0"
            tool["q300_qty"] = qty
            cleaned_tools.append(tool)

        return page_number, cleaned_tools

    except json.JSONDecodeError as e:
        print(f"  Warning page {page_number}: Could not parse JSON: {e}")
        return page_number, []


def batch_pages(pages: list, batch_size: int = 2) -> list:
    """
    Groups pages into batches to reduce number of LLM calls.

    Args:
        pages: list of page dictionaries
        batch_size: number of pages per batch

    Returns:
        List of batches, each batch is a list of pages
    """
    batches = []
    for i in range(0, len(pages), batch_size):
        batch = pages[i:i + batch_size]
        batches.append(batch)
    return batches


def process_page_batch(batch: list) -> tuple:
    """
    Processes a batch of ITEM pages in a single LLM call.

    Args:
        batch: list of page dictionaries

    Returns:
        Tuple of (first_page_number, list of tools)
    """
    first_page = batch[0]["page_number"]

    # Combine text from all pages in batch
    combined_text = ""
    for page in batch:
        combined_text += f"\n--- PAGE {page['page_number']} ---\n"
        combined_text += page["text"]

    prompt = f"""Extract all tools from these ITEM Numerical Index pages.
Focus ONLY on Q300 quantity and priority columns.

RAW PAGES TEXT:
{combined_text}

Return ONLY a JSON array of tools. No other text."""

    raw_response = ask_llm(prompt, SYSTEM_PROMPT)
    cleaned = clean_llm_response(raw_response)

    try:
        tools = json.loads(cleaned)

        if not isinstance(tools, list):
            return first_page, []

        cleaned_tools = []
        for tool in tools:
            qty = str(tool.get("q300_qty", "0")).strip()
            if qty.upper() == "AR":
                qty = "AR"
            elif qty.isdigit():
                qty = qty
            else:
                qty = "0"
            tool["q300_qty"] = qty
            cleaned_tools.append(tool)

        return first_page, cleaned_tools

    except json.JSONDecodeError as e:
        print(f"  Warning batch starting page {first_page}: {e}")
        return first_page, []


def parse_item_with_llm(pdf_path: str, max_workers: int = 4, batch_size: int = 2) -> dict:
    """
    Full pipeline for ITEM document with caching, parallel processing and batching.

    Args:
        pdf_path: path to ITEM PDF file
        max_workers: number of parallel threads
        batch_size: pages per LLM call

    Returns:
        Dictionary with file metadata and list of parsed tools
    """
    # Check cache first
    cached = load_cache(pdf_path, "item")
    if cached:
        return cached

    document = extract_text_from_pdf(pdf_path)

    # Filter to only numerical index pages
    data_pages = [
        page for page in document["pages"]
        if is_numerical_index_page(page["text"])
    ]

    skipped = document["total_pages"] - len(data_pages)

    # Group pages into batches
    batches = batch_pages(data_pages, batch_size)

    print(f"  Skipping {skipped} non-index pages")
    print(f"  {len(data_pages)} pages → {len(batches)} batches of {batch_size}")
    print(f"  Processing in parallel (workers={max_workers})...")

    all_tools = []

    # Process batches in parallel
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        future_to_batch = {
            executor.submit(process_page_batch, batch): batch[0]["page_number"]
            for batch in batches
        }

        batch_results = {}
        for future in as_completed(future_to_batch):
            first_page, tools = future.result()
            batch_results[first_page] = tools
            print(f"  ✓ Batch starting page {first_page} done — {len(tools)} tools found")

    # Sort by page number
    for first_page in sorted(batch_results.keys()):
        tools = batch_results[first_page]
        for tool in tools:
            tool["source_file"] = document["file_name"]
            all_tools.append(tool)

    result = {
        "file_name": document["file_name"],
        "total_pages": document["total_pages"],
        "total_tools": len(all_tools),
        "tools": all_tools
    }

    # Save to cache
    save_cache(pdf_path, "item", result)

    return result