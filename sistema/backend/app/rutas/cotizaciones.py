"""Calcular, guardar, consultar y mover de estado las cotizaciones."""

from fastapi import APIRouter, Depends, Query, status

from app import servicios
from app.esquemas import (
    CambioEstado,
    Cotizacion,
    Desglose,
    Estado,
    NuevaCotizacion,
    ResumenCotizacion,
    SolicitudCotizacion,
)
from app.repositorios import cotizaciones
from app.seguridad import solo_roles, usuario_actual

router = APIRouter(prefix="/cotizaciones", tags=["Cotizaciones"])
# Calcular es libre; guardar y cambiar estado son de quien vende.
vendedor = solo_roles("ADMIN", "ASESOR")


# POST /cotizaciones/calcular: hace las cuentas sin guardar nada.
@router.post(
    "/calcular",
    response_model=Desglose,
    summary="Calcular cotización (sin guardar)",
)
def calcular_cotizacion(solicitud: SolicitudCotizacion):
    """Para mostrar el resumen mientras el asesor arma la cotización."""
    return servicios.calcular(solicitud)


# POST /cotizaciones: guarda y le da un código como COT-000001.
@router.post(
    "",
    response_model=Cotizacion,
    status_code=status.HTTP_201_CREATED,
    summary="Guardar cotización",
)
def guardar_cotizacion(
    nueva: NuevaCotizacion, usuario: dict = Depends(vendedor)
):
    return servicios.crear(nueva, usuario)


# GET /cotizaciones: lista las cotizaciones; se puede filtrar por estado.
@router.get(
    "",
    response_model=list[ResumenCotizacion],
    summary="Ver cotizaciones (las más nuevas primero)",
    dependencies=[Depends(usuario_actual)],
)
def ver_cotizaciones(
    estado: Estado | None = None,
    limite: int = Query(default=50, ge=1, le=200),
):
    return cotizaciones.listar(estado, limite)


# GET /cotizaciones/{codigo}: una cotización con todo su detalle.
@router.get(
    "/{codigo}",
    response_model=Cotizacion,
    summary="Ver una cotización",
    dependencies=[Depends(usuario_actual)],
)
def ver_cotizacion(codigo: str):
    return servicios.obtener(codigo)


# PATCH /cotizaciones/{codigo}/estado: mueve la cotización de estado.
@router.patch(
    "/{codigo}/estado",
    response_model=Cotizacion,
    summary="Cambiar estado de una cotización",
    dependencies=[Depends(vendedor)],
)
def cambiar_estado(codigo: str, cambio: CambioEstado):
    """ABIERTA → ENVIADA → APROBADA o RECHAZADA. Se puede ANULAR antes de
    que el cliente responda. Aprobada, rechazada y anulada son finales.
    """
    return servicios.cambiar_estado(codigo, cambio.estado)
