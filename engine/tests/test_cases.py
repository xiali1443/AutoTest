import pytest
from engine import list_cases
from engine.cases import get_case


@pytest.mark.parametrize("case", list_cases(), ids=lambda c: c["id"])
def test_registered_assertion(case, vehicle):
    """Exercise every registered scenario using an independent Pytest fixture."""
    definition = get_case(case["id"])
    assert definition.observe(vehicle) == definition.expected


def test_catalog_unique_and_self_contained():
    catalog = list_cases()
    assert len(catalog) >= 30
    assert len({c["id"] for c in catalog}) == len(catalog)
    assert all(c["id"] == c["script_ref"] and c["steps"] for c in catalog)
