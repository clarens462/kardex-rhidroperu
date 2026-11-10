from app.models.almacen import Almacen
from app.models.auditoria import Auditoria
from app.models.cargo import Cargo
from app.models.consumo_fifo import ConsumoFIFO
from app.models.documento_compra import (
    DocumentoCompra,
    ExpedienteCompra,
)
from app.models.entrega_epp import (
    EntregaEPP,
    EntregaEPPDetalle,
)
from app.models.lote import Lote
from app.models.matriz_epp import (
    MatrizEPP,
    MatrizEPPDetalle,
)
from app.models.movimiento import (
    Movimiento,
    MovimientoDetalle,
)
from app.models.movimiento_financiero import (
    MovimientoFinanciero,
    MovimientoFinancieroArchivo,
    MovimientoFinancieroDetalle,
)
from app.models.orden_compra import (
    OrdenCompra,
    OrdenCompraDetalle,
)
from app.models.producto import Producto
from app.models.producto_epp import ProductoEPP
from app.models.proveedor import Proveedor
from app.models.proyecto import Proyecto
from app.models.usuario_proyecto import UsuarioProyecto
from app.models.organizacion import SubunidadOrganizacional, UsuarioSubunidad
from app.models.stock import StockAlmacen
from app.models.tipo_epp import TipoEPP
from app.models.trabajador import Trabajador
from app.models.usuario import Usuario
from app.models.activo_hse import (
    ActivoHSE,
    ActivoHSEAsignacion,
)
from app.models.inspeccion_hse import (
    ChecklistHSE,
    ChecklistHSEItem,
    InspeccionHSE,
    InspeccionHSEDetalle,
)
from app.models.reposicion_hse import (
    ReposicionHSE,
)
from app.models.maar import (
    MAAR,
    MAAREvidencia,
    MAARSeguimiento,
)
from app.models.importacion import (
    ImportacionArchivo,
    ImportacionIncidencia,
    ImportacionReferencia,
)

__all__ = [
    "Almacen",
    "Auditoria",
    "Cargo",
    "ConsumoFIFO",
    "DocumentoCompra",
    "EntregaEPP",
    "EntregaEPPDetalle",
    "ExpedienteCompra",
    "Lote",
    "MatrizEPP",
    "MatrizEPPDetalle",
    "Movimiento",
    "MovimientoDetalle",
    "MovimientoFinanciero",
    "MovimientoFinancieroArchivo",
    "MovimientoFinancieroDetalle",
    "OrdenCompra",
    "OrdenCompraDetalle",
    "Producto",
    "ProductoEPP",
    "Proveedor",
    "Proyecto",
    "StockAlmacen",
    "TipoEPP",
    "Trabajador",
    "Usuario",
]
from app.models.inventario_fisico import (
    InventarioFisico,
    InventarioFisicoDetalle,
    OperacionPendienteInventario,
)
from app.models.orden_compra_respuesta_proveedor import OrdenCompraRespuestaProveedor
from app.models.requerimiento import (
    AreaRequerimiento,
    AreaRequerimientoAlmacen,
    CatalogoRequerimientoProducto,
    Requerimiento,
    RequerimientoDetalle,
    RequerimientoEvento,
    Cotizacion,
    CotizacionDetalle,
    CotizacionArchivo,
)

from app.models.empresa_gestionada import EmpresaGestionada
from app.models.onboarding_inventario import UnidadMedidaTenant, OnboardingInventario

from app.models.authorization import (
    AlcancePermiso,
    AreaOrganizacional,
    AsignacionPermiso,
    Instalacion,
    Modulo,
    Permiso,
    PermisoTipoAlcance,
    Rol,
    Tenant,
    TenantModulo,
)

__all__ += [
    "SubunidadOrganizacional",
    "UsuarioSubunidad",
    "AlcancePermiso",
    "AreaOrganizacional",
    "AsignacionPermiso",
    "Instalacion",
    "Modulo",
    "Permiso",
    "PermisoTipoAlcance",
    "Rol",
    "Tenant",
    "TenantModulo",
]

from app.models.identidad import IdentidadAcceso

__all__ += ['IdentidadAcceso']

from app.models.roles_asignaciones import AsignacionRol, AlcanceAsignacionRol, DenegacionPermiso

__all__ += ['AsignacionRol', 'AlcanceAsignacionRol', 'DenegacionPermiso']

from app.models.gre import Conductor, Vehiculo, SerieGre, GuiaRemision, GuiaRemisionIntento
from app.models.entrega_operacion import EntregaOperacion
from app.models.gre_externa import GreExterna, GreExternaDocumento, GreExternaEvento, GreExternaHabilitacion
from app.models.gre_simulada import GreSimulada, GreSimuladaRespuesta
from app.models.politica_aprobacion import PoliticaAprobacionEntrega  # UAT-007

__all__ += ['Conductor', 'Vehiculo', 'SerieGre', 'GuiaRemision', 'GuiaRemisionIntento']

from app.models.adjunto_operativo import AdjuntoOperativo

__all__ += ['AdjuntoOperativo']
