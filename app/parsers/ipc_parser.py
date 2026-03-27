import re
from app.parsers.pdf_extractor import extract_text_from_pdf


# Lines that are known noise — headers, footers, print dates
NOISE_PATTERNS = [
    r"^Print Date:",
    r"^ILLUSTRATED PARTS CATALOG",
    r"^PSM\s+\d",
    r"^EFFECTIVITY:",
    r"^See Effectivity",
    r"^\*\*ON A/C",
    r"^FIG\s+ITEM",
    r"^PART NUMBER",
    r"^NOMENCLATURE",
    r"^UNITS PER",
    r"^\(−ITEM NOT",
    r"^\*\(For EFF",
    r"^Page\s+\d",
    r"^Sep\s+\d",
    r"^Apr\s+\d",
    r"^Mar\s+\d",
    r"^ATTACHING PARTS",
    r"^\d{2}−\d{2}−\d{2}",
    r"^FIG\.",
    r"^EFF",
    r"^REF",
]


def is_noise_line(line: str) -> bool:
    """
    Returns True if this line is known noise that should be ignored.
    Noise includes headers, footers, print dates, column headers.

    Args:
        line: a single line of text

    Returns:
        True if this line should be skipped
    """
    cleaned = line.strip()

    if not cleaned:
        return True

    for pattern in NOISE_PATTERNS:
        if re.match(pattern, cleaned):
            return True

    return False


def is_ipc_row_start(line: str) -> bool:
    """
    Detects if a line is the start of a new IPC row.
    IPC rows always start with ITEM_NUMBER followed by PART_NUMBER.

    Examples:
        -1  83220001−005
        30  DSC429
        140A  NAS6204−7D
    """
    cleaned = line.strip()
    pattern = r"^-?\d+[A-Z]?\s+\S+"
    return bool(re.match(pattern, cleaned))


def is_data_page(text: str) -> bool:
    """
    Checks if a page contains actual IPC data rows.
    Skips pages that are clearly not data pages:
    - Effectivity pages (only aircraft numbers)
    - Pure illustration pages (only callout numbers)
    - Blank pages
    """
    lines = [l.strip() for l in text.split("\n") if l.strip()]

    # Pages with very few lines are likely blank or illustration only
    if len(lines) < 5:
        return False

    # Count how many lines look like IPC row starts
    # (item number + part number with letters)
    ipc_row_count = 0
    for line in lines:
        match = re.match(r"^-?\d+[A-Z]?\s+([A-Z0-9][A-Z0-9\-\.]+)", line.strip())
        if match:
            candidate = match.group(1)
            # Part number must have at least one letter AND be longer than 2 chars
            if re.search(r"[A-Z]", candidate) and len(candidate) > 2:
                ipc_row_count += 1

    # Page needs at least 2 valid IPC rows to be considered a data page
    if ipc_row_count >= 2:
        return True

    # Also check if page contains known IPC keywords
    text_upper = text.upper()
    ipc_keywords = [
        "NOMENCLATURE",
        "PART NUMBER",
        "UNITS PER ASSY",
        "ILLUSTRATED PARTS CATALOG",
        "ATTACHING PARTS"
    ]

    keyword_count = sum(1 for kw in ipc_keywords if kw in text_upper)
    if keyword_count >= 2:
        return True

    return False


def extract_figure_number(text: str) -> str:
    """
    Extracts the figure number from a page's raw text.
    """
    match = re.search(r"FIGURE\s+(\d+)", text)
    if match:
        return match.group(1)

    match = re.search(r"FIG\.\s*(\d+)", text)
    if match:
        return match.group(1)

    return "UNKNOWN"


def extract_quantity_from_row(tokens: list) -> tuple:
    """
    Extracts quantity and eff_ref by scanning tokens from the end.
    Skips over bracket notes like (REF DH DWG ...) to find real quantity.

    Args:
        tokens: list of word tokens from a reconstructed row

    Returns:
        A tuple of (quantity, eff_ref, nomenclature_end_idx)
    """
    valid_quantities = {"RF", "NP", "AR"}

    # Scan from the end, skip tokens inside brackets
    inside_bracket = False
    quantity = "0"
    eff_ref = ""
    nomenclature_end_idx = len(tokens)

    # Walk backwards through tokens
    for i in range(len(tokens) - 1, 1, -1):
        token = tokens[i]

        # Track bracket depth
        if token.endswith(")"):
            inside_bracket = True
            continue
        if token.startswith("("):
            inside_bracket = False
            continue
        if inside_bracket:
            continue

        # Found a quantity token
        if token.isdigit() or token in valid_quantities:
            quantity = token
            nomenclature_end_idx = i

            # Check if token before quantity is eff ref (single letter)
            if i > 2:
                prev_token = tokens[i - 1]
                if re.match(r"^[A-Z]$", prev_token):
                    eff_ref = prev_token
                    nomenclature_end_idx = i - 1

            break

    return quantity, eff_ref, nomenclature_end_idx


def parse_ipc_row(raw_row: str, figure_number: str = "UNKNOWN") -> dict:
    """
    Parses a single reconstructed IPC row into structured fields.

    Args:
        raw_row: reconstructed row string
        figure_number: figure number for this page

    Returns:
        Dictionary with parsed fields
    """
    tokens = raw_row.split()

    if len(tokens) < 2:
        return {}

    item_number = tokens[0]
    part_number = tokens[1]

    # Extract quantity smartly (skipping bracket notes)
    quantity, eff_ref, nomenclature_end_idx = extract_quantity_from_row(tokens)

    # Everything between part number and nomenclature_end_idx is nomenclature
    nomenclature_tokens = tokens[2:nomenclature_end_idx]
    nomenclature = " ".join(nomenclature_tokens)

    # Remove leading dots
    nomenclature = re.sub(r"^[.\s]+", "", nomenclature).strip()

    # Keep only main name before first bracket
    main_name = nomenclature.split("(")[0].strip()

    return {
        "figure": figure_number,
        "item_number": item_number,
        "part_number": part_number,
        "nomenclature": main_name,
        "eff_ref": eff_ref,
        "quantity": quantity
    }


def reconstruct_ipc_rows(text: str) -> list:
    """
    Takes raw extracted IPC page text and reconstructs
    broken table rows into complete single lines.
    Skips noise lines before reconstruction.
    """
    lines = text.split("\n")
    rows = []
    current_row = ""

    for line in lines:
        # Skip noise lines entirely
        if is_noise_line(line):
            continue

        if is_ipc_row_start(line):
            if current_row:
                rows.append(current_row.strip())
            current_row = line.strip()
        else:
            current_row += " " + line.strip()

    if current_row:
        rows.append(current_row.strip())

    return rows


def parse_ipc_document(pdf_path: str) -> dict:
    """
    Full pipeline: PDF → extract → reconstruct → parse
    """
    document = extract_text_from_pdf(pdf_path)
    all_parts = []

    for page in document["pages"]:
        page_text = page["text"]

        if not is_data_page(page_text):
            print(f"  Skipping page {page['page_number']} (not a data page)")
            continue

        figure_number = extract_figure_number(page_text)
        rows = reconstruct_ipc_rows(page_text)

        for raw_row in rows:
            parsed = parse_ipc_row(raw_row, figure_number)

            if parsed and parsed.get("part_number"):
                parsed["page_number"] = page["page_number"]
                parsed["source_file"] = document["file_name"]
                all_parts.append(parsed)

    return {
        "file_name": document["file_name"],
        "total_pages": document["total_pages"],
        "total_parts": len(all_parts),
        "parts": all_parts
    }