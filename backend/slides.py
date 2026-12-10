import os
import re
import uuid
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

try:
    import pymupdf as fitz  # newer PyMuPDF
except ImportError:  # pragma: no cover
    import fitz  # older PyMuPDF

from database import SessionLocal
import models
from auth import get_current_user

router = APIRouter()

UPLOAD_DIR = os.path.abspath("uploads")
CACHE_DIR = os.path.abspath("slide_cache")

# Only plain PDF file names are accepted (no folders, no "..", no spaces)
SAFE_PDF_NAME = re.compile(r"^[A-Za-z0-9._-]+\.pdf$", re.IGNORECASE)

MAX_RENDER_WIDTH = 1400   # pixels
MAX_RENDER_HEIGHT = 2400  # pixels


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def resolve_pdf(filename: str) -> str:
    """Returns the full path of an uploaded PDF, or raises an error."""
    if not SAFE_PDF_NAME.match(filename) or ".." in filename:
        raise HTTPException(status_code=400, detail="Invalid PDF file name")
    path = os.path.abspath(os.path.join(UPLOAD_DIR, filename))
    if os.path.dirname(path) != UPLOAD_DIR or not os.path.isfile(path):
        raise HTTPException(status_code=404, detail="PDF not found")
    return path


@router.get("/slides/{filename}/info")
def slide_info(filename: str):
    """Number of pages and the size of each page of an uploaded PDF."""
    path = resolve_pdf(filename)
    try:
        with fitz.open(path) as doc:
            sizes = []
            for index in range(doc.page_count):
                rect = doc.load_page(index).rect
                sizes.append([round(rect.width, 1), round(rect.height, 1)])
    except Exception:
        raise HTTPException(status_code=400, detail="Could not read this PDF")
    return {"pages": len(sizes), "sizes": sizes}


@router.get("/slides/{filename}/page/{page_number}")
def slide_page(filename: str, page_number: int):
    """One page of a PDF as a PNG image. Pages are saved after the first time."""
    path = resolve_pdf(filename)
    cache_folder = os.path.join(CACHE_DIR, filename)
    cache_file = os.path.join(cache_folder, f"{page_number}.png")

    if not os.path.isfile(cache_file):
        try:
            with fitz.open(path) as doc:
                if page_number < 1 or page_number > doc.page_count:
                    raise HTTPException(status_code=404, detail="Page not found")
                page = doc.load_page(page_number - 1)
                width = max(page.rect.width, 1)
                height = max(page.rect.height, 1)
                zoom = min(MAX_RENDER_WIDTH / width, MAX_RENDER_HEIGHT / height)
                pixmap = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), alpha=False)

                os.makedirs(cache_folder, exist_ok=True)
                temp_file = f"{cache_file}.{uuid.uuid4().hex}.tmp"
                pixmap.save(temp_file, output="png")
                os.replace(temp_file, cache_file)
        except HTTPException:
            raise
        except Exception:
            raise HTTPException(status_code=400, detail="Could not draw this page")

    return FileResponse(
        cache_file,
        media_type="image/png",
        headers={"Cache-Control": "public, max-age=86400"},
    )


@router.get("/classes/{class_id}/documents")
def class_documents(
    class_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user)
):
    """PDFs this teacher has already uploaded to the class (for choosing slides)."""
    class_obj = db.query(models.Class).filter(models.Class.id == class_id).first()
    if not class_obj or class_obj.teacher_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized")

    topics = (
        db.query(models.Topic)
        .filter(models.Topic.class_id == class_id, models.Topic.file_path.isnot(None))
        .order_by(models.Topic.id.desc())
        .all()
    )

    documents = []
    seen = set()
    for topic in topics:
        name = os.path.basename((topic.file_path or "").replace("\\", "/"))
        if name in seen:
            continue
        if SAFE_PDF_NAME.match(name) and os.path.isfile(os.path.join(UPLOAD_DIR, name)):
            seen.add(name)
            documents.append({"topic_id": topic.id, "title": topic.title, "file": name})

    return {"documents": documents}