"""Reuse identical scalar SELECTs inside one explicitly opted-in read request.

The permission evaluator still runs for every resource. Results never survive this
context or cross Session/principal boundaries; ORM scope handlers stay unchanged.
"""
from contextlib import contextmanager
from sqlalchemy import event
from sqlalchemy.sql.elements import TextClause
from sqlalchemy.sql.selectable import Select


@contextmanager
def reutilizar_lecturas(db, actor):
    principal = (actor.tenant_id, actor.id, actor.rol_id, actor.rol)
    results = {}

    def execute(state):
        statement = state.statement
        if not isinstance(statement, (TextClause, Select)) or state.is_orm_statement:
            if not state.is_select:
                results.clear()
            return None
        compiled = statement.compile()
        sql = str(compiled).strip()
        upper = sql.upper()
        # No locks, session configuration, sequences, or non-SELECT operations.
        if not upper.startswith('SELECT') or any(word in upper for word in (
            'FOR UPDATE', 'FOR SHARE', 'FOR NO KEY UPDATE', 'FOR KEY SHARE',
            'SET_CONFIG(', 'NEXTVAL(', 'SETVAL(', 'ADVISORY',
        )):
            results.clear()
            return None
        current = (actor.tenant_id, actor.id, actor.rol_id, actor.rol)
        if current != principal:
            results.clear()
            return None
        parameters = state.parameters or {}
        if not isinstance(parameters, dict):
            return None
        bindings = {**compiled.params, **parameters}
        key = (db.info.get('project_principal'), sql, repr(sorted(bindings.items())))
        if key not in results:
            results[key] = state.invoke_statement().freeze()
        return results[key]()

    event.listen(db, 'do_orm_execute', execute, retval=True)
    def flushed(*args):
        results.clear()
    event.listen(db, 'after_flush', flushed)
    try:
        yield
    finally:
        event.remove(db, 'do_orm_execute', execute)
        event.remove(db, 'after_flush', flushed)
        results.clear()
