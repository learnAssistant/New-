from pydantic import BaseModel, ConfigDict, Field


class FolderInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    label: str = Field(min_length=1, max_length=100)
    path: str = Field(min_length=1, max_length=4096)


class RevokeInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_version: int = Field(ge=1)


class FolderRead(BaseModel):
    id: int
    label: str
    path: str
    active: bool
    version: int


class FolderList(BaseModel):
    items: list[FolderRead]


class FolderRevoked(BaseModel):
    id: int
    active: bool
    version: int


class FileEntry(BaseModel):
    name: str
    kind: str
    size: int | None


class EntryList(BaseModel):
    path: str
    items: list[FileEntry]
    total: int


class TextPreview(BaseModel):
    path: str
    content: str
