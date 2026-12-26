"""Filesystem Module: modelli e funzioni CRUD sicure di file/cartelle."""


from pydantic import BaseModel


class FolderRenameRequest(BaseModel):
    path: str
    new_name: str


class FolderDeleteRequest(BaseModel):
    path: str


class FileCreateRequest(BaseModel):
    folder: str = ""
    filename: str
    content: str = ""


class FolderCreateRequest(BaseModel):
    parent: str = ""
    name: str


class FileRenameRequest(BaseModel):
    path: str
    new_name: str


class FileDeleteRequest(BaseModel):
    path: str
