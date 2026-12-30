"""Use cases: store uploaded files until a run uses them."""

from datetime import UTC, datetime, timedelta
from pathlib import PurePath
from typing import Annotated

from fastapi import Depends
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.datastructures import UploadFile

from app.database.models.files import UploadedFile
from app.database.session import SessionDependency

MAX_FILE_BYTES = 15_000_000
_CONTENT_TYPE_BY_SUFFIX = {
    ".pdf": "application/pdf",
    ".txt": "text/plain",
    ".md": "text/plain",
    ".html": "text/html",
}


class FileRejectedError(Exception):
    """The file is too large, empty or of an unsupported type."""


class FileService:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def save(self, upload: UploadFile) -> UploadedFile:
        name = PurePath(upload.filename or "").name[:255]
        content_type = _CONTENT_TYPE_BY_SUFFIX.get(PurePath(name).suffix.lower())
        if content_type is None:
            raise FileRejectedError("Upload PDF, text, Markdown or HTML files.")
        # One byte past the limit is enough to know that the file is too large.
        content = await upload.read(MAX_FILE_BYTES + 1)
        if len(content) > MAX_FILE_BYTES:
            raise FileRejectedError(f"{name} is larger than {MAX_FILE_BYTES // 1_000_000} MB.")
        if not content:
            raise FileRejectedError(f"{name} is empty.")
        file = UploadedFile(name=name, content_type=content_type, content=content)
        self._session.add(file)
        await self._session.commit()
        return file

    async def delete_unused(self) -> None:
        await self._session.execute(
            delete(UploadedFile).where(
                UploadedFile.run_id.is_(None),
                UploadedFile.created_at < datetime.now(UTC) - timedelta(days=1),
            )
        )
        await self._session.commit()


def get_file_service(session: SessionDependency) -> FileService:
    return FileService(session)


FileServiceDependency = Annotated[FileService, Depends(get_file_service)]
 