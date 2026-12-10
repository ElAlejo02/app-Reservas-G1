"""
Transcriptor de video a texto usando faster-whisper (CTranslate2).

Optimizado para CPU sin GPU y para videos largos (varias horas).

Genera:
  1. <nombre>_transcripcion.txt   -> texto corrido
  2. <nombre>_con_tiempos.txt     -> texto con marcas [hh:mm:ss]
  3. <nombre>.srt                 -> subtitulos estandar
  4. <nombre>_para_ia.md          -> markdown en bloques de 5 min, listo para
                                     pegarle a Claude y pedir resumen/analisis
  5. <nombre>_parcial.jsonl       -> respaldo incremental (por si se corta)

Requisitos:
    pip install faster-whisper

Uso:
    python transcripcion_video.py video.mp4 small es
    python transcripcion_video.py                      (modo interactivo)
"""

import json
import os
import sys
import time
from pathlib import Path

from faster_whisper import WhisperModel


# ---------------------------------------------------------------------------
# UTILIDADES DE TIEMPO
# ---------------------------------------------------------------------------

def formatear_tiempo(segundos, para_srt=False):
    """
    Convierte segundos (float) a texto legible.

    para_srt=True  -> 00:01:23,456   (lo que exige el estandar SRT: coma)
    para_srt=False -> 00:01:23       (lectura humana)
    """
    horas = int(segundos // 3600)
    minutos = int((segundos % 3600) // 60)
    segs = int(segundos % 60)

    if para_srt:
        milis = int(round((segundos - int(segundos)) * 1000))
        return f"{horas:02d}:{minutos:02d}:{segs:02d},{milis:03d}"
    return f"{horas:02d}:{minutos:02d}:{segs:02d}"


# ---------------------------------------------------------------------------
# GENERADORES DE ARCHIVOS DE SALIDA
# ---------------------------------------------------------------------------

def guardar_txt_plano(segmentos, ruta):
    """Texto corrido, sin marcas. Util para lectura o para copiar y pegar."""
    with open(ruta, "w", encoding="utf-8") as f:
        f.write(" ".join(s["texto"] for s in segmentos))


def guardar_txt_con_tiempos(segmentos, ruta):
    """Cada linea precedida de su marca: [00:12:34] texto..."""
    with open(ruta, "w", encoding="utf-8") as f:
        for s in segmentos:
            f.write(f"[{formatear_tiempo(s['inicio'])}] {s['texto']}\n")


def guardar_srt(segmentos, ruta):
    """
    Formato SRT. Cada bloque es:
        1
        00:00:00,000 --> 00:00:04,320
        Texto
        (linea vacia)
    """
    with open(ruta, "w", encoding="utf-8") as f:
        for i, s in enumerate(segmentos, start=1):
            ini = formatear_tiempo(s["inicio"], para_srt=True)
            fin = formatear_tiempo(s["fin"], para_srt=True)
            f.write(f"{i}\n{ini} --> {fin}\n{s['texto']}\n\n")


def guardar_markdown_para_ia(segmentos, ruta, nombre_video, minutos_por_bloque=5):
    """
    Agrupa la transcripcion en bloques de N minutos con encabezado de tiempo.

    Por que asi: cuando le pases esto a Claude para que resuma, los encabezados
    le permiten citar "esto se dijo en el minuto 47" en vez de devolverte un
    resumen sin referencias. Ademas los bloques evitan un muro de texto plano.
    """
    ventana = minutos_por_bloque * 60

    with open(ruta, "w", encoding="utf-8") as f:
        f.write(f"# Transcripcion: {nombre_video}\n\n")
        if segmentos:
            total = formatear_tiempo(segmentos[-1]["fin"])
            f.write(f"Duracion: {total} | Segmentos: {len(segmentos)}\n\n")
        f.write("---\n\n")

        bloque_actual = -1
        for s in segmentos:
            # Division entera: en que bloque de 5 min cae este segmento
            bloque = int(s["inicio"] // ventana)

            if bloque != bloque_actual:
                bloque_actual = bloque
                ini_bloque = formatear_tiempo(bloque * ventana)
                fin_bloque = formatear_tiempo((bloque + 1) * ventana)
                f.write(f"\n\n## [{ini_bloque} - {fin_bloque}]\n\n")

            f.write(s["texto"] + " ")


# ---------------------------------------------------------------------------
# TRANSCRIPCION
# ---------------------------------------------------------------------------

def transcribir_video(ruta_video, modelo="small", idioma="es"):
    """
    Transcribe un video con faster-whisper.

    Args:
        ruta_video (str): ruta del archivo de video o audio.
        modelo (str): tiny | base | small | medium | large-v3
        idioma (str): codigo ISO ('es', 'en', ...)
    """

    if not os.path.exists(ruta_video):
        print(f"[ERROR] No existe el archivo: {ruta_video}")
        return None

    ruta = Path(ruta_video)
    carpeta = ruta.parent
    nombre = ruta.stem

    salida_txt = carpeta / f"{nombre}_transcripcion.txt"
    salida_tiempos = carpeta / f"{nombre}_con_tiempos.txt"
    salida_srt = carpeta / f"{nombre}.srt"
    salida_md = carpeta / f"{nombre}_para_ia.md"
    salida_parcial = carpeta / f"{nombre}_parcial.jsonl"

    tamano_mb = os.path.getsize(ruta_video) / (1024 * 1024)

    print("=" * 60)
    print("TRANSCRIPTOR DE VIDEO A TEXTO  ::  faster-whisper (CPU int8)")
    print("=" * 60)
    print(f"Archivo : {ruta.name}  ({tamano_mb:.1f} MB)")
    print(f"Modelo  : {modelo}")
    print(f"Idioma  : {idioma}")
    print("-" * 60)

    try:
        print("[1/2] Cargando modelo...")
        print("      (la primera vez descarga los pesos, puede tardar)")

        # compute_type="int8" cuantiza los pesos a enteros de 8 bits.
        # En CPU esto duplica o triplica la velocidad y baja el uso de RAM
        # a la mitad, con una perdida de precision practicamente nula.
        # cpu_threads=0 deja que CTranslate2 use todos los nucleos disponibles.
        modelo_w = WhisperModel(
            modelo,
            device="cpu",
            compute_type="int8",
            cpu_threads=0,
        )

        print("[2/2] Transcribiendo...\n")

        # OJO: transcribe() devuelve un GENERADOR, no una lista.
        # No procesa nada hasta que empiezas a iterar sobre 'segmentos'.
        # Eso es lo que permite ir mostrando avance en vivo.
        #
        # vad_filter=True activa deteccion de voz: salta los silencios en vez
        # de intentar transcribirlos. En un video de 2h con pausas esto ahorra
        # bastante tiempo y evita que Whisper "alucine" texto en el silencio.
        segmentos_gen, info = modelo_w.transcribe(
            str(ruta_video),
            language=idioma,
            vad_filter=True,
            vad_parameters={"min_silence_duration_ms": 500},
            beam_size=5,
        )

        duracion_total = info.duration
        print(f"Duracion del audio: {formatear_tiempo(duracion_total)}\n")

        segmentos = []
        inicio_reloj = time.time()

        # Se escribe cada segmento al .jsonl apenas se produce.
        # Si el proceso se cae a las 2 horas, no pierdes el trabajo hecho.
        with open(salida_parcial, "w", encoding="utf-8") as respaldo:
            for seg in segmentos_gen:
                item = {
                    "inicio": seg.start,
                    "fin": seg.end,
                    "texto": seg.text.strip(),
                }
                segmentos.append(item)
                respaldo.write(json.dumps(item, ensure_ascii=False) + "\n")
                respaldo.flush()

                # ---- Reporte de avance ----
                transcurrido = time.time() - inicio_reloj
                progreso = seg.end / duracion_total if duracion_total else 0
                # Regla de tres: si en 'transcurrido' hice 'progreso',
                # cuanto falta para llegar a 1.0
                restante = (transcurrido / progreso - transcurrido) if progreso > 0 else 0
                velocidad = seg.end / transcurrido if transcurrido > 0 else 0

                print(
                    f"[{formatear_tiempo(seg.start)}] "
                    f"{progreso * 100:5.1f}% | "
                    f"{velocidad:4.1f}x | "
                    f"faltan ~{formatear_tiempo(restante)} | "
                    f"{item['texto'][:70]}"
                )

        # ---- Generar salidas finales ----
        guardar_txt_plano(segmentos, salida_txt)
        guardar_txt_con_tiempos(segmentos, salida_tiempos)
        guardar_srt(segmentos, salida_srt)
        guardar_markdown_para_ia(segmentos, salida_md, ruta.name)

        total_seg = time.time() - inicio_reloj
        palabras = sum(len(s["texto"].split()) for s in segmentos)

        print("\n" + "=" * 60)
        print("TRANSCRIPCION COMPLETADA")
        print("=" * 60)
        print(f"Tiempo de proceso : {formatear_tiempo(total_seg)}")
        print(f"Velocidad media   : {duracion_total / total_seg:.1f}x tiempo real")
        print(f"Segmentos         : {len(segmentos)}")
        print(f"Palabras          : {palabras:,}")
        print("\nArchivos generados:")
        print(f"  - {salida_txt.name}")
        print(f"  - {salida_tiempos.name}")
        print(f"  - {salida_srt.name}")
        print(f"  - {salida_md.name}   <-- este es el que le pasas a la IA")
        print("=" * 60)

        return segmentos

    except KeyboardInterrupt:
        print("\n[AVISO] Interrumpido por el usuario.")
        print(f"        Lo transcrito hasta ahora quedo en: {salida_parcial.name}")
        return None

    except Exception as e:
        print(f"\n[ERROR] {type(e).__name__}: {e}")
        return None


# ---------------------------------------------------------------------------
# PUNTO DE ENTRADA
# ---------------------------------------------------------------------------

if __name__ == "__main__":

    if len(sys.argv) > 1:
        ruta_video = sys.argv[1]
        modelo = sys.argv[2] if len(sys.argv) > 2 else "small"
        idioma = sys.argv[3] if len(sys.argv) > 3 else "es"
    else:
        print("=== TRANSCRIPTOR DE VIDEO A TEXTO ===\n")
        ruta_video = input("Ruta del video: ").strip().strip('"')

        print("\nModelos: tiny | base | small | medium | large-v3")
        modelo = input("Modelo [small]: ").strip() or "small"

        print("\nIdioma: es | en | fr ...")
        idioma = input("Idioma [es]: ").strip() or "es"

    transcribir_video(ruta_video, modelo, idioma)
