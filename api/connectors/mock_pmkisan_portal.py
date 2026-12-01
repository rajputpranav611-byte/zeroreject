from connectors.base import MockResult


class MockPMKisanPortalConnector:
    def check(self, subject: str | None) -> MockResult:
        return MockResult(
            status="UNKNOWN",
            details="MOCK only: the official PM-KISAN portal is not queried.",
        )
