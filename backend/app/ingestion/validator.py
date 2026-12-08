import csv
import hashlib
import io
import zipfile
from dataclasses import dataclass
from pathlib import Path

ALLOWED_FILE_TYPES = {
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "txt": "text/plain",
    "md": "text/markdown",
    "markdown": "text/markdown",
    "csv": "text/csv",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}


@dataclass
class ValidatedUpload:
    file_type: str
    mime_type: str
    size_bytes: int
    sha256_hash: str


class FileValidationError(ValueError):
    """Raised when an uploaded file fails extension, size, or content signature checks."""


def validate_upload(filename: str, content: bytes, max_size_mb: int = 25) -> ValidatedUpload:
    if not content:
        raise FileValidationError("Uploaded file is empty.")

    size_bytes = len(content)
    if size_bytes > max_size_mb * 1024 * 1024:
        raise FileValidationError(f"File exceeds maximum allowed size of {max_size_mb} MB.")

    ext = Path(filename).suffix.lower().lstrip(".")
    if ext not in ALLOWED_FILE_TYPES:
        raise FileValidationError(
            f"Unsupported file type '.{ext}'. Allowed types: PDF, DOCX, TXT, MD, CSV, XLSX."
        )

    # Reject obvious executable signatures regardless of extension
    if content[:2] in (b"MZ", b"#!") or content[:4] == b"\x7fELF":
        raise FileValidationError("Executable or script payloads are not permitted.")

    if ext == "pdf":
        if not content[:1024].lstrip().startswith(b"%PDF-"):
            raise FileValidationError("Invalid PDF signature: file content does not match PDF format.")

    elif ext in ("docx", "xlsx"):
        if not content.startswith(b"PK\x03\x04"):
            raise FileValidationError(f"Invalid {ext.upper()} container signature.")
        try:
            with zipfile.ZipFile(io.BytesIO(content)) as zf:
                names = set(zf.namelist())
        except zipfile.BadZipFile as exc:
            raise FileValidationError(f"Corrupted {ext.upper()} archive.") from exc

        if ext == "docx" and "word/document.xml" not in names:
            raise FileValidationError("Archive is not a valid DOCX document (missing word/document.xml).")
        if ext == "xlsx" and not any(n.startswith("xl/workbook") for n in names):
            raise FileValidationError("Archive is not a valid XLSX spreadsheet (missing xl/workbook).")

    elif ext in ("txt", "csv", "md", "markdown"):
        if b"\x00" in content[:4096]:
            raise FileValidationError(f"Binary null bytes detected in {ext.upper()} upload.")
        try:
            decoded = content.decode("utf-8")
        except UnicodeDecodeError:
            try:
                decoded = content.decode("latin-1")
            except UnicodeDecodeError as exc:
                raise FileValidationError("Text file could not be decoded safely.") from exc

        if ext == "csv":
            sample = decoded[:4096]
            try:
                rows = list(csv.reader(io.StringIO(sample)))
                if not rows:
                    raise FileValidationError("CSV file contains no readable rows.")
            except csv.Error as exc:
                raise FileValidationError("Malformed CSV structure.") from exc

    normalized_ext = "md" if ext == "markdown" else ext
    sha256_hash = hashlib.sha256(content).hexdigest()
    return ValidatedUpload(
        file_type=normalized_ext,
        mime_type=ALLOWED_FILE_TYPES[normalized_ext],
        size_bytes=size_bytes,
        sha256_hash=sha256_hash,
    )
