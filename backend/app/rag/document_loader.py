from pathlib import Path

from pypdf import PdfReader

from .config import MAX_DOCUMENT_SIZE_MB


SUPPORTED_EXTENSIONS = {".pdf", ".txt", ".md"}


class DocumentLoadError(Exception):
    """Raised when a document cannot be loaded."""


def load_document(file_path: str | Path) -> dict:
    path = Path(file_path)

    if not path.exists() or not path.is_file():
        raise DocumentLoadError("The specified document does not exist.")

    if path.suffix.lower() not in SUPPORTED_EXTENSIONS:
        raise DocumentLoadError(
            f"Unsupported file type: {path.suffix}. "
            "Supported types are PDF, TXT and Markdown."
        )

    max_bytes = MAX_DOCUMENT_SIZE_MB * 1024 * 1024

    if path.stat().st_size > max_bytes:
        raise DocumentLoadError(
            f"Document exceeds the {MAX_DOCUMENT_SIZE_MB} MB size limit."
        )

    try:
        if path.suffix.lower() == ".pdf":
            reader = PdfReader(str(path))

            if reader.is_encrypted:
                try:
                    reader.decrypt("")
                except Exception as exc:
                    raise DocumentLoadError(
                        "The PDF is encrypted and cannot be read."
                    ) from exc

            pages = []

            for page in reader.pages:
                pages.append(page.extract_text() or "")

            text = "\n\n".join(pages)

        else:
            text = path.read_text(encoding="utf-8", errors="replace")

    except DocumentLoadError:
        raise
    except Exception as exc:
        raise DocumentLoadError(
            f"Failed to read document: {exc}"
        ) from exc

    text = text.strip()

    if not text:
        raise DocumentLoadError("The document contains no extractable text.")

    return {
        "text": text,
        "metadata": {
            "source": path.name,
            "file_path": str(path.resolve()),
            "file_type": path.suffix.lower(),
        },
    }
