# Empresa compradora V10 — especificación aprobada

ESTADO = APPROVED_BY_OWNER. Aprobación explícita recibida en esta sesión: «Apruebo la especificación y la política histórica». Autoriza implementación y pruebas desechables; no aplicar a instalaciones persistentes.

Fuente recuperada: D:/proyectos/kardex-rhidroperu/.kardex-ai/diagnostics/comercial-post-v9/DISENO_EMPRESA_COMPRADORA.md.
Estado textual original: «PROPUESTA, sin implementar. Espera tu decisión». SHA256: caa07beb30da7a48626640b7968cae52aee3d835fa3fc1d940554db32d659644.

## Reglas verificadas

Las siete reglas del propietario coinciden con la intención del documento: comprador jurídico real; puede ser principal o vinculada; selección explícita entre opciones; snapshot al crear; posteriores cambios del maestro no alteran nuevas órdenes emitidas; no rellenar artificialmente las antiguas; no derivar del dueño del proyecto. El documento no contiene aprobación definitiva y deja abiertas tres decisiones.

El modelo actual conserva snapshots del proveedor/proyecto y datos_pdf, pero no comprador. La API de creación no admite comprador. El frontend de nueva orden no lo selecciona. El PDF consulta actualmente el perfil vigente de la principal. empresas_gestionadas ya contiene razón social, RUC, domicilio fiscal y dirección para documentos; el formulario los muestra solo para PRINCIPAL. Se reutilizarán modelo, permisos y componentes existentes.

## Implementación autorizada

1. Empresa compradora activa del tenant del actor, PRINCIPAL o VINCULADA, con datos fiscales completos y RUC válido. No aceptar una empresa ajena/inactiva/incompleta.
2. Selección explícita obligatoria al crear toda nueva orden; sin preselección por proyecto, organización o posición en el catálogo.
3. Añadir los cinco campos nulos propuestos originalmente a ordenes_compra: empresa_compradora_id y cuatro snapshots (razón social, RUC, domicilio, dirección documental). Solo las nuevas órdenes reciben valores. Se probaría una migración aditiva reversible sobre PostgreSQL desechable, sin tocar instalaciones persistentes.
4. Los snapshots se capturan una sola vez. Nuevas versiones heredan comprador y foto; no permiten cambiar la identidad a través del payload. Corregir una compradora errónea exige una orden nueva conforme al flujo vigente, sin reescribir versiones históricas.
5. El PDF y la consulta de la orden usan esos snapshots. Cambiar/desactivar el maestro no cambia la identidad ya emitida. Un snapshot incompleto falla cerrado; no se sustituye con la principal ni con variables de entorno.
6. Mostrar los datos fiscales también para vinculadas en el formulario empresarial existente, sin rediseño. El selector de orden se obtiene de un catálogo autorizado del mismo tenant.
7. Numeración: conservar por organización, según la propuesta original. No implementar contabilidad intercompañía ni numeración por compradora. La validación tributaria real sigue como gate separado.

## Límite histórico que necesita decisión expresa

No se puede reconstruir la identidad fiscal original de una orden antigua sin snapshot. No se tocarán ni rellenarán sus filas. La propuesta original conserva su generación dinámica de PDF actual; eso NO garantiza que el PDF histórico permanezca idéntico tras editar el maestro. La política histórica aprobada conserva las órdenes y archivos existentes, pero impide generar automáticamente nuevos PDF con una identidad inferida cuando falta snapshot, explicando el motivo. El propietario aprobó expresamente esta diferencia con el fallback del documento original; se implementó y probó en el candidato, sin aplicarla a instalaciones persistentes.

## Aceptación funcional requerida

PostgreSQL y frontend reales: dos compradoras válidas del mismo tenant; principal y vinculada; selección obligatoria; no inferir proyecto; empresa ajena/inactiva/incompleta rechazada; importes/stock/pagos/recepción sin cambio; PDF con compradora elegida; cambios posteriores del maestro no alteran PDF ni snapshot; nueva versión hereda identidad; órdenes antiguas no se actualizan; política histórica aprobada; aislamiento entre instalaciones. Mantener contratos congelados y actualizar únicamente el sucesor candidato con controles negativos nuevos.

Aprobación solicitada: puntos1–7 y política histórica del párrafo anterior. Aprobación del propietario recibida: PURCHASER_FISCAL_DESIGN=APPROVED; se implementa en el candidato y se verifica en ensayos. Continúan las demás tareas autorizadas del cierre.
