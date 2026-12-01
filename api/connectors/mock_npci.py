from connectors.base import MockResult


class MockNPCIConnector:
    def check(self, subject: str | None) -> MockResult:
        return MockResult(
            status="UNKNOWN",
            details="MOCK only: official NPCI mapper is not queried.",
        )
