"""Reutiliza las aserciones históricas con la identidad de los clientes limpios."""
import json
import os
from pathlib import Path


def pytest_collection_modifyitems(items):
    cfg = Path(os.environ['KARDEX_CFG_DIR'])
    for module in {item.module for item in items}:
        if Path(module.__file__).name == 'test_worker_v9.py':
            module.RUC = {n: json.loads((cfg / f'cliente_{n}.json').read_text(encoding='utf-8'))['organizacion']['ruc'] for n in 'ab'}
            assert module.RUC['a'] != module.RUC['b']
