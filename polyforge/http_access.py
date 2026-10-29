"""HTTP identity checks, including the operation behind queued transports."""


class AccessDenied(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


ADMIN_RECORD_KINDS = frozenset({'commercial_account', 'internal_stock_declaration'})


def authenticate_request(access, headers, method, path, expected_origin):
    if not access.enabled:
        return None
    for name in ('Authorization', 'Cookie'):
        if len(headers.get_all(name, [])) > 1:
            raise AccessDenied(401, 'Ambiguous credentials')
    bearer_header, cookie_header = headers.get('Authorization'), headers.get('Cookie')
    bearer = access.authenticate_bearer(bearer_header)
    session = access.authenticate_session(cookie_header)
    if bearer_header is not None and bearer is None:
        raise AccessDenied(401, 'Authentication required')
    if bearer is not None and session is not None and bearer != session:
        raise AccessDenied(401, 'Ambiguous credentials')
    principal = bearer or session
    if principal is None:
        raise AccessDenied(401, 'Authentication required')
    if method not in {'GET', 'HEAD'} and bearer is None and headers.get('Origin') != expected_origin:
        raise AccessDenied(403, 'Cookie-authenticated writes require the exact workspace Origin')
    if not access.authorize(principal, method, path):
        raise AccessDenied(403, 'This role cannot perform the requested action')
    return principal


def authorize_effective_input(access, principal, path, body, service, jobs=None, workflows=None):
    """A job or frozen plan cannot lend its transport role to a privileged op."""
    if not access.enabled or principal.role == 'admin':
        return

    def operation(name, data=None):
        if not isinstance(name, str) or not access.authorize(principal, 'POST', '/api/operations/' + name):
            raise AccessDenied(403, 'This role cannot execute the requested operation')
        if name == 'compile_computational_program' and isinstance(data, dict):
            program = service.ledger.get(data.get('program_id'))
            for stage in program['payload'].get('stages', []):
                if stage.get('kind') == 'operation':
                    operation(stage.get('operation'), stage.get('input'))

    def plan(plan_id):
        record = service.ledger.get(plan_id)
        if record['kind'] != 'workflow_plan':
            raise ValueError('Workflow plan required')
        for node in record['payload'].get('nodes', []):
            operation(node.get('operation'), node.get('input'))

    if path == '/api/records' and body.get('kind') in ADMIN_RECORD_KINDS:
        raise AccessDenied(403, 'This record kind requires an administrator')
    if path == '/api/manufacturing-completion/demo':
        raise AccessDenied(403, 'Preparing internal commercial controls requires an administrator')
    if path.startswith('/api/operations/'):
        operation(path[len('/api/operations/'):], body)
    elif path == '/api/jobs':
        operation(body.get('operation'), body.get('input'))
    elif path == '/api/workflows/compile':
        for node in body.get('nodes', []):
            if isinstance(node, dict):
                operation(node.get('operation'), node.get('input'))
    elif path == '/api/workflows':
        plan(body.get('plan_id'))
    elif path.startswith('/api/jobs/') and (path.endswith('/retry') or path.endswith('/cancel')):
        key = path[len('/api/jobs/'):].rsplit('/', 1)[0]
        job = jobs.get(key)
        operation(job['operation'], job['input'])
    elif path.startswith('/api/workflows/'):
        key, action = path[len('/api/workflows/'):].rsplit('/', 1)
        if action == 'resume':
            checkpoint = service.ledger.get(key)
            if checkpoint['kind'] != 'workflow_checkpoint':
                raise ValueError('Workflow checkpoint required')
            plan(checkpoint['payload']['plan_id'])
        elif action in {'cancel', 'checkpoint'}:
            plan(workflows.get(key)['plan_id'])
