# Scientific dependencies and source provenance

POLYFORGE supplies a worker bridge and operation contracts, not new implementations of the upstream scientific algorithms.

The setup lock records third-party packages and exact artifact hashes. Preserve their installed licence and copyright notices. PolyConstruct/PolyConf is pinned to OMaraLab/polyconstruct commit ccaecfc21ba28e9514fb6cdd6cd14f7d5b1a8b91: its root licence contains GPLv3 while component metadata identifies MIT; this discrepancy is retained rather than represented as resolved. GROMACS and its bundled force-field data remain separately installed upstream components with their applicable notices.

The supplied polymer-builder and Bevy MD demonstration code are not copied into this worker. Their interactive examples do not replace the registered scientific backends or qualified material models.
