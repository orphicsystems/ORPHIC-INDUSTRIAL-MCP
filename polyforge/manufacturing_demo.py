"""Explicitly fictional POLYFORGE manufacturing fixture; no hardware is accessed."""
from datetime import datetime, timedelta, timezone
import threading

from .manufacturing import Manufacturing

DEMO_KEY = "polyforge.manufacturing.demo/0.1"
_SEED_LOCK = threading.Lock()


def seed_manufacturing(service):
    """Retain one complete synthetic enclosure campaign; serial repeats reuse IDs."""
    with _SEED_LOCK:
        existing = [r for r in service.ledger.list("manufacturing_demo") if r["payload"].get("demo_key") == DEMO_KEY]
        if existing:
            return dict(existing[-1]["payload"]["ids"], created=False)
        m = Manufacturing(service.ledger)
        material = service.record("material", {"name":"Fictional outdoor housing polymer", "family":"thermoplastic", "nature":"synthetic"})
        grade = service.record("grade", {"name":"DEMO weatherable housing grade", "material_id":material["id"],
            "supplier":"Fictional supplier — no commercial grade claim", "specification_revision":"synthetic/1", "nature":"synthetic"})
        seal_material = service.record("material", {"name":"Fictional enclosure seal silicone", "family":"silicone.addition_cure", "nature":"synthetic"})
        seal_grade = service.record("grade", {"name":"DEMO seal grade", "material_id":seal_material["id"],
            "supplier":"Fictional supplier", "specification_revision":"synthetic/1", "nature":"synthetic"})
        part = m.record("part", {"name":"Outdoor sensor enclosure body", "family":"thermoplastic", "grade_id":grade["id"],
            "process":"injection_moulding", "requirements":[{"property":"part_mass", "min":11.5,"max":12.5,"unit":"g","method_revision":"synthetic-balance/1"}]})
        seal = m.record("part", {"name":"Replaceable perimeter seal", "family":"silicone.addition_cure", "grade_id":seal_grade["id"],
            "process":"lsr_moulding", "requirements":[]})
        assembly = m.record("assembly", {"name":"POLYFORGE outdoor sensor enclosure · demonstration", "application_profile":"outdoor_sensor",
            "components":[{"part_id":part["id"],"quantity":1},{"part_id":seal["id"],"quantity":1}],
            "interfaces":[{"name":"Perimeter gasket interface", "requirement":"Geometry and actual ingress evidence remain unresolved"}],
            "demo_key":DEMO_KEY})
        machine = m.record("machine", {"name":"Synthetic injection cell · no equipment connection", "manufacturer":"Engel (candidate profile only)",
            "model":"Unselected; fictional 1000 kN envelope", "controller_revision":"unconfigured",
            "processes":["injection_moulding"],"nature":"synthetic","clamp_force_kn":1000,
            "interfaces":[{"protocol":"synthetic_import","mode":"read_only"}]})
        tool = m.record("tool", {"name":"Fictional single-cavity housing tool", "part_id":part["id"],"cavity_count":1,"process":"injection_moulding"})
        recipe = m.record("recipe", {"name":"DEMO prescribed housing recipe", "machine_id":machine["id"],"tool_id":tool["id"],
            "parameters":{"pack_pressure":{"value":45,"unit":"MPa","tolerance":2},
                          "melt_temperature":{"value":230,"unit":"C","tolerance":3},
                          "cycle_time":{"value":30,"unit":"s","tolerance":2}}})
        lots=[]; orders=[]; cycles=[]; inspections=[]
        start = datetime.now(timezone.utc)
        pressures = [30,34,38,42,46,50,54,60]
        for lot_index in range(3):
            lot = service.record("lot", {"name":f"Synthetic housing lot {lot_index+1}","grade_id":grade["id"],"nature":"synthetic"})
            lots.append(lot["id"])
            order = m.record("work_order", {"name":f"Housing research run {lot_index+1} · synthetic", "assembly_id":assembly["id"],
                "part_id":part["id"],"machine_id":machine["id"],"tool_id":tool["id"],"recipe_id":recipe["id"],
                "lot_id":lot["id"],"target_quantity":8,"nature":"synthetic"})
            orders.append(order["id"])
            for index, pressure in enumerate(pressures):
                actuals={"pack_pressure":{"value":pressure,"unit":"MPa"},
                         "melt_temperature":{"value":230+((index%3)-1)*.5,"unit":"C"},
                         "cycle_time":{"value":30+((index%3)-1)*.2,"unit":"s"}}
                if lot_index==1 and index==3:
                    del actuals["melt_temperature"]
                cycle = m.record("cycle", {"work_order_id":order["id"],"cycle_number":index+1,
                    "started_at":(start+timedelta(seconds=30*(lot_index*8+index))).isoformat(),
                    "actuals":actuals,"status":"rejected" if index==7 else "completed",
                    "nature":"synthetic","capture_channel":"synthetic_generator"})
                cycles.append(cycle["id"])
                mass = round(12 + .04*(pressure-45) + (lot_index-1)*.04 + [0,.01,-.015,.02,-.01,.015,-.02,.005][index],4)
                inspection = m.record("inspection", {"cycle_id":cycle["id"],"property":"part_mass","value":mass,"unit":"g",
                    "uncertainty":.03,"method_revision":"synthetic-balance/1","qualifier":"=","nature":"synthetic"})
                inspections.append(inspection["id"])
        ids={"assembly_id":assembly["id"],"machine_id":machine["id"],"part_ids":[part["id"],seal["id"]],
             "part_id":part["id"],"recipe_id":recipe["id"],"tool_id":tool["id"],"grade_id":grade["id"],
             "lot_ids":lots,"work_order_ids":orders,"cycle_ids":cycles,"inspection_ids":inspections}
        service.ledger.append("manufacturing_demo", {"demo_key":DEMO_KEY,"ids":ids,"nature":"synthetic",
            "qualification":"NOT_QUALIFIED_SYNTHETIC_ONLY"},[assembly["id"],*orders,*inspections])
        return dict(ids,created=True)
