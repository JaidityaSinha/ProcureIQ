import pymupdf as fitz

def extract_pdf_content(file_bytes: bytes) -> dict:
    """
    Extract text from a PDF while preserving page boundaries.
    """

    pages = []

    with fitz.open(stream=file_bytes, filetype="pdf") as document:

        if document.needs_pass:
            raise ValueError("Password-protected PDFs are not supported.")

        for page_number, page in enumerate(document, start=1):

            text = page.get_text("text").strip()

            pages.append({
                "page_number": page_number,
                "text": text,
                "has_text": bool(text)
            })

    total_pages = len(pages)

    pages_with_text = sum(
        1 for page in pages if page["has_text"]
    )

    return {
        "total_pages": total_pages,
        "pages_with_text": pages_with_text,
        "pages_without_text": total_pages - pages_with_text,
        "pages": pages
    }
