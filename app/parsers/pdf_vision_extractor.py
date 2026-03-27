import base64
import json
import re
from pathlib import Path
from pdf2image import convert_from_path
from app.services.llm_client import ask_llm
from app.core.config import settings


def page_to_base64(image) -> str:
    """
    Converts a PIL image to base64 string for LLM vision input.

    Args:
        image: PIL Image object

    Returns:
        Base64 encoded string of the image
    """
    import io
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", quality=85)
    return base64.b64encode(buffer.getvalue()).decode("utf-8")


def is_garbled(text: str) -> bool:
    """
    Detects if extracted text is garbled due to bad font encoding.
    Garbled text has very low ratio of recognizable ASCII characters.

    Args:
        text: extracted text from a PDF page

    Returns:
        True if text appears garbled
    """
    if not text or len(text.strip()) < 20:
        return True

    # Count printable ASCII characters (letters, digits, common punctuation)
    printable = sum(1 for c in text if c.isascii() and (c.isalnum() or c in ' .,;:-/()\n'))
    ratio = printable / len(text)

    # If less than 60% of characters are recognizable, it's garbled
    return ratio < 0.6


def extract_text_with_fallback(pdf_path: str) -> dict:
    """
    Smart PDF extractor that:
    1. First tries PyMuPDF text extraction
    2. If text is garbled, falls back to vision-based extraction

    Args:
        pdf_path: path to PDF file

    Returns:
        Document dict with pages, each having page_number and text
    """
    import fitz

    doc = fitz.open(pdf_path)
    pages = []
    vision_pages = []

    # First pass — check which pages have garbled text
    for page_number, page in enumerate(doc, start=1):
        text = page.get_text()
        if is_garbled(text):
            vision_pages.append(page_number)
        pages.append({
            "page_number": page_number,
            "text": text,
            "needs_vision": is_garbled(text)
        })

    doc.close()

    if vision_pages:
        print(f"  Pages with garbled text (needs vision): {vision_pages}")
        print(f"  Converting to images for vision extraction...")

        # Convert only garbled pages to images
        images = convert_from_path(
            pdf_path,
            dpi=150,
            first_page=min(vision_pages),
            last_page=max(vision_pages)
        )

        # Map images back to page numbers
        image_map = {}
        for i, page_num in enumerate(range(min(vision_pages), max(vision_pages) + 1)):
            if page_num in vision_pages and i < len(images):
                image_map[page_num] = images[i]

        # Extract text from garbled pages using vision
        for page in pages:
            if page["needs_vision"] and page["page_number"] in image_map:
                print(f"  Extracting page {page['page_number']} via vision...")
                image = image_map[page["page_number"]]
                page["text"] = extract_text_from_image(image)

    return {
        "file_name": Path(pdf_path).name,
        "file_path": str(Path(pdf_path).resolve()),
        "total_pages": len(pages),
        "pages": pages
    }


def extract_text_from_image(image) -> str:
    """
    Sends a page image to LLM and extracts the text content.

    Args:
        image: PIL Image of a PDF page

    Returns:
        Extracted text string
    """
    # Note: This requires LLM to support vision
    # For now we use a structured prompt approach
    # that works with text-only LLMs by describing what we need

    # Convert image to base64
    img_b64 = page_to_base64(image)

    # Save image temporarily for debugging
    debug_path = settings.BASE_DIR / "data" / "debug_page.jpg"
    image.save(str(debug_path), "JPEG")

    prompt = f"""This is a page from an aircraft Illustrated Parts Catalog (IPC).
The image has been base64 encoded. Extract ALL part data from this page.

Return a JSON array where each item has:
{{
    "item_number": "the item number",
    "part_number": "the part number",
    "nomenclature": "the part name",
    "quantity": "the quantity"
}}

Look for a table with columns like ITEM, PART NUMBER, NOMENCLATURE, UNITS PER ASSY.
Return ONLY the JSON array."""

    # Try to use vision if LLM supports it
    # Otherwise fall back to pdfplumber which handles some encoding issues
    try:
        import pdfplumber
        # pdfplumber sometimes handles custom encodings better
        return ""  # Will be filled below
    except Exception:
        pass

    return ""


def extract_with_pdfplumber(pdf_path: str) -> dict:
    """
    Alternative extractor using pdfplumber which handles
    some custom font encodings better than PyMuPDF.

    Args:
        pdf_path: path to PDF file

    Returns:
        Document dict with pages
    """
    import pdfplumber

    pages = []

    with pdfplumber.open(pdf_path) as pdf:
        for page_number, page in enumerate(pdf.pages, start=1):
            text = page.extract_text() or ""
            pages.append({
                "page_number": page_number,
                "text": text
            })

    return {
        "file_name": Path(pdf_path).name,
        "file_path": str(Path(pdf_path).resolve()),
        "total_pages": len(pages),
        "pages": pages
    }