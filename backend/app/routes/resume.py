
from io import BytesIO
from xml.etree import ElementTree
from zipfile import ZipFile, BadZipFile

from pypdf import PdfReader
from fastapi import APIRouter, UploadFile, File, HTTPException


router = APIRouter(
    prefix="/api/resumes",
    tags=["Resume"]
)


# --------------------------------------------------
# SECURITY LIMITS
# --------------------------------------------------

MAX_FILE_SIZE = 10 * 1024 * 1024
MAX_TEXT_LENGTH = 200_000
MAX_PDF_PAGES = 50
MAX_DOCX_UNCOMPRESSED = 30 * 1024 * 1024
MAX_DOCX_FILES = 2000


# --------------------------------------------------
# FILE VALIDATION
# --------------------------------------------------

async def read_and_validate(file: UploadFile):

    filename = file.filename or ""

    extension = (
        filename.rsplit(".", 1)[-1].lower()
        if "." in filename else ""
    )

    if extension not in {"pdf", "docx", "txt"}:
        raise HTTPException(
            status_code=400,
            detail="Only PDF, DOCX and TXT files are supported"
        )

    content = bytearray()

    while True:

        chunk = await file.read(64 * 1024)

        if not chunk:
            break

        content.extend(chunk)

        if len(content) > MAX_FILE_SIZE:
            raise HTTPException(
                status_code=413,
                detail="Maximum file size is 10 MB"
            )

    data = bytes(content)

    if not data:
        raise HTTPException(
            status_code=400,
            detail="Uploaded file is empty"
        )

    # PDF validation
    if extension == "pdf":

        if not data.startswith(b"%PDF-"):
            raise HTTPException(
                status_code=400,
                detail="Invalid PDF file signature"
            )

    # DOCX validation
    elif extension == "docx":

        try:

            with ZipFile(BytesIO(data)) as archive:

                files = archive.infolist()
                names = {item.filename for item in files}

                total_size = sum(
                    item.file_size for item in files
                )

                if len(files) > MAX_DOCX_FILES:
                    raise HTTPException(
                        status_code=400,
                        detail="DOCX contains too many files"
                    )

                if total_size > MAX_DOCX_UNCOMPRESSED:
                    raise HTTPException(
                        status_code=413,
                        detail="DOCX expanded size exceeds limit"
                    )

                if "word/document.xml" not in names:
                    raise HTTPException(
                        status_code=400,
                        detail="Invalid DOCX structure"
                    )

                if any(
                    "vbaproject" in name.lower()
                    for name in names
                ):
                    raise HTTPException(
                        status_code=400,
                        detail="Macro-enabled documents are not supported"
                    )

                if archive.testzip() is not None:
                    raise HTTPException(
                        status_code=400,
                        detail="Corrupted DOCX document"
                    )

        except BadZipFile:

            raise HTTPException(
                status_code=400,
                detail="Invalid DOCX file"
            )

    # TXT validation
    elif extension == "txt":

        try:
            data.decode("utf-8-sig")

        except UnicodeDecodeError:

            raise HTTPException(
                status_code=400,
                detail="TXT must use UTF-8 encoding"
            )

    return data, extension


# --------------------------------------------------
# PDF TEXT EXTRACTION
# --------------------------------------------------

def extract_pdf_text(data: bytes) -> str:

    try:

        pdf_stream = BytesIO(data)

        reader = PdfReader(
            pdf_stream,
            strict=False
        )

        # Check encryption
        if reader.is_encrypted:

            raise HTTPException(
                status_code=400,
                detail="Password-protected PDFs are not supported"
            )

        # Check page count
        if len(reader.pages) > MAX_PDF_PAGES:

            raise HTTPException(
                status_code=400,
                detail="PDF cannot exceed 50 pages"
            )

        text_parts = []

        for page in reader.pages:

            page_text = page.extract_text() or ""

            text_parts.append(page_text)

        extracted_text = "\n".join(text_parts)

        return extracted_text

    except HTTPException:
        raise

    except Exception as exc:

        raise HTTPException(
            status_code=400,
            detail=f"Unable to read PDF document: {type(exc).__name__}"
        ) from exc


# --------------------------------------------------
# DOCX TEXT EXTRACTION
# --------------------------------------------------

def extract_docx_text(data: bytes) -> str:

    try:

        with ZipFile(BytesIO(data)) as archive:

            xml_content = archive.read(
                "word/document.xml"
            )

        root = ElementTree.fromstring(xml_content)

        namespace = (
            "{http://schemas.openxmlformats.org/"
            "wordprocessingml/2006/main}"
        )

        body = root.find(f"{namespace}body")

        parts = []

        if body is not None:

            for element in body:

                # Paragraph extraction
                if element.tag == f"{namespace}p":

                    paragraph = "".join(
                        node.text or ""
                        for node in element.iter(
                            f"{namespace}t"
                        )
                    )

                    parts.append(paragraph)

                # Table extraction
                elif element.tag == f"{namespace}tbl":

                    for row in element.findall(
                        f"{namespace}tr"
                    ):

                        cells = []

                        for cell in row.findall(
                            f"{namespace}tc"
                        ):

                            cell_text = "".join(
                                node.text or ""
                                for node in cell.iter(
                                    f"{namespace}t"
                                )
                            )

                            cells.append(cell_text)

                        parts.append(" | ".join(cells))

        return "\n".join(parts)

    except Exception as exc:

        raise HTTPException(
            status_code=400,
            detail=f"Unable to read DOCX document: {type(exc).__name__}"
        ) from exc


# --------------------------------------------------
# MAIN TEXT EXTRACTION
# --------------------------------------------------

def extract_text(data: bytes, extension: str) -> str:

    if extension == "pdf":

        text = extract_pdf_text(data)

    elif extension == "docx":

        text = extract_docx_text(data)

    elif extension == "txt":

        text = data.decode("utf-8-sig")

    else:

        raise HTTPException(
            status_code=400,
            detail="Unsupported file type"
        )

    text = text.strip()

    if not text:

        raise HTTPException(
            status_code=422,
            detail=(
                "No readable text found. "
                "Scanned PDFs may require OCR."
            )
        )

    if len(text) > MAX_TEXT_LENGTH:

        raise HTTPException(
            status_code=413,
            detail="Extracted text exceeds the allowed limit"
        )

    return text


# --------------------------------------------------
# RESUME UPLOAD API
# --------------------------------------------------

@router.post("/parse")
async def parse_resume(
    file: UploadFile = File(...)
):

    try:

        data, extension = await read_and_validate(file)

        extracted_text = extract_text(
            data,
            extension
        )

        return {
            "success": True,
            "filename": file.filename,
            "file_type": extension,
            "text_length": len(extracted_text),
            "extracted_text": extracted_text
        }

    finally:

        await file.close()
