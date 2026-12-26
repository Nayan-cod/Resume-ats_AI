import os
import pypdf

_converter = None


def _should_use_docling() -> bool:
    """
    Use Docling locally for layout-rich Markdown, but default to lightweight pypdf
    on Render free tier where PyTorch/RapidOCR models can exceed 512 MB RAM (OOM/502).
    Set USE_DOCLING=true in env to force Docling in production.
    """
    flag = os.getenv("USE_DOCLING", "").strip().lower()
    if flag in ("true", "1", "yes"):
        return True
    if flag in ("false", "0", "no"):
        return False
    return os.getenv("RENDER") != "true"


def parse_resume(file_path: str) -> str:
    """
    Parses a PDF resume using Docling (returning structured Markdown),
    falling back to pypdf (raw text) if Docling is disabled, fails, or is unavailable.
    """
    global _converter

    # Try using Docling first when enabled
    if _should_use_docling():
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
    else:
        print(f"[Parser] Using lightweight pypdf parser (RENDER/low-RAM mode): {file_path}")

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


