"""Prueba de carga simple (RNF-02): varios asesores al tiempo.

Con la API prendida (uvicorn app.main:app --port 8000), corre desde la
carpeta backend:   python tests/carga_usuarios.py
Cada asesor hace 10 vueltas de: ver destinos, buscar hoteles y calcular.
"""

import json
import statistics
import time
from concurrent.futures import ThreadPoolExecutor

import httpx

BASE = "http://127.0.0.1:8000"
BUSQUEDA = {
    "destino": "CTG",
    "fecha_entrada": "2027-02-10",
    "fecha_salida": "2027-02-14",
    "adultos": 2,
    "ninos": 1,
}
ERRORES = []


def asesor(_numero):
    tiempos = []
    with httpx.Client(base_url=BASE, timeout=10) as cliente:
        id_tarifa = cliente.post("/disponibilidad", json=BUSQUEDA).json()[0][
            "id_tarifa"
        ]
        calculo = {**BUSQUEDA, "id_tarifa": id_tarifa}
        pedidos = (
            ("GET", "/destinos", None),
            ("POST", "/disponibilidad", BUSQUEDA),
            ("POST", "/cotizaciones/calcular", calculo),
        )
        for _ in range(10):
            for metodo, ruta, cuerpo in pedidos:
                inicio = time.perf_counter()
                r = cliente.request(metodo, ruta, json=cuerpo)
                tiempos.append((time.perf_counter() - inicio) * 1000)
                if r.status_code != 200:
                    ERRORES.append((ruta, r.status_code))
    return tiempos


if __name__ == "__main__":
    for usuarios in (1, 10, 25, 50):
        ERRORES.clear()
        inicio = time.perf_counter()
        with ThreadPoolExecutor(usuarios) as pool:
            tiempos = sorted(t for lista in pool.map(asesor, range(usuarios))
                             for t in lista)
        segundos = time.perf_counter() - inicio
        print(json.dumps({
            "usuarios": usuarios,
            "peticiones": len(tiempos),
            "errores": len(ERRORES),
            "media_ms": round(statistics.mean(tiempos), 1),
            "p95_ms": round(tiempos[int(len(tiempos) * 0.95) - 1], 1),
            "max_ms": round(tiempos[-1], 1),
            "peticiones_por_segundo": round(len(tiempos) / segundos, 1),
        }))
