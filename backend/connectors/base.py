from abc import abstractmethod
from contextlib import AbstractContextManager
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field

Kind = Literal["sqlite", "postgresql", "mysql", "mssql", "mongodb", "firestore"]


class ConnectionSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=False)
    kind: Kind
    name: str = Field(min_length=1, max_length=100)
    path: str = Field(default="", max_length=500)
    host: str = Field(default="", max_length=100)
    port: int = Field(default=5432, ge=1, le=65535)
    database: str = Field(default="", max_length=128)
    username: str = Field(default="", max_length=200)
    password: str = Field(default="", max_length=1024, repr=False)


class BaseConnector(AbstractContextManager):
    def __init__(self, spec):
        self.spec = spec

    def __enter__(self):
        try:
            self.connect()
            return self
        except Exception:
            self.disconnect()
            raise

    def __exit__(self, *args):
        self.disconnect()

    @abstractmethod
    def connect(self): ...

    @abstractmethod
    def test(self): ...

    @abstractmethod
    def tables(self): ...

    @abstractmethod
    def describe(self, name): ...

    @abstractmethod
    def fetch(self, name, limit, offset): ...

    @abstractmethod
    def disconnect(self): ...

    def schema(self):
        return {name: self.describe(name) for name in self.tables()}
