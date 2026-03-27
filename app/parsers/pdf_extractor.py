import fitz
from pathlib import Path


def is_garbled(text: str) -> bool:
    """
    Detects if extracted text is garbled due to bad font encoding.

    Args:
        text: extracted text

    Returns:
        True if text appears garbled
    """
    if not text or len(text.strip()) < 20:
        return True

    printable = sum(
        1 for c in text
        if c.isascii() and (c.isalnum() or c in ' .,;:-/()\n')
    )
    ratio = printable / len(text)
    return ratio < 0.6


def extract_text_from_pdf(pdf_path: str) -> dict:
    """
    Opens a PDF and extracts text from all pages.
    Automatically detects garbled pages and tries pdfplumber as fallback.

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

    # If any page is garbled, retry with pdfplumber
    if has_garbled:
        print(f"  Detected garbled text — retrying with pdfplumber...")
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

            # Use pdfplumber results for garbled pages
            for i, page in enumerate(pages):
                if is_garbled(page["text"]) and i < len(plumber_pages):
                    plumber_text = plumber_pages[i]["text"]
                    if not is_garbled(plumber_text):
                        print(f"  Page {page['page_number']}: pdfplumber extracted good text!")
                        page["text"] = plumber_text
                    else:
                        print(f"  Page {page['page_number']}: still garbled after pdfplumber")

        except ImportError:
            print("  pdfplumber not installed — install with: pip install pdfplumber")
        except Exception as e:
            print(f"  pdfplumber failed: {e}")

    return {
        "file_name": path.name,
        "file_path": str(path.resolve()),
        "total_pages": len(pages),
        "pages": pages
    }