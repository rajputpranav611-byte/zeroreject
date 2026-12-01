from typing import Protocol

from pydantic import BaseModel


class MockResult(BaseModel):
    status: str
    source: str = "MOCK"
    details: str


class NPCIConnector(Protocol):
    def check(self, subject: str | None) -> MockResult: ...


class PMKisanPortalConnector(Protocol):
    def check(self, subject: str | None) -> MockResult: ...


class FarmerRegistryConnector(Protocol):
    def check(self, subject: str | None) -> MockResult: ...
