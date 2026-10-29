# Material supply context in POLYFORGE

POLYFORGE connects material discovery to source-linked trade evidence, site/corridor geometry and static supply-network scenarios. A research candidate can retain good predicted properties while failing the declared sourcing constraint. The property models continue to learn from material and process observations; network capacity is calculated from explicit assumptions rather than presented as a learned disruption forecast.

This extends the existing discovery compiler and supplier-alternative records. The same contracts accept different industry contexts:

| Context | Material research and evidence to bind |
| --- | --- |
| Agriculture, outdoor equipment and robotics | Exact resin/additive grades, application-specific weather/chemical/seal requirements, supplier origins and declared corridors |
| Automotive and mobility | Exact resin/coating/adhesive grades, assembly/process change scope and qualification evidence |
| Electronics and semiconductor materials | Exact material identities and separately scoped purity, contamination, compatibility and qualification requirements |
| Energy and industrial gases | Defined material/feedstock identity, explicit flow units, sites and process/application requirements |
| Pharmaceuticals and process manufacturing | Exact material identity, method/process context and separately established regulatory and application qualification |

An `industry` label describes context. It does not install a sector-specific forecasting model or confer that sector's approval. Existing physical observation, change-assessment, qualification and responsible-release contracts remain applicable.

## Source records

Register these through `POST /api/records`. Each requires a name and nonempty `source_ids`; declared source rights propagate through calculations.

- `trade_flow_evidence`: `reporter`, `partner`, import/export `direction`, explicit `hs_code` and `hs_revision`, reporting period and mass `quantity` in kg, g or t. Optional trade value retains its stated currency. These are country-pair/commodity aggregates. They never automatically establish an exact commercial grade, a supplier's capacity or a network connection.
- `material_flow_snapshot`: material and optional exact grade, `industry`, `as_of`, explicit assumptions, nodes and directed edges. A node declares ID/name/kind, throughput `capacity` and external `supply`; suppliers with undeclared supply remain unknown. Transit-node external feed defaults to zero by its declared role. Edges declare endpoints, throughput and transport mode. Capacities are quantities in kg/day, g/day, kg/h or g/h, normalized to kg/day; missing capacity is retained as `null`.
- `supply_scenario`: `snapshot_id`, rationale, blocked node/edge IDs and/or multiplicative capacity factors from zero to one. Node factors apply to throughput and external supply. The snapshot remains unchanged.

Snapshots support 1–64 nodes and at most 256 edges, with rates bounded to 1e15 kg/day. Exact-grade networks must reference a grade belonging to the declared material. Source evidence and optional trade references explain the declarations; they do not authenticate them.

## Three operations

`import_supply_geojson` takes `{artifact_id,purpose?:"research"}`. It verifies retained bytes and rights, then accepts a WGS84 RFC 7946 FeatureCollection of Point sites and LineString corridors. Limits are 2 MiB, 256 features and 4096 coordinate positions. It retains geometry, original artifact hash and bounding box. Bind node/edge `geo_feature_id` explicitly through the snapshot's `geo_context_id`. Nearby geometry does not infer a supplier relationship, transport capacity or route viability.

`evaluate_supply_scenario` takes `{scenario_id,destination_node_id,required_rate,screen_single_node_failures?:false,purpose?:"research"}`. It calculates a baseline and disrupted maximum flow using supplier feeds, directed edge capacities and shared node-throughput capacities. Results retain individual flows, a minimum cut, reachable nodes, declared shortfall and optional independent single-node failure losses against the baseline. Parallel paths share the same hub constraint; they cannot each claim its full capacity. Unknown capacity anywhere in the declared graph makes the result unresolved rather than supplying a zero or unlimited value.

`assess_material_supply` takes `{definition_id,total_supplied_rate,evaluation_ids,purpose?:"research"}`. The rate is **raw supplied mass input**, not net product output. Every positive formulation ingredient needs its own exact supplied `grade_id`; the base resin does not cover an unidentified filler or additive. Required rates use as-supplied mass fractions, aggregating repeated use of the same grade. The assessment retains each grade's rate, evaluation, network and destination. Alternative networks are compared individually, never summed. Resource sharing between different grade networks, inventory, processing yield and delivery dates remain unestablished.

`GET /api/supply` returns the six source/result collections. The operations are also available through jobs, CLI, MCP and the shared browser/Bevy operation workbenches. They do not add a GIS map renderer to the native runner.

## Discovery compiler binding

Optional `supply_assessment_ids` bind one retained assessment to each exact candidate definition. `supply_policy:"observe"` preserves acquisition eligibility while attaching supply context.

`supply_policy:"require_declared_capacity"` additionally requires:

```json
{
  "supply_required_rate": {"value": 100, "unit": "kg/day"},
  "supply_reference_date": "2026-10-28",
  "max_supply_age_days": 30,
  "supply_destinations": {
    "EXACT_SUPPLIED_GRADE_ID": [
      {"snapshot_id": "EXACT_SNAPSHOT_ID", "destination_node_id": "destination"}
    ]
  }
}
```

The IDs above are placeholders. Bind every known supplied ingredient grade, with one or more explicit network/destination pairs. Snapshot-scoped IDs prevent identical local node names in different graphs from silently representing the same site. Each assessment must use the campaign's unit-equivalent raw input rate. Missing candidate assessments, mismatched input rates or missing known-grade destination bindings block compilation. Only permitted destinations with snapshots at or before the reference date and within the declared age can satisfy the gate. A smaller fresh alternative remains available even if another network has larger stale capacity.

Unresolved ingredients, route mismatch, unknown capacity, shortfall or stale evidence exclude a candidate. The compiler freezes these inputs into the real acquisition workflow and retains source ancestry; it does not change the property prediction or manufacture a qualification result. A later research round preserves remaining candidate bindings and requires new evidence for its property-model update.

## Executable synthetic example

```sh
source scripts/env.sh
polyforge supply-demo
polyforge workflow-run WORKFLOW_PLAN_ID --wait
```

Use the returned plan ID with the running backend and the same ledger. The idempotent fixture preserves earlier discovery records and creates fictional Ontario-area geometry, a trade aggregate, two exact-grade networks and six candidate assessments. A filler hub falls from 40 to 10 kg/day. At 100 kg/day of raw formulation input, 15% and 25% filler candidates exceed that bound; 5% candidates remain source-eligible. Without the gate the same property models prefer a 25% candidate. All example observations, sites, grades and flows are synthetic. The retained execution is recorded in [the example report](examples/supply-context-run.json).

Live trade/satellite feeds, authenticated supplier inventory, seasonal demand forecasting, multi-commodity resource allocation, tariff/margin models, time-dependent routing and purchasing are future bindings or implementations. The present calculation is a static research constraint. Material substitution still needs its own application/process qualification and responsible disposition.
