"""Release snapshot tests use tiny disposable repositories, never the project checkout."""
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / 'deploy/scripts/package_release.py'
spec = importlib.util.spec_from_file_location('package_release', SCRIPT)
packager = importlib.util.module_from_spec(spec)
spec.loader.exec_module(packager)


@pytest.fixture
def source(tmp_path, request):
    root = tmp_path / 'source'
    for name, data in {
        'backend/app/main.py': 'original', 'backend/migrations/env.py': '# migration',
        'backend/scripts/init.py': '# init', 'backend/requirements.txt': 'fastapi',
        'backend/alembic.ini': '[alembic]', 'deploy/scripts/install.sh': '#!/bin/sh\n',
        'deploy/config/kardex.env.example': 'DATABASE_URL=REQUIRED',
        'frontend/dist/index.html': '<html>production</html>',
    }.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(data, encoding='utf-8', newline='\n')
    from kardex_test_network import permitir_git_fixture
    permission = permitir_git_fixture(root)
    permission.__enter__()
    request.addfinalizer(lambda: permission.__exit__(None,None,None))
    for args in (('init', '-q'), ('add', '.'), ('-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid', 'commit', '-qm', 'fixture')):
        subprocess.run(['git', '-C', str(root), *args], capture_output=True, check=True)
    return root


def test_snapshot_includes_modified_and_untracked_code_with_verifiable_manifest(source, tmp_path):
    (source / 'backend/app/main.py').write_text('latest Claude + Codex')
    (source / 'backend/app/worker.py').write_text('new untracked worker')
    before = subprocess.check_output(['git', '-C', str(source), 'status', '--porcelain'])
    output = tmp_path / 'release'
    packager.package_release(source, output)
    assert (output / 'backend/app/worker.py').read_text() == 'new untracked worker'
    assert (output / 'backend/app/main.py').read_text() == 'latest Claude + Codex'
    receipt = json.loads((output / 'RELEASE.json').read_text())
    assert receipt['source'] == 'WORKTREE_SNAPSHOT'
    assert receipt['approval'] == 'PENDING_OWNER_RELEASE_REVIEW'
    for line in (output / 'RELEASE_SHA256SUMS').read_text().splitlines():
        digest, name = line.split('  ', 1)
        assert name != 'RELEASE_SHA256SUMS'
        assert hashlib.sha256((output / name).read_bytes()).hexdigest() == digest
    assert subprocess.check_output(['git', '-C', str(source), 'status', '--porcelain']) == before


def test_snapshot_excludes_databases_keys_env_storage_and_dependencies(source, tmp_path):
    forbidden = ('backend/app/.env', 'backend/app/key.p12', 'backend/app/secrets/sol.json',
                 'backend/app/storage/doc.pdf', 'backend/app/__pycache__/cache.pyc',
                 'backend/.venv/secret.txt', 'backend/pilot.dump', 'frontend/.env')
    for name in forbidden:
        path = source / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text('PRIVATE')
    output = tmp_path / 'release'
    packager.package_release(source, output)
    assert all(not (output / name).exists() for name in forbidden)
    assert (output / 'deploy/config/kardex.env.example').exists()


def test_refuses_overwrite_and_output_inside_source(source, tmp_path):
    with pytest.raises(ValueError, match='fuera'):
        packager.package_release(source, source / 'release')
    output = tmp_path / 'existing'
    output.mkdir()
    (output / 'keep').write_text('unique data')
    with pytest.raises(ValueError, match='no se sobrescribe'):
        packager.package_release(source, output)
    assert (output / 'keep').read_text() == 'unique data'


def test_missing_frontend_fails_before_staging(source, tmp_path):
    (source / 'frontend/dist/index.html').unlink()
    with pytest.raises(ValueError, match='index.html'):
        packager.package_release(source, tmp_path / 'release')
    assert not list(tmp_path.glob('.kardex-release-*'))


def test_refuses_junction_without_following_it(source, tmp_path):
    target = tmp_path / 'private'
    target.mkdir()
    (target / 'private.txt').write_text('private')
    junction = source / 'backend/app/linked'
    import os
    if os.name == 'nt':
        import _winapi
        _winapi.CreateJunction(str(target), str(junction))
    else:
        junction.symlink_to(target, target_is_directory=True)
    try:
        with pytest.raises(ValueError, match='enlaces'):
            packager.package_release(source, tmp_path / 'release')
        assert (target / 'private.txt').read_text() == 'private'
    finally:
        if os.name == 'nt': junction.rmdir()
        else: junction.unlink()


def test_refuses_windows_shell_scripts_in_linux_release(source, tmp_path):
    (source / 'deploy/scripts/install.sh').write_bytes(b'#!/usr/bin/env bash\r\nset -euo pipefail\r\n')
    with pytest.raises(ValueError, match='LF'):
        packager.package_release(source, tmp_path / 'release')
    assert not (tmp_path / 'release').exists()
    assert not list(tmp_path.glob('.kardex-release-*'))


def test_snapshot_excludes_editor_and_recovery_copies(source, tmp_path):
    copies = ('backend/app/main.py.backup_historial_40', 'backend/app/main.py.bak',
              'backend/app/main.py.orig', 'backend/app/main.py.rej', 'backend/app/main.py~')
    for name in copies:
        (source / name).write_text('obsolete source, not a product asset')
    output = tmp_path / 'release'
    packager.package_release(source, output)
    assert all(not (output / name).exists() for name in copies)
    assert (output / 'backend/app/main.py').exists()


def test_deployment_shell_sources_have_linux_line_endings():
    for script in SCRIPT.parent.glob('*.sh'):
        assert b'\r' not in script.read_bytes(), f'Linux shell script requires LF: {script.name}'


def test_same_sources_produce_identical_release_bytes(source, tmp_path):
    first, second = tmp_path / 'release_a', tmp_path / 'release_b'
    packager.package_release(source, first)
    packager.package_release(source, second)
    files = sorted(p.relative_to(first) for p in first.rglob('*') if p.is_file())
    assert files == sorted(p.relative_to(second) for p in second.rglob('*') if p.is_file())
    assert all((first / p).read_bytes() == (second / p).read_bytes() for p in files)
