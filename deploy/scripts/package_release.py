"""Package current source and built frontend without Git mutations or secret/storage copies."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

SOURCE_DIRS = ('backend/app', 'backend/migrations', 'backend/scripts', 'deploy')
SOURCE_FILES = ('backend/requirements.txt', 'backend/alembic.ini')
OMIT_DIRS = {'.git', '.venv', 'node_modules', '__pycache__', '.pytest_cache', 'secrets', 'storage', 'backups', 'dist'}
OMIT_SUFFIXES = {'.pyc', '.pyo', '.p12', '.pfx', '.pem', '.key', '.crt', '.dump', '.log'}
OMIT_RECOVERY_SUFFIXES = {'.bak', '.orig', '.rej'}


def source_files(root, relative):
    base = root / relative
    if not base.is_dir():
        raise ValueError('Falta directorio requerido: ' + relative)
    for ancestor in (base, *base.parents):
        if ancestor == root: break
        if ancestor.is_symlink() or (hasattr(ancestor, 'is_junction') and ancestor.is_junction()):
            raise ValueError('No se empaquetan enlaces: ' + relative)
    for current, dirs, files in os.walk(base, followlinks=False):
        dirs[:] = sorted(d for d in dirs if d not in OMIT_DIRS)
        for name in dirs + sorted(files):
            path = Path(current) / name
            if path.is_symlink() or (hasattr(path, 'is_junction') and path.is_junction()):
                raise ValueError('No se empaquetan enlaces: ' + str(path.relative_to(root)))
        for name in sorted(files):
            path = Path(current) / name
            if (name.startswith('.env') or path.suffix.lower() in OMIT_SUFFIXES | OMIT_RECOVERY_SUFFIXES
                or '.backup' in name.lower() or name.endswith('~')):
                continue
            yield path


def package_release(root, output):
    root = Path(root).resolve(strict=True)
    output = Path(output).absolute()
    if output.exists() or output.is_symlink():
        raise ValueError('El destino ya existe; no se sobrescribe')
    if output.resolve().is_relative_to(root):
        raise ValueError('El destino debe estar fuera del repositorio')
    for required in (*SOURCE_FILES, 'frontend/dist/index.html'):
        if not (root / required).is_file():
            raise ValueError('Falta archivo requerido: ' + required)
    output.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix='.kardex-release-', dir=output.parent))
    try:
        sources = [root / p for p in SOURCE_FILES]
        for directory in (*SOURCE_DIRS, 'frontend/dist'):
            sources.extend(source_files(root, directory))
        hashes = {}
        for path in sorted(set(sources)):
            if path.is_symlink():
                raise ValueError('No se empaquetan enlaces')
            relative = path.relative_to(root).as_posix()
            data = path.read_bytes()
            if path.suffix == '.sh' and b'\r' in data:
                raise ValueError('Los scripts Linux requieren finales LF: ' + relative)
            target = staging / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
            target.chmod(0o755 if path.suffix == '.sh' else 0o644)
            hashes[relative] = hashlib.sha256(data).hexdigest()
        head = subprocess.run(['git', '-C', str(root), 'rev-parse', 'HEAD'], capture_output=True, text=True, check=True).stdout.strip()
        provenance = dict(format=1, source='WORKTREE_SNAPSHOT', head=head,
                          approval='PENDING_OWNER_RELEASE_REVIEW', files=hashes.copy())
        receipt = json.dumps(provenance, ensure_ascii=False, indent=2).encode('utf-8') + b'\n'
        (staging / 'RELEASE.json').write_bytes(receipt)
        hashes['RELEASE.json'] = hashlib.sha256(receipt).hexdigest()
        (staging / 'RELEASE_SHA256SUMS').write_text(
            ''.join(f'{digest}  {name}\n' for name, digest in sorted(hashes.items())), encoding='utf-8', newline='\n')
        current = [root / p for p in SOURCE_FILES]
        for directory in (*SOURCE_DIRS, 'frontend/dist'):
            current.extend(source_files(root, directory))
        if {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in current} != provenance['files']:
            raise ValueError('Las fuentes cambiaron durante el empaquetado; repita')
        staging.rename(output)
    finally:
        if staging.exists():
            shutil.rmtree(staging)
    return provenance


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[2])
    args = parser.parse_args()
    try:
        receipt = package_release(args.root, args.output)
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        parser.exit(2, f'RELEASE_RECHAZADO: {error}\n')
    print(f'RELEASE_OK files={len(receipt["files"])} approval=PENDING_OWNER_RELEASE_REVIEW')


if __name__ == '__main__':
    main()
