"""Bounded scientific contracts and fictional numerical workers.

All calculations are deterministic. Cure outputs are synthetic mathematical proxies,
never physical measurements, recipes, or qualification evidence.
"""
from __future__ import annotations

from copy import deepcopy
import hashlib
import json
import math

REVISION = "polyforge.science/0.1"
FAMILIES = {"thermoplastic", "silicone.addition_cure", "thermoset"}


def _number(value, field, low=None, high=None):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"{field} must be a finite number")
    value = float(value)
    if low is not None and value < low or high is not None and value > high:
        raise ValueError(f"{field} must be between {low} and {high}")
    return value


def _text(data, key):
    value = data.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{key} is required")
    return value


def _digest(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def convert_quantity(value, unit, target, kind="generic"):
    """Convert declared units; temperature intervals never receive an offset."""
    value = _number(value, "value")
    if unit in {"degC", "°C"}:
        unit = "C"
    if target in {"degC", "°C"}:
        target = "C"
    if unit in {"C", "K"} or target in {"C", "K"}:
        if unit not in {"C", "K"} or target not in {"C", "K"}:
            raise ValueError("Incompatible temperature units")
        if kind not in {"absolute_temperature", "temperature_interval"}:
            raise ValueError("Temperature requires absolute_temperature or temperature_interval kind")
        if kind == "absolute_temperature":
            kelvin = value + 273.15 if unit == "C" else value
            if kelvin < 0:
                raise ValueError("Absolute temperature is below zero kelvin")
            return kelvin - 273.15 if target == "C" else kelvin
        return value
    groups = [
        {"Pa": 1, "kPa": 1e3, "bar": 1e5, "MPa": 1e6, "GPa": 1e9},
        {"g": 1, "kg": 1e3, "mg": 1e-3},
        {"s": 1, "min": 60, "h": 3600},
        {"m": 1, "cm": .01, "mm": .001, "nm": 1e-9, "angstrom": 1e-10},
        {"kg/m3": 1, "g/cm3": 1000},
        {"Pa*s": 1, "mPa*s": .001},
        {"1/s": 1, "s^-1": 1},
        {"m/s": 1, "mm/s": .001},
        {"N": 1, "kN": 1000}, {"rpm": 1},
        {"fraction": 1, "1": 1, "percent": .01, "%": .01},
        {"CAD_per_kg": 1}, {"mol_per_kg": 1}, {"J_per_g": 1},
    ]
    for group in groups:
        if unit in group and target in group:
            return value * group[unit] / group[target]
    raise ValueError(f"Unsupported or incompatible units: {unit} -> {target}")


def convert_process_quantity(value, unit, target, *, interval=False):
    """Process readings are absolute; their uncertainty and step limits are intervals."""
    return convert_quantity(value, unit, target,
                            "temperature_interval" if interval else "absolute_temperature")


def validate_formulation(data):
    if not isinstance(data, dict):
        raise ValueError("Formulation must be an object")
    basis = data.get("basis")
    if basis not in {"mass_as_supplied", "phr"}:
        raise ValueError("basis must be mass_as_supplied or phr; phr is not weight percent")
    ingredients = data.get("ingredients")
    if not isinstance(ingredients, list) or not ingredients:
        raise ValueError("At least one ingredient is required")
    ids = set()
    total = 0.
    resin = 0.
    result = []
    unresolved = []

    def expand(node, ancestors, weight, path):
        if not isinstance(node, dict):
            raise ValueError("Nested ingredient must be an object")
        identity = _text(node, "id")
        if identity in ancestors:
            raise ValueError(f"Nested composition cycle at {identity}")
        components = node.get("components")
        if components is None:
            if "unknown_fraction" in node:
                unknown = _number(node["unknown_fraction"], "unknown_fraction", 0, 1)
                if unknown != 1:
                    raise ValueError("A composition without components can only declare unknown_fraction=1")
                return [{"id": identity + ":unknown", "mass_fraction": weight, "unresolved": True, "path": path}]
            return [{"id": identity, "mass_fraction": weight, "unresolved": False, "path": path}]
        if not isinstance(components, list):
            raise ValueError("components must be an array")
        unknown = _number(node.get("unknown_fraction", 0), "unknown_fraction", 0, 1)
        if any(not isinstance(c, dict) for c in components):
            raise ValueError("Nested component must be an object")
        fractions = [_number(c.get("fraction"), "component fraction", 0, 1) for c in components]
        if not math.isclose(sum(fractions) + unknown, 1., abs_tol=1e-8):
            raise ValueError(f"Known fractions plus explicit unknown_fraction must close to one at {identity}")
        children = set()
        rows = []
        for child, fraction in zip(components, fractions):
            child_id = _text(child, "id")
            if child_id in children:
                raise ValueError(f"Duplicate component {child_id}")
            children.add(child_id)
            rows.extend(expand(child, ancestors | {identity}, weight * fraction, path + [child_id]))
        if unknown:
            rows.append({"id": identity + ":unknown", "mass_fraction": weight * unknown, "unresolved": True, "path": path})
        return rows

    for ingredient in ingredients:
        if not isinstance(ingredient, dict):
            raise ValueError("Each ingredient must be an object")
        identity = _text(ingredient, "id")
        if identity in ids:
            raise ValueError(f"Duplicate supplied ingredient {identity}")
        ids.add(identity)
        amount = _number(ingredient.get("amount"), "amount", 0, 1e12)
        total += amount
        if ingredient.get("role") == "resin":
            resin += amount
        result.append({"id": identity, "name": ingredient.get("name", identity), "amount": amount})
    if total <= 0:
        raise ValueError("Total supplied amount must be positive")
    if basis == "phr" and not math.isclose(resin, 100., abs_tol=1e-8):
        raise ValueError("phr requires explicitly role=resin ingredients summing to 100 parts")
    flattened = []
    hydride = vinyl = 0.
    reactive_complete = True
    reactive_any = False
    for original, row in zip(ingredients, result):
        fraction = row["amount"] / total
        row["mass_fraction"] = fraction
        flattened.extend(expand(original, set(), fraction, [row["id"]]))
        reactive = original.get("reactive")
        if reactive is None:
            reactive_complete = False
            continue
        reactive_any = True
        if not isinstance(reactive, dict):
            raise ValueError("Reactive concentrations must be an object")
        if reactive.get("basis") not in {"as_supplied", "active_polymer"}:
            raise ValueError("Reactive concentration basis must be as_supplied or active_polymer")
        active = 1.
        if reactive["basis"] == "active_polymer":
            active = _number(reactive.get("active_fraction"), "active_fraction", 0, 1)
        hydride += fraction * active * _number(reactive.get("hydride_mol_per_kg"), "hydride_mol_per_kg", 0, 1e6)
        vinyl += fraction * active * _number(reactive.get("vinyl_mol_per_kg"), "vinyl_mol_per_kg", 0, 1e6)
    if reactive_any and not reactive_complete:
        unresolved.append("Reactive concentrations missing for supplied ingredients; no H:V ratio inferred")
    ratio = None
    if reactive_any and reactive_complete:
        if vinyl == 0:
            unresolved.append("Reactive vinyl total is zero; H:V ratio undefined")
        else:
            ratio = hydride / vinyl
    if any(r["unresolved"] for r in flattened):
        unresolved.append("Nested composition contains explicitly unresolved mass fractions")
    return {"revision": REVISION, "basis": basis, "amount_unit": "g" if basis == "mass_as_supplied" else "parts",
            "total_amount": total, "ingredients": result, "constituents": flattened,
            "hydride_to_vinyl_ratio": ratio, "diagnostics": unresolved,
            "input_digest": _digest(data), "status": "valid"}


def normalize_observation(data):
    if not isinstance(data, dict):
        raise ValueError("Observation must be an object")
    result = deepcopy(data)
    nature = _text(data, "nature")
    channel = _text(data, "channel")
    compatible = {"physical": {"instrument", "manual"}, "reported": {"document", "manual"},
                  "simulation": {"solver"}, "prediction": {"model"}, "synthetic": {"synthetic_generator"}}
    if nature not in compatible or channel not in compatible[nature]:
        raise ValueError("Evidence nature and capture channel are inconsistent")
    for key in ("property", "method_revision", "unit"):
        _text(data, key)
    if nature == "physical":
        _text(data, "specimen_id")
    if nature in {"simulation", "prediction"}:
        _text(data, "model_revision")
    if nature == "reported":
        _text(data, "source_id")
    value = _number(data.get("value"), "value")
    unit = data["unit"]
    kind = data.get("quantity_kind", "generic")
    canonical = {"bar": "MPa", "1": "fraction", "kPa": "MPa", "Pa": "MPa", "GPa": "MPa", "degC": "K", "°C": "K", "C": "K", "%": "fraction", "percent": "fraction", "mg": "g", "kg": "g", "min": "s", "h": "s"}.get(unit, unit)
    result["value"] = convert_quantity(value, unit, canonical, kind)
    result["unit"] = canonical
    qualifier = data.get("qualifier", "=")
    if qualifier not in {"=", "<", "<=", ">", ">="}:
        raise ValueError("Unsupported censor qualifier")
    result["qualifier"] = qualifier
    if "uncertainty" in data:
        uncertainty = _number(data["uncertainty"], "uncertainty", 0)
        uncertainty_unit = data.get("uncertainty_unit", unit)
        result["uncertainty"] = convert_quantity(uncertainty, uncertainty_unit, canonical,
                                                   "temperature_interval" if kind == "absolute_temperature" else kind)
        result["uncertainty_unit"] = canonical
    result["input_snapshot"] = deepcopy(data)
    result["normalization_revision"] = REVISION
    result["input_digest"] = _digest(data)
    return result


def compile_campaign(data):
    if not isinstance(data, dict):
        raise ValueError("Campaign must be an object")
    diagnostics = []
    for key in ("name", "family", "adapter"):
        try:
            _text(data, key)
        except ValueError as exc:
            diagnostics.append({"field": key, "message": str(exc)})
    if data.get("family") not in FAMILIES:
        diagnostics.append({"field": "family", "message": "Unsupported family profile"})
    if data.get("adapter") not in {"simulation", "manual_protocol"}:
        diagnostics.append({"field": "adapter", "message": "Unsupported capability; physical actuation is not registered"})
    if data.get("adapter") == "simulation" and data.get("family") != "silicone.addition_cure":
        diagnostics.append({"field": "adapter", "message": "Only the fictional silicone cure proxy has a simulation worker"})
    normalized = None
    try:
        normalized = validate_formulation(data.get("formulation"))
        if data.get("family") == "silicone.addition_cure" and normalized["diagnostics"]:
            diagnostics.extend({"field": "formulation", "message": message} for message in normalized["diagnostics"])
    except (ValueError, TypeError) as exc:
        diagnostics.append({"field": "formulation", "message": str(exc)})
    requirements = data.get("requirements")
    if not isinstance(requirements, list) or not requirements:
        diagnostics.append({"field": "requirements", "message": "At least one numerical requirement and method revision is required"})
    else:
        for index, requirement in enumerate(requirements):
            try:
                if not isinstance(requirement, dict):
                    raise ValueError("Requirement must be an object")
                for key in ("property", "unit", "method_revision"):
                    _text(requirement, key)
                if "min" not in requirement and "max" not in requirement:
                    raise ValueError("Requirement needs min or max")
                values = {k: _number(requirement[k], k) for k in ("min", "max") if k in requirement}
                if values.get("min", -math.inf) > values.get("max", math.inf):
                    raise ValueError("Requirement min exceeds max")
                convert_quantity(next(iter(values.values())), requirement["unit"], requirement["unit"], requirement.get("quantity_kind", "generic"))
            except (ValueError, TypeError) as exc:
                diagnostics.append({"field": f"requirements.{index}", "message": str(exc)})
    status = "blocked" if diagnostics else "ready"
    plan = {"compiler_revision": REVISION, "adapter": data.get("adapter"), "input_snapshot": deepcopy(data), "formulation": normalized,
            "capabilities": [data["adapter"]] if status == "ready" else [],
            "operations": ([{"operation": "simulate_cure", "nature": "synthetic"}] if data.get("adapter") == "simulation" else [{"operation": "manual_protocol", "requires_operator": True}]) if status == "ready" else [],
            "qualification": "NOT_QUALIFIED", "status": status}
    return {"status": status, "diagnostics": diagnostics, "plan": plan, "digest": _digest(plan)}


def simulate_cure(data):
    if not isinstance(data, dict):
        raise ValueError("Simulation input must be an object")
    defaults = {"temperature_c": 150., "duration_s": 600., "thermal_lag_s": 30., "initial_temperature_c": 25.,
                "rate_at_reference_s": .003, "reference_temperature_c": 150., "activation_energy_j_mol": 50000.}
    bounds = {"temperature_c": (0, 250), "initial_temperature_c": (0, 250), "reference_temperature_c": (0, 250),
              "duration_s": (.1, 86400), "thermal_lag_s": (0, 10000), "rate_at_reference_s": (1e-12, 10),
              "activation_energy_j_mol": (0, 200000)}
    params = {key: _number(data.get(key, default), key, *bounds[key]) for key, default in defaults.items()}
    duration, lag = params["duration_s"], params["thermal_lag_s"]
    steps = 2000
    dt = duration / steps
    dose = 0.
    curve = []
    def point(t):
        temp = params["temperature_c"] if lag == 0 else params["temperature_c"] + (params["initial_temperature_c"] - params["temperature_c"]) * math.exp(-t / lag)
        rate = params["rate_at_reference_s"] * math.exp(-params["activation_energy_j_mol"] / 8.314462618 * (1 / (temp + 273.15) - 1 / (params["reference_temperature_c"] + 273.15)))
        return temp, rate
    previous = point(0)[1]
    for i in range(steps + 1):
        temp, rate = point(i * dt)
        if i:
            dose += .5 * (previous + rate) * dt
        previous = rate
        if i % 20 == 0:
            curve.append({"time_s": i * dt, "temperature_c": temp, "alpha_proxy": -math.expm1(-dose)})
    uniform_rate = params["rate_at_reference_s"] * math.exp(-params["activation_energy_j_mol"] / 8.314462618 * (1 / (params["temperature_c"] + 273.15) - 1 / (params["reference_temperature_c"] + 273.15)))
    return {"model_revision": "fictional-first-order-cure/0.1", "nature": "synthetic", "channel": "synthetic_generator",
            "qualification": "NOT_QUALIFIED_SYNTHETIC_ONLY", "inputs": params, "dose": dose, "eta": math.log(dose),
            "alpha_proxy": -math.expm1(-dose), "uniform_alpha_proxy": -math.expm1(-uniform_rate * duration),
            "curve": curve, "numerics": {"method": "trapezoidal thermal-dose integration", "steps": steps},
            "limitations": ["Invented parameters; no material calibration or physical validation", "No flow, reaction heat, inhibition, diffusion or spatial gradients", "Alpha is a mathematical proxy, not measured conversion or demolding readiness"],
            "input_digest": _digest(params)}


def propose_experiments(data):
    if not isinstance(data, dict):
        raise ValueError("Proposal input must be an object")
    temperatures = data.get("temperatures_c", [120, 140, 160])
    durations = data.get("durations_s", [120, 300, 600])
    target = _number(data.get("target_alpha", .9), "target_alpha", 0, 1)
    budget = data.get("budget", 5)
    if isinstance(budget, bool) or not isinstance(budget, int) or not 1 <= budget <= 100:
        raise ValueError("budget must be an integer between 1 and 100")
    if not isinstance(temperatures, list) or not isinstance(durations, list) or not temperatures or not durations or len(temperatures) * len(durations) > 2500:
        raise ValueError("Nonempty grid required with at most 2500 candidates")
    if not isinstance(data.get("model_inputs", {}), dict):
        raise ValueError("model_inputs must be an object")
    rows = []
    for temp in temperatures:
        for duration in durations:
            params = {**data.get("model_inputs", {}), "temperature_c": temp, "duration_s": duration}
            result = simulate_cure(params)
            rows.append({"temperature_c": temp, "duration_s": duration, "alpha_proxy": result["alpha_proxy"],
                         "feasible": result["alpha_proxy"] >= target,
                         "cost_proxy": (temp + 273.15) * duration})
    unique = {(r["temperature_c"], r["duration_s"]): r for r in rows}
    rows = list(unique.values())
    feasible = [r for r in rows if r["feasible"]]
    selected = []
    pool = list(feasible)
    if pool:
        max_cost = max(r["cost_proxy"] for r in pool)
        max_temp = max(r["temperature_c"] for r in rows) - min(r["temperature_c"] for r in rows) or 1
        max_duration = max(r["duration_s"] for r in rows) - min(r["duration_s"] for r in rows) or 1
        while pool and len(selected) < budget:
            for r in pool:
                distance = min(((r["temperature_c"] - s["temperature_c"]) / max_temp) ** 2 + ((r["duration_s"] - s["duration_s"]) / max_duration) ** 2 for s in selected) if selected else 0
                r["score"] = 1 - abs(r["alpha_proxy"] - target) - .15 * r["cost_proxy"] / max_cost + .1 * distance
            chosen = max(pool, key=lambda r: (r["score"], -r["cost_proxy"]))
            selected.append(dict(chosen, rationale="Toy threshold met; ranked by threshold proximity, cost proxy and distance from selected grid points"))
            pool.remove(chosen)
    return {"status": "proposed" if selected else "no_feasible_candidate", "candidates": rows, "selected": selected,
            "candidate_count": len(rows), "feasible_count": len(feasible), "target_alpha": target,
            "nature": "synthetic", "qualification": "NOT_QUALIFIED_SYNTHETIC_ONLY",
            "algorithm_revision": "finite-grid-heuristic/0.1", "input_digest": _digest(data),
            "limitations": ["No uncertainty model or Bayesian optimization", "Cost is a numerical proxy, not price or equipment energy", "Proposals are synthetic comparisons, not authorized physical experiments"]}
