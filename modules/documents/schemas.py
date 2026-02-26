from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel


class IndexingStatus(str, Enum):
    pending = "pending"
    processing = "processing"
    indexed = "indexed"
    failed = "failed"


class DocumentCreate(BaseModel):
    filename: str
    content_type: Optional[str]
    size: Optional[int]


class DocumentOut(BaseModel):
    id: int
    owner_id: int
    filename: str
    content_type: Optional[str]
    s3_key: Optional[str]
    size: Optional[int]
    indexing_status: IndexingStatus
    created_at: datetime
    updated_at: datetime

    class Config:
        orm_mode = True


class UploadProgressOut(BaseModel):
    upload_id: str
    bytes_received: int
    total_bytes: Optional[int]
    updated_at: datetime

    class Config:
        orm_mode = True


class JobOut(BaseModel):
    job_id: str
    document_id: Optional[int]
    task_type: str
    status: str
    attempts: int
    error: Optional[str]
    created_at: datetime
    updated_at: datetime

    class Config:
        orm_mode = True
