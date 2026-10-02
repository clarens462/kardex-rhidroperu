# KARDEX RHIDROPERU - ARQUITECTURA OBJETIVO

Estado: ACTIVA
Tipo: Arquitectura objetivo del ERP

## 1. PRINCIPIO CENTRAL

Kardex RHidroperu NO debe diseñarse como Área = Módulo.
Las áreas son actores organizacionales. Los módulos representan capacidades funcionales reutilizables.
Los usuarios reciben acceso a las capacidades mediante roles, permisos y contexto.

## 2. AREAS ORGANIZACIONALES

Actualmente la arquitectura contempla 9 áreas/actores:

1. HSE
2. Constructoras
3. Habilitación
4. Almacén
5. Proveedores
6. Contabilidad
7. Tesorería
8. Administración
9. Gerencia

Nota: inicialmente se indicó 8 áreas, pero posteriormente se enumeraron 9. No eliminar ni fusionar ninguna sin decisión explícita.

## 3. CORE

El CORE debe proporcionar capacidades transversales:

- Identidad
- Usuarios
- Autenticación
- Autorización
- Roles
- Permisos
- Contexto organizacional
- Configuración
- Auditoría
- Documentos
- Notificaciones
- Workflows y estados
- Trazabilidad

Las áreas NO son módulos.

## 4. HSE

- Envío y entrega de EPP.
- Requerimientos de compra para materiales de su almacén.
- Inventario.
- Entradas.
- Salidas.
- Ajustes.
- Seguimiento de activos.
- Tarjetas MAAR.
- Inspecciones.
- Matrices.

Debe reutilizar capacidades comunes del ERP.

## 5. CONSTRUCTORAS

- Capataces por obra generan requerimientos.
- Los capataces NO pueden ver el stock del almacén.
- El jefe del área revisa/aprueba el requerimiento.
- El jefe puede registrar en comentarios la urgencia del envío.
- El requerimiento aprobado llega a Almacén.
- Almacén realiza la entrega/salida según requerimiento y stock disponible.

### Conductores

Constructoras utiliza una capacidad transversal de vehículos/recorridos.

- El trabajador registra ubicación al llegar a puntos del recorrido.
- No se requiere tracking GPS en tiempo real.
- Los eventos pueden ser Punto B, Punto C, Punto D, etc.

### Combustible

- Foto del medidor al inicio de jornada.
- Foto del medidor al final de jornada.
- Requerimiento de gasolina.
- Evidencias trazables.

## 6. HABILITACION

- Genera requerimientos de materiales.
- El requerimiento llega a Almacén.
- Almacén revisa stock y realiza el envío.

Los conductores de Habilitación utilizan LA MISMA capacidad transversal de recorridos y combustible que Constructoras.

NO duplicar el sistema de recorridos.

## 7. ALMACEN

- Genera requerimientos de compra.
- Revisa cotizaciones.
- Gestiona su almacén.
- Stock.
- Entradas.
- Salidas.
- Ajustes.
- Gestiona proveedores.
- Envía/gestiona órdenes de compra según el flujo autorizado.

### Proveedores sin acceso

Si un proveedor no utiliza el sistema:

Requerimiento -> PDF -> proveedor externo -> respuesta -> Almacén carga cotización -> mismo flujo de compras.

NO crear dos sistemas diferentes de cotización.

## 8. GERENCIA Y VISTO BUENO

El requerimiento debe poder:

- Imprimirse.
- Ser revisado físicamente.
- Obtener visto bueno.
- Registrar posteriormente la decisión/evidencia en el ERP.

También debe existir aprobación directamente dentro del sistema.

Debe quedar trazabilidad de usuario, fecha/hora, estado, decisión y comentarios/evidencia cuando corresponda.

## 9. PROVEEDORES

Con acceso al sistema:

- Revisan requerimientos autorizados.
- Envían cotizaciones.

Sin acceso:

- Reciben requerimiento PDF.
- Responden externamente.
- Almacén carga la cotización.

Ambos canales deben converger en el mismo modelo de cotización.

## 10. CONTABILIDAD

- Gestión documentaria.
- Revisión de facturas.
- Revisión de órdenes de compra.
- Documentación asociada.
- Documentación sin factura.

Debe mantenerse la trazabilidad documental.

## 11. TESORERIA

- Recibe la información necesaria para el pago.
- Gestiona pagos.
- Consulta pagos e historial.
- El pago debe depender de los estados/aprobaciones correspondientes.

## 12. ADMINISTRACION

- Genera las órdenes de compra utilizadas por Almacén.
- Utiliza la información proveniente del flujo de compras.

## 13. GERENCIA

- Revisa compras.
- Da visto bueno.
- Aprueba compras según sus permisos.
- La aprobación debe quedar trazable.

Gerencia NO obtiene acceso implícito a todos los módulos por pertenecer al área.

## 14. AUTORIZACION

No duplicar lógica como:

if user.area == 'ALMACEN'

por todo el backend.

El acceso debe basarse en una abstracción reutilizable de autorización.

Conceptualmente:

Usuario -> Rol/Permisos -> Área/Contexto -> Acción -> Recurso

Ejemplos conceptuales de capacidades:

- requerimiento.crear
- requerimiento.ver
- requerimiento.aprobar
- requerimiento.ver_stock
- cotizacion.ver
- cotizacion.revisar
- orden_compra.crear
- pago.ver
- pago.crear
- inventario.ver
- inventario.entrada
- inventario.salida
- inventario.ajuste

Estos nombres son conceptuales. NO implementar sin verificar el código actual.

## 15. MODULO HABILITADO VS PERMISO

Debe existir separación entre:

1. Módulo/capacidad disponible para la instalación.
2. Permiso/autorización del usuario.

Acceso efectivo = módulo habilitado AND usuario autorizado.

## 16. FLUJO CENTRAL DE COMPRAS

Requerimiento
-> Revisión
-> Aprobación correspondiente
-> Cotización
-> Revisión de Almacén
-> Visto bueno/aprobación
-> Orden de Compra
-> Documentación
-> Tesorería
-> Pago
-> Proveedor
-> Recepción
-> Almacén
-> Inventario / lotes / stock

Debe ser un flujo transversal y no nueve flujos independientes.

## 17. FLOTA Y RECORRIDOS

Debe existir una capacidad transversal reutilizable:

Vehículo -> Jornada -> Recorrido -> Eventos de ubicación -> Evidencias

NO crear implementaciones independientes para Constructoras y Habilitación.

El sistema NO requiere GPS en tiempo real.

## 18. COMBUSTIBLE

Debe integrarse con vehículos/jornadas.

- Medición inicial.
- Foto inicial.
- Fecha/hora.
- Evidencia.
- Medición final.
- Foto final.
- Fecha/hora.
- Evidencia.
- Requerimiento de gasolina.

## 19. DOCUMENTOS

Los documentos deben manejarse mediante capacidades reutilizables.

Casos:

- PDF de requerimiento.
- Cotización.
- Orden de compra.
- Factura.
- Documentación sin factura.
- Evidencia de aprobación.
- Fotos de combustible.
- Evidencias HSE.

## 20. INVENTARIO

Toda funcionalidad que afecte inventario debe considerar:

- Entradas.
- Salidas.
- Ajustes.
- Lotes.
- Disponibilidad.
- FIFO cuando corresponda.
- Trazabilidad.
- Documentos relacionados.

No modificar stock directamente desde una pantalla sin pasar por el mecanismo de movimientos existente.

## 21. REUSE GATE

Antes de crear una capacidad nueva:

1. Buscar implementación existente.
2. Buscar servicio existente.
3. Buscar endpoint existente.
4. Buscar componente existente.
5. Buscar modelo existente.
6. Buscar migración existente.
7. Evaluar reutilización.
8. Evaluar adaptación.
9. Evaluar refactor.
10. Crear nuevo únicamente si no existe una solución reutilizable.

## 22. FUENTE DE VERDAD

El código real, la base de datos, las migraciones y el estado verificado tienen prioridad sobre supuestos.

No asumir:

- tablas;
- columnas;
- endpoints;
- servicios;
- funciones;
- rutas;
- variables de entorno;
- permisos;
- roles.

Si falta información, detenerse y solicitarla.

## 23. ESTADO DE IMPLEMENTACION

PLANNED -> DESIGNED -> IN_PROGRESS -> IMPLEMENTED -> VERIFIED -> COMPLETE

No declarar COMPLETE solamente porque exista código.

## 24. OBJETIVO FINAL

Construir un ERP modular donde las capacidades sean reutilizables y las áreas organizacionales reciban acceso mediante permisos, roles y contexto.

No construir nueve ERPs dentro de un ERP.

## ESTADO

Arquitectura objetivo: ACTIVE
Implementación completa: NO
Este documento debe actualizarse cuando exista una nueva decisión arquitectónica explícita.

---

## Authorization Target V1

Documento objetivo de autorización:
.kardex-ai/architecture/KARDEX_AUTHORIZATION_TARGET_V1.md

Las áreas representan estructura organizacional y no son módulos.
Los módulos representan capacidades funcionales reutilizables.
Cada usuario pertenece a exactamente un área.
Cada usuario posee exactamente un rol.
Los permisos representan capacidades funcionales.
Los permisos pueden tener alcance sobre recursos.
Los permisos adicionales pueden otorgarse directamente a un usuario.
stock.ver puede concederse directamente a un usuario y restringirse a almacenes específicos.
Las obras y proyectos son contexto operativo.
Un usuario puede trabajar con múltiples obras.
El ERP objetivo es multi-tenant.
La disponibilidad de módulos debe separarse de la autorización del usuario.
El backend es la autoridad final de autorización.
Toda implementación futura debe pasar primero por Reuse Gate.

Implementación del modelo objetivo: NO INICIADA.
