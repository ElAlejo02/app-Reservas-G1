"""Registro, inicio de sesión y administración de usuarios."""

from fastapi import APIRouter, Depends, status

from app import autenticacion
from app.esquemas import (
    CambioUsuario,
    Credenciales,
    NuevoUsuario,
    Sesion,
    Usuario,
)
from app.repositorios import usuarios
from app.seguridad import solo_roles, usuario_actual

router = APIRouter(tags=["Usuarios"])
solo_admin = solo_roles("ADMIN")


# POST /auth/registro: crea la cuenta (201) o 409 si el correo existe.
@router.post(
    "/auth/registro",
    response_model=Usuario,
    status_code=status.HTTP_201_CREATED,
    summary="Registrar usuario",
)
def registrar_usuario(nuevo: NuevoUsuario):
    """Queda como ASESOR. La clave necesita mínimo 8 caracteres, con
    letras y números.
    """
    return autenticacion.registrar(nuevo)


# POST /auth/login: valida correo y clave. Responde 200 con el token o 401.
@router.post("/auth/login", response_model=Sesion, summary="Iniciar sesión")
def iniciar_sesion(credenciales: Credenciales):
    """Devuelve el token. En /docs se pega en el botón **Authorize**."""
    return autenticacion.iniciar_sesion(credenciales)


# GET /auth/yo: datos del usuario dueño del token (pide sesión).
@router.get("/auth/yo", response_model=Usuario, summary="Ver mi usuario")
def ver_mi_usuario(usuario: dict = Depends(usuario_actual)):
    return usuario


# GET /usuarios: lista de usuarios, solo para el rol ADMIN.
@router.get(
    "/usuarios",
    response_model=list[Usuario],
    summary="Ver usuarios (solo ADMIN)",
    dependencies=[Depends(solo_admin)],
)
def ver_usuarios():
    return usuarios.listar()


# PATCH /usuarios/{id}: el ADMIN cambia el rol o desactiva una cuenta.
@router.patch(
    "/usuarios/{id_usuario}",
    response_model=Usuario,
    summary="Cambiar rol o activar/desactivar (solo ADMIN)",
)
def cambiar_usuario(
    id_usuario: int,
    cambio: CambioUsuario,
    admin: dict = Depends(solo_admin),
):
    return autenticacion.cambiar(id_usuario, cambio, admin)
