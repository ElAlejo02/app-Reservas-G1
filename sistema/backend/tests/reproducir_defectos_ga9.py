"""Pruebas de caja negra de la GA9 contra la API prendida.

Reproduce los defectos del registro (DEF-01, 02, 03, 05 y 06) llamando
la API como lo haría un usuario. Corre desde la carpeta backend con la
API en el puerto 8000:   python tests/reproducir_defectos_ga9.py
"""

import os
import sys
from pathlib import Path

import httpx
from dotenv import load_dotenv

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.repositorios import cotizaciones, usuarios  # noqa: E402

BASE = "http://127.0.0.1:8000"
CLAVE = "Caja2026negra"
ASESOR_A = "cajanegra.a@hyd.test"
ASESOR_B = "cajanegra.b@hyd.test"
BUSQUEDA = {"destino": "CTG", "fecha_entrada": "2027-02-10",
            "fecha_salida": "2027-02-14", "adultos": 2, "ninos": 1}


def titulo(texto):
    print(f"\n--- {texto}")


def entrar(api, correo):
    r = api.post("/auth/login", json={"correo": correo, "clave": CLAVE})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def main():
    creadas = []
    with httpx.Client(base_url=BASE, timeout=15) as api:
        for correo in (ASESOR_A, ASESOR_B):
            usuarios.borrar(correo)
            api.post("/auth/registro",
                     json={"nombre": correo, "correo": correo, "clave": CLAVE})

        titulo("DEF-01 Login con clave errada 8 veces seguidas")
        codigos = [api.post("/auth/login", json={"correo": ASESOR_A,
                            "clave": f"Errada{i}x"}).status_code
                   for i in range(1, 9)]
        print("POST /auth/login ->", codigos)
        print("Resultado:", "DEFECTO CONFIRMADO (nunca 429)"
              if 429 not in codigos else "No se reproduce (hay bloqueo)")

        titulo("DEF-03 Asesor B cambia la cotizacion del asesor A")
        tarifa = api.post("/disponibilidad", json=BUSQUEDA).json()[0]
        datos = {**BUSQUEDA, "id_tarifa": tarifa["id_tarifa"],
                 "cliente_nombre": "Cliente Caja Negra",
                 "cliente_correo": "cliente@correo.com"}
        auth_a = entrar(api, ASESOR_A)
        r = api.post("/cotizaciones", json=datos, headers=auth_a)
        codigo = r.json()["codigo"]
        creadas.append(codigo)
        print(f"Asesor A crea {codigo} -> {r.status_code}")
        auth_b = entrar(api, ASESOR_B)
        r = api.patch(f"/cotizaciones/{codigo}/estado",
                      json={"estado": "ENVIADA"}, headers=auth_b)
        print(f"Asesor B: PATCH /cotizaciones/{codigo}/estado -> "
              f"{r.status_code} estado={r.json().get('estado')}")
        print("Resultado:", "DEFECTO CONFIRMADO" if r.status_code == 200
              else "No se reproduce")

        titulo("DEF-02 Estadia del 13 al 17-dic-2026 (cruza dos temporadas)")
        cruce = {**BUSQUEDA, "fecha_entrada": "2026-12-13",
                 "fecha_salida": "2026-12-17", "ninos": 0}
        r = api.post("/disponibilidad", json=cruce)
        opciones = r.json() if r.status_code == 200 else []
        print(f"POST /disponibilidad -> {r.status_code}, "
              f"{len(opciones)} hoteles")
        print("Resultado:", "DEFECTO CONFIRMADO (sin hoteles)"
              if not opciones else "No se reproduce")

        titulo("DEF-05 CORS desde el front de Vite (puerto 5173)")
        for origen in ("http://localhost:5500", "http://localhost:5173"):
            r = api.options("/disponibilidad", headers={
                "Origin": origen, "Access-Control-Request-Method": "POST"})
            permitido = r.headers.get("access-control-allow-origin")
            print(f"Origen {origen} -> {r.status_code}, "
                  f"allow-origin={permitido}")

        titulo("DEF-06 JWT_SECRETO en el archivo .env (sin mostrar valor)")
        load_dotenv()
        print("JWT_SECRETO:", "definido" if os.getenv("JWT_SECRETO")
              else "NO definido -> la API usa una clave temporal")

    for codigo in creadas:
        cotizaciones.borrar(codigo)
    for correo in (ASESOR_A, ASESOR_B):
        usuarios.borrar(correo)
    print("\nDatos de prueba borrados.")


if __name__ == "__main__":
    main()
