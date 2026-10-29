# MaterialX appearance assets

POLYFORGE inspects retained MaterialX documents with the actual MaterialX 1.39.5
CPU library in the isolated NVIDIA worker. The result describes rendering
appearance: shader nodes, typed input literals, local connections, colour spaces,
and declared appearance units. It preserves the original XML bytes and digest.

An optional `material_id` names one exact existing `material` ledger record. This
is an identity reference. It supplies no density, thermal conductivity, rheology,
elasticity, strength, ageing, or sealing evidence. The operation never creates or
updates a `physics_model` card, simulation solver parameter, qualification, or
machine setting. Engineering models continue to require their own sources,
parameters, domain, and validation evidence.

## Inspect a retained document

First retain UTF-8 `.mtlx` bytes as an `evidence_artifact` with explicit permitted
uses and source provenance, using the existing artifact API. Then invoke the
registered operation:

```json
{
  "artifact_id": "<retained evidence_artifact ID>",
  "source_ids": ["<retained source, claim, or evidence_artifact ID>"],
  "material_id": "<optional exact material ID>",
  "name": "Outdoor housing appearance",
  "purpose": "research"
}
```

The operation name is `inspect_materialx_asset`. `source_ids` requires 1–64
distinct records. `material_id` can be omitted or null; it does not accept a grade,
formulation definition, solver card, or arbitrary material name. `name` and
`purpose` default to `MaterialX appearance asset` and `research`.

The core service checks the requested purpose against the complete ancestry of
the input artifact, all sources, and the optional material before reading bytes
or calling the worker. A permitted purpose such as `display` stays `display`.
This checks declared transformation rights; it does not authenticate the source
or create a rights grant.

A minimal resource-free MaterialX document is:

```xml
<?xml version="1.0" encoding="UTF-8"?>
<materialx version="1.39">
  <standard_surface name="Paint" type="surfaceshader">
    <input name="base_color" type="color3" value="0.2, 0.4, 0.8"/>
    <input name="specular_roughness" type="float" value="0.35"/>
  </standard_surface>
  <surfacematerial name="Coating" type="material">
    <input name="surfaceshader" type="surfaceshader" nodename="Paint"/>
  </surfacematerial>
</materialx>
```

The retained `material_appearance_asset` record contains original and inspection
artifact IDs and SHA256 digests, worker code identity, MaterialX version, standard
definition file hashes, native validation output, node and graph port metadata,
shader-to-material connections, unknown categories/types, and the exact material
record ID and hash if supplied. The detailed inspection JSON is retained as a
separate derived artifact; the XML is never overwritten or normalized.

## What validation establishes

`appearance_document_valid` means `MaterialX.Document.validate()` accepted the
document and its node definitions/types resolved within the inspector's supported
standard vocabulary. Native validation can accept an unknown custom category;
`appearance_document_unresolved` distinguishes that case while preserving the
native validation result and explicit definition-resolution status.
`appearance_document_invalid` retains native validation failures and parsed
metadata. Unresolved custom node categories and unsupported types remain explicit.
For example, an input with no value or connection remains null and causes native
validation to report the incomplete binding. No standard shader default is
inserted into the retained input metadata.

Numeric scalar and tuple values remain in the units and colour space written in
the document. Vector and colour tuples become numeric JSON arrays; `matrix33` and
`matrix44` retain their 9 or 16 source-order components. There is no conversion to
engineering units, matrix reinterpretation, colour clamping, or physical-property
inference. Unknown typed literals keep their source string and a null parsed
value with `value_status: unparsed_type`.

All results explicitly retain:

```json
{
  "scope": "software_appearance_document_only",
  "engineering_properties_bound": false,
  "solver_parameters_changed": false,
  "physical_qualification_established": false,
  "qualification": "NOT_QUALIFIED",
  "production_authorized": false,
  "machine_write_enabled": false
}
```

Synthetic ancestry stays synthetic. Other appearance inspections are derived
reported documents; they cannot become physical observations through this path.

## Resource and size limits

The worker parses incoming XML only after a resource-free preflight. It rejects
DTD/entity declarations, external entities, processing instructions other than an
XML declaration, namespaces/XInclude/includes, filename ports, file prefixes,
URI/external-path references, executable implementation attributes, and supplied
definition or implementation libraries. XML must declare UTF-8 if it declares an
encoding. Incoming XML cannot choose a library search path.

Only standard definitions inside the installed MaterialX package are loaded.
Their local `.mtlx` file paths and content digests identify the definition bundle;
absolute environment paths are not exposed. The worker disables incoming
XInclude handling and document upgrades. It does not fetch textures, resolve
external resources, execute shaders, render an image, or bind appearance to USD.
Texture-backed assets therefore need a separately designed retained-resource
workflow before they can use this inspector.

The current bounds are 1 MiB of UTF-8 XML, 2,048 XML elements, 8,192 attributes,
64 levels of depth, and 8,192 characters per attribute. Supported literal types
are float, signed 32-bit integer, boolean, string, colour/vector tuples, and 3×3
or 4×4 matrices. Floating values must be finite and have magnitude at most
`1e12`; numeric arrays are rejected in this increment. Supplied node graphs and
their connections are inspected without execution.

Unsafe XML, encoding/size errors, worker failure, or digest mismatch produce a
retained `material_appearance_failure` record and diagnostic artifact and raise a
`ValueError` carrying `result_record_id`. They do not produce a successful asset.
Rights and request-shape failures are rejected before transformation.

## Validation

Run the optional worker setup from the repository, then:

```bash
source scripts/env.sh
python -m unittest discover -s tests -p test_material_assets.py -v
```

The focused checks use actual MaterialX validation and node-definition lookup,
exact retained XML hashes, local standard-library identity, null and tuple
preservation, shader connections, inherited-purpose rejection before bytes or
worker access, failed-evidence retention, and absence of engineering-model
creation. Cheap preflight tests also run without the optional MaterialX library.
