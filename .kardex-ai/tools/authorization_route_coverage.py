"""ROUTE_COVERAGE_V1: every HTTP route must carry verifiable authorization. Static AST only; no settings or DB imports.

A route passes only as one of:
  ROUTE_GUARD      Depends(requerir_permiso('<code>') | requerir_roles(<roles>) | requerir_usuario_proveedor) in its signature
  ROUTER_GUARD     the same guard declared in its APIRouter(dependencies=[...])
  SERVICE_GUARDED  authenticated + exact reviewed route body (semantic hash) whose service call chain reaches an authorization primitive
  AUTHENTICATED_SELF / PUBLIC  exact reviewed entries with justification (semantic hash)
Guards must be imported from app.core.dependencies and never redefined in the module; codes/roles must be literal.
Anything else, or a stale registry entry, fails.
"""
import ast, hashlib, json, re
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
REGISTRY = Path(__file__).with_name('authorization_route_coverage_v1.json')
GUARDS = {'requerir_permiso', 'requerir_roles', 'requerir_usuario_proveedor'}
AUTH = 'obtener_usuario_actual'
ROLES = {'ADMIN', 'ALMACEN', 'HSE', 'CONTABILIDAD', 'CONSULTA', 'PROVEEDOR'}
CODE = re.compile(r'^[a-z][a-z_]*(\.[a-z_]+)+$')
METHODS = ('get', 'post', 'put', 'patch', 'delete', 'api_route')


def name(n): return n.id if isinstance(n, ast.Name) else n.attr if isinstance(n, ast.Attribute) else ''


def semantic(node): return hashlib.sha256(ast.dump(node, include_attributes=False).encode()).hexdigest()


def parse(path): return ast.parse(path.read_text(encoding='utf-8-sig'))


def guard_ok(call, imported, defined):
    """A literal guard imported from app.core.dependencies; decorative or dynamic guards are rejected."""
    g = name(call.func) if isinstance(call, ast.Call) else name(call)
    if g not in GUARDS or g not in imported or g in defined:
        return False
    if g == 'requerir_usuario_proveedor':
        return not isinstance(call, ast.Call)
    if not isinstance(call, ast.Call) or not call.args or not all(isinstance(a, ast.Constant) and isinstance(a.value, str) for a in call.args):
        return False
    if g == 'requerir_permiso':
        return len(call.args) == 1 and bool(CODE.match(call.args[0].value))
    return all(a.value in ROLES for a in call.args)


class Resolver:
    """Follows service calls (direct, module attribute or passed as argument) up to an authorization primitive."""
    def __init__(self, root, primitives):
        self.root, self.primitives, self.cache = root, set(primitives), {}

    def funcs(self, path):
        if path not in self.cache:
            p = self.root / path
            self.cache[path] = {f.name: f for f in parse(p).body if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef))} if p.is_file() else {}
        return self.cache[path]

    def reaches(self, path, fn, depth=0, seen=None):
        seen = set() if seen is None else seen
        if (path, fn) in seen or depth > 4:
            return None
        seen.add((path, fn))
        node = self.funcs(path).get(fn)
        if node is None:  # re-exported service function: follow its explicit app.services import
            p = self.root / path
            for n in (parse(p).body if p.is_file() else ()):
                if isinstance(n, ast.ImportFrom) and n.module and n.module.startswith('app.services.'):
                    for a in n.names:
                        if (a.asname or a.name) == fn:
                            return self.reaches('backend/' + n.module.replace('.', '/') + '.py', a.name, depth + 1, seen)
            return None
        for n in ast.walk(node):
            if isinstance(n, ast.Call):
                c = name(n.func)
                if c in self.primitives:
                    return f'{path}:{fn}->{c}'
                if c in self.funcs(path) and (hit := self.reaches(path, c, depth + 1, seen)):
                    return hit
        return None


def imports_of(tree):
    services, deps = {}, set()
    for n in tree.body:
        if isinstance(n, ast.ImportFrom) and n.module:
            for a in n.names:
                if n.module == 'app.core.dependencies':
                    deps.add(a.asname or a.name)
                elif n.module == 'app.services':
                    services[a.asname or a.name] = ('mod', f'backend/app/services/{a.name}.py')
                elif n.module.startswith('app.services.'):
                    services[a.asname or a.name] = ('fn', 'backend/' + n.module.replace('.', '/') + '.py', a.name)
    return services, deps


def service_guard(fn, rel, services, resolver):
    local = rel
    for n in ast.walk(fn):
        targets = []
        if isinstance(n, ast.Call):
            c = name(n.func)
            if c in resolver.primitives:
                return f'{rel}:{fn.name}->{c}'
            targets.append(n.func)
            targets.extend(a for a in n.args if isinstance(a, (ast.Name, ast.Attribute)))
        for t in targets:
            hit = None
            if isinstance(t, ast.Attribute) and isinstance(t.value, ast.Name) and services.get(t.value.id, ('',))[0] == 'mod':
                hit = resolver.reaches(services[t.value.id][1], t.attr)
            elif isinstance(t, ast.Name) and services.get(t.id, ('',))[0] == 'fn':
                hit = resolver.reaches(services[t.id][1], services[t.id][2])
            elif isinstance(t, ast.Name):
                hit = resolver.reaches(local, t.id)
            if hit:
                return hit
    return None


def routes(root):
    files = sorted((root / 'backend/app/api').glob('*.py')) + [root / 'backend/app/main.py']
    for path in files:
        tree = parse(path)
        rel = path.relative_to(root).as_posix()
        services, deps = imports_of(tree)
        defined = {n.name for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))} | {
            t.id for n in tree.body if isinstance(n, ast.Assign) for t in n.targets if isinstance(t, ast.Name)}
        routers = {}
        for n in tree.body:
            if isinstance(n, ast.Assign) and isinstance(n.value, ast.Call) and name(n.value.func) in ('APIRouter', 'FastAPI'):
                kw = {k.arg: k.value for k in n.value.keywords}
                guarded = isinstance(kw.get('dependencies'), (ast.List, ast.Tuple)) and any(
                    isinstance(e, ast.Call) and name(e.func) == 'Depends' and e.args and guard_ok(e.args[0], deps, defined)
                    for e in kw['dependencies'].elts)
                for t in n.targets:
                    routers[t.id] = guarded
        for fn in tree.body:
            if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            decs = [d for d in fn.decorator_list if isinstance(d, ast.Call) and isinstance(d.func, ast.Attribute) and d.func.attr in METHODS]
            if not decs:
                continue
            depends = [d.args[0] for d in ast.walk(fn.args) if isinstance(d, ast.Call) and name(d.func) == 'Depends' and d.args]
            yield dict(key=f'{rel}:{fn.name}', rel=rel, fn=fn, depends=depends, deps=deps, defined=defined, services=services,
                       router_guard=any(routers.get(name(d.func.value)) for d in decs))


def classify(root, registry):
    resolver = Resolver(root, registry['service_primitives'])
    result, failures, seen = {}, [], set()
    for r in routes(root):
        key, fn = r['key'], r['fn']
        seen.add(key)
        authenticated = any(name(d) == AUTH and AUTH in r['deps'] and AUTH not in r['defined'] for d in r['depends'])
        if any(guard_ok(d, r['deps'], r['defined']) for d in r['depends']):
            result[key] = 'ROUTE_GUARD'
        elif r['router_guard']:
            result[key] = 'ROUTER_GUARD'
        elif key in registry['service_guarded']:
            entry = registry['service_guarded'][key]
            chain = service_guard(fn, r['rel'], r['services'], resolver)
            if not authenticated or semantic(fn) != entry['sha256'] or chain is None:
                failures.append(f'SERVICE_GUARD_CHANGED: {key}')
            result[key] = 'SERVICE_GUARDED'
        elif key in registry['authenticated_self'] or key in registry['public']:
            kind = 'authenticated_self' if key in registry['authenticated_self'] else 'public'
            entry = registry[kind][key]
            if semantic(fn) != entry['sha256'] or (kind == 'authenticated_self') != authenticated or (kind == 'public' and r['depends'] and
                    any(name(d) != 'get_db' for d in r['depends'])):
                failures.append(f'REVIEWED_ROUTE_CHANGED: {key}')
            result[key] = kind.upper()
        else:
            failures.append(f'ROUTE_WITHOUT_AUTHORIZATION: {key}')
    stale = (set(registry['service_guarded']) | set(registry['authenticated_self']) | set(registry['public'])) - seen
    failures.extend(f'STALE_ROUTE_EXCEPTION: {k}' for k in sorted(stale))
    return result, failures


def validate(root=ROOT, registry=None):
    registry = registry or json.loads(REGISTRY.read_text(encoding='utf-8'))
    result, failures = classify(root, registry)
    assert not failures, 'ROUTE_COVERAGE_FAIL: ' + '; '.join(failures[:5])
    counts = {}
    for v in result.values():
        counts[v] = counts.get(v, 0) + 1
    return dict(status='PASS', routes=len(result), classes=counts)


if __name__ == '__main__':
    print(json.dumps(validate()))
