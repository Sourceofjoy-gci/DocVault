"""OCR service boundary."""


async def extract_text(file_name: str, mime_type: str, data: bytes) -> str:
    """Extract text from a file.

    The current implementation handles text-like files directly and leaves
    binary OCR engines behind this boundary for later deployment.
    """
    if mime_type.startswith("text/"):
        return data.decode("utf-8", errors="ignore")
    return ""
