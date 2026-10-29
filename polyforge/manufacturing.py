"""POLYFORGE manufacturing records and cycle analysis.

This module records declared cell capabilities and imported observations. It has no
machine-write transport, PLC connection, or qualified process model.
"""
from copy import deepcopy
from datetime import datetime
import math
import sqlite3
from statistics import mean

from .ledger import canonical
from .processes import PROCESSES as EXTENDED_PROCESSES
from .science import convert_quantity

KINDS = frozenset({"part", "assembly", "machine", "tool", "recipe", "work_order", "cycle", "inspection"})
OPERATIONS = frozenset({"analyze_cycles"})
PROCESSES = EXTENDED_PROCESSES
NATURES = frozenset({"synthetic", "physical"})
UNIT_GROUPS = (
    {"Pa": 1.0, "kPa": 1000.0, "MPa": 1e6, "bar": 1e5},
    {"g": 1.0, "kg": 1000.0, "mg": .001},
    {"s": 1.0, "min": 60.0, "h": 3600.0},
    {"mm": 1.0, "cm": 10.0, "m": 1000.0},
    {"mm/s": 1.0, "m/s": 1000.0},
    {"N": 1.0, "kN": 1000.0},
    {"fraction": 1.0, "percent": .01, "%": .01, "1": 1.0},
    {"rpm": 1.0},
)


def number(value, field, minimum=None):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"{field} must be a finite number")
    if minimum is not None and value < minimum:
        raise ValueError(f"{field} must be at least {minimum}")
    return value


def text(data, field):
    value = data.get(field)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be nonempty text")
    return value


def positive_integer(value, field):
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ValueError(f"{field} must be a positive integer")
    return value


def convert_value(value, source, target):
    """Convert explicit process quantities; temperatures are absolute values."""
    number(value, "value")
    if source in {"C", "K", "degC", "°C"} or target in {"C", "K", "degC", "°C"}:
        if source not in {"C", "K", "degC", "°C"} or target not in {"C", "K", "degC", "°C"}:
            raise ValueError(f"Incompatible process units: {source} and {target}")
        kelvin = value if source == "K" else value + 273.15
        if kelvin < 0:
            raise ValueError("Temperature cannot be below zero kelvin")
        return kelvin if target == "K" else kelvin - 273.15
    for group in UNIT_GROUPS:
        if source in group and target in group:
            return value * group[source] / group[target]
    return convert_quantity(value, source, target)


def parameters(data, field, allow_empty=False):
    values = data.get(field)
    if not isinstance(values, dict) or (not values and not allow_empty):
        raise ValueError(f"{field} must be {'an' if allow_empty else 'a nonempty'} object of quantities")
    for key, item in values.items():
        if not isinstance(key, str) or not key.strip() or not isinstance(item, dict):
            raise ValueError(f"{field} requires named quantity objects")
        number(item.get("value"), f"{field}.{key}.value")
        unit = text(item, "unit")
        convert_value(item["value"], unit, unit)
        if "tolerance" in item:
            number(item["tolerance"], f"{field}.{key}.tolerance", 0)
    return values


class Manufacturing:
    def __init__(self, ledger):
        self.ledger = ledger
        # A partial database index makes duplicate acquisition keys atomic across
        # concurrent requests and independent processes using the same ledger.
        with ledger.connect() as db:
            db.execute("""CREATE UNIQUE INDEX IF NOT EXISTS manufacturing_cycle_key
                ON records(json_extract(payload, '$.work_order_id'), json_extract(payload, '$.cycle_number'))
                WHERE kind = 'cycle'""")

    def reference(self, data, field, expected_kind):
        record = self.ledger.get(text(data, field))
        if record["kind"] != expected_kind:
            raise ValueError(f"{field} must reference {expected_kind}")
        return record

    def record(self, kind, data, parents=None):
        if kind not in KINDS:
            raise ValueError("Unsupported manufacturing record kind")
        if not isinstance(data, dict):
            raise ValueError("Manufacturing record data must be an object")
        if parents is not None and (not isinstance(parents, list) or any(not isinstance(p, str) for p in parents)):
            raise ValueError("parents must be an array of record IDs")
        data = deepcopy(data)
        canonical(data)
        links = list(parents or [])

        def ref(field, expected_kind):
            record = self.reference(data, field, expected_kind)
            links.append(record["id"])
            return record

        def nature():
            value = text(data, "nature")
            if value not in NATURES:
                raise ValueError("nature must be synthetic or physical")
            return value

        def process():
            value = text(data, "process")
            if value not in PROCESSES:
                raise ValueError("Unsupported manufacturing process")
            return value

        if kind == "part":
            text(data, "name"); text(data, "family"); process()
            grade = ref("grade_id", "grade")
            material = self.ledger.get(grade["payload"]["material_id"])
            if data["family"] != material["payload"].get("family"):
                raise ValueError("Part family must match the grade's material family")
            requirements = data.get("requirements", [])
            if not isinstance(requirements, list) or any(not isinstance(r, dict) for r in requirements):
                raise ValueError("requirements must be an array of objects")
            data["requirements"] = requirements
        elif kind == "assembly":
            text(data, "name"); text(data, "application_profile")
            components = data.get("components")
            if not isinstance(components, list) or not components:
                raise ValueError("assembly requires a nonempty components array")
            seen = set()
            for component in components:
                if not isinstance(component, dict):
                    raise ValueError("Assembly component must be an object")
                part = self.reference(component, "part_id", "part")
                positive_integer(component.get("quantity"), "component.quantity")
                if part["id"] in seen:
                    raise ValueError("Duplicate assembly part; use quantity")
                seen.add(part["id"]); links.append(part["id"])
            if "interfaces" in data and not isinstance(data["interfaces"], list):
                raise ValueError("interfaces must be an array")
        elif kind == "machine":
            for field in ("name", "manufacturer", "model", "controller_revision"):
                text(data, field)
            nature()
            processes = data.get("processes")
            if not isinstance(processes, list) or not processes or any(p not in PROCESSES for p in processes):
                raise ValueError("machine requires supported processes")
            if len(set(processes)) != len(processes):
                raise ValueError("Duplicate machine process")
            interfaces = data.get("interfaces")
            if not isinstance(interfaces, list):
                raise ValueError("machine interfaces must be an array")
            for interface in interfaces:
                if not isinstance(interface, dict):
                    raise ValueError("Interface must be an object")
                text(interface, "protocol")
                if interface.get("mode") != "read_only":
                    raise ValueError("Only read_only interface declarations are supported")
            if data.get("writes_enabled") not in (None, False):
                raise ValueError("Machine writes are not registered")
            data["writes_enabled"] = False
            data["connection_status"] = "not_connected"
            if "clamp_force_kn" in data:
                number(data["clamp_force_kn"], "clamp_force_kn", 0)
        elif kind == "tool":
            text(data, "name"); process()
            part = ref("part_id", "part")
            positive_integer(data.get("cavity_count"), "cavity_count")
            if part["payload"]["process"] != data["process"]:
                raise ValueError("Tool process must match its part")
        elif kind == "recipe":
            text(data, "name")
            machine = ref("machine_id", "machine")
            tool = ref("tool_id", "tool")
            if tool["payload"]["process"] not in machine["payload"]["processes"]:
                raise ValueError("Machine does not support the tool process")
            parameters(data, "parameters")
            data["status"] = "prescribed"
        elif kind == "work_order":
            text(data, "name"); nature()
            assembly = ref("assembly_id", "assembly")
            part = ref("part_id", "part")
            machine = ref("machine_id", "machine")
            tool = ref("tool_id", "tool")
            recipe = ref("recipe_id", "recipe")
            lot = ref("lot_id", "lot")
            positive_integer(data.get("target_quantity"), "target_quantity")
            if part["id"] not in {c["part_id"] for c in assembly["payload"]["components"]}:
                raise ValueError("Work-order part is not in the assembly")
            if tool["payload"]["part_id"] != part["id"]:
                raise ValueError("Work-order tool does not make its part")
            if recipe["payload"]["machine_id"] != machine["id"] or recipe["payload"]["tool_id"] != tool["id"]:
                raise ValueError("Work-order recipe must bind the same machine and tool")
            if part["payload"]["process"] not in machine["payload"]["processes"]:
                raise ValueError("Work-order machine process mismatch")
            if lot["payload"]["grade_id"] != part["payload"]["grade_id"]:
                raise ValueError("Lot grade does not match part grade")
            grade = self.ledger.get(part["payload"]["grade_id"])
            if data["nature"] == "physical" and any(r["payload"].get("nature") == "synthetic" for r in (machine, lot, grade)):
                raise ValueError("Synthetic machine/lot/grade cannot support physical production")
            data["status"] = "planned"
        elif kind == "cycle":
            order = ref("work_order_id", "work_order")
            nature()
            positive_integer(data.get("cycle_number"), "cycle_number")
            if data["nature"] != order["payload"]["nature"]:
                raise ValueError("Cycle nature must match work order")
            channel = text(data, "capture_channel")
            if (data["nature"] == "synthetic" and channel != "synthetic_generator") or (data["nature"] == "physical" and channel not in {"manual", "instrument"}):
                raise ValueError("Cycle nature and capture channel disagree")
            if data.get("status") not in {"completed", "rejected", "interrupted"}:
                raise ValueError("Unsupported cycle status")
            stamp = text(data, "started_at")
            try:
                parsed = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
                if parsed.tzinfo is None:
                    raise ValueError("timezone required")
            except ValueError as exc:
                raise ValueError("started_at must be an ISO timestamp with timezone") from exc
            parameters(data, "actuals", allow_empty=True)
            recipe = self.ledger.get(order["payload"]["recipe_id"])
            for name, actual in data["actuals"].items():
                prescribed = recipe["payload"]["parameters"].get(name)
                if prescribed:
                    convert_value(actual["value"], actual["unit"], prescribed["unit"])
        elif kind == "inspection":
            cycle = ref("cycle_id", "cycle")
            nature()
            if data["nature"] != cycle["payload"]["nature"]:
                raise ValueError("Inspection nature must match cycle")
            text(data, "property"); text(data, "method_revision")
            number(data.get("value"), "value")
            number(data.get("uncertainty"), "uncertainty", 0)
            unit = text(data, "unit")
            convert_value(data["value"], unit, unit)
            data.setdefault("qualifier", "=")
            if data["qualifier"] not in {"=", "<"}:
                raise ValueError("Inspection qualifier must be = or <")
        data["qualification"] = "NOT_QUALIFIED_SYNTHETIC_ONLY" if data.get("nature") == "synthetic" else "NOT_QUALIFIED"
        try:
            return self.ledger.append(kind, data, list(dict.fromkeys(links)))
        except sqlite3.IntegrityError as exc:
            raise ValueError("A cycle with this work_order_id and cycle_number already exists") from exc

    def analyze_cycles(self, data):
        if not isinstance(data, dict):
            raise ValueError("Cycle analysis input must be an object")
        order = self.reference(data, "work_order_id", "work_order")
        recipe = self.ledger.get(order["payload"]["recipe_id"])
        cycles = [r for r in self.ledger.list("cycle") if r["payload"]["work_order_id"] == order["id"]]
        cycles.sort(key=lambda r: r["payload"]["cycle_number"])
        counts = {key: 0 for key in ("completed", "rejected", "interrupted")}
        parameter_rows = {name: [] for name in recipe["payload"]["parameters"]}
        rows = []
        missing_count = 0
        for cycle in cycles:
            payload = cycle["payload"]
            counts[payload["status"]] += 1
            missing = []
            deviations = []
            for name, prescribed in recipe["payload"]["parameters"].items():
                if name not in payload["actuals"]:
                    missing.append(name)
                    continue
                actual = payload["actuals"][name]
                value = convert_value(actual["value"], actual["unit"], prescribed["unit"])
                delta = value - prescribed["value"]
                parameter_rows[name].append(value)
                tolerance = prescribed.get("tolerance")
                deviations.append({"parameter": name, "unit": prescribed["unit"], "prescribed": prescribed["value"],
                                   "actual": value, "delta": delta,
                                   "within_tolerance": abs(delta) <= tolerance if tolerance is not None else None})
            missing_count += len(missing)
            rows.append({"cycle_id": cycle["id"], "cycle_number": payload["cycle_number"], "status": payload["status"],
                         "started_at": payload["started_at"], "deviations": deviations, "missing_parameters": missing,
                         "unprescribed_parameters": sorted(set(payload["actuals"]) - set(parameter_rows))})
        summaries = {}
        for name, values in parameter_rows.items():
            prescribed = recipe["payload"]["parameters"][name]
            summaries[name] = {"unit": prescribed["unit"], "prescribed": prescribed["value"], "count": len(values),
                               "missing_count": len(cycles)-len(values), "mean": mean(values) if values else None,
                               "min": min(values) if values else None, "max": max(values) if values else None,
                               "mean_deviation": mean(values)-prescribed["value"] if values else None}
        result = {"schema": "polyforge.cycle_analysis/0.1", "work_order_id": order["id"], "recipe_id": recipe["id"],
                  "nature": order["payload"]["nature"], "cycle_count": len(cycles), "status_counts": counts,
                  "rejected_count": counts["rejected"], "interrupted_count": counts["interrupted"],
                  "missing_parameter_count": missing_count, "parameters": summaries, "cycles": rows,
                  "qualification": "NOT_QUALIFIED_SYNTHETIC_ONLY" if order["payload"]["nature"] == "synthetic" else "NOT_QUALIFIED",
                  "limitations": ["Descriptive comparison, not a trained process or quality model", "Missing values remain missing; no production release is granted"]}
        return result, [order["id"], recipe["id"]] + [r["id"] for r in cycles]

    def operate(self, operation, data):
        if operation not in OPERATIONS:
            raise ValueError("Unsupported manufacturing operation")
        result, parents = self.analyze_cycles(data)
        record = self.ledger.append("cycle_analysis", result, parents)
        return {"result": result, "record": record}

    def state(self):
        plural = {"part":"parts", "assembly":"assemblies", "machine":"machines", "tool":"tools", "recipe":"recipes",
                  "work_order":"work_orders", "cycle":"cycles", "inspection":"inspections"}
        grouped = {label: self.ledger.list(kind) for kind, label in plural.items()}
        grouped["summary"] = {name: len(records) for name, records in grouped.items()}
        grouped["schema"] = "polyforge.manufacturing/0.1"
        grouped["writes_enabled"] = False
        return grouped
