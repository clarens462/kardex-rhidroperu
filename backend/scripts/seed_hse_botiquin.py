from datetime import date
import argparse
from decimal import Decimal

from sqlalchemy import select, func

from app.database.connection import SessionLocal
from app.models.producto import Producto
from app.services.proyecto_scope import contexto_operativo_verificado
from app.services.auditoria import registrar_auditoria
from app.models.inspeccion_hse import (
    ChecklistHSE,
    ChecklistHSEItem,
)


CHECKLIST_CODIGO = "HSE-F-00-34"
CHECKLIST_VERSION = 4


ITEMS = [
    ("BOT-001", "Frasco de agua oxigenada 120ml", "RHP-BOT-AGOX", "6"),
    ("BOT-002", "Paquetes de guantes quirúrgicos", "RHP-BOT-GUA", "1"),
    ("BOT-003", "Frasco de yodopovidona 120ml antiseptico", "RHP-BOT-YOD", "1"),
    ("BOT-004", "Frasco de colirio de 10ml", "RHP-BOT-COL", "1"),
    ("BOT-005", "Paquetes de gasas esterilizadas de 10 cm x 10 cm", "RHP-BOT-GAS", "1"),
    ("BOT-006", "Frasco de alcohol mediano 120 ml", "RHP-BOT-ALC", "6"),
    ("BOT-007", "Paquetes de apósitos 10 x 10 cm", "RHP-BOT-APO", "2"),
    ("BOT-008", "Rollo de esparadrapo 5 cm x 4.5 mts", "RHP-BOT-ESP", "8"),
    ("BOT-009", "Rollo de venda elastica de 4 pulgadas x 5 yardas", "RHP-BOT-VEN-4X5", "4"),
    ("BOT-010", "Rollo de venda elastica de 3 pulg x 5 yardas", "RHP-BOT-VEN-3X5", "4"),
    ("BOT-011", "Paquete de algodon x 100gr", "RHP-BOT-ALG", "1"),
    ("BOT-012", "Vendas triangular o cabestrillo", "RHP-BOT-CAB", "1"),
    ("BOT-013", "Frasco de solucion de cloruro de sodio 1000 MLT", "RHP-BOT-CSO", "10"),
    ("BOT-014", "Paletas baja lenguas", "RHP-BOT-BAJ", "1"),
    ("BOT-015", "Jabon desinfectante", "RHP-BOT-JAB", "10"),
    ("BOT-016", "Bandas adhesivas-curitas", "RHP-BOT-CUR", "1"),
    ("BOT-017", "Tijera quirurgica no esteril", "RHP-BOT-TIJ", "2"),
    ("BOT-018", "Paquete de gasa tipo jelonet", "RHP-BOT-JEL", "1"),
    ("BOT-019", "Pinza quirurgica no esteril", "RHP-BOT-PIN", "1"),
]


def main(argv=None):
    parser = argparse.ArgumentParser(description='Seed checklist within an explicitly authorized company.')
    parser.add_argument('--usuario-id', type=int, required=True)
    args = parser.parse_args(argv)
    db = SessionLocal()

    try:
        actor = contexto_operativo_verificado(db, args.usuario_id, permiso_codigo='checklists.crear')
        if actor.rol not in {'ADMIN', 'HSE'}:
            raise RuntimeError('Actor no autorizado para el seed HSE.')
        print("")
        print("=" * 72)
        print(" SEED HSE - CHECKLIST BOTIQUIN")
        print("=" * 72)

        # ------------------------------------------------------------
        # 1. Verificar productos fuente
        # ------------------------------------------------------------
        print("")
        print("===== VERIFICANDO PRODUCTOS HSE-BOT =====")

        productos = {}

        for _, descripcion, codigo, _ in ITEMS:
            producto = db.scalar(
                select(Producto).where(
                    func.upper(Producto.codigo) == codigo.upper()
                )
            )

            if producto is None:
                raise RuntimeError(
                    f"No existe el producto requerido: {codigo}"
                )

            if hasattr(producto, "activo") and not producto.activo:
                raise RuntimeError(
                    f"El producto esta inactivo: {codigo}"
                )

            productos[codigo] = producto

            print(
                f"OK | ID={producto.id} | "
                f"{producto.codigo} | "
                f"{producto.descripcion} | "
                f"UNIDAD={producto.unidad}"
            )

        print("")
        print(f"PRODUCTOS VERIFICADOS: {len(productos)}")

        # ------------------------------------------------------------
        # 2. Buscar checklist existente
        # ------------------------------------------------------------
        print("")
        print("===== VERIFICANDO CHECKLIST =====")

        checklist = db.scalar(
            select(ChecklistHSE).where(
                ChecklistHSE.codigo == CHECKLIST_CODIGO,
                ChecklistHSE.version == CHECKLIST_VERSION,
            )
        )

        # ------------------------------------------------------------
        # 3. Si ya existe, validar que sea exactamente igual
        # ------------------------------------------------------------
        if checklist is not None:

            print(
                f"YA EXISTE | ID={checklist.id} | "
                f"{checklist.codigo} | "
                f"VERSION={checklist.version}"
            )

            if checklist.tipo_activo != "BOTIQUIN":
                raise RuntimeError(
                    "El checklist existente tiene un tipo_activo diferente."
                )

            items_existentes = db.scalars(
                select(ChecklistHSEItem)
                .where(
                    ChecklistHSEItem.checklist_id == checklist.id,
                    ChecklistHSEItem.activo.is_(True),
                )
                .order_by(
                    ChecklistHSEItem.orden,
                    ChecklistHSEItem.id,
                )
            ).all()

            if len(items_existentes) != len(ITEMS):
                raise RuntimeError(
                    f"Checklist existente inconsistente: "
                    f"{len(items_existentes)} items; "
                    f"se esperaban {len(ITEMS)}."
                )

            for existente, esperado in zip(items_existentes, ITEMS):

                codigo_item, descripcion, producto_codigo, cantidad = esperado
                producto = productos[producto_codigo]

                if existente.codigo != codigo_item:
                    raise RuntimeError(
                        f"Item inconsistente: "
                        f"BD={existente.codigo} "
                        f"ESPERADO={codigo_item}"
                    )

                if existente.producto_id != producto.id:
                    raise RuntimeError(
                        f"Producto inconsistente en {codigo_item}: "
                        f"BD={existente.producto_id} "
                        f"ESPERADO={producto.id}"
                    )

                if Decimal(str(existente.cantidad_requerida)) != Decimal(cantidad):
                    raise RuntimeError(
                        f"Cantidad inconsistente en {codigo_item}: "
                        f"BD={existente.cantidad_requerida} "
                        f"ESPERADO={cantidad}"
                    )

            db.rollback()

            print("")
            print("CHECKLIST_EXISTENTE_Y_VALIDADO_OK")
            return

        # ------------------------------------------------------------
        # 4. Crear checklist
        # ------------------------------------------------------------
        print("")
        print("===== CREANDO CHECKLIST =====")

        checklist = ChecklistHSE(
            codigo=CHECKLIST_CODIGO,
            nombre=(
                "Inspeccion de Botiquin para Atencion "
                "en Primeros Auxilios Tipo I"
            ),
            tipo_activo="BOTIQUIN",
            version=CHECKLIST_VERSION,
            vigencia_desde=date(2024, 2, 15),
            vigencia_hasta=None,
            observacion=(
                "Fuente: HSE-F-00-34, version 04, "
                "fecha de aprobacion 15/02/2024."
            ),
            activo=True,
        )

        db.add(checklist)
        db.flush()

        print(
            f"CHECKLIST CREADO | ID={checklist.id} | "
            f"{checklist.codigo} | VERSION={checklist.version}"
        )

        # ------------------------------------------------------------
        # 5. Crear items
        # ------------------------------------------------------------
        print("")
        print("===== CREANDO ITEMS =====")

        for orden, (
            codigo_item,
            descripcion,
            producto_codigo,
            cantidad,
        ) in enumerate(ITEMS, start=1):

            producto = productos[producto_codigo]

            item = ChecklistHSEItem(
                checklist_id=checklist.id,
                codigo=codigo_item,
                descripcion=descripcion,
                tipo_control="CANTIDAD",
                producto_id=producto.id,
                cantidad_requerida=Decimal(cantidad),
                unidad=producto.unidad,
                orden=orden,
                obligatorio=True,
                permite_reposicion=True,
                activo=True,
                observacion=None,
            )

            db.add(item)

            print(
                f"{orden:02d} | {codigo_item} | "
                f"{producto.codigo} | "
                f"CANTIDAD={cantidad} | "
                f"UNIDAD={producto.unidad}"
            )

        db.flush()

        # ------------------------------------------------------------
        # 6. Verificacion antes del commit
        # ------------------------------------------------------------
        print("")
        print("===== VERIFICACION PRE-COMMIT =====")

        cantidad_items = db.scalar(
            select(func.count(ChecklistHSEItem.id)).where(
                ChecklistHSEItem.checklist_id == checklist.id,
                ChecklistHSEItem.activo.is_(True),
            )
        )

        if cantidad_items != len(ITEMS):
            raise RuntimeError(
                f"Cantidad de items invalida antes del commit: "
                f"{cantidad_items}"
            )

        print(f"ITEMS VERIFICADOS: {cantidad_items}")

        # ------------------------------------------------------------
        # 7. Commit
        # ------------------------------------------------------------
        registrar_auditoria(db=db, usuario_id=actor.id, accion='SEED_CHECKLIST_BOTIQUIN',
                           entidad='CHECKLIST_HSE', entidad_id=checklist.id,
                           detalle='Seed server-side HSE-F-00-34 version 4.')
        db.commit()

        print("")
        print("===== COMMIT =====")
        print("CHECKLIST_HSE_INSERTADO_OK")

        # ------------------------------------------------------------
        # 8. Verificacion posterior al commit
        # ------------------------------------------------------------
        checklist_db = db.scalar(
            select(ChecklistHSE).where(
                ChecklistHSE.codigo == CHECKLIST_CODIGO,
                ChecklistHSE.version == CHECKLIST_VERSION,
            )
        )

        if checklist_db is None:
            raise RuntimeError(
                "El checklist no existe despues del commit."
            )

        items_db = db.scalar(
            select(func.count(ChecklistHSEItem.id)).where(
                ChecklistHSEItem.checklist_id == checklist_db.id,
                ChecklistHSEItem.activo.is_(True),
            )
        )

        print("")
        print("===== VERIFICACION POST-COMMIT =====")
        print(
            f"CHECKLIST ID : {checklist_db.id}"
        )
        print(
            f"CODIGO       : {checklist_db.codigo}"
        )
        print(
            f"TIPO         : {checklist_db.tipo_activo}"
        )
        print(
            f"VERSION      : {checklist_db.version}"
        )
        print(
            f"ITEMS ACTIVOS: {items_db}"
        )

        if items_db != len(ITEMS):
            raise RuntimeError(
                "La cantidad final de items no coincide."
            )

        print("")
        print("=" * 72)
        print(" HSE BOTIQUIN SEED COMPLETADO")
        print("=" * 72)

    except Exception:
        db.rollback()
        print("")
        print("=" * 72)
        print(" ROLLBACK EJECUTADO")
        print("=" * 72)
        raise

    finally:
        db.close()


if __name__ == "__main__":
    main()
