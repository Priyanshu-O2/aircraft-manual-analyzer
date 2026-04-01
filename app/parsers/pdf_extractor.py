import fitz
from pathlib import Path


def is_garbled(text: str) -> bool:
    """
    Detects if extracted text is garbled due to bad font encoding.
    Handles two cases:
    1. Raw byte garbage: )*+,-./))0123...
    2. CID sequences: (cid:5)(cid:12)(cid:7)...

    Args:
        text: extracted text

    Returns:
        True if text appears garbled
    """
    if not text or len(text.strip()) < 20:
        return True

    # Detect CID sequences — clear sign of unmapped font
    # If more than 10% of text is CID codes, it's garbled
    import re
    cid_matches = len(re.findall(r'\(cid:\d+\)', text))
    if cid_matches > 3:
        print(f"    Detected {cid_matches} CID sequences — garbled")
        return True

    printable = sum(
        1 for c in text
        if c.isascii() and (c.isalnum() or c in ' .,;:-/()\n')
    )
    ratio = printable / len(text)
    return ratio < 0.6


def extract_text_with_ocr(pdf_path: str, page_numbers: list) -> dict:
    """
    Converts specific PDF pages to images and runs OCR on them.
    Used as final fallback when both PyMuPDF and pdfplumber fail.

    Args:
        pdf_path: path to the PDF file
        page_numbers: list of 1-based page numbers to OCR

    Returns:
        Dictionary mapping page_number → extracted text
    """
    try:
        from pdf2image import convert_from_path
        import pytesseract
    except ImportError:
        print("  OCR packages not installed. Run: pip install pdf2image pytesseract pillow")
        return {}

    print(f"  Running OCR on pages: {page_numbers}")

    # Convert only the needed pages to images
    # DPI 300 gives good quality for OCR
    images = convert_from_path(
        pdf_path,
        dpi=300,
        first_page=min(page_numbers),
        last_page=max(page_numbers)
    )

    # Map images to page numbers
    results = {}
    for i, page_num in enumerate(range(min(page_numbers), max(page_numbers) + 1)):
        if page_num in page_numbers and i < len(images):
            image = images[i]

            # Run OCR — psm 6 assumes uniform block of text (good for tables)
            # lang eng for English text
            text = pytesseract.image_to_string(
                image,
                lang="eng",
                config="--psm 6"
            )

            print(f"  Page {page_num}: OCR extracted {len(text)} characters")
            results[page_num] = text

    return results


def extract_text_from_pdf(pdf_path: str) -> dict:
    """
    Opens a PDF and extracts text from all pages.
    Uses a 3-tier fallback strategy:
      1. PyMuPDF  (fastest, works for most PDFs)
      2. pdfplumber (handles some encoding issues)
      3. OCR via pytesseract (handles garbled/image PDFs)

    Args:
        pdf_path: Full path to the PDF file

    Returns:
        Dictionary with file metadata and pages list
    """
    path = Path(pdf_path)
    doc = fitz.open(pdf_path)

    pages = []
    has_garbled = False

    for page_number, page in enumerate(doc, start=1):
        text = page.get_text()
        if is_garbled(text):
            has_garbled = True
        pages.append({
            "page_number": page_number,
            "text": text
        })

    doc.close()

    # Tier 2 — pdfplumber fallback
    if has_garbled:
        print(f"  Detected garbled text — trying pdfplumber...")
        try:
            import pdfplumber

            plumber_pages = []
            with pdfplumber.open(pdf_path) as pdf:
                for page_number, page in enumerate(pdf.pages, start=1):
                    text = page.extract_text() or ""
                    plumber_pages.append({
                        "page_number": page_number,
                        "text": text
                    })

            # Replace garbled pages with pdfplumber output
            still_garbled = []
            for i, page in enumerate(pages):
                if is_garbled(page["text"]) and i < len(plumber_pages):
                    plumber_text = plumber_pages[i]["text"]
                    if not is_garbled(plumber_text):
                        print(f"  Page {page['page_number']}: pdfplumber succeeded!")
                        page["text"] = plumber_text
                    else:
                        print(f"  Page {page['page_number']}: pdfplumber also garbled — queuing for OCR")
                        still_garbled.append(page["page_number"])

        except ImportError:
            print("  pdfplumber not installed")
            still_garbled = [p["page_number"] for p in pages if is_garbled(p["text"])]
        except Exception as e:
            print(f"  pdfplumber failed: {e}")
            still_garbled = [p["page_number"] for p in pages if is_garbled(p["text"])]

        # Tier 3 — OCR fallback for pages still garbled
        if still_garbled:
            print(f"  Falling back to OCR for pages: {still_garbled}")
            ocr_results = extract_text_with_ocr(pdf_path, still_garbled)

            for page in pages:
                if page["page_number"] in ocr_results:
                    ocr_text = ocr_results[page["page_number"]]
                    if not is_garbled(ocr_text):
                        print(f"  Page {page['page_number']}: OCR succeeded!")
                        page["text"] = ocr_text
                    else:
                        print(f"  Page {page['page_number']}: OCR also failed — page will be skipped")

    return {
        "file_name": path.name,
        "file_path": str(path.resolve()),
        "total_pages": len(pages),
        "pages": pages
    }