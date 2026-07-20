import pypdf

_converter = None

def parse_resume(file_path: str) -> str:
    """
    Parses a PDF resume using Docling (returning structured Markdown),
    falling back to pypdf (raw text) if Docling fails or is unavailable.
    """
    global _converter

    # Try using Docling first for high-fidelity structured Markdown output
    try:
        if _converter is None:
            print("[Parser] Initializing Docling DocumentConverter...")
            from docling.document_converter import DocumentConverter
            _converter = DocumentConverter()

        print(f"[Parser] Parsing resume using Docling: {file_path}")
        result = _converter.convert(file_path)
        text = result.document.export_to_markdown()
        if text and len(text.strip()) > 0:
            return text
    except Exception as docling_exc:
        print(f"[Parser] Docling failed: {docling_exc}. Falling back to pypdf.")

    # Fallback to pypdf
    try:
        print(f"[Parser] Parsing resume using pypdf fallback: {file_path}")
        reader = pypdf.PdfReader(file_path)
        text = ""
        for page in reader.pages:
            page_text = page.extract_text()
            if page_text:
                text += page_text + "\n"
        return text
    except Exception as e:
        print(f"Error parsing resume via pypdf fallback: {e}")
        raise e


