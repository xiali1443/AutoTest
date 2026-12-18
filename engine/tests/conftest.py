import pytest
from engine import TestEngine, VirtualVehicle


@pytest.fixture
def vehicle():
    with VirtualVehicle(seed=42, device_id="virtual-test") as simulator:
        yield simulator


@pytest.fixture
def engine():
    with TestEngine(seed=42, device_id="virtual-test") as runner:
        yield runner
