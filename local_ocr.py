"""Recognize text on scanned PDF pages using local ONNX models."""

from threading import Lock

_OCR_LOCK = Lock()
_ENGINE = None
MAX_OCR_PAGES = 16


def recognize_pdf_pages(data, pages):
    global _ENGINE
    if len(pages) > MAX_OCR_PAGES:
        raise ValueError(f"OCR supports up to {MAX_OCR_PAGES} scanned pages per upload. Split this PDF into smaller files.")
    try:
        import pypdfium2
        from rapidocr_onnxruntime import RapidOCR
    except ImportError as error:
        raise ValueError("Install Ultron's requirements to enable scanned PDF OCR.") from error
    results = {}
    with _OCR_LOCK:
        if _ENGINE is None:
            _ENGINE = RapidOCR()
        document = pypdfium2.PdfDocument(data)
        try:
            for index in pages:
                page = document[index]
                try:
                    width, height = page.get_size()
                    bitmap = page.render(scale=min(2.2, 1900 / max(width, height)), rev_byteorder=True)
                    try:
                        rows, _ = _ENGINE(bitmap.to_numpy().copy())
                        results[index] = "\n".join(row[1] for row in rows or [])
                    finally:
                        bitmap.close()
                finally:
                    page.close()
        finally:
            document.close()
    return results
