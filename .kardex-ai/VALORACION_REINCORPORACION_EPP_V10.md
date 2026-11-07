# Valoración de reincorporación EPP — APROBADA

ESTADO=APPROVED_BY_OWNER. Aprobación expresa: «Apruebo conservar el costo FIFO original».
EPP_RETURNS_POLICY=APPROVED_WITH_INSPECTION
EPP_REUSE_POLICY=APPROVED
EPP_STOCK_REINTEGRATION=ALLOWED_ONLY_AFTER_AUTHORIZED_APPROVAL

La entrega conserva consumo_fifo_id, lote_id, cantidad y costo unitario real. La devolución general aplica mayor costo histórico y almacén PRINCIPAL; no se reutiliza su valoración para EPP.

Regla aprobada: devolución enlazada al consumo/lote original. Tras inspección APTO, condiciones de categoría/fabricante vigentes y autorización independiente, se crea un movimiento DEVOLUCION y un lote nuevo en el almacén EPP configurado. Se conserva costo_unitario_real del consumo original, sin depreciación, máximos históricos ni precios introducidos por el usuario. El total aplica cantidad × costo con el redondeo monetario existente. Fecha del lote = fecha de reincorporación. Los lotes y consumos históricos no se reabren, borran ni revalúan. Una segunda entrega consume el lote recuperado por FIFO normal.

Una clave de aprobación no puede ingresar stock otra vez, aunque el movimiento se anule después. Solo una reincorporación vigente por devolución. Una anulación de ingreso sin consumo revierte únicamente su lote y stock, devuelve el EPP a custodia APTO y conserva el evento; una nueva autorización lleva otra clave/documento. Si el lote recuperado tiene consumo FIFO posterior, se bloquea su anulación. Tampoco se anula la devolución de custodia mientras exista ingreso vigente.

No reincorporar durante inventario físico abierto. Una referencia FIFO alterada, catálogo/categoría/marca/norma cambiado o condiciones de fabricante distintas a la inspección falla cerrado. No se migran instalaciones persistentes ni se activan operaciones tributarias reales por esta aprobación.
