"""Bounded single-commodity throughput under explicit disruption assumptions.

Edmonds–Karp operates on Decimal residual capacities with split input/output
states for every node. A node's capacity constrains all flow through it,
including locally supplied material. This is a steady rate model, not routing,
lead-time simulation, a demand forecast or a multi-commodity allocation model.
"""
from collections import deque
from decimal import Decimal, localcontext
import math

MAX_NODES = 64
MAX_EDGES = 256
MAX_CAPACITY = 1e15
DECIMAL_PRECISION = 800


def _identity(value, name):
    if (not isinstance(value, str) or not value or value.strip() != value
            or len(value) > 128 or any(ord(c) < 32 or ord(c) == 127 for c in value)):
        raise ValueError(f'{name} requires a nonblank bounded identifier')
    return value


def _number(value, name, maximum=MAX_CAPACITY):
    if (isinstance(value, bool) or not isinstance(value, (int, float))
            or value < 0 or value > maximum or not math.isfinite(value)):
        raise ValueError(f'{name} must be finite and between 0 and {maximum:g}')
    return Decimal(str(value))


def _blocked(values, allowed, name):
    if values is None:
        return set()
    if not isinstance(values, (list, tuple)) or len(values) > len(allowed):
        raise ValueError(f'{name} must be a bounded list of known identifiers')
    result = [_identity(value, name) for value in values]
    if len(set(result)) != len(result) or not set(result) <= allowed:
        raise ValueError(f'{name} must contain distinct known identifiers')
    return set(result)


def _factors(values, allowed, name):
    if values is None:
        return {}
    if not isinstance(values, dict) or not set(values) <= allowed:
        raise ValueError(f'{name} must map known identifiers to factors')
    return {_identity(key, name):_number(value, name, maximum=1)
            for key, value in values.items()}


def _numeric(value):
    result = float(value)
    if not math.isfinite(result) or value != 0 and result == 0:
        raise ValueError('Flow result overflows or underflows the finite JSON numeric range')
    return 0. if result == 0 else result


def analyze_flow(nodes, edges, *, destination, blocked_nodes=None,
                 blocked_edges=None, node_factors=None, edge_factors=None):
    """Compute one homogeneous material/rate flow and its residual min-cut.

    Nodes are ``{id,supply,capacity}``; edges are ``{id,from,to,capacity}``.
    All capacities/supplies are explicit, nonnegative finite numbers <=1e15.
    Input metadata beyond these fields is ignored by this mathematical seam.
    Blocked nodes/edges have zero effective capacity. A node factor multiplies
    both its available supply and throughput capacity. Parallel, anti-parallel
    and cyclic connections retain separate residual arcs.

    ``reachable_nodes`` names reachable *output-side* states; input-side states
    are returned separately to explain node cuts. Topology exposure deliberately
    over-approximates potential effects from a disrupted node or either endpoint
    of a disrupted edge. It does not measure actual demand or flow loss.
    Numeric projections use JSON-compatible floats; ``exact`` preserves Decimal
    values when tiny increments disappear in an aggregate float representation.
    Positive results that would project to zero are rejected, never erased.
    """
    if not isinstance(nodes, (list, tuple)) or not 1 <= len(nodes) <= MAX_NODES:
        raise ValueError(f'nodes must contain 1–{MAX_NODES} explicit nodes')
    if not isinstance(edges, (list, tuple)) or len(edges) > MAX_EDGES:
        raise ValueError(f'edges must contain at most {MAX_EDGES} explicit edges')
    node_data = {}; edge_data = {}
    for node in nodes:
        if not isinstance(node, dict):
            raise ValueError('Each node must be an object')
        key = _identity(node.get('id'), 'node id')
        if key in node_data:
            raise ValueError('Node identifiers must be unique')
        node_data[key] = {'supply':_number(node.get('supply'), 'node supply'),
                          'capacity':_number(node.get('capacity'), 'node capacity')}
    for edge in edges:
        if not isinstance(edge, dict):
            raise ValueError('Each edge must be an object')
        key = _identity(edge.get('id'), 'edge id')
        if key in edge_data:
            raise ValueError('Edge identifiers must be unique')
        origin = _identity(edge.get('from'), 'edge origin')
        target = _identity(edge.get('to'), 'edge destination')
        if origin not in node_data or target not in node_data:
            raise ValueError('Edge endpoints must reference known nodes')
        edge_data[key] = {'from':origin, 'to':target,
                          'capacity':_number(edge.get('capacity'), 'edge capacity')}
    destination = _identity(destination, 'destination')
    if destination not in node_data:
        raise ValueError('Destination must reference a known node')
    blocked_n = _blocked(blocked_nodes, set(node_data), 'blocked_nodes')
    blocked_e = _blocked(blocked_edges, set(edge_data), 'blocked_edges')
    factors_n = _factors(node_factors, set(node_data), 'node_factors')
    factors_e = _factors(edge_factors, set(edge_data), 'edge_factors')

    with localcontext() as context:
        # Finite float capacities can be ~5e-324; multiplying two such declared
        # numbers needs ~650 decimal places alongside a 1e15 connection. This
        # precision covers that entire bounded input domain without epsilon loss.
        context.prec = DECIMAL_PRECISION
        positions = {key:index for index, key in enumerate(node_data)}
        source = len(node_data)*2
        sink = positions[destination]*2+1
        adjacency = [[] for _ in range(source+1)]
        handles = []

        def add_arc(origin, target, capacity, kind, identity):
            forward = [target, len(adjacency[target]), capacity]
            reverse = [origin, len(adjacency[origin]), Decimal(0)]
            adjacency[origin].append(forward)
            adjacency[target].append(reverse)
            handles.append((origin, len(adjacency[origin])-1, capacity, kind, identity))

        supplier_handles = {}; node_handles = {}; edge_handles = {}
        for key, node in node_data.items():
            factor = Decimal(0) if key in blocked_n else factors_n.get(key, Decimal(1))
            index = positions[key]*2
            add_arc(index, index+1, node['capacity']*factor, 'node', key)
            node_handles[key] = len(handles)-1
            if node['supply'] > 0:
                add_arc(source, index, node['supply']*factor, 'supplier', key)
                supplier_handles[key] = len(handles)-1
        for key, edge in edge_data.items():
            factor = Decimal(0) if key in blocked_e else factors_e.get(key, Decimal(1))
            add_arc(positions[edge['from']]*2+1, positions[edge['to']]*2,
                    edge['capacity']*factor, 'edge', key)
            edge_handles[key] = len(handles)-1
        total_supply = sum((node_data[key]['supply'] for key in supplier_handles), Decimal(0))
        _numeric(total_supply)
        total_flow = Decimal(0); augmentations = 0
        while True:
            path = {source:None}; queue = deque([source])
            while queue and sink not in path:
                origin = queue.popleft()
                for index, arc in enumerate(adjacency[origin]):
                    if arc[2] > 0 and arc[0] not in path:
                        path[arc[0]] = (origin, index)
                        queue.append(arc[0])
                        if arc[0] == sink:
                            break
            if sink not in path:
                reachable = set(path)
                break
            cursor = sink; amount = None
            while cursor != source:
                origin, index = path[cursor]
                capacity = adjacency[origin][index][2]
                amount = capacity if amount is None else min(amount, capacity)
                cursor = origin
            if amount is None or amount <= 0:
                raise ValueError('Invalid residual augmentation')
            cursor = sink
            while cursor != source:
                origin, index = path[cursor]
                arc = adjacency[origin][index]
                arc[2] -= amount
                adjacency[arc[0]][arc[1]][2] += amount
                cursor = origin
            total_flow += amount; augmentations += 1

        def flow(handle):
            origin, index, capacity, _, _ = handles[handle]
            result = capacity-adjacency[origin][index][2]
            if not Decimal(0) <= result <= capacity:
                raise ValueError('Residual flow violates a declared capacity')
            return result

        edges_exact = {key:flow(handle) for key, handle in edge_handles.items()}
        suppliers_exact = {key:flow(handle) for key, handle in supplier_handles.items()}
        nodes_exact = {key:flow(handle) for key, handle in node_handles.items()}
        cut = {'node_ids':[], 'edge_ids':[], 'supplier_ids':[]}
        cut_capacity = Decimal(0)
        for origin, index, capacity, kind, key in handles:
            if origin in reachable and adjacency[origin][index][0] not in reachable:
                cut[{'node':'node_ids', 'edge':'edge_ids', 'supplier':'supplier_ids'}[kind]].append(key)
                cut_capacity += capacity
        if cut_capacity != total_flow:
            raise ValueError('Residual min-cut and maximum flow do not agree')
        cut.update(capacity=_numeric(cut_capacity))
        for key in ('node_ids', 'edge_ids', 'supplier_ids'):
            cut[key].sort()

        disrupted_nodes = blocked_n | {key for key, value in factors_n.items() if value < 1}
        disrupted_edges = blocked_e | {key for key, value in factors_e.items() if value < 1}
        affected = set(disrupted_nodes)
        for key in disrupted_edges:
            affected.update((edge_data[key]['from'], edge_data[key]['to']))
        queue = deque(affected)
        downstream = {key:[] for key in node_data}
        for edge in edge_data.values():
            downstream[edge['from']].append(edge['to'])
        while queue:
            key = queue.popleft()
            for target in downstream[key]:
                if target not in affected:
                    affected.add(target); queue.append(target)
        result = {'max_flow':_numeric(total_flow),
                  'edge_flows':{key:_numeric(value) for key, value in edges_exact.items()},
                  'supplier_flows':{key:_numeric(value) for key, value in suppliers_exact.items()},
                  'node_flows':{key:_numeric(value) for key, value in nodes_exact.items()},
                  'min_cut':cut,
                  'reachable_nodes':sorted(key for key,index in positions.items() if index*2+1 in reachable),
                  'reachable_node_inputs':sorted(key for key,index in positions.items() if index*2 in reachable),
                  'topology_affected_nodes':sorted(affected),
                  'augmentations':augmentations,
                  'arithmetic':f'Decimal residual arithmetic, precision {DECIMAL_PRECISION}; exact decimal values retained',
                  'exact':{'max_flow':str(total_flow), 'min_cut_capacity':str(cut_capacity),
                           'edge_flows':{key:str(value) for key,value in edges_exact.items()},
                           'supplier_flows':{key:str(value) for key,value in suppliers_exact.items()}},
                  'assumptions':['One homogeneous commodity/rate and one destination; no shared multi-commodity resource allocation.',
                                 'Node throughput includes locally supplied and incoming flow; destination throughput is bounded.',
                                 'No routing-cost, travel-time, inventory, forecast or qualification result is established.',
                                 'The residual min-cut is one limiting cut, not a unique causal bottleneck or exhaustive failure ranking.',
                                 'Residual output-side reachability is distinct from input-side reachability at saturated node cuts.',
                                 'Topology exposure is downstream reachability from disrupted nodes and both endpoints of disrupted edges, independent of actual flow loss.']}
        return result
