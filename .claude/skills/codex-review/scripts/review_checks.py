"""Small, evidence-bound checks; these are not an independent Codex review.

Checks select extracted blocks, never compare unrelated numbers automatically.
An ambiguous/missing observation is UNVERIFIED, not a successful comparison.
"""
from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP


NUMBER = r"[-+−]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?(?:[eE][-+]?\d+)?"


def decimal(value):
    return Decimal(str(value).replace(",", "").replace("−", "-").strip())


def observation(bundle, spec):
    """Resolve exactly one block and exactly one value, retaining the evidence."""
    docs = [d for d in bundle["documents"] if d["id"] == spec["document"]]
    if len(docs) != 1:
        raise ValueError(f"unknown document: {spec['document']}")
    blocks = docs[0]["blocks"]
    if "locator" in spec:
        blocks = [b for b in blocks if b["locator"] == spec["locator"]]
    if "contains" in spec:
        blocks = [b for b in blocks if spec["contains"] in b["text"]]
    if len(blocks) != 1:
        raise ValueError(f"selector matched {len(blocks)} blocks, expected exactly one")
    block = blocks[0]
    pattern = spec.get("pattern", NUMBER)
    matches = list(re.finditer(pattern, block["text"], re.MULTILINE))
    occurrence = spec.get("occurrence")
    if occurrence is None and len(matches) != 1:
        raise ValueError(f"value pattern matched {len(matches)} values, expected exactly one")
    index = 0 if occurrence is None else int(occurrence) - 1
    if index < 0 or index >= len(matches):
        raise ValueError("value occurrence is out of range")
    match = matches[index]
    value = match.groupdict().get("value")
    if value is None:
        value = match.group(1) if match.lastindex else match.group(0)
    return {
        "value": decimal(value), "display": value,
        "basis": spec.get("basis"), "unit": spec.get("unit"),
        "evidence": {"document_id": spec["document"], "locator": block["locator"],
                     "asset_id": None, "quote": block["text"][:1200]},
    }


def same_value(left, right, rule):
    if left["unit"] != right["unit"] or left["basis"] != right["basis"]:
        raise ValueError("unit or analytical basis differs; normalize explicitly before comparison")
    a, b = left["value"], right["value"]
    tolerance = decimal(rule.get("absolute_tolerance", "0"))
    if tolerance < 0:
        raise ValueError("absolute_tolerance must be nonnegative")
    if abs(a - b) <= tolerance:
        return True
    if rule.get("allow_rounding", True):
        # Compare at the coarser displayed precision. Do not add the rounding
        # half-widths: doing so hides adjacent two-decimal values (R26 ash).
        precision = max(a.as_tuple().exponent, b.as_tuple().exponent)
        quantum = Decimal(1).scaleb(precision)
        return a.quantize(quantum, rounding=ROUND_HALF_UP) == b.quantize(quantum, rounding=ROUND_HALF_UP)
    return False


def run_checks(bundle, checks):
    results, findings, gaps = [], [], []
    seen = set()
    for rule in checks:
        identifier = rule.get("id", "")
        if not identifier or identifier in seen:
            raise ValueError("check IDs must be nonempty and unique")
        if rule.get("severity", "medium") not in {"high", "medium", "low"}:
            raise ValueError("check severity must be high, medium or low")
        seen.add(identifier)
        evidence = []
        try:
            kind = rule["type"]
            if kind == "numeric_consistency":
                values = [observation(bundle, s) for s in rule["observations"]]
                if len(values) < 2:
                    raise ValueError("numeric_consistency requires at least two observations")
                evidence = [v["evidence"] for v in values]
                passed = all(same_value(values[0], v, rule) for v in values[1:])
                detail = "Displayed values: " + ", ".join(v["display"] for v in values)
            elif kind == "sum":
                values = [observation(bundle, s) for s in rule["terms"]]
                if not values:
                    raise ValueError("sum requires terms")
                if len({(v["unit"], v["basis"]) for v in values}) != 1:
                    raise ValueError("sum terms have different units/bases")
                evidence = [v["evidence"] for v in values]
                actual, expected = sum(v["value"] for v in values), decimal(rule["expected"])
                tolerance = decimal(rule.get("absolute_tolerance", "0"))
                if tolerance < 0:
                    raise ValueError("absolute_tolerance must be nonnegative")
                passed = abs(actual - expected) <= tolerance
                detail = f"Sum {actual}; expected {expected}; allowed absolute difference {tolerance}."
            elif kind == "product":
                values = [observation(bundle, s) for s in rule["factors"]]
                target = observation(bundle, rule["total"])
                if not values:
                    raise ValueError("product requires factors")
                actual = Decimal(1)
                for v in values:
                    actual *= v["value"]
                evidence = [v["evidence"] for v in values] + [target["evidence"]]
                passed = actual == target["value"]
                detail = f"Factor product {actual}; stated total {target['display']}."
            elif kind == "table_equality":
                pair, tables = [], []
                for spec in rule["tables"]:
                    doc = next((d for d in bundle["documents"] if d["id"] == spec["document"]), None)
                    if doc is None:
                        raise ValueError("table document is missing")
                    cells = [b for b in doc["blocks"] if b.get("table") == spec["table"] and b.get("kind") in ("cell", "table_cell")]
                    if not cells:
                        raise ValueError("table has no extracted cells")
                    pair.append({(b["row"], b["column"]): re.sub(r"\s+", " ", b["text"]).strip() for b in cells})
                    tables.append((doc, cells, spec["table"]))
                if len(pair) < 2:
                    raise ValueError("table_equality requires two tables")
                coordinates = sorted(set().union(*(set(item) for item in pair)))
                differences = [key for key in coordinates if len({item.get(key) for item in pair}) > 1]
                passed = not differences
                detail = "Compared table cell text and coordinates, including headers."
                if differences:
                    detail += f" {len(differences)} differing coordinates."
                    for row, column in differences[:10]:
                        descriptions = []
                        for (doc, cells, table), values in zip(tables, pair):
                            value = values.get((row, column))
                            descriptions.append(f"{doc['id']} T{table:03}:R{row:03}:C{column:03}=" + ("[missing cell]" if value is None else repr(value)))
                            # For an absent coordinate cite existing table context,
                            # not a fabricated cell. State absence in the finding.
                            block = next((b for b in cells if b['row'] == row and b['column'] == column), cells[0])
                            source_evidence = {"document_id": doc["id"], "locator": block["locator"], "asset_id": None, "quote": block["text"]}
                            if source_evidence not in evidence:
                                evidence.append(source_evidence)
                        detail += " " + "; ".join(descriptions) + "."
            else:
                raise ValueError(f"unsupported check type: {kind}")
            result = {"id": identifier, "status": "PASS" if passed else "FAIL", "detail": detail, "evidence": evidence}
            if not passed:
                findings.append({"id": "CHECK-" + identifier, "severity": rule.get("severity", "medium"),
                                 "category": "cross_file", "description": rule.get("description", identifier) + ". " + detail,
                                 "evidence": evidence, "fix": rule.get("fix", "Reconcile the linked source values and document the justified correction.")})
        except (ValueError, KeyError, InvalidOperation, TypeError, re.error) as exc:
            result = {"id": identifier, "status": "UNVERIFIED", "detail": str(exc), "evidence": evidence}
            gaps.append({"id": "CHECK-" + identifier, "document_id": None, "severity": "high", "reason": str(exc)})
        results.append(result)
    return {"checks": results, "findings": findings, "gaps": gaps,
            "label": "Deterministic evidence checks only; not a Codex or visual review."}
