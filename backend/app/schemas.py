from pydantic import BaseModel, Field


class ScanRequest(BaseModel):
    url: str = Field(min_length=8, max_length=2048)
    max_pages: int = Field(default=8, ge=1, le=20)
    depth: int = Field(default=1, ge=0, le=3)


class ConvertRequest(ScanRequest):
    pass


class JobResponse(BaseModel):
    id: str
    status: str
    progress: int = 0
    message: str = ""
    original_url: str = ""
    title: str = ""
    pages_downloaded: int = 0
    assets_downloaded: int = 0
    archive_size: int = 0
    report: dict = Field(default_factory=dict)
    error: str = ""
