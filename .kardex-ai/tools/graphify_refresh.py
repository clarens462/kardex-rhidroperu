"""Graphify maintenance after every relevant change (rule: GRAPHIFY FIRST, keep the index current).

Runs the officially supported incremental `graphify update .` (AST only, no LLM), WITHOUT truncating its output (piping it
into `head` kills the process before graph.json is written), verifies the graph was rewritten, checks that the expected
symbols exist (`graphify explain`), and records the indexed state in .kardex-ai/GRAPHIFY_STATE.json.
Usage:  backend\\.venv\\Scripts\\python.exe .kardex-ai/tools/graphify_refresh.py [--expect "symbol()" ...] [--label text]
"""
import argparse, datetime as dt, hashlib, json, subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
GRAPHIFY = Path.home() / '.local/bin/graphify.exe'
GRAPH = ROOT / 'graphify-out/graph.json'
STATE = ROOT / '.kardex-ai/GRAPHIFY_STATE.json'
LOG = ROOT / '.kardex-ai/graphify_last_update.log'


def run(*args, timeout=1800):
    return subprocess.run([str(GRAPHIFY), *args], cwd=ROOT, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=timeout)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--expect', nargs='*', default=[])
    ap.add_argument('--label', default='')
    args = ap.parse_args()
    before = GRAPH.stat().st_mtime if GRAPH.exists() else 0
    r = run('update', '.')
    LOG.write_text(r.stdout + r.stderr, encoding='utf-8')
    rewritten = GRAPH.exists() and GRAPH.stat().st_mtime > before
    # graphify skips writing when the AST topology is unchanged: that is a current index, not a failure.
    unchanged = 'No code-graph topology changes detected' in (r.stdout + r.stderr)
    graph = json.loads(GRAPH.read_text(encoding='utf-8'))
    # 'label' or 'label@path/fragment'; checked in graph.json (explain refuses ambiguous labels shared by several files).
    present = lambda e: any(n.get('label') == e.split('@')[0] and (('@' not in e) or e.split('@', 1)[1] in (n.get('source_file') or ''))
                            for n in graph.get('nodes', []))
    missing = [e for e in args.expect if not present(e)]
    status = subprocess.run(['git', 'status', '--porcelain=v1', '--untracked-files=all'], cwd=ROOT, capture_output=True).stdout
    state = dict(
        updated_at=dt.datetime.now().isoformat(timespec='seconds'), label=args.label, graphify_exit=r.returncode, graph_rewritten=rewritten, topology_unchanged=unchanged,
        head=subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=ROOT, capture_output=True, text=True).stdout.strip(),
        worktree_fingerprint=hashlib.sha256(status).hexdigest(), worktree_entries=len(status.splitlines()),
        graph_sha256=hashlib.sha256(GRAPH.read_bytes()).hexdigest(), nodes=len(graph.get('nodes', [])), edges=len(graph.get('links', graph.get('edges', []))),
        expected_symbols=args.expect, missing_symbols=missing,
        stale_nodes=sorted({n['source_file'] for n in graph.get('nodes', []) if n.get('source_file') and not (ROOT / n['source_file']).exists()})[:50],
        summary=next((l.strip() for l in (r.stdout + r.stderr).splitlines() if 'Rebuilt:' in l), ''))
    STATE.write_text(json.dumps(state, indent=1), encoding='utf-8')
    print(json.dumps(state))
    sys.exit(0 if r.returncode == 0 and (rewritten or unchanged) and not missing and not state['stale_nodes'] else 1)


if __name__ == '__main__':
    main()
