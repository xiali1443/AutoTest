"""Versioned assertion identity for durable snapshots and evidence comparison.

This identifies the registered check and its simulation semantics, not the
observed outcome or the conditions of a particular execution. Source-only
deployment is expected: missing source/DBC must fail closed rather than
inventing an identity.
"""
from __future__ import annotations

import ast
from functools import lru_cache
import hashlib
import inspect
import json
from pathlib import Path
from textwrap import dedent
from typing import Any, Callable

from . import simulator

IDENTITY_SCHEME = "autotest.assertion.v1"
ENGINE_SEMANTICS_VERSION = "1"
# Increment this if the observation / expected-value comparison rule changes.
ASSERTION_EVALUATOR_VERSION = "1"


def _sha256_json(value: Any) -> str:
    canonical = json.dumps(value, ensure_ascii=False, sort_keys=True,
                           separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class _RemoveDocstrings(ast.NodeTransformer):
    """Exclude incidental prose, line numbers, and source formatting."""

    def _strip(self, node):
        self.generic_visit(node)
        if (node.body and isinstance(node.body[0], ast.Expr)
                and isinstance(node.body[0].value, ast.Constant)
                and isinstance(node.body[0].value.value, str)):
            node.body.pop(0)
        return node

    visit_Module = _strip
    visit_ClassDef = _strip
    visit_FunctionDef = _strip
    visit_AsyncFunctionDef = _strip


def _source_shape(obj: Callable, *, registered_case: bool = False) -> str:
    tree = ast.parse(dedent(inspect.getsource(obj)))
    # Registration holds display labels, priority, steps, and expected values.
    # Those values are either not executable or already represented canonically below.
    if registered_case:
        if not tree.body or not isinstance(tree.body[0], (ast.FunctionDef, ast.AsyncFunctionDef)):
            raise RuntimeError("Registered observation must be a named source function")
        tree.body[0].decorator_list = []
    tree = _RemoveDocstrings().visit(tree)
    return ast.dump(tree, annotate_fields=True, include_attributes=False)


@lru_cache(maxsize=1)
def simulator_fingerprint() -> str:
    """A conservative digest of authored executable simulator/DBC semantics.

    Python text reads normalize native line endings, and AST shape does not
    include source positions or comments. UUID channels, paths, and clocks
    observed during execution never enter the digest.
    """
    dbc = (Path(simulator.__file__).parent / "data" / "virtual_vehicle.dbc").read_text(encoding="utf-8")
    return _sha256_json({
        "engine_semantics_version": ENGINE_SEMANTICS_VERSION,
        "vehicle_state": _source_shape(simulator.VehicleState),
        "virtual_vehicle": _source_shape(simulator.VirtualVehicle),
        "fault_validation": _source_shape(simulator.validate_fault),
        "dbc_loader": _source_shape(simulator._dbc),
        "dbc_text": dbc,
        "doors": simulator.DOORS,
        "fault_ids": sorted(simulator.FAULTS),
        "virtual_epoch": simulator.SIM_EPOCH.isoformat(),
    })


@lru_cache(maxsize=256)
def _observation_fingerprint(observe: Callable) -> str:
    return _sha256_json(_source_shape(observe, registered_case=True))


def assertion_revision(
    script_ref: str,
    assertion_version: str,
    expected: Any,
    observe: Callable,
    *,
    engine_semantics_version: str = ENGINE_SEMANTICS_VERSION,
    evaluator_version: str = ASSERTION_EVALUATOR_VERSION,
) -> str:
    """Stable SHA-256 for the case definition and the assertion comparison rule.

    Expected is the actual registered assertion value (not editable business
    case text). JSON types are retained even where Python equality may be lenient.
    Fault injection, seed, device, display name, and run ID are run conditions
    or metadata, not assertion identity.
    """
    return _sha256_json({
        "scheme": IDENTITY_SCHEME,
        "script_ref": script_ref,
        "assertion_version": assertion_version,
        "engine_semantics_version": engine_semantics_version,
        "evaluator_version": evaluator_version,
        "expected": expected,
        "observation": _observation_fingerprint(observe),
        "simulator": simulator_fingerprint(),
    })
