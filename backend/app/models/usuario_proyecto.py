from datetime import datetime

from sqlalchemy import BigInteger, Boolean, DateTime, ForeignKeyConstraint, Index, Integer, func, text
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class UsuarioProyecto(Base):
    """Revocable participation; neither a role nor an operation permission."""

    __tablename__ = 'usuarios_proyectos'
    __table_args__ = (
        ForeignKeyConstraint(['usuario_id', 'tenant_id'], ['usuarios.id', 'usuarios.tenant_id'],
                             name='fk_usuarios_proyectos_usuario_tenant', ondelete='RESTRICT'),
        ForeignKeyConstraint(['proyecto_id', 'tenant_id'], ['proyectos.id', 'proyectos.tenant_id'],
                             name='fk_usuarios_proyectos_proyecto_tenant', ondelete='RESTRICT'),
        Index('ix_usuarios_proyectos_proyecto_activo', 'proyecto_id', 'activo'),
    )

    usuario_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    proyecto_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tenant_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    activo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default=text('true'))
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    actualizado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now())
