// Display metadata only. API/PDP remain the only authorization authority.
// Provenance: diagnostics/role-ux-v2/CAPABILITY_CLASSIFICATION.json. Proposed risk is not policy.
export const capabilityPresentation = {
  "activos.asignaciones.crear": {
    "module": "HSE",
    "submodule": "Activos HSE",
    "resource": "Activos HSE · asignaciones",
    "action": "Crear",
    "column": "Crear",
    "label": "Crear asignaciones de activos",
    "risk": "Medio (mutación)",
    "classification": "Candidata a delegable con controles",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/activos_hse.py:189 · asignar_o_trasladar_activo",
      "backend/app/services/activo_hse.py:747 · asignar_activo_hse"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "activos.cerrar_asignacion": {
    "module": "HSE",
    "submodule": "Activos HSE",
    "resource": "Activos HSE",
    "action": "Cerrar asignación",
    "column": "Otras acciones",
    "label": "Cerrar asignación activos hse",
    "risk": "Medio (mutación)",
    "classification": "Candidata a delegable con controles",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/activos_hse.py:227 · cerrar_asignacion",
      "backend/app/services/activo_hse.py:947 · cerrar_asignacion_activo_hse"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "activos.crear": {
    "module": "HSE",
    "submodule": "Activos HSE",
    "resource": "Activos HSE",
    "action": "Crear",
    "column": "Crear",
    "label": "Crear activos hse",
    "risk": "Medio (mutación)",
    "classification": "Candidata a delegable con controles",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/activos_hse.py:90 · registrar_activo_hse",
      "backend/app/services/activo_hse.py:334 · crear_activo_hse"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "activos.editar": {
    "module": "HSE",
    "submodule": "Activos HSE",
    "resource": "Activos HSE",
    "action": "Modificar",
    "column": "Modificar",
    "label": "Modificar activos hse",
    "risk": "Medio (mutación)",
    "classification": "Candidata a delegable con controles",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/activos_hse.py:150 · modificar_activo_hse",
      "backend/app/services/activo_hse.py:563 · actualizar_activo_hse"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "activos.historial.ver": {
    "module": "HSE",
    "submodule": "Activos HSE",
    "resource": "Activos HSE · historial",
    "action": "Consultar",
    "column": "Consultar",
    "label": "Consultar historial",
    "risk": "Bajo (consulta)",
    "classification": "Candidata a delegable con controles",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/activos_hse.py:269 · consultar_historial_activo",
      "backend/app/services/activo_hse.py:1031 · obtener_historial_activo_hse"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "activos.inspecciones.ver": {
    "module": "HSE",
    "submodule": "Activos HSE",
    "resource": "Activos HSE · inspecciones",
    "action": "Consultar",
    "column": "Consultar",
    "label": "Consultar inspecciones",
    "risk": "Bajo (consulta)",
    "classification": "Candidata a delegable con controles",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/inspecciones_hse.py:113 · consultar_inspecciones_activo",
      "backend/app/services/inspeccion_hse.py:1513 · listar_inspecciones_activo_hse"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "activos.ver": {
    "module": "HSE",
    "submodule": "Activos HSE",
    "resource": "Activos HSE",
    "action": "Consultar",
    "column": "Consultar",
    "label": "Consultar activos hse",
    "risk": "Bajo (consulta)",
    "classification": "Candidata a delegable con controles",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/activos_hse.py:55 · consultar_activos_hse",
      "backend/app/api/activos_hse.py:126 · consultar_activo_hse",
      "backend/app/services/activo_hse.py:464 · listar_activos_hse",
      "backend/app/services/activo_hse.py:541 · obtener_activo_hse"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "almacenes.crear": {
    "module": "Maestros",
    "submodule": "Almacenes",
    "resource": "Almacenes",
    "action": "Crear",
    "column": "Crear",
    "label": "Crear almacenes",
    "risk": "Medio (mutación)",
    "classification": "Candidata a delegable con controles",
    "description": "Gestión manual de almacenes",
    "scopes": [
      "tenant"
    ],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/almacenes.py:24 · capacidades_almacenes",
      "backend/app/services/almacen.py:54 · guardar_almacen"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "almacenes.editar": {
    "module": "Maestros",
    "submodule": "Almacenes",
    "resource": "Almacenes",
    "action": "Modificar",
    "column": "Modificar",
    "label": "Modificar almacenes",
    "risk": "Medio (mutación)",
    "classification": "Candidata a delegable con controles",
    "description": "Gestión manual de almacenes",
    "scopes": [
      "almacen",
      "tenant"
    ],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/almacenes.py:16 · respuesta",
      "backend/app/services/almacen.py:54 · guardar_almacen"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "almacenes.estado.editar": {
    "module": "Maestros",
    "submodule": "Almacenes",
    "resource": "Almacenes · estado",
    "action": "Modificar",
    "column": "Modificar",
    "label": "Modificar estado",
    "risk": "Medio (mutación)",
    "classification": "Candidata a delegable con controles",
    "description": "Gestión manual de almacenes",
    "scopes": [
      "almacen",
      "tenant"
    ],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/almacenes.py:16 · respuesta",
      "backend/app/services/almacen.py:54 · guardar_almacen"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "almacenes.ver": {
    "module": "Maestros",
    "submodule": "Almacenes",
    "resource": "Almacenes",
    "action": "Consultar",
    "column": "Consultar",
    "label": "Consultar almacenes",
    "risk": "Bajo (consulta)",
    "classification": "Candidata a delegable con controles",
    "description": "Gestión manual de almacenes",
    "scopes": [
      "tenant"
    ],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/almacenes.py:24 · capacidades_almacenes",
      "backend/app/api/almacenes.py:32 · listar_almacenes",
      "backend/app/services/almacen.py:14 · permitido"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "auditoria.ver": {
    "module": "Administración",
    "submodule": "Auditoría",
    "resource": "Auditoría",
    "action": "Consultar",
    "column": "Consultar",
    "label": "Consultar auditoría",
    "risk": "Administrativo/restringido",
    "classification": "Reservada/no delegable",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/auditoria.py:37 · listar_auditoria",
      "backend/app/services/auditoria.py:8 · criterio_auditoria_visible"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "cargos.crear": {
    "module": "Maestros",
    "submodule": "Cargos",
    "resource": "Cargos",
    "action": "Crear",
    "column": "Crear",
    "label": "Crear cargos",
    "risk": "Medio (mutación)",
    "classification": "Candidata a delegable con controles",
    "description": "",
    "scopes": [
      "tenant"
    ],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/configuracion_integrada.py:37 · capacidades",
      "backend/app/api/personal_matriz_epp.py:83 · registrar_cargo",
      "backend/app/services/personal_matriz_epp.py:146 · crear_cargo"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "cargos.editar": {
    "module": "Maestros",
    "submodule": "Cargos",
    "resource": "Cargos",
    "action": "Modificar",
    "column": "Modificar",
    "label": "Modificar cargos",
    "risk": "Medio (mutación)",
    "classification": "Candidata a delegable con controles",
    "description": "",
    "scopes": [
      "tenant"
    ],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/configuracion_integrada.py:37 · capacidades",
      "backend/app/api/personal_matriz_epp.py:114 · modificar_cargo",
      "backend/app/services/personal_matriz_epp.py:232 · actualizar_cargo"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "cargos.ver": {
    "module": "Maestros",
    "submodule": "Cargos",
    "resource": "Cargos",
    "action": "Consultar",
    "column": "Consultar",
    "label": "Consultar cargos",
    "risk": "Bajo (consulta)",
    "classification": "Candidata a delegable con controles",
    "description": "",
    "scopes": [
      "tenant"
    ],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/configuracion_integrada.py:37 · capacidades",
      "backend/app/api/personal_matriz_epp.py:63 · consultar_cargos",
      "backend/app/services/configuracion_integrada.py:83 · plantilla_trabajadores",
      "backend/app/services/configuracion_integrada.py:127 · previsualizar_trabajadores",
      "backend/app/services/personal_matriz_epp.py:203 · listar_cargos"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "catalogos.almacenes.ver": {
    "module": "Maestros",
    "submodule": "Almacenes",
    "resource": "Almacenes · almacenes",
    "action": "Consultar",
    "column": "Consultar",
    "label": "Consultar almacenes",
    "risk": "Bajo (consulta)",
    "classification": "Candidata a delegable con controles",
    "description": "",
    "scopes": [
      "tenant"
    ],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/compras.py:323 · listar_almacenes_compra"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "catalogos.productos.crear": {
    "module": "Maestros",
    "submodule": "Productos",
    "resource": "Productos · productos",
    "action": "Crear",
    "column": "Crear",
    "label": "Crear productos",
    "risk": "Medio (mutación)",
    "classification": "Candidata a delegable con controles",
    "description": "",
    "scopes": [
      "tenant"
    ],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/compras.py:565 · crear_producto_catalogo_compra",
      "backend/app/api/configuracion_integrada.py:37 · capacidades",
      "backend/app/services/catalogos_compra.py:119 · crear_producto_compra",
      "backend/app/services/onboarding_autorizacion.py:22 · permitido",
      "backend/app/services/onboarding_productos.py:59 · preparar_catalogos",
      "backend/app/services/onboarding_productos.py:240 · confirmar_productos"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "catalogos.productos.ver": {
    "module": "Maestros",
    "submodule": "Productos",
    "resource": "Productos · productos",
    "action": "Consultar",
    "column": "Consultar",
    "label": "Consultar productos",
    "risk": "Bajo (consulta)",
    "classification": "Candidata a delegable con controles",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/requerimientos.py:67 · consultar_productos_catalogo",
      "backend/app/services/requerimiento.py:331 · listar_productos_catalogo_requerimiento"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "catalogos.proveedores.crear": {
    "module": "Maestros",
    "submodule": "Proveedores",
    "resource": "Proveedores · proveedores",
    "action": "Crear",
    "column": "Crear",
    "label": "Crear proveedores",
    "risk": "Medio (mutación)",
    "classification": "Candidata a delegable con controles",
    "description": "",
    "scopes": [
      "tenant"
    ],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/compras.py:420 · crear_proveedor_catalogo_compra",
      "backend/app/api/configuracion_integrada.py:37 · capacidades",
      "backend/app/services/catalogos_compra.py:34 · crear_proveedor_compra"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "catalogos.proveedores.ver": {
    "module": "Maestros",
    "submodule": "Proveedores",
    "resource": "Proveedores · proveedores",
    "action": "Consultar",
    "column": "Consultar",
    "label": "Consultar proveedores",
    "risk": "Administrativo/restringido",
    "classification": "Reservada/no delegable",
    "description": "",
    "scopes": [],
    "status": "Registrada: sin consumidor literal directo localizado; no se presume redundante",
    "dependencies": [],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "catalogos.unidades.gestionar": {
    "module": "Configuración inicial",
    "submodule": "Unidades",
    "resource": "Unidades · unidades",
    "action": "Administrar",
    "column": "Otras acciones",
    "label": "Administrar unidades",
    "risk": "Medio (mutación)",
    "classification": "Delegable actualmente",
    "description": "Configuración inicial de inventario",
    "scopes": [
      "tenant"
    ],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/services/onboarding_productos.py:59 · preparar_catalogos",
      "backend/app/services/onboarding_productos.py:68 · aprobar_unidad"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Solo tenant exacto; actor debe tener prueba efectiva no vencida y sin fin; rol no protegido/asignado."
    ]
  },
  "catalogos.unidades.ver": {
    "module": "Configuración inicial",
    "submodule": "Unidades",
    "resource": "Unidades · unidades",
    "action": "Consultar",
    "column": "Consultar",
    "label": "Consultar unidades",
    "risk": "Bajo (consulta)",
    "classification": "Candidata a delegable con controles",
    "description": "",
    "scopes": [
      "tenant"
    ],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/compras.py:451 · listar_unidades_compra"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "catalogos.ver": {
    "module": "Almacén",
    "submodule": "Compras / Requerimientos",
    "resource": "Compras / Requerimientos",
    "action": "Consultar",
    "column": "Consultar",
    "label": "Consultar compras / requerimientos",
    "risk": "Bajo (consulta)",
    "classification": "Candidata a delegable con controles",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/requerimientos.py:52 · consultar_catalogos",
      "backend/app/services/requerimiento.py:244 · listar_catalogos_requerimiento"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "checklists.crear": {
    "module": "HSE",
    "submodule": "Inspecciones",
    "resource": "Inspecciones",
    "action": "Crear",
    "column": "Crear",
    "label": "Crear inspecciones",
    "risk": "Medio (mutación)",
    "classification": "Candidata a delegable con controles",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/checklists_hse.py:76 · registrar_checklist",
      "backend/app/services/checklist_hse.py:432 · crear_checklist_hse"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "checklists.editar": {
    "module": "HSE",
    "submodule": "Inspecciones",
    "resource": "Inspecciones",
    "action": "Modificar",
    "column": "Modificar",
    "label": "Modificar inspecciones",
    "risk": "Medio (mutación)",
    "classification": "Candidata a delegable con controles",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/checklists_hse.py:126 · modificar_checklist",
      "backend/app/services/checklist_hse.py:806 · actualizar_checklist_hse"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "checklists.items.crear": {
    "module": "HSE",
    "submodule": "Inspecciones",
    "resource": "Inspecciones · ítems",
    "action": "Crear",
    "column": "Crear",
    "label": "Crear ítems",
    "risk": "Medio (mutación)",
    "classification": "Candidata a delegable con controles",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/checklists_hse.py:160 · registrar_item",
      "backend/app/services/checklist_hse.py:937 · agregar_item_checklist_hse"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "checklists.ver": {
    "module": "HSE",
    "submodule": "Inspecciones",
    "resource": "Inspecciones",
    "action": "Consultar",
    "column": "Consultar",
    "label": "Consultar inspecciones",
    "risk": "Bajo (consulta)",
    "classification": "Candidata a delegable con controles",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/checklists_hse.py:48 · consultar_checklists",
      "backend/app/api/checklists_hse.py:107 · consultar_checklist",
      "backend/app/services/checklist_hse.py:716 · listar_checklists_hse",
      "backend/app/services/checklist_hse.py:784 · obtener_checklist_hse"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "compras.catalogos.productos.ver": {
    "module": "Almacén",
    "submodule": "Compras",
    "resource": "Compras · catálogos / productos",
    "action": "Consultar",
    "column": "Consultar",
    "label": "Consultar catálogos / productos",
    "risk": "Bajo (consulta)",
    "classification": "Candidata a delegable con controles",
    "description": "",
    "scopes": [
      "tenant"
    ],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/compras.py:493 · listar_productos_compra",
      "backend/app/api/configuracion_integrada.py:37 · capacidades"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "compras.crear": {
    "module": "Almacén",
    "submodule": "Compras",
    "resource": "Compras",
    "action": "Crear",
    "column": "Crear",
    "label": "Crear compras",
    "risk": "Medio (mutación)",
    "classification": "Candidata a delegable con controles",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/compras.py:606 · crear_compra_desde_cotizacion_pagada",
      "backend/app/api/compras.py:648 · crear_compra_desde_pago_oc",
      "backend/app/api/compras.py:720 · crear_compra",
      "backend/app/services/cierre_inventario.py:429 · _aplicar_operacion_pendiente",
      "backend/app/services/cola_inventario.py:383 · intentar_encolar_compra",
      "backend/app/services/compra_requerimiento.py:886 · finalizar_vinculo_compra_requerimiento",
      "backend/app/services/compra_requerimiento.py:1077 · finalizar_compra_requerimiento_desde_cola",
      "backend/app/services/compra_requerimiento.py:1316 · registrar_compra_desde_cotizacion_legacy",
      "backend/app/services/compra_requerimiento.py:1357 · registrar_compra_desde_pago",
      "backend/app/services/inventario_fisico.py:953 · encolar_operacion_pendiente"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "compras.simular": {
    "module": "Almacén",
    "submodule": "Compras",
    "resource": "Compras",
    "action": "Simular",
    "column": "Otras acciones",
    "label": "Simular compras",
    "risk": "Medio (análisis/simulación)",
    "classification": "Candidata a delegable con controles",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/compras.py:684 · simular_compra"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "contabilidad.movimientos.crear": {
    "module": "Almacén",
    "submodule": "Movimientos / Contabilidad",
    "resource": "Movimientos / Contabilidad · movimientos contables",
    "action": "Crear",
    "column": "Crear",
    "label": "Crear movimientos contables",
    "risk": "Alto",
    "classification": "Sensible, requiere autorización especial",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/movimientos_financieros.py:105 · registrar_movimiento",
      "backend/app/services/movimiento_financiero.py:263 · crear_movimiento_financiero"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "contabilidad.movimientos.evidencia.crear": {
    "module": "Almacén",
    "submodule": "Movimientos / Contabilidad",
    "resource": "Movimientos / Contabilidad · movimientos contables / evidencia",
    "action": "Crear",
    "column": "Crear",
    "label": "Crear movimientos contables / evidencia",
    "risk": "Alto",
    "classification": "Sensible, requiere autorización especial",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/movimientos_financieros.py:181 · subir_evidencia",
      "backend/app/services/movimiento_financiero.py:609 · guardar_evidencia_financiera"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "contabilidad.movimientos.evidencia.ver": {
    "module": "Almacén",
    "submodule": "Movimientos / Contabilidad",
    "resource": "Movimientos / Contabilidad · movimientos contables / evidencia",
    "action": "Consultar",
    "column": "Consultar",
    "label": "Consultar movimientos contables / evidencia",
    "risk": "Bajo (consulta)",
    "classification": "Candidata a delegable con controles",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/movimientos_financieros.py:233 · ver_evidencia",
      "backend/app/services/movimiento_financiero.py:870 · obtener_evidencia_financiera"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "contabilidad.movimientos.saldos.ver": {
    "module": "Almacén",
    "submodule": "Movimientos / Contabilidad",
    "resource": "Movimientos / Contabilidad · movimientos contables / saldos",
    "action": "Consultar",
    "column": "Consultar",
    "label": "Consultar movimientos contables / saldos",
    "risk": "Bajo (consulta)",
    "classification": "Candidata a delegable con controles",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/movimientos_financieros.py:136 · consultar_saldos",
      "backend/app/services/movimiento_financiero.py:516 · obtener_saldos_financieros"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "contabilidad.movimientos.ver": {
    "module": "Almacén",
    "submodule": "Movimientos / Contabilidad",
    "resource": "Movimientos / Contabilidad · movimientos contables",
    "action": "Consultar",
    "column": "Consultar",
    "label": "Consultar movimientos contables",
    "risk": "Bajo (consulta)",
    "classification": "Candidata a delegable con controles",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/movimientos_financieros.py:56 · listar_movimientos",
      "backend/app/api/movimientos_financieros.py:160 · consultar_movimiento",
      "backend/app/services/movimiento_financiero.py:391 · listar_movimientos_financieros",
      "backend/app/services/movimiento_financiero.py:494 · obtener_movimiento_financiero"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "cotizaciones.aprobar_pago": {
    "module": "Almacén",
    "submodule": "Compras / Cotizaciones",
    "resource": "Compras / Cotizaciones",
    "action": "Aprobar pago",
    "column": "Otras acciones",
    "label": "Aprobar pago compras / cotizaciones",
    "risk": "Alto",
    "classification": "Sensible, requiere autorización especial",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/cotizaciones.py:270 · aprobar_para_pago",
      "backend/app/services/cotizacion.py:731 · aprobar_cotizacion_pago"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "cotizaciones.archivo.crear": {
    "module": "Almacén",
    "submodule": "Compras / Cotizaciones",
    "resource": "Compras / Cotizaciones · archivos",
    "action": "Crear",
    "column": "Crear",
    "label": "Crear archivos",
    "risk": "Alto",
    "classification": "Sensible, requiere autorización especial",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/cotizaciones.py:203 · subir_archivo",
      "backend/app/services/cotizacion.py:445 · guardar_archivo_cotizacion"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "cotizaciones.archivo.ver": {
    "module": "Almacén",
    "submodule": "Compras / Cotizaciones",
    "resource": "Compras / Cotizaciones · archivos",
    "action": "Consultar",
    "column": "Consultar",
    "label": "Consultar archivos",
    "risk": "Bajo (consulta)",
    "classification": "Candidata a delegable con controles",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/cotizaciones.py:237 · ver_archivo",
      "backend/app/services/cotizacion.py:597 · obtener_archivo_cotizacion"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "cotizaciones.catalogos.proveedores.crear": {
    "module": "Almacén",
    "submodule": "Compras / Cotizaciones",
    "resource": "Compras / Cotizaciones · catálogos / proveedores",
    "action": "Crear",
    "column": "Crear",
    "label": "Crear catálogos / proveedores",
    "risk": "Alto",
    "classification": "Sensible, requiere autorización especial",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/cotizaciones.py:79 · crear_proveedor"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "cotizaciones.catalogos.proveedores.ver": {
    "module": "Almacén",
    "submodule": "Compras / Cotizaciones",
    "resource": "Compras / Cotizaciones · catálogos / proveedores",
    "action": "Consultar",
    "column": "Consultar",
    "label": "Consultar catálogos / proveedores",
    "risk": "Bajo (consulta)",
    "classification": "Candidata a delegable con controles",
    "description": "",
    "scopes": [
      "tenant"
    ],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/compras.py:365 · listar_proveedores_compra",
      "backend/app/api/configuracion_integrada.py:37 · capacidades",
      "backend/app/api/cotizaciones.py:56 · listar_proveedores"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "cotizaciones.orden_compra.crear": {
    "module": "Almacén",
    "submodule": "Compras / Cotizaciones",
    "resource": "Compras / Cotizaciones · orden de compra",
    "action": "Crear",
    "column": "Crear",
    "label": "Crear orden de compra",
    "risk": "Alto",
    "classification": "Sensible, requiere autorización especial",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/ordenes_compra.py:61 · crear_orden_compra",
      "backend/app/services/orden_compra.py:384 · crear_orden_compra_desde_cotizacion"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "cotizaciones.ordenes_compra.ver": {
    "module": "Almacén",
    "submodule": "Compras / Cotizaciones",
    "resource": "Compras / Cotizaciones · órdenes de compra",
    "action": "Consultar",
    "column": "Consultar",
    "label": "Consultar órdenes de compra",
    "risk": "Bajo (consulta)",
    "classification": "Candidata a delegable con controles",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/ordenes_compra.py:91 · listar_ordenes_compra",
      "backend/app/services/orden_compra.py:769 · listar_ordenes_cotizacion"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "cotizaciones.pago.crear": {
    "module": "Almacén",
    "submodule": "Compras / Cotizaciones",
    "resource": "Compras / Cotizaciones · pagos",
    "action": "Crear",
    "column": "Crear",
    "label": "Crear pagos",
    "risk": "Alto",
    "classification": "Sensible, requiere autorización especial",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/movimientos_financieros.py:276 · pagar_cotizacion",
      "backend/app/services/movimiento_financiero.py:951 · registrar_pago_cotizacion"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "cotizaciones.pago.ver": {
    "module": "Almacén",
    "submodule": "Compras / Cotizaciones",
    "resource": "Compras / Cotizaciones · pagos",
    "action": "Consultar",
    "column": "Consultar",
    "label": "Consultar pagos",
    "risk": "Bajo (consulta)",
    "classification": "Candidata a delegable con controles",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/movimientos_financieros.py:370 · consultar_pago_cotizacion",
      "backend/app/services/movimiento_financiero.py:1319 · obtener_pago_cotizacion"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "cotizaciones.ver": {
    "module": "Almacén",
    "submodule": "Compras / Cotizaciones",
    "resource": "Compras / Cotizaciones",
    "action": "Consultar",
    "column": "Consultar",
    "label": "Consultar compras / cotizaciones",
    "risk": "Bajo (consulta)",
    "classification": "Candidata a delegable con controles",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/cotizaciones.py:183 · consultar_cotizacion",
      "backend/app/services/cotizacion.py:428 · obtener_cotizacion"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "detalles.ver": {
    "module": "HSE",
    "submodule": "Reposiciones",
    "resource": "Reposiciones",
    "action": "Consultar",
    "column": "Consultar",
    "label": "Consultar reposiciones",
    "risk": "Bajo (consulta)",
    "classification": "Candidata a delegable con controles",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/reposiciones_hse.py:103 · consultar_estado_reposicion",
      "backend/app/services/reposicion_hse.py:203 · obtener_estado_reposicion_hse"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "devoluciones.crear": {
    "module": "Almacén",
    "submodule": "Devoluciones",
    "resource": "Devoluciones",
    "action": "Crear",
    "column": "Crear",
    "label": "Crear devoluciones",
    "risk": "Medio (mutación)",
    "classification": "Candidata a delegable con controles",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/devoluciones.py:100 · crear_devolucion",
      "backend/app/services/cierre_inventario.py:429 · _aplicar_operacion_pendiente",
      "backend/app/services/cola_inventario.py:575 · intentar_encolar_devolucion",
      "backend/app/services/inventario_fisico.py:953 · encolar_operacion_pendiente"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "devoluciones.simular": {
    "module": "Almacén",
    "submodule": "Devoluciones",
    "resource": "Devoluciones",
    "action": "Simular",
    "column": "Otras acciones",
    "label": "Simular devoluciones",
    "risk": "Medio (análisis/simulación)",
    "classification": "Candidata a delegable con controles",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/devoluciones.py:42 · simular_devolucion"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "documentos.archivo.ver": {
    "module": "Administración",
    "submodule": "Documentos",
    "resource": "Documentos · archivos",
    "action": "Consultar",
    "column": "Consultar",
    "label": "Consultar archivos",
    "risk": "Bajo (consulta)",
    "classification": "Candidata a delegable con controles",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/documentos_compra.py:138 · obtener_archivo_documento",
      "backend/app/services/documento_compra.py:810 · obtener_archivo_documento_compra"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "empresas.crear": {
    "module": "Maestros",
    "submodule": "Empresas gestionadas",
    "resource": "Empresas gestionadas",
    "action": "Crear",
    "column": "Crear",
    "label": "Crear empresas gestionadas",
    "risk": "Medio (mutación)",
    "classification": "Candidata a delegable con controles",
    "description": "Maestros: empresas gestionadas",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/empresas_gestionadas.py:26 · capacidades_empresas",
      "backend/app/api/empresas_gestionadas.py:44 · crear_empresa",
      "backend/app/services/empresa_gestionada.py:20 · guardar_empresa"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "empresas.editar": {
    "module": "Maestros",
    "submodule": "Empresas gestionadas",
    "resource": "Empresas gestionadas",
    "action": "Modificar",
    "column": "Modificar",
    "label": "Modificar empresas gestionadas",
    "risk": "Medio (mutación)",
    "classification": "Candidata a delegable con controles",
    "description": "Maestros: empresas gestionadas",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/empresas_gestionadas.py:26 · capacidades_empresas",
      "backend/app/api/empresas_gestionadas.py:50 · editar_empresa",
      "backend/app/services/empresa_gestionada.py:20 · guardar_empresa"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "empresas.estado.editar": {
    "module": "Maestros",
    "submodule": "Empresas gestionadas",
    "resource": "Empresas gestionadas · estado",
    "action": "Modificar",
    "column": "Modificar",
    "label": "Modificar estado",
    "risk": "Medio (mutación)",
    "classification": "Candidata a delegable con controles",
    "description": "Maestros: empresas gestionadas",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/empresas_gestionadas.py:26 · capacidades_empresas",
      "backend/app/api/empresas_gestionadas.py:56 · estado_empresa",
      "backend/app/services/empresa_gestionada.py:20 · guardar_empresa"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "entregas.crear": {
    "module": "HSE",
    "submodule": "EPP / Dotación",
    "resource": "EPP / Dotación",
    "action": "Crear",
    "column": "Crear",
    "label": "Crear epp / dotación",
    "risk": "Medio (mutación)",
    "classification": "Candidata a delegable con controles",
    "description": "",
    "scopes": [
      "tenant"
    ],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/epp.py:65 · crear_entrega_epp",
      "backend/app/services/cierre_inventario.py:429 · _aplicar_operacion_pendiente",
      "backend/app/services/cola_inventario.py:665 · intentar_encolar_entrega_epp",
      "backend/app/services/entrega_epp.py:376 · registrar_entrega_epp",
      "backend/app/services/inventario_fisico.py:953 · encolar_operacion_pendiente"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "historial.ver": {
    "module": "Almacén",
    "submodule": "Compras / Historial",
    "resource": "Compras / Historial",
    "action": "Consultar",
    "column": "Consultar",
    "label": "Consultar compras / historial",
    "risk": "Bajo (consulta)",
    "classification": "Candidata a delegable con controles",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/compras.py:83 · listar_historial_compras",
      "backend/app/api/compras.py:270 · consultar_detalle_historial_compra"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "inspecciones.crear": {
    "module": "HSE",
    "submodule": "Inspecciones",
    "resource": "Inspecciones",
    "action": "Crear",
    "column": "Crear",
    "label": "Crear inspecciones",
    "risk": "Medio (mutación)",
    "classification": "Candidata a delegable con controles",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/inspecciones_hse.py:46 · crear_inspeccion",
      "backend/app/services/inspeccion_hse.py:515 · registrar_inspeccion_hse"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "inspecciones.ver": {
    "module": "HSE",
    "submodule": "Inspecciones",
    "resource": "Inspecciones",
    "action": "Consultar",
    "column": "Consultar",
    "label": "Consultar inspecciones",
    "risk": "Bajo (consulta)",
    "classification": "Candidata a delegable con controles",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/inspecciones_hse.py:85 · consultar_inspeccion",
      "backend/app/services/inspeccion_hse.py:1136 · obtener_inspeccion_hse"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "inventario.catalogos.ver": {
    "module": "Almacén",
    "submodule": "Reportes / Inventario",
    "resource": "Reportes / Inventario · catálogos",
    "action": "Consultar",
    "column": "Consultar",
    "label": "Consultar catálogos",
    "risk": "Bajo (consulta)",
    "classification": "Candidata a delegable con controles",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/movimientos.py:443 · listar_proveedores_movimiento",
      "backend/app/api/reportes.py:249 · obtener_catalogos_reporte"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "inventario.ver": {
    "module": "Almacén",
    "submodule": "Reportes / Inventario",
    "resource": "Reportes / Inventario",
    "action": "Consultar",
    "column": "Consultar",
    "label": "Consultar reportes / inventario",
    "risk": "Bajo (consulta)",
    "classification": "Candidata a delegable con controles",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/reportes.py:323 · obtener_reporte_inventario"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "inventarios_fisicos.analizar": {
    "module": "Almacén",
    "submodule": "Ajuste de inventario",
    "resource": "Ajuste de inventario",
    "action": "Analizar",
    "column": "Otras acciones",
    "label": "Analizar ajuste de inventario",
    "risk": "Medio (análisis/simulación)",
    "classification": "Candidata a delegable con controles",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/inventarios_fisicos.py:191 · analizar_inventario",
      "backend/app/services/inventario_fisico.py:706 · analizar_inventario_fisico"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "inventarios_fisicos.cancelar": {
    "module": "Almacén",
    "submodule": "Ajuste de inventario",
    "resource": "Ajuste de inventario",
    "action": "Cancelar",
    "column": "Otras acciones",
    "label": "Cancelar ajuste de inventario",
    "risk": "Alto",
    "classification": "Sensible, requiere autorización especial",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/inventarios_fisicos.py:253 · cancelar_inventario",
      "backend/app/services/inventario_fisico.py:792 · cancelar_inventario_fisico"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "inventarios_fisicos.cerrar": {
    "module": "Almacén",
    "submodule": "Ajuste de inventario",
    "resource": "Ajuste de inventario",
    "action": "Cerrar",
    "column": "Otras acciones",
    "label": "Cerrar ajuste de inventario",
    "risk": "Alto",
    "classification": "Sensible, requiere autorización especial",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/inventarios_fisicos.py:318 · cerrar_inventario",
      "backend/app/services/cierre_inventario.py:846 · cerrar_inventario_fisico"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "inventarios_fisicos.cerrar.simular": {
    "module": "Almacén",
    "submodule": "Ajuste de inventario",
    "resource": "Ajuste de inventario · cerrar",
    "action": "Simular",
    "column": "Otras acciones",
    "label": "Simular cierre de inventario",
    "risk": "Medio (análisis/simulación)",
    "classification": "Candidata a delegable con controles",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/inventarios_fisicos.py:283 · simular_cierre_inventario",
      "backend/app/services/cierre_inventario.py:846 · cerrar_inventario_fisico"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "inventarios_fisicos.conteos.editar": {
    "module": "Almacén",
    "submodule": "Ajuste de inventario",
    "resource": "Ajuste de inventario · conteos",
    "action": "Modificar",
    "column": "Modificar",
    "label": "Modificar conteos",
    "risk": "Alto",
    "classification": "Sensible, requiere autorización especial",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/inventarios_fisicos.py:157 · guardar_conteos",
      "backend/app/services/inventario_fisico.py:595 · guardar_conteos_inventario"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "inventarios_fisicos.crear": {
    "module": "Almacén",
    "submodule": "Ajuste de inventario",
    "resource": "Ajuste de inventario",
    "action": "Crear",
    "column": "Crear",
    "label": "Crear ajuste de inventario",
    "risk": "Alto",
    "classification": "Sensible, requiere autorización especial",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/inventarios_fisicos.py:93 · crear_inventario",
      "backend/app/services/inventario_fisico.py:384 · crear_inventario_fisico"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "inventarios_fisicos.iniciar": {
    "module": "Almacén",
    "submodule": "Ajuste de inventario",
    "resource": "Ajuste de inventario",
    "action": "Iniciar",
    "column": "Otras acciones",
    "label": "Iniciar ajuste de inventario",
    "risk": "Alto",
    "classification": "Sensible, requiere autorización especial",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/inventarios_fisicos.py:125 · iniciar_inventario",
      "backend/app/services/inventario_fisico.py:455 · iniciar_inventario_fisico"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "inventarios_fisicos.ver": {
    "module": "Almacén",
    "submodule": "Ajuste de inventario",
    "resource": "Ajuste de inventario",
    "action": "Consultar",
    "column": "Consultar",
    "label": "Consultar ajuste de inventario",
    "risk": "Bajo (consulta)",
    "classification": "Candidata a delegable con controles",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/inventarios_fisicos.py:44 · listar_inventarios",
      "backend/app/api/inventarios_fisicos.py:72 · obtener_inventario",
      "backend/app/services/inventario_fisico.py:858 · obtener_inventario_fisico",
      "backend/app/services/inventario_fisico.py:878 · listar_inventarios_fisicos"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "inventarios_fisicos.volver_conteo": {
    "module": "Almacén",
    "submodule": "Ajuste de inventario",
    "resource": "Ajuste de inventario",
    "action": "Volver a conteo",
    "column": "Otras acciones",
    "label": "Volver a conteo ajuste de inventario",
    "risk": "Alto",
    "classification": "Sensible, requiere autorización especial",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/inventarios_fisicos.py:222 · volver_conteo",
      "backend/app/services/inventario_fisico.py:760 · volver_a_conteo_inventario"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "items.editar": {
    "module": "HSE",
    "submodule": "Inspecciones / Checklists",
    "resource": "Inspecciones / Checklists",
    "action": "Modificar",
    "column": "Modificar",
    "label": "Modificar inspecciones / checklists",
    "risk": "Medio (mutación)",
    "classification": "Candidata a delegable con controles",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/checklists_hse.py:193 · modificar_item",
      "backend/app/services/checklist_hse.py:1086 · actualizar_item_checklist_hse"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "maar.anular": {
    "module": "Seguridad",
    "submodule": "MAAR",
    "resource": "MAAR",
    "action": "Anular",
    "column": "Otras acciones",
    "label": "Anular maar",
    "risk": "Alto",
    "classification": "Sensible, requiere autorización especial",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/maar.py:284 · anular_reporte_maar",
      "backend/app/services/maar.py:1166 · anular_maar"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "maar.cerrar": {
    "module": "Seguridad",
    "submodule": "MAAR",
    "resource": "MAAR",
    "action": "Cerrar",
    "column": "Otras acciones",
    "label": "Cerrar maar",
    "risk": "Alto",
    "classification": "Sensible, requiere autorización especial",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/maar.py:246 · cerrar_reporte_maar",
      "backend/app/services/maar.py:1056 · cerrar_maar"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "maar.crear": {
    "module": "Seguridad",
    "submodule": "MAAR",
    "resource": "MAAR",
    "action": "Crear",
    "column": "Crear",
    "label": "Crear maar",
    "risk": "Medio (mutación)",
    "classification": "Candidata a delegable con controles",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/maar.py:115 · registrar_maar",
      "backend/app/services/maar.py:488 · crear_maar"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "maar.evidencias.archivo.ver": {
    "module": "Seguridad",
    "submodule": "MAAR",
    "resource": "MAAR · evidencias / archivos",
    "action": "Consultar",
    "column": "Consultar",
    "label": "Consultar evidencias / archivos",
    "risk": "Bajo (consulta)",
    "classification": "Candidata a delegable con controles",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/evidencias_maar.py:191 · obtener_archivo_evidencia",
      "backend/app/services/maar_evidencia.py:842 · obtener_archivo_evidencia_maar"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "maar.evidencias.crear": {
    "module": "Seguridad",
    "submodule": "MAAR",
    "resource": "MAAR · evidencias",
    "action": "Crear",
    "column": "Crear",
    "label": "Crear evidencias",
    "risk": "Medio (mutación)",
    "classification": "Candidata a delegable con controles",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/evidencias_maar.py:58 · subir_evidencia_maar",
      "backend/app/services/maar_evidencia.py:352 · guardar_evidencia_maar"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "maar.evidencias.ver": {
    "module": "Seguridad",
    "submodule": "MAAR",
    "resource": "MAAR · evidencias",
    "action": "Consultar",
    "column": "Consultar",
    "label": "Consultar evidencias",
    "risk": "Bajo (consulta)",
    "classification": "Candidata a delegable con controles",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/evidencias_maar.py:157 · consultar_evidencias_maar",
      "backend/app/services/maar_evidencia.py:723 · listar_evidencias_maar"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "maar.seguimientos.crear": {
    "module": "Seguridad",
    "submodule": "MAAR",
    "resource": "MAAR · seguimientos",
    "action": "Crear",
    "column": "Crear",
    "label": "Crear seguimientos",
    "risk": "Medio (mutación)",
    "classification": "Candidata a delegable con controles",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/maar.py:178 · registrar_seguimiento",
      "backend/app/services/maar.py:862 · agregar_seguimiento_maar"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "maar.seguimientos.ver": {
    "module": "Seguridad",
    "submodule": "MAAR",
    "resource": "MAAR · seguimientos",
    "action": "Consultar",
    "column": "Consultar",
    "label": "Consultar seguimientos",
    "risk": "Bajo (consulta)",
    "classification": "Candidata a delegable con controles",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/maar.py:220 · consultar_seguimientos",
      "backend/app/services/maar.py:1000 · obtener_historial_maar"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "maar.ver": {
    "module": "Seguridad",
    "submodule": "MAAR",
    "resource": "MAAR",
    "action": "Consultar",
    "column": "Consultar",
    "label": "Consultar maar",
    "risk": "Bajo (consulta)",
    "classification": "Candidata a delegable con controles",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/maar.py:58 · consultar_maars",
      "backend/app/api/maar.py:151 · consultar_maar",
      "backend/app/services/maar.py:716 · listar_maars",
      "backend/app/services/maar.py:840 · obtener_maar"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "matrices.crear": {
    "module": "HSE",
    "submodule": "Matrices EPP",
    "resource": "Matrices EPP",
    "action": "Crear",
    "column": "Crear",
    "label": "Crear matrices epp",
    "risk": "Medio (mutación)",
    "classification": "Candidata a delegable con controles",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/personal_matriz_epp.py:275 · registrar_matriz",
      "backend/app/services/personal_matriz_epp.py:899 · crear_matriz_epp"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "matrices.detalles.crear": {
    "module": "HSE",
    "submodule": "Matrices EPP",
    "resource": "Matrices EPP · detalles",
    "action": "Crear",
    "column": "Crear",
    "label": "Crear detalles",
    "risk": "Medio (mutación)",
    "classification": "Candidata a delegable con controles",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/personal_matriz_epp.py:345 · registrar_detalle_matriz",
      "backend/app/services/personal_matriz_epp.py:1200 · agregar_detalle_matriz_epp"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "matrices.detalles.editar": {
    "module": "HSE",
    "submodule": "Matrices EPP",
    "resource": "Matrices EPP · detalles",
    "action": "Modificar",
    "column": "Modificar",
    "label": "Modificar detalles",
    "risk": "Medio (mutación)",
    "classification": "Candidata a delegable con controles",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/personal_matriz_epp.py:380 · modificar_detalle_matriz",
      "backend/app/services/personal_matriz_epp.py:1300 · actualizar_detalle_matriz_epp"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "matrices.editar": {
    "module": "HSE",
    "submodule": "Matrices EPP",
    "resource": "Matrices EPP",
    "action": "Modificar",
    "column": "Modificar",
    "label": "Modificar matrices epp",
    "risk": "Medio (mutación)",
    "classification": "Candidata a delegable con controles",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/personal_matriz_epp.py:306 · modificar_matriz",
      "backend/app/services/personal_matriz_epp.py:1086 · actualizar_matriz_epp"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "matrices.ver": {
    "module": "HSE",
    "submodule": "Matrices EPP",
    "resource": "Matrices EPP",
    "action": "Consultar",
    "column": "Consultar",
    "label": "Consultar matrices epp",
    "risk": "Bajo (consulta)",
    "classification": "Candidata a delegable con controles",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/personal_matriz_epp.py:250 · consultar_matrices",
      "backend/app/services/personal_matriz_epp.py:1047 · listar_matrices_epp"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "movimientos.anular": {
    "module": "Almacén",
    "submodule": "Movimientos",
    "resource": "Movimientos",
    "action": "Anular",
    "column": "Otras acciones",
    "label": "Anular movimientos",
    "risk": "Alto",
    "classification": "Sensible, requiere autorización especial",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/anulaciones.py:22 · anular_movimiento_api",
      "backend/app/api/entregas.py:167 · anular_entrega_registrada",
      "backend/app/services/anulacion_movimiento.py:18 · anular_movimiento"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "movimientos.documentos.crear": {
    "module": "Almacén",
    "submodule": "Movimientos",
    "resource": "Movimientos · documentos",
    "action": "Crear",
    "column": "Crear",
    "label": "Crear documentos",
    "risk": "Alto",
    "classification": "Sensible, requiere autorización especial",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/documentos_compra.py:40 · subir_documento",
      "backend/app/services/documento_compra.py:280 · guardar_documento_compra"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "movimientos.documentos.ver": {
    "module": "Almacén",
    "submodule": "Movimientos",
    "resource": "Movimientos · documentos",
    "action": "Consultar",
    "column": "Consultar",
    "label": "Consultar documentos",
    "risk": "Bajo (consulta)",
    "classification": "Candidata a delegable con controles",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/control_documentario.py:35 · consultar_control_documentario",
      "backend/app/api/documentos_compra.py:115 · consultar_documentos_compra",
      "backend/app/services/control_documentario.py:192 · listar_control_documentario",
      "backend/app/services/documento_compra.py:731 · listar_documentos_compra"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "movimientos.entregas.crear": {
    "module": "Almacén",
    "submodule": "Movimientos",
    "resource": "Movimientos · entregas",
    "action": "Crear",
    "column": "Crear",
    "label": "Crear entregas",
    "risk": "Alto",
    "classification": "Sensible, requiere autorización especial",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/entregas.py:102 · crear_entrega",
      "backend/app/services/cierre_inventario.py:429 · _aplicar_operacion_pendiente",
      "backend/app/services/cola_inventario.py:485 · intentar_encolar_entrega",
      "backend/app/services/inventario_fisico.py:953 · encolar_operacion_pendiente"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "movimientos.entregas.simular": {
    "module": "Almacén",
    "submodule": "Movimientos",
    "resource": "Movimientos · entregas",
    "action": "Simular",
    "column": "Otras acciones",
    "label": "Simular entregas",
    "risk": "Medio (análisis/simulación)",
    "classification": "Candidata a delegable con controles",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/entregas.py:45 · simular_entrega"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "movimientos.revision.editar": {
    "module": "Almacén",
    "submodule": "Movimientos",
    "resource": "Movimientos · revisión",
    "action": "Modificar",
    "column": "Modificar",
    "label": "Modificar revisión",
    "risk": "Alto",
    "classification": "Sensible, requiere autorización especial",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/control_documentario.py:74 · revisar_documentacion",
      "backend/app/services/control_documentario.py:498 · revisar_documentacion_compra"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "movimientos.ver": {
    "module": "Almacén",
    "submodule": "Movimientos",
    "resource": "Movimientos",
    "action": "Consultar",
    "column": "Consultar",
    "label": "Consultar movimientos",
    "risk": "Bajo (consulta)",
    "classification": "Candidata a delegable con controles",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/movimientos.py:61 · listar_movimientos",
      "backend/app/api/movimientos.py:483 · obtener_movimiento"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "negativos.crear": {
    "module": "Almacén",
    "submodule": "Ajustes negativos",
    "resource": "Ajustes negativos",
    "action": "Crear",
    "column": "Crear",
    "label": "Crear ajustes negativos",
    "risk": "Alto",
    "classification": "Sensible, requiere autorización especial",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/ajustes.py:205 · crear_ajuste_negativo",
      "backend/app/services/ajuste.py:1322 · registrar_ajuste_negativo"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "negativos.simular": {
    "module": "Almacén",
    "submodule": "Ajustes negativos",
    "resource": "Ajustes negativos",
    "action": "Simular",
    "column": "Otras acciones",
    "label": "Simular ajustes negativos",
    "risk": "Medio (análisis/simulación)",
    "classification": "Candidata a delegable con controles",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/ajustes.py:149 · simular_ajuste_negativo",
      "backend/app/services/ajuste.py:1322 · registrar_ajuste_negativo"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "onboarding.ver": {
    "module": "Configuración inicial",
    "submodule": "Configurar mi empresa",
    "resource": "Configurar mi empresa",
    "action": "Consultar",
    "column": "Consultar",
    "label": "Consultar configuración inicial",
    "risk": "Bajo (consulta)",
    "classification": "Delegable actualmente",
    "description": "Configuración inicial de inventario",
    "scopes": [
      "tenant"
    ],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/configuracion_integrada.py:37 · capacidades",
      "backend/app/services/onboarding_autorizacion.py:33 · autorizar",
      "backend/app/services/proyecto_scope.py:330 · endpoint_empresarial_habilitado"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Solo tenant exacto; actor debe tener prueba efectiva no vencida y sin fin; rol no protegido/asignado."
    ]
  },
  "ordenes_compra.aprobar": {
    "module": "Almacén",
    "submodule": "Compras / Órdenes de compra",
    "resource": "Compras / Órdenes de compra",
    "action": "Aprobar",
    "column": "Otras acciones",
    "label": "Aprobar compras / órdenes de compra",
    "risk": "Alto",
    "classification": "Sensible, requiere autorización especial",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/ordenes_compra.py:202 · aprobar_oc",
      "backend/app/services/orden_compra.py:1006 · aprobar_orden_compra"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "ordenes_compra.enviar_aprobacion": {
    "module": "Almacén",
    "submodule": "Compras / Órdenes de compra",
    "resource": "Compras / Órdenes de compra",
    "action": "Enviar a aprobación",
    "column": "Otras acciones",
    "label": "Enviar a aprobación compras / órdenes de compra",
    "risk": "Alto",
    "classification": "Sensible, requiere autorización especial",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/ordenes_compra.py:172 · enviar_oc_aprobacion",
      "backend/app/services/orden_compra.py:939 · enviar_orden_compra_aprobacion"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "ordenes_compra.enviar_proveedor": {
    "module": "Almacén",
    "submodule": "Compras / Órdenes de compra",
    "resource": "Compras / Órdenes de compra",
    "action": "Enviar al proveedor",
    "column": "Otras acciones",
    "label": "Enviar al proveedor compras / órdenes de compra",
    "risk": "Alto",
    "classification": "Sensible, requiere autorización especial",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/ordenes_compra.py:232 · enviar_oc_proveedor",
      "backend/app/services/orden_compra.py:1074 · enviar_orden_compra_proveedor"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "ordenes_compra.nueva_version": {
    "module": "Almacén",
    "submodule": "Compras / Órdenes de compra",
    "resource": "Compras / Órdenes de compra",
    "action": "Crear nueva versión",
    "column": "Otras acciones",
    "label": "Crear nueva versión compras / órdenes de compra",
    "risk": "Alto",
    "classification": "Sensible, requiere autorización especial",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/ordenes_compra.py:262 · crear_nueva_version_oc",
      "backend/app/services/orden_compra.py:1142 · crear_nueva_version_orden_compra"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "ordenes_compra.pagos.crear": {
    "module": "Almacén",
    "submodule": "Compras / Órdenes de compra",
    "resource": "Compras / Órdenes de compra · pagos",
    "action": "Crear",
    "column": "Crear",
    "label": "Crear pagos",
    "risk": "Alto",
    "classification": "Sensible, requiere autorización especial",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/pagos_orden_compra.py:44 · pagar_orden_compra",
      "backend/app/services/pago_orden_compra.py:255 · registrar_pago_orden_compra"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "ordenes_compra.pagos.ver": {
    "module": "Almacén",
    "submodule": "Compras / Órdenes de compra",
    "resource": "Compras / Órdenes de compra · pagos",
    "action": "Consultar",
    "column": "Consultar",
    "label": "Consultar pagos",
    "risk": "Bajo (consulta)",
    "classification": "Candidata a delegable con controles",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/pagos_orden_compra.py:159 · consultar_pagos_orden_compra",
      "backend/app/services/pago_orden_compra.py:918 · listar_pagos_orden_compra"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "ordenes_compra.pdf.ver": {
    "module": "Almacén",
    "submodule": "Compras / Órdenes de compra",
    "resource": "Compras / Órdenes de compra · PDF",
    "action": "Consultar",
    "column": "Consultar",
    "label": "Consultar PDF",
    "risk": "Bajo (consulta)",
    "classification": "Candidata a delegable con controles",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/ordenes_compra.py:131 · descargar_pdf_orden_compra"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "ordenes_compra.ver": {
    "module": "Almacén",
    "submodule": "Compras / Órdenes de compra",
    "resource": "Compras / Órdenes de compra",
    "action": "Consultar",
    "column": "Consultar",
    "label": "Consultar compras / órdenes de compra",
    "risk": "Bajo (consulta)",
    "classification": "Candidata a delegable con controles",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/ordenes_compra.py:112 · consultar_orden_compra",
      "backend/app/services/orden_compra.py:719 · obtener_orden_compra"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "positivos.crear": {
    "module": "Almacén",
    "submodule": "Ajustes positivos",
    "resource": "Ajustes positivos",
    "action": "Crear",
    "column": "Crear",
    "label": "Crear ajustes positivos",
    "risk": "Alto",
    "classification": "Sensible, requiere autorización especial",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/ajustes.py:94 · crear_ajuste_positivo",
      "backend/app/services/ajuste.py:1307 · registrar_ajuste_positivo"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "positivos.simular": {
    "module": "Almacén",
    "submodule": "Ajustes positivos",
    "resource": "Ajustes positivos",
    "action": "Simular",
    "column": "Otras acciones",
    "label": "Simular ajustes positivos",
    "risk": "Medio (análisis/simulación)",
    "classification": "Candidata a delegable con controles",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/ajustes.py:38 · simular_ajuste_positivo",
      "backend/app/services/ajuste.py:1307 · registrar_ajuste_positivo"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "productos.crear": {
    "module": "Maestros",
    "submodule": "Productos",
    "resource": "Productos",
    "action": "Crear",
    "column": "Crear",
    "label": "Crear productos",
    "risk": "Medio (mutación)",
    "classification": "Candidata a delegable con controles",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/maestros_epp.py:167 · registrar_producto_epp",
      "backend/app/services/maestros_epp.py:416 · crear_producto_epp"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "productos.editar": {
    "module": "Maestros",
    "submodule": "Productos",
    "resource": "Productos",
    "action": "Modificar",
    "column": "Modificar",
    "label": "Modificar productos",
    "risk": "Medio (mutación)",
    "classification": "Candidata a delegable con controles",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/maestros_epp.py:198 · modificar_producto_epp",
      "backend/app/services/maestros_epp.py:565 · actualizar_producto_epp"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "productos.ver": {
    "module": "Maestros",
    "submodule": "Productos",
    "resource": "Productos",
    "action": "Consultar",
    "column": "Consultar",
    "label": "Consultar productos",
    "risk": "Bajo (consulta)",
    "classification": "Candidata a delegable con controles",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/maestros_epp.py:142 · consultar_productos_epp",
      "backend/app/services/maestros_epp.py:507 · listar_productos_epp"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "proyectos.asignaciones.gestionar": {
    "module": "Maestros",
    "submodule": "Proyectos y obras",
    "resource": "Proyectos y obras · asignaciones",
    "action": "Administrar",
    "column": "Otras acciones",
    "label": "Administrar asignaciones",
    "risk": "Administrativo/restringido",
    "classification": "Reservada/no delegable",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/proyectos.py:103 · consultar_asignaciones_proyectos",
      "backend/app/api/proyectos.py:111 · gestionar_asignacion_proyecto",
      "backend/app/services/usuario_proyecto.py:14 · _administrador"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "proyectos.crear": {
    "module": "Maestros",
    "submodule": "Proyectos y obras",
    "resource": "Proyectos y obras",
    "action": "Crear",
    "column": "Crear",
    "label": "Crear proyectos y obras",
    "risk": "Medio (mutación)",
    "classification": "Candidata a delegable con controles",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/proyectos.py:89 · consultar_capacidades_proyectos",
      "backend/app/api/proyectos.py:132 · registrar_proyecto",
      "backend/app/services/importacion_proyectos.py:34 · importar_proyectos_aprobados",
      "backend/app/services/proyecto.py:79 · crear_proyecto"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "proyectos.editar": {
    "module": "Maestros",
    "submodule": "Proyectos y obras",
    "resource": "Proyectos y obras",
    "action": "Modificar",
    "column": "Modificar",
    "label": "Modificar proyectos y obras",
    "risk": "Medio (mutación)",
    "classification": "Candidata a delegable con controles",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/proyectos.py:89 · consultar_capacidades_proyectos",
      "backend/app/api/proyectos.py:164 · editar_nombre_proyecto",
      "backend/app/services/proyecto.py:204 · renombrar_proyecto"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "proyectos.estado.editar": {
    "module": "Maestros",
    "submodule": "Proyectos y obras",
    "resource": "Proyectos y obras · estado",
    "action": "Modificar",
    "column": "Modificar",
    "label": "Modificar estado",
    "risk": "Medio (mutación)",
    "classification": "Candidata a delegable con controles",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/proyectos.py:89 · consultar_capacidades_proyectos",
      "backend/app/api/proyectos.py:202 · actualizar_estado_proyecto",
      "backend/app/services/proyecto.py:149 · cambiar_estado_proyecto"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "proyectos.ver": {
    "module": "Maestros",
    "submodule": "Proyectos y obras",
    "resource": "Proyectos y obras",
    "action": "Consultar",
    "column": "Consultar",
    "label": "Consultar proyectos y obras",
    "risk": "Bajo (consulta)",
    "classification": "Candidata a delegable con controles",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/empresas_gestionadas.py:17 · listar_empresas",
      "backend/app/api/empresas_gestionadas.py:26 · capacidades_empresas",
      "backend/app/api/proyectos.py:42 · listar_proyectos",
      "backend/app/api/proyectos.py:89 · consultar_capacidades_proyectos"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "reposiciones.crear": {
    "module": "HSE",
    "submodule": "Reposiciones",
    "resource": "Reposiciones",
    "action": "Crear",
    "column": "Crear",
    "label": "Crear reposiciones",
    "risk": "Medio (mutación)",
    "classification": "Candidata a delegable con controles",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/reposiciones_hse.py:51 · crear_reposicion_hse",
      "backend/app/services/cierre_inventario.py:429 · _aplicar_operacion_pendiente",
      "backend/app/services/cola_inventario.py:953 · intentar_encolar_reposicion_hse",
      "backend/app/services/inventario_fisico.py:953 · encolar_operacion_pendiente",
      "backend/app/services/reposicion_hse.py:319 · registrar_reposicion_hse"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "requerimientos.cotizaciones.crear": {
    "module": "Almacén",
    "submodule": "Compras / Requerimientos",
    "resource": "Compras / Requerimientos · cotizaciones",
    "action": "Crear",
    "column": "Crear",
    "label": "Crear cotizaciones",
    "risk": "Medio (mutación)",
    "classification": "Candidata a delegable con controles",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/cotizaciones.py:108 · registrar_cotizacion",
      "backend/app/services/cotizacion.py:256 · crear_cotizacion"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "requerimientos.cotizaciones.enviar_revision": {
    "module": "Almacén",
    "submodule": "Compras / Requerimientos",
    "resource": "Compras / Requerimientos · cotizaciones",
    "action": "Enviar a revisión",
    "column": "Otras acciones",
    "label": "Enviar a revisión cotizaciones",
    "risk": "Medio (mutación)",
    "classification": "Candidata a delegable con controles",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/cotizaciones.py:155 · enviar_revision",
      "backend/app/services/cotizacion.py:639 · enviar_cotizaciones_revision"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "requerimientos.cotizaciones.ver": {
    "module": "Almacén",
    "submodule": "Compras / Requerimientos",
    "resource": "Compras / Requerimientos · cotizaciones",
    "action": "Consultar",
    "column": "Consultar",
    "label": "Consultar cotizaciones",
    "risk": "Bajo (consulta)",
    "classification": "Candidata a delegable con controles",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/cotizaciones.py:136 · listar_cotizaciones",
      "backend/app/services/cotizacion.py:398 · listar_cotizaciones_requerimiento"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "requerimientos.crear": {
    "module": "Almacén",
    "submodule": "Compras / Requerimientos",
    "resource": "Compras / Requerimientos",
    "action": "Crear",
    "column": "Crear",
    "label": "Crear compras / requerimientos",
    "risk": "Medio (mutación)",
    "classification": "Candidata a delegable con controles",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/requerimientos.py:104 · registrar_requerimiento",
      "backend/app/services/requerimiento.py:398 · crear_requerimiento"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "requerimientos.enviar": {
    "module": "Almacén",
    "submodule": "Compras / Requerimientos",
    "resource": "Compras / Requerimientos",
    "action": "Enviar",
    "column": "Otras acciones",
    "label": "Enviar compras / requerimientos",
    "risk": "Medio (mutación)",
    "classification": "Candidata a delegable con controles",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/requerimientos.py:221 · enviar",
      "backend/app/services/requerimiento.py:885 · enviar_requerimiento"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "requerimientos.ver": {
    "module": "Almacén",
    "submodule": "Compras / Requerimientos",
    "resource": "Compras / Requerimientos",
    "action": "Consultar",
    "column": "Consultar",
    "label": "Consultar compras / requerimientos",
    "risk": "Bajo (consulta)",
    "classification": "Candidata a delegable con controles",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/requerimientos.py:135 · consultar_requerimientos",
      "backend/app/api/requerimientos.py:200 · consultar_requerimiento",
      "backend/app/services/requerimiento.py:680 · listar_requerimientos",
      "backend/app/services/requerimiento.py:992 · obtener_requerimiento"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "roles.capacidades.gestionar": {
    "module": "Administración",
    "submodule": "Roles y permisos",
    "resource": "Roles y permisos · capacidades del rol",
    "action": "Administrar",
    "column": "Otras acciones",
    "label": "Administrar capacidades del rol",
    "risk": "Administrativo/restringido",
    "classification": "Reservada/no delegable",
    "description": "Configurar capacidades delegables de roles propios no protegidos del tenant autorizado.",
    "scopes": [
      "tenant"
    ],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/services/roles_capacidades.py:17 · READ/WRITE → _admin → _proof"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "roles.capacidades.ver": {
    "module": "Administración",
    "submodule": "Roles y permisos",
    "resource": "Roles y permisos · capacidades del rol",
    "action": "Consultar",
    "column": "Consultar",
    "label": "Consultar capacidades del rol",
    "risk": "Administrativo/restringido",
    "classification": "Reservada/no delegable",
    "description": "Consultar el catálogo y las capacidades asociadas a roles del tenant autorizado.",
    "scopes": [
      "tenant"
    ],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/services/roles_capacidades.py:17 · READ/WRITE → _admin → _proof"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "roles.crear": {
    "module": "Administración",
    "submodule": "Roles y permisos",
    "resource": "Roles y permisos",
    "action": "Crear",
    "column": "Crear",
    "label": "Crear roles y permisos",
    "risk": "Administrativo/restringido",
    "classification": "Reservada/no delegable",
    "description": "Crear definiciones personalizadas vacías, sin capacidades ni usuarios.",
    "scopes": [
      "tenant"
    ],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/roles_definiciones.py:57 · listar",
      "backend/app/services/roles_definiciones.py:85 · crear_rol",
      "backend/app/services/roles_definiciones.py:106 · copiar_definicion"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "roles.editar": {
    "module": "Administración",
    "submodule": "Roles y permisos",
    "resource": "Roles y permisos",
    "action": "Modificar",
    "column": "Modificar",
    "label": "Modificar roles y permisos",
    "risk": "Administrativo/restringido",
    "classification": "Reservada/no delegable",
    "description": "Editar campos autorizados de definiciones personalizadas no protegidas; sin grants ni asignaciones.",
    "scopes": [
      "tenant"
    ],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/roles_definiciones.py:57 · listar",
      "backend/app/services/roles_definiciones.py:115 · actualizar_rol"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "roles.ver": {
    "module": "Administración",
    "submodule": "Roles y permisos",
    "resource": "Roles y permisos",
    "action": "Consultar",
    "column": "Consultar",
    "label": "Consultar roles y permisos",
    "risk": "Administrativo/restringido",
    "classification": "Reservada/no delegable",
    "description": "Consultar definiciones de roles del tenant autorizado.",
    "scopes": [
      "tenant"
    ],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/services/roles_definiciones.py:70 · listar_roles",
      "backend/app/services/roles_definiciones.py:80 · obtener_rol",
      "backend/app/services/roles_definiciones.py:106 · copiar_definicion",
      "backend/app/services/roles_definiciones.py:144 · consultar_capacidades_rol"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "stock.apertura.crear": {
    "module": "Almacén",
    "submodule": "Stock",
    "resource": "Stock · apertura de stock",
    "action": "Crear",
    "column": "Crear",
    "label": "Crear apertura de stock",
    "risk": "Administrativo/restringido",
    "classification": "Reservada/no delegable",
    "description": "Configuración inicial de inventario",
    "scopes": [
      "almacen"
    ],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/services/apertura_inventario.py:16 · registrar_apertura_inventario",
      "backend/app/services/onboarding_productos.py:59 · preparar_catalogos",
      "backend/app/services/onboarding_productos.py:114 · validar"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "stock.minimo.editar": {
    "module": "Almacén",
    "submodule": "Stock",
    "resource": "Stock · stock mínimo",
    "action": "Modificar",
    "column": "Modificar",
    "label": "Modificar stock mínimo",
    "risk": "Medio (mutación)",
    "classification": "Candidata a delegable con controles",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/stock.py:664 · actualizar_stock_minimo"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "stock.ver": {
    "module": "Almacén",
    "submodule": "Stock",
    "resource": "Stock",
    "action": "Consultar",
    "column": "Consultar",
    "label": "Consultar stock",
    "risk": "Bajo (consulta)",
    "classification": "Candidata a delegable con controles",
    "description": "",
    "scopes": [
      "almacen"
    ],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/services/permission.py:43 · almacenes_lectura_stock",
      "backend/app/services/proyecto_scope.py:330 · endpoint_empresarial_habilitado"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "tenant.perfil.editar": {
    "module": "Administración",
    "submodule": "Perfil empresarial",
    "resource": "Perfil empresarial · perfil empresarial",
    "action": "Modificar",
    "column": "Modificar",
    "label": "Modificar perfil empresarial",
    "risk": "Administrativo/restringido",
    "classification": "Reservada/no delegable",
    "description": "Editar identidad del tenant",
    "scopes": [
      "tenant"
    ],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/tenant_profile.py:78 · _puede_editar"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "tipos.crear": {
    "module": "HSE",
    "submodule": "EPP / Tipos",
    "resource": "EPP / Tipos",
    "action": "Crear",
    "column": "Crear",
    "label": "Crear epp / tipos",
    "risk": "Medio (mutación)",
    "classification": "Candidata a delegable con controles",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/maestros_epp.py:71 · registrar_tipo_epp",
      "backend/app/services/maestros_epp.py:123 · crear_tipo_epp"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "tipos.editar": {
    "module": "HSE",
    "submodule": "EPP / Tipos",
    "resource": "EPP / Tipos",
    "action": "Modificar",
    "column": "Modificar",
    "label": "Modificar epp / tipos",
    "risk": "Medio (mutación)",
    "classification": "Candidata a delegable con controles",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/maestros_epp.py:102 · modificar_tipo_epp",
      "backend/app/services/maestros_epp.py:255 · actualizar_tipo_epp"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "tipos.ver": {
    "module": "HSE",
    "submodule": "EPP / Tipos",
    "resource": "EPP / Tipos",
    "action": "Consultar",
    "column": "Consultar",
    "label": "Consultar epp / tipos",
    "risk": "Bajo (consulta)",
    "classification": "Candidata a delegable con controles",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/maestros_epp.py:51 · consultar_tipos_epp",
      "backend/app/services/maestros_epp.py:227 · listar_tipos_epp"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "trabajadores.crear": {
    "module": "Maestros",
    "submodule": "Trabajadores",
    "resource": "Trabajadores",
    "action": "Crear",
    "column": "Crear",
    "label": "Crear trabajadores",
    "risk": "Medio (mutación)",
    "classification": "Candidata a delegable con controles",
    "description": "",
    "scopes": [
      "tenant"
    ],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/configuracion_integrada.py:37 · capacidades",
      "backend/app/api/configuracion_integrada.py:84 · excel_trabajadores",
      "backend/app/api/personal_matriz_epp.py:179 · registrar_trabajador",
      "backend/app/services/configuracion_integrada.py:83 · plantilla_trabajadores",
      "backend/app/services/configuracion_integrada.py:127 · previsualizar_trabajadores",
      "backend/app/services/configuracion_integrada.py:140 · obtener_importacion",
      "backend/app/services/personal_matriz_epp.py:422 · crear_trabajador"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "trabajadores.dotacion.ver": {
    "module": "Maestros",
    "submodule": "Trabajadores",
    "resource": "Trabajadores · dotación",
    "action": "Consultar",
    "column": "Consultar",
    "label": "Consultar dotación",
    "risk": "Bajo (consulta)",
    "classification": "Candidata a delegable con controles",
    "description": "",
    "scopes": [
      "tenant"
    ],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/epp.py:146 · obtener_dotacion_epp",
      "backend/app/services/dotacion_epp.py:216 · consultar_dotacion_trabajador"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "trabajadores.editar": {
    "module": "Maestros",
    "submodule": "Trabajadores",
    "resource": "Trabajadores",
    "action": "Modificar",
    "column": "Modificar",
    "label": "Modificar trabajadores",
    "risk": "Medio (mutación)",
    "classification": "Candidata a delegable con controles",
    "description": "",
    "scopes": [
      "tenant"
    ],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/configuracion_integrada.py:37 · capacidades",
      "backend/app/api/personal_matriz_epp.py:210 · modificar_trabajador",
      "backend/app/services/personal_matriz_epp.py:548 · actualizar_trabajador"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "trabajadores.historial.ver": {
    "module": "Maestros",
    "submodule": "Trabajadores",
    "resource": "Trabajadores · historial",
    "action": "Consultar",
    "column": "Consultar",
    "label": "Consultar historial",
    "risk": "Bajo (consulta)",
    "classification": "Candidata a delegable con controles",
    "description": "",
    "scopes": [
      "tenant"
    ],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/epp.py:117 · obtener_historial_epp",
      "backend/app/services/historial_epp.py:69 · listar_historial_epp_trabajador"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "trabajadores.ver": {
    "module": "Maestros",
    "submodule": "Trabajadores",
    "resource": "Trabajadores",
    "action": "Consultar",
    "column": "Consultar",
    "label": "Consultar trabajadores",
    "risk": "Bajo (consulta)",
    "classification": "Candidata a delegable con controles",
    "description": "",
    "scopes": [
      "tenant"
    ],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/configuracion_integrada.py:37 · capacidades",
      "backend/app/api/personal_matriz_epp.py:154 · consultar_trabajadores",
      "backend/app/services/personal_matriz_epp.py:501 · listar_trabajadores"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "usuarios.crear": {
    "module": "Administración",
    "submodule": "Usuarios",
    "resource": "Usuarios",
    "action": "Crear",
    "column": "Crear",
    "label": "Crear usuarios",
    "risk": "Administrativo/restringido",
    "classification": "Reservada/no delegable",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/usuarios.py:93 · registrar_usuario"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "usuarios.estado.editar": {
    "module": "Administración",
    "submodule": "Usuarios",
    "resource": "Usuarios · estado",
    "action": "Modificar",
    "column": "Modificar",
    "label": "Modificar estado",
    "risk": "Administrativo/restringido",
    "classification": "Reservada/no delegable",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/usuarios.py:153 · cambiar_estado_usuario"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  },
  "usuarios.ver": {
    "module": "Administración",
    "submodule": "Usuarios",
    "resource": "Usuarios",
    "action": "Consultar",
    "column": "Consultar",
    "label": "Consultar usuarios",
    "risk": "Administrativo/restringido",
    "classification": "Reservada/no delegable",
    "description": "",
    "scopes": [],
    "status": "Implementada: consumidor directo",
    "dependencies": [
      "backend/app/api/usuarios.py:56 · listar_usuarios"
    ],
    "restrictions": [
      "No concede por visibilidad ni por posesión efectiva.",
      "Tenant y recursos explícitos; sin GLOBAL ni ampliación implícita.",
      "Edición bloqueada por política E2-C2A actual. Cualquier propuesta requiere aprobación posterior."
    ]
  }
} as const;
