# Transcriptor de video a texto

Convierte un video o audio (por ejemplo, la grabación de una clase) en texto
usando `faster-whisper`. Corre en CPU, no necesita tarjeta gráfica.
No hace parte del sistema de reservas.

## Instalar

```powershell
cd transcriptor-video
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

## Usar

```powershell
python transcripcion_video.py "C:\ruta\clase.mp4" small es
```

Sin argumentos pregunta la ruta, el modelo y el idioma. Los modelos son
`tiny`, `base`, `small`, `medium` y `large-v3`; la primera vez se descarga el
que elijas.

## Qué genera (junto al video)

| Archivo | Para qué |
|---|---|
| `<nombre>_transcripcion.txt` | Texto corrido |
| `<nombre>_con_tiempos.txt` | Texto con marcas `[hh:mm:ss]` |
| `<nombre>.srt` | Subtítulos |
| `<nombre>_para_ia.md` | Bloques de 5 minutos para pedir resúmenes |
| `<nombre>_parcial.jsonl` | Respaldo por si se corta a la mitad |

Los videos y las transcripciones no se suben a Git.
