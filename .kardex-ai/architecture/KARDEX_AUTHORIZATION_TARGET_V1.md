# KARDEX RHIDROPERU - AUTHORIZATION TARGET V1

Estado: DESIGNED
Tipo: Arquitectura objetivo de autorización
Fecha: 2026-10-02

---

## 1. PRINCIPIO

Kardex RHidroperu NO debe utilizar Área = Módulo.

Las áreas representan estructura organizacional.

Los módulos representan capacidades funcionales.

Los roles representan conjuntos de permisos base.

Los permisos representan acciones autorizadas.

Los alcances determinan sobre qué recursos aplica una autorización.

---

## 2. REGLAS FIJAS DE USUARIO

Cada usuario tendrá exactamente:

- 1 área organizacional.
- 1 rol.

No se permitirán múltiples roles simultáneos por usuario.

El área no concede permisos automáticamente.

El rol tampoco determina por sí solo el área.

---

## 3. ÁREA

El área representa pertenencia organizacional.

Áreas/actores actualmente definidos:

1. HSE
2. Constructoras
3. Habilitación
4. Almacén
5. Proveedores
6. Contabilidad
7. Tesorería
8. Administración
9. Gerencia

NOTA:

Inicialmente se indicó que existían 8 áreas, pero posteriormente se enumeraron 9.

No fusionar ni eliminar ninguna sin decisión arquitectónica explícita.

---

## 4. ROL

Un usuario posee exactamente un rol.

El rol NO debe representar necesariamente un área.

Ejemplos conceptuales:

- usuario solicitante;
- aprobador;
- gestor de almacén;
- gestor documental;
- gestor de pagos;
- administrador.

Los nombres definitivos de roles NO están congelados todavía.

---

## 5. PERMISO

Un permiso representa una capacidad funcional.

Ejemplos conceptuales:

- requerimiento.crear
- requerimiento.ver
- requerimiento.enviar
- requerimiento.aprobar
- stock.ver
- inventario.entrada
- inventario.salida
- inventario.ajuste
- cotizacion.ver
- cotizacion.registrar
- cotizacion.revisar
- orden_compra.crear
- orden_compra.aprobar
- pago.ver
- pago.crear

Estos nombres son conceptuales.

NO crear tablas, endpoints o código solamente a partir de estos nombres sin pasar nuevamente por Reuse Gate.

---

## 6. PERMISOS DEL ROL

Un rol puede tener permisos base.

Conceptualmente:

USUARIO
  -> ROL
      -> PERMISOS

El usuario hereda los permisos definidos por su rol.

---

## 7. PERMISOS ADICIONALES DEL USUARIO

El administrador podrá otorgar permisos adicionales directamente a un usuario.

Esto NO cambia su rol.

Ejemplo:

Usuario:
Juan

Rol:
SOLICITANTE

Permiso adicional:
stock.ver

Esto permite configurar excepciones controladas sin crear un nuevo rol únicamente para una excepción.

---

## 8. ALCANCE

Los permisos pueden tener alcance sobre recursos.

El motor de autorización debe ser genérico.

No crear una solución especial únicamente para stock.

Ejemplos conceptuales de recursos:

- almacén;
- proyecto/obra;
- documento;
- proveedor;
- vehículo;
- recurso global.

El tipo de alcance dependerá del permiso.

---

## 9. STOCK

El permiso conceptual:

stock.ver

puede configurarse desde la cuenta del usuario.

El administrador podrá otorgarlo mediante configuración de permisos.

El alcance puede restringirse a almacenes específicos.

Ejemplo:

Usuario
  -> stock.ver
      -> ALM-001
      -> ALM-003

No implica automáticamente:

ALM-002
ALM-004
ALM-005

La visibilidad de stock NO debe depender exclusivamente del rol.

---

## 10. PROYECTOS / OBRAS

Un usuario no queda asociado permanentemente a una única obra por el hecho de pertenecer a un área.

Un trabajador puede realizar requerimientos para múltiples obras.

Ejemplo:

Área:
Constructoras

Usuario:
Capatáz

Requerimiento A -> Obra A
Requerimiento B -> Obra B
Requerimiento C -> Obra C

La obra/proyecto es contexto operativo.

No constituye una segunda pertenencia organizacional del usuario.

---

## 11. MULTI-TENANT

Kardex debe poder comercializarse como ERP para múltiples clientes/empresas/instalaciones.

Debe existir separación conceptual entre:

- cliente/tenant;
- módulos habilitados;
- usuarios;
- áreas;
- roles;
- permisos;
- alcances;
- datos operativos.

---

## 12. MÓDULO HABILITADO

Debe separarse:

1. disponibilidad del módulo para el tenant;
2. autorización del usuario.

Conceptualmente:

ACCESO EFECTIVO
=
TENANT VÁLIDO
AND
MÓDULO HABILITADO
AND
USUARIO ACTIVO
AND
PERMISO AUTORIZADO
AND
ALCANCE VÁLIDO

---

## 13. ÁREA NO ES AUTORIZACIÓN

NO implementar lógica distribuida como:

if usuario.area == "ALMACEN"

para decidir permisos.

La autorización debe pasar por una abstracción central reutilizable.

---

## 14. PROYECTOS COMO CONTEXTO

Los proyectos/obras pueden utilizarse como contexto operativo.

Un usuario puede trabajar con múltiples proyectos.

No utilizar proyecto como sustituto de área.

No utilizar proyecto como sustituto de rol.

---

## 15. FRONTEND

El frontend debe consumir capacidades/autorización efectiva para:

- mostrar módulos;
- mostrar menús;
- habilitar acciones;
- ocultar acciones no autorizadas.

El frontend NO constituye la autoridad final.

---

## 16. BACKEND

El backend es la autoridad final de autorización.

Ningún permiso concedido únicamente por frontend es válido.

La autorización debe centralizarse progresivamente en una abstracción reutilizable.

---

## 17. COMPATIBILIDAD CON SISTEMA ACTUAL

Actualmente existe autorización basada en:

usuario.rol

y:

requerir_roles(...)

Esto constituye el modelo TRANSITORIO.

La migración debe realizarse progresivamente.

NO eliminar inmediatamente requerir_roles().

NO cambiar todos los endpoints en una sola modificación sin pruebas.

---

## 18. PROVEEDORES

Los proveedores constituyen un actor externo.

El flujo actual utiliza una dependencia específica de usuario proveedor.

No asumir que PROVEEDOR debe convertirse inmediatamente en un rol interno común.

Debe preservarse el flujo existente mientras se diseña la migración.

---

## 19. REUSE GATE

Antes de crear una nueva capacidad:

1. Buscar implementación existente.
2. Buscar endpoint existente.
3. Buscar servicio existente.
4. Buscar modelo existente.
5. Buscar esquema existente.
6. Buscar migración existente.
7. Buscar componente frontend existente.
8. Evaluar reutilización.
9. Evaluar adaptación.
10. Evaluar refactor.
11. Crear nuevo solamente cuando no exista solución reutilizable.

---

## 20. IMPACTO

La transición de:

Usuario.rol

hacia:

Usuario
 -> Rol
 -> Permisos
 -> Alcances

es un cambio arquitectónico LEVEL 3.

Requiere:

- análisis del modelo actual;
- análisis de migraciones;
- estrategia de compatibilidad;
- migración de usuarios existentes;
- migración de autorizaciones existentes;
- adaptación backend;
- adaptación frontend;
- pruebas de autorización;
- verificación de regresión.

---

## 21. ESTADO

Arquitectura objetivo:
DESIGNED

Implementación:
NO INICIADA

Base de datos:
NO MODIFICADA

Backend:
NO MODIFICADO

Frontend:
NO MODIFICADO

---

## 22. REGLA FINAL

No construir nueve sistemas independientes por área.

Construir un CORE y capacidades/módulos reutilizables.

Las áreas utilizan esas capacidades mediante:

USUARIO
 -> ÁREA
 -> 1 ROL
 -> PERMISOS
 -> ALCANCES
 -> CONTEXTO OPERATIVO
 -> RECURSO

La pertenencia a un área no debe convertirse automáticamente en acceso a todo el sistema.
