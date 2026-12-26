"""JSON API for files that serve as sources."""

from fastapi import APIRouter, UploadFile, status

from app.schemas.files import FileResponse
from app.services.files import FileServiceDependency

router = APIRouter(prefix="/api/files", tags=["Files"])


@router.post("", status_code=status.HTTP_201_CREATED, response_model=FileResponse)
async def upload_file(file: UploadFile, service: FileServiceDependency) -> object:
    """Upload a PDF, text, Markdown or HTML file, then pass its ID when you start a run."""
    return await service.save(file)
 