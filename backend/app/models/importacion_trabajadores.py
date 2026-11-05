from datetime import datetime
from sqlalchemy import BigInteger, DateTime, ForeignKey, ForeignKeyConstraint, JSON, String, func
from sqlalchemy.orm import Mapped, mapped_column
from app.database.base import Base


class ImportacionTrabajadores(Base):
    __tablename__ = 'importaciones_trabajadores'
    __table_args__ = (ForeignKeyConstraint(['usuario_id','tenant_id'],['usuarios.id','usuarios.tenant_id'],ondelete='RESTRICT'),)
    id: Mapped[str] = mapped_column(String(36),primary_key=True)
    tenant_id: Mapped[int] = mapped_column(BigInteger,ForeignKey('tenants.id',ondelete='RESTRICT'),nullable=False,index=True)
    usuario_id: Mapped[int] = mapped_column(nullable=False)
    contenido_hash: Mapped[str] = mapped_column(String(64),nullable=False)
    contenido: Mapped[list] = mapped_column(JSON,nullable=False)
    resultado: Mapped[list] = mapped_column(JSON,nullable=False,default=list)
    estado: Mapped[str] = mapped_column(String(20),nullable=False,default='VALIDADO')
    vence_en: Mapped[datetime] = mapped_column(DateTime(timezone=True),nullable=False)
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True),nullable=False,server_default=func.now())
