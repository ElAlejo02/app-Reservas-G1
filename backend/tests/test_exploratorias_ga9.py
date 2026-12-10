"""Pruebas exploratorias de la GA9: casos que salen del documento de
requerimientos y que las 41 pruebas del proyecto todavía no cubrían.

Las que terminan en defecto van marcadas con expectedFailure: la prueba
dice lo que DEBERÍA pasar y falla porque el software aún no lo cumple.
Cuando el defecto se corrija, quitar el decorador.
Necesitan la base con 01_esquema.sql, 02_datos_prueba.sql y 03_usuarios.sql.
"""

import subprocess
import sys
import time
import unittest
import warnings
from datetime import datetime, timedelta, timezone
from pathlib import Path

import jwt

from app.config import config
from app.repositorios import cotizaciones, usuarios
from tests.test_api import BUSQUEDA, hay_base_de_datos

with warnings.catch_warnings():
    warnings.simplefilter("ignore")
    from fastapi.testclient import TestClient

from app.main import app

RAIZ = Path(__file__).resolve().parents[1]
CLAVE = "Explora2026"
ASESOR_A = "explora.a@hyd.test"
ASESOR_B = "explora.b@hyd.test"
OPERADOR = "explora.op@hyd.test"


@unittest.skipUnless(hay_base_de_datos(), "MySQL no está disponible")
class PruebasExploratorias(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.api = TestClient(app)
        cls.creadas = []
        for correo in (ASESOR_A, ASESOR_B, OPERADOR):
            usuarios.borrar(correo)
            cls.api.post(
                "/auth/registro",
                json={"nombre": correo, "correo": correo, "clave": CLAVE},
            )
        id_op = usuarios.buscar_para_login(OPERADOR)["id_usuario"]
        usuarios.actualizar(id_op, {"rol": "OPERACION"})

    @classmethod
    def tearDownClass(cls):
        for codigo in cls.creadas:
            cotizaciones.borrar(codigo)
        for correo in (ASESOR_A, ASESOR_B, OPERADOR):
            usuarios.borrar(correo)

    def _auth(self, correo):
        sesion = self.api.post(
            "/auth/login", json={"correo": correo, "clave": CLAVE}
        ).json()
        return {"Authorization": f"Bearer {sesion['access_token']}"}

    def _cotizacion(self, auth):
        tarifa = self.api.post("/disponibilidad", json=BUSQUEDA).json()[0]
        datos = {
            **BUSQUEDA,
            "id_tarifa": tarifa["id_tarifa"],
            "cliente_nombre": "Cliente Exploratorio",
            "cliente_correo": "cliente@correo.com",
        }
        r = self.api.post("/cotizaciones", json=datos, headers=auth)
        self.assertEqual(r.status_code, 201, r.text)
        self.creadas.append(r.json()["codigo"])
        return r.json()["codigo"]

    # ---------------------------------------------------- entradas malas
    def test_entrada_en_el_pasado(self):
        busqueda = {**BUSQUEDA, "fecha_entrada": "2020-01-10",
                    "fecha_salida": "2020-01-12"}
        r = self.api.post("/disponibilidad", json=busqueda)
        self.assertEqual(r.status_code, 422)
        self.assertIn("pasado", r.json()["detail"])

    def test_mas_adultos_de_los_permitidos(self):
        r = self.api.post("/disponibilidad", json={**BUSQUEDA, "adultos": 11})
        self.assertEqual(r.status_code, 422)

    def test_mas_de_treinta_noches(self):
        busqueda = {**BUSQUEDA, "fecha_entrada": "2027-02-01",
                    "fecha_salida": "2027-03-05"}
        r = self.api.post("/disponibilidad", json=busqueda)
        self.assertEqual(r.status_code, 422)
        self.assertIn("Máximo 30 noches", r.json()["detail"])

    def test_correo_del_cliente_mal_escrito(self):
        tarifa = self.api.post("/disponibilidad", json=BUSQUEDA).json()[0]
        datos = {**BUSQUEDA, "id_tarifa": tarifa["id_tarifa"],
                 "cliente_nombre": "Cliente", "cliente_correo": "sin-arroba"}
        r = self.api.post("/cotizaciones", json=datos,
                          headers=self._auth(ASESOR_A))
        self.assertEqual(r.status_code, 422)

    def test_inyeccion_sql_en_el_destino(self):
        r = self.api.get("/hoteles", params={"destino": "' OR 1=1 --"})
        # Se rechaza (422) o no devuelve nada; nunca debe listar hoteles.
        self.assertIn(r.status_code, (200, 422))
        self.assertNotIn("Hotel", r.text)

    # ------------------------------------------------------- seguridad
    def test_token_vencido(self):
        id_usuario = usuarios.buscar_para_login(ASESOR_A)["id_usuario"]
        antes = datetime.now(timezone.utc) - timedelta(hours=9)
        token = jwt.encode(
            {"sub": str(id_usuario), "rol": "ASESOR", "iat": antes,
             "exp": antes + timedelta(hours=8)},
            config.jwt_secreto, algorithm="HS256",
        )
        r = self.api.get("/auth/yo",
                         headers={"Authorization": f"Bearer {token}"})
        self.assertEqual(r.status_code, 401)
        self.assertIn("venció", r.json()["detail"])

    def test_operacion_no_guarda_cotizaciones(self):
        tarifa = self.api.post("/disponibilidad", json=BUSQUEDA).json()[0]
        datos = {**BUSQUEDA, "id_tarifa": tarifa["id_tarifa"],
                 "cliente_nombre": "Cliente", "cliente_correo": "a@b.com"}
        r = self.api.post("/cotizaciones", json=datos,
                          headers=self._auth(OPERADOR))
        self.assertEqual(r.status_code, 403)

    # ------------------------------------------- rendimiento (RNF-01)
    def test_busqueda_responde_en_menos_de_2_segundos(self):
        tiempos = []
        for _ in range(20):
            inicio = time.perf_counter()
            r = self.api.post("/disponibilidad", json=BUSQUEDA)
            tiempos.append(time.perf_counter() - inicio)
            self.assertEqual(r.status_code, 200)
        self.assertLess(max(tiempos), 2)

    # --------------------------------------------------------- defectos
    @unittest.expectedFailure
    def test_d01_login_se_bloquea_tras_5_intentos(self):
        """RNF-05. Hoy los 10 intentos devuelven 401 y nunca se bloquea."""
        codigos = [
            self.api.post(
                "/auth/login", json={"correo": ASESOR_A, "clave": f"Mala{i}x"}
            ).status_code
            for i in range(10)
        ]
        self.assertIn(429, codigos)

    @unittest.expectedFailure
    def test_d02_estadia_que_cruza_dos_temporadas(self):
        """RF-07. Del 13 al 17 de dic. cruza Baja (hasta el 14) y Alta."""
        busqueda = {**BUSQUEDA, "fecha_entrada": "2026-12-13",
                    "fecha_salida": "2026-12-17", "ninos": 0}
        opciones = self.api.post("/disponibilidad", json=busqueda).json()
        self.assertTrue(opciones)

    @unittest.expectedFailure
    def test_d03_asesor_solo_cambia_sus_cotizaciones(self):
        """Regla del negocio: otro asesor no debe poder cambiarla."""
        codigo = self._cotizacion(self._auth(ASESOR_A))
        r = self.api.patch(
            f"/cotizaciones/{codigo}/estado",
            json={"estado": "ENVIADA"}, headers=self._auth(ASESOR_B),
        )
        self.assertEqual(r.status_code, 403)

    @unittest.expectedFailure
    def test_d04_pagos_py_se_puede_compilar(self):
        """RNF-10. app/rutas/pagos.py tiene una función sin cuerpo."""
        r = subprocess.run(
            [sys.executable, "-m", "py_compile", "app/rutas/pagos.py"],
            cwd=RAIZ, capture_output=True,
        )
        self.assertEqual(r.returncode, 0)

    @unittest.expectedFailure
    def test_d05_puerto_5173_de_vite_permitido(self):
        """El front de Laura (Vite) corre en el 5173 y la API no lo deja."""
        r = self.api.options(
            "/disponibilidad",
            headers={"Origin": "http://localhost:5173",
                     "Access-Control-Request-Method": "POST"},
        )
        self.assertEqual(
            r.headers.get("access-control-allow-origin"),
            "http://localhost:5173",
        )

    def test_jwt_secreto_vacio_avisa_en_la_terminal(self):
        """Sin JWT_SECRETO la API usa uno temporal, pero lo dice."""
        env = {**__import__("os").environ, "JWT_SECRETO": ""}
        r = subprocess.run(
            [sys.executable, "-c", "import app.config"],
            cwd=RAIZ, capture_output=True, text=True, env=env,
            encoding="utf-8",  # en Windows la consola no es UTF-8
        )
        self.assertIn("JWT_SECRETO vacío", r.stderr)


if __name__ == "__main__":
    unittest.main()
