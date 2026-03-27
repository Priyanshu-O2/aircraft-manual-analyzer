import fitz
from pathlib import Path

def extract_text_from_pdf(pdf_path: str) -> str:
    """
    Open a PDF file and extract the text from all pages.

    Args:
        pdf_path: Path to the PDF file

    Returns:
        A dictionary with:
            - file_name: name of the PDF file
            - file_path: full path to the PDF file
            - total_pages: total number of pages
            - pages: list of dicts, one per page
                     each with page_number and text
    """

    path = Path(pdf_path)

    doc = fitz.open(pdf_path)

    pages = []
    for page_number, page in enumerate(doc, start=1):
        text = page.get_text()
        pages.append({
            "page_number": page_number,
            "text": text
        })

    doc.close()


    return {
        "file_name": path.name,
        "file_path": str(path.resolve()),
        "total_pages": len(pages),
        "pages": pages
    }