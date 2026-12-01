# Protocolo de grabación (datos reales con el iPhone)

Objetivo: grabar 3–4 recorridos con **video + sensores** y una **verdad de referencia**
(cuándo cruzaste cada puerta), para correr el pipeline offline.

## Antes de grabar (una sola vez)

1. **Formato de video compatible**: Ajustes → Cámara → Formatos → *Más compatible* (H.264).
   Así OpenCV abre el video sin convertirlo. (Si grabas en HEVC: `ffmpeg -i IMG.MOV -c:v libx264 video.mp4`).
2. **App de sensores**: instala una app que registre acelerómetro, barómetro y magnetómetro
   y exporte CSV (p. ej. *Sensor Logger* ⚠️ verifica en la App Store). Activa: Accelerometer
   (o Total Acceleration), Barometer, Magnetometer. Frecuencia: ≥ 50 Hz para acelerómetro y
   magnetómetro.
3. **Prueba de 1 minuto**: inicia la app de sensores, cambia a la Cámara y graba 1 min.
   Exporta y comprueba que el CSV cubre todo el minuto (⚠️ algunas apps pausan en segundo
   plano). Si no, usa la grabación de cámara de la propia app de sensores si la tiene.
4. Revisa los nombres de archivos/columnas exportados y, si difieren, ajústalos en
   `roomdetect/sensors.py` (`SENSOR_FILES`).

## Espacio

- 4–6 espacios con puertas: casa, facultad o un museo local (pide permiso).
- Incluye **dos espacios parecidos** si puedes (p. ej. dos recámaras o dos salones).
- Si hay escaleras, incluye un **cambio de piso**.
- Opcional: pega letreros impresos ("SALA 1", "SALA 2"...) en una pared de cada espacio,
  **y uno visible desde la puerta de la sala vecina** (caso difícil).

## Cada recorrido

1. Inicia la app de sensores. Inicia el video.
2. **Sacude el teléfono 1 segundo** frente a la cámara (sincronización). Anota en qué
   segundo del video ocurre → `video_shake_t` en `meta.yaml`.
3. Recorre con el teléfono en la mano, cámara al frente, a paso normal. **Al cruzar cada
   puerta di en voz alta el nombre del espacio** ("cocina", "sala uno"): el audio del video
   es tu verdad de referencia.
4. Incluye a propósito (no todo en cada recorrido):
   - giro de 360° quieto dentro de un espacio
   - caminar dentro del espacio hacia una pared que aún no viste
   - quedarte 10 s en el umbral de una puerta mirando al otro espacio
   - regresar a un espacio ya visitado
   - **tramo en el bolsillo**: guarda el teléfono (sin detener nada) y cruza 1–2 puertas,
     sácalo de nuevo. Sigue diciendo los nombres en voz alta.
5. Detén el video y luego la app de sensores. Exporta.

Graba al menos un recorrido **otro día u otra hora** (luz distinta): si todo se graba en
las mismas condiciones, los resultados salen optimistas.

## Archivos de cada recorrido

```
data/recorrido1/
  video.mp4
  sensors/Accelerometer.csv  Barometer.csv  Magnetometer.csv
  labels.csv
  meta.yaml
```

`labels.csv` (escuchando el audio; segundos del video):

```
t_start,room
0,entrada
14.5,sala_1
41.0,cocina
...
```

`meta.yaml`:

```yaml
video_shake_t: 2.4          # segundo del video en que sacudiste el teléfono
pocket_real: [[95, 118]]    # (opcional, informativo) tramos reales en el bolsillo
pocket_sim: [[40, 55]]      # (opcional) tramos donde run_pipeline apagará la cámara
notes: "casa, tarde, luz artificial"
```

> En los tramos reales en el bolsillo el video sale negro/oscuro. `extract_features.py`
> marca automáticamente como "sin cámara" los frames con brillo medio < 18 (ajustable con
> `--dark-threshold`). Si el bolsillo deja pasar luz, añade el tramo a `pocket_real` y
> `run_pipeline.py` lo apagará igualmente.
