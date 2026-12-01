from connectors.base import MockResult


class MockFarmerRegistryConnector:
    def check(self, subject: str | None) -> MockResult:
        return MockResult(
            status="UNKNOWN",
            details="MOCK only: the Gujarat Farmer Registry is not queried.",
        )
