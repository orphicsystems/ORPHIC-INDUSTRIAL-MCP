"""Inspect bounded, resource-free appearance XML with the real MaterialX API.

Only installed, trusted standard definitions may be linked. Incoming XML cannot
load files, include libraries, execute implementations, or supply physics cards.
"""
from collections import Counter
import hashlib
from importlib.metadata import version
import math
from pathlib import Path
import re
import xml.etree.ElementTree as ET

MAX_XML_BYTES = 1024 * 1024
MAX_ELEMENTS = 2048
MAX_ATTRIBUTES = 8192
MAX_DEPTH = 64
NUMERIC_SHAPES = {'float': 1, 'integer': 1, 'boolean': 1,
    'color3': 3, 'color4': 4, 'vector2': 2, 'vector3': 3, 'vector4': 4,
    'matrix33': 9, 'matrix44': 16}
STRING_TYPES = {'string'}
NO_VALUE_TYPES = {'material', 'surfaceshader', 'volumeshader', 'displacementshader',
                  'lightshader', 'BSDF', 'EDF', 'VDF', 'multioutput'}
FORBIDDEN_ELEMENTS = {'include', 'xinclude', 'implementation', 'nodedef', 'typedef',
                      'unitdef', 'unittypedef', 'geompropdef', 'targetdef'}
FORBIDDEN_ATTRIBUTES = {'file', 'filename', 'href', 'uri', 'url', 'src', 'sourceuri',
                        'fileprefix', 'sourcecode', 'code', 'function', 'library',
                        'path', 'searchpath', 'filepath', 'directory'}
RESOURCE_PATTERN = re.compile(r'(?i)(?:[a-z][a-z0-9+.-]*://|\b(?:file|http|https|ftp|data|javascript):|(?:^|\s)(?:[/\\]|[a-z]:[/\\]|\.\.?[/\\]))')
FLOAT_LITERAL = re.compile(r'^[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?$')
INTEGER_LITERAL = re.compile(r'^[+-]?[0-9]+$')


def _literal(kind, raw):
    if raw is None:
        return None, 'unreported'
    if kind in NUMERIC_SHAPES:
        pieces = [piece.strip() for piece in raw.split(',')]
        if len(pieces) != NUMERIC_SHAPES[kind] or any(not piece for piece in pieces):
            raise ValueError('MaterialX ' + kind + ' literal has the wrong tuple shape')
        if kind == 'boolean':
            if pieces[0] not in {'true', 'false'}:
                raise ValueError('MaterialX boolean literal requires true or false')
            return pieces[0] == 'true', 'reported'
        values = []
        for piece in pieces:
            if not (INTEGER_LITERAL if kind == 'integer' else FLOAT_LITERAL).fullmatch(piece):
                raise ValueError('MaterialX numeric literal is malformed')
            try:
                value = int(piece) if kind == 'integer' else float(piece)
            except ValueError as exc:
                raise ValueError('MaterialX numeric literal is malformed') from exc
            bounded = -2**31 <= value < 2**31 if kind == 'integer' else math.isfinite(value) and abs(value) <= 1e12
            if not bounded:
                raise ValueError('MaterialX numeric literal must be finite and bounded')
            values.append(value)
        return values[0] if len(values) == 1 else values, 'reported'
    if kind.endswith('array'):
        raise ValueError('MaterialX array literals are outside this bounded appearance inspector')
    if kind in STRING_TYPES:
        return raw, 'reported'
    return None, 'unparsed_type'


def _preflight(xml):
    if not isinstance(xml, str) or not xml.strip() or len(xml.encode('utf-8')) > MAX_XML_BYTES:
        raise ValueError('MaterialX input needs nonempty UTF-8 XML of at most 1 MiB')
    if '\x00' in xml or re.search(r'<!\s*(?:DOCTYPE|ENTITY)', xml, re.I):
        raise ValueError('MaterialX DTD/entity declarations are forbidden')
    if re.search(r'<\?(?!xml(?:\s|\?>))', xml, re.I):
        raise ValueError('MaterialX processing instructions are forbidden')
    if re.search(r'\bxmlns(?:\s*=|:)', xml):
        raise ValueError('MaterialX namespace declarations are outside this resource-free inspector')
    declaration = re.match(r'^\ufeff?\s*<\?xml\s+([^?]*)\?>', xml, re.I)
    if declaration:
        encoding = re.search(r'encoding\s*=\s*[\'"]([^\'"]+)[\'"]', declaration.group(1), re.I)
        if encoding and encoding.group(1).lower() not in {'utf-8', 'utf8'}:
            raise ValueError('MaterialX XML declaration must use UTF-8')
    try:
        root = ET.fromstring(xml)
    except ET.ParseError as exc:
        raise ValueError('MaterialX XML is malformed') from exc
    if root.tag != 'materialx':
        raise ValueError('MaterialX requires an unnamespaced materialx root')
    counts = Counter()
    pending = [(root, 1)]
    while pending:
        element, depth = pending.pop()
        counts['elements'] += 1
        counts['attributes'] += len(element.attrib)
        if counts['elements'] > MAX_ELEMENTS or counts['attributes'] > MAX_ATTRIBUTES or depth > MAX_DEPTH:
            raise ValueError('MaterialX document exceeds bounded elements, attributes, or depth')
        if not isinstance(element.tag, str) or ':' in element.tag or '{' in element.tag or element.tag.lower() in FORBIDDEN_ELEMENTS:
            raise ValueError('MaterialX includes, namespaces, or supplied definition/implementation libraries are forbidden')
        for key, value in element.attrib.items():
            if (key.lower() in FORBIDDEN_ATTRIBUTES or ':' in key or '{' in key or
                    len(value) > 8192 or RESOURCE_PATTERN.search(value) or '..\\' in value or '../' in value):
                raise ValueError('MaterialX external resources, paths, or executable attributes are forbidden')
        if element.attrib.get('type') == 'filename':
            raise ValueError('MaterialX filename ports are forbidden; no resource resolution is performed')
        if 'value' in element.attrib:
            _literal(element.attrib.get('type', ''), element.attrib['value'])
        pending.extend((child, depth + 1) for child in element)
    return root, dict(counts)


def _standard_library(mx):
    """Load only definitions distributed inside the installed MaterialX package."""
    package = Path(mx.__file__).resolve().parent
    folder = package / 'libraries'
    if not folder.is_dir():
        raise ValueError('Installed MaterialX standard definition library is unavailable')
    files = sorted(folder.rglob('*.mtlx'))
    if not files or len(files) > 1024:
        raise ValueError('Installed MaterialX standard library is outside its bounded file budget')
    manifest = []
    for path in files:
        resolved = path.resolve()
        if not resolved.is_relative_to(folder.resolve()) or path.is_symlink():
            raise ValueError('Installed MaterialX definitions must remain inside their package')
        manifest.append({'path': path.relative_to(package).as_posix(),
                         'sha256': hashlib.sha256(path.read_bytes()).hexdigest()})
    library = mx.createDocument()
    loaded = mx.loadLibraries(['libraries'], mx.FileSearchPath(str(package)), library)
    loaded_paths = []
    for path in loaded:
        resolved = Path(str(path)).resolve()
        if not resolved.is_relative_to(folder.resolve()):
            raise ValueError('MaterialX loaded a definition outside its trusted package library')
        loaded_paths.append(resolved.relative_to(package).as_posix())
    identity = hashlib.sha256()
    for entry in manifest:
        identity.update(entry['path'].encode() + b'\0' + entry['sha256'].encode() + b'\0')
    return library, {'scope': 'installed_materialx_standard_definitions_only',
        'loaded_files': sorted(loaded_paths), 'files': manifest, 'sha256': identity.hexdigest(),
        'input_library_imports_allowed': False, 'external_resource_resolution_performed': False}


def _input(element):
    raw = element.getAttribute('value') if element.hasAttribute('value') else None
    kind = element.getType()
    value, status = _literal(kind, raw)
    connection = {key: element.getAttribute(key) if element.hasAttribute(key) else None
                  for key in ('nodename', 'nodegraph', 'output', 'interfacename', 'channels')}
    return {'name': element.getName(), 'path': element.getNamePath(), 'type': kind,
            'value': value, 'value_status': status, 'value_string': raw,
            'unit': element.getAttribute('unit') if element.hasAttribute('unit') else None,
            'unit_type': element.getAttribute('unittype') if element.hasAttribute('unittype') else None,
            'color_space': element.getAttribute('colorspace') if element.hasAttribute('colorspace') else None,
            'connection': connection}


def inspect_materialx(data):
    if not isinstance(data, dict) or set(data) != {'xml'}:
        raise ValueError('MaterialX inspection requires only bounded xml text')
    xml = data['xml']
    root, counts = _preflight(xml)
    import MaterialX as mx
    library, library_identity = _standard_library(mx)
    document = mx.createDocument()
    options = mx.XmlReadOptions()
    options.readXIncludeFunction = None
    options.upgradeVersion = False
    mx.readFromXmlString(document, xml, mx.FileSearchPath(), options)
    document.setDataLibrary(library)
    valid, message = document.validate()
    nodes = []
    graphs = []
    materials = []
    unknown_categories = set()
    unknown_types = set()
    for element in document.traverseTree():
        if element.isA(mx.NodeGraph):
            graph = {'name': element.getName(), 'path': element.getNamePath(),
                     'inputs': [_input(item) for item in element.getInputs()],
                     'outputs': [_input(item) for item in element.getOutputs()]}
            graphs.append(graph)
            for item in graph['inputs'] + graph['outputs']:
                if item['type'] not in NUMERIC_SHAPES and item['type'] not in STRING_TYPES and item['type'] not in NO_VALUE_TYPES:
                    unknown_types.add(item['type'])
        if not element.isA(mx.Node):
            continue
        kind = element.getType()
        if kind not in NUMERIC_SHAPES and kind not in STRING_TYPES and kind not in NO_VALUE_TYPES:
            unknown_types.add(kind)
        definition = element.getNodeDef()
        if definition is None:
            unknown_categories.add(element.getCategory())
        inputs = [_input(item) for item in element.getInputs()]
        for item in inputs:
            if item['type'] not in NUMERIC_SHAPES and item['type'] not in STRING_TYPES and item['type'] not in NO_VALUE_TYPES:
                unknown_types.add(item['type'])
        node = {'name': element.getName(), 'path': element.getNamePath(), 'category': element.getCategory(),
                'type': kind, 'node_definition': definition.getName() if definition is not None else None,
                'definition_status': 'installed_standard_definition' if definition is not None else 'unresolved_category',
                'inputs': inputs, 'outputs': [_input(item) for item in element.getOutputs()]}
        nodes.append(node)
        if kind == 'material':
            bindings = []
            for port in element.getInputs():
                connected = port.getConnectedNode()
                bindings.append({'input_name': port.getName(), 'shader_type': port.getType(),
                    'connection': _input(port)['connection'],
                    'resolved_node_path': connected.getNamePath() if connected is not None else None})
            materials.append({'material_path': element.getNamePath(), 'category': element.getCategory(),
                              'shader_bindings': bindings})
    return {'schema': 'polyforge.materialx_appearance_inspection/0.1',
        'xml_sha256': hashlib.sha256(xml.encode('utf-8')).hexdigest(),
        'materialx_version': mx.getVersionString(), 'materialx_package_version': version('MaterialX'),
        'document_version': root.attrib.get('version'),
        'document_validation': {'valid': bool(valid), 'message': str(message)[:24000]},
        'standard_library': library_identity, 'document_counts': counts,
        'nodes': nodes, 'node_graphs': graphs, 'material_bindings': materials,
        'unknown_categories': sorted(unknown_categories), 'unknown_types': sorted(unknown_types),
        'definition_resolution': {'complete': not unknown_categories and not unknown_types,
                                  'status': 'unresolved' if unknown_categories or unknown_types else 'resolved'},
        'scope': 'software_appearance_document_only', 'engineering_properties_bound': False,
        'solver_parameters_changed': False, 'shader_execution_performed': False,
        'resource_resolution_performed': False, 'document_upgrade_performed': False,
        'physical_qualification_established': False}
