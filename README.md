# Otto Engineering Challenge — detección de sala en museos solo con el iPhone

Prototipo **offline** para responder: *¿puede una app de iPhone saber en qué sala de un
museo está el usuario y cuándo cambia de sala, sin instalar nada en el museo, sin convenio
y sin mapa previo?*

Restricciones (dadas por Otto): funcionar en cualquier museo, sin hardware, sin que el museo
participe; pensado para iOS. Por eso se descartaron beacons BLE, Wi‑Fi fingerprinting
(iOS no ofrece API de escaneo Wi‑Fi — Apple TN3111) y la calibración previa por sala.

> **Estado:** el pipeline corre de punta a punta sobre un recorrido **sintético**. Los
> números sintéticos validan la *lógica*, no el desempeño real. Falta correrlo con
> recorridos grabados con el iPhone (ver `docs/protocolo_grabacion.md`).

## Idea

Sin mapa no se puede *nombrar* la sala desde cero, pero sí **segmentar la visita**:
detectar "cambié de sala", numerar las salas (#1, #2…), reconocer cuando el usuario
**regresa** a una ya visitada y ponerle nombre cuando la cámara lee un letrero.

| Señal (solo iPhone) | Qué aporta | Funciona en el bolsillo |
|---|---|---|
| Cámara → embedding de escena (Apple Vision `VNGenerateImageFeaturePrintRequest`) | ¿se parece esta vista a la sala actual / a una ya visitada? | no |
| Cámara → OCR (Apple Vision `VNRecognizeTextRequest`) | nombre de la sala ("Sala 12") | no |
| Acelerómetro | ¿está caminando? (un cambio de sala exige movimiento) | sí |
| Barómetro | cambio de piso | sí |
| Magnetómetro (experimento) | picos de anomalía de \|B\| como candidatos a cruce de puerta | sí |
| GPS (no prototipado) | en qué museo está, al entrar | — |

### El segmentador (`roomdetect/segmenter.py`)

Cada sala es una **galería** de vistas. Para cada frame:

1. Se parece a la sala actual → seguimos en ella.
2. No se parece, pero el usuario está **quieto** → giró y ve otra pared: la vista se agrega
   a la galería (evita el falso "sala nueva" al girar).
3. No se parece y **hubo movimiento** → *candidato* a cambio. Se decide tras 3 s de
   evidencia sostenida (histéresis):
   - si aún se parece lo suficiente a la sala actual (`tau_stay`) → no hubo cambio (caminó
     dentro de la sala). Si durante el candidato hubo **pico magnético** (posible puerta),
     ese umbral se vuelve exigente.
   - si se parece a una sala ya visitada → **revisita**.
   - si no → **sala nueva**.
4. Sin cámara (bolsillo): se mantiene la sala; tras caminar > 5 s pasa a **incierta**, y al
   volver la cámara se re-adquiere con confirmación más corta.
5. Cambio de piso (barómetro) fuerza a re-evaluar.

El sistema **dice "incierta"** en lugar de inventar: por eso se reporta *precisión cuando
responde* junto con *cobertura*.

## Instalación

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
# En macOS, para usar Apple Vision (las mismas APIs que en iOS):
pip install pyobjc-framework-Vision
python scripts/extract_features.py --selftest   # debe decir backend=vision y leer "SALA 12"
```

Sin macOS se usa un backend de respaldo (`hist`: histograma de color + miniatura), mucho
más débil; sirve solo para probar el flujo.

## Uso

### 1. Demo sintética (sin grabar nada)

```bash
python scripts/make_synthetic.py data/sintetico
python scripts/run_pipeline.py data/sintetico
python scripts/make_demo_video.py data/sintetico
pytest -q
```

### 2. Con datos reales del iPhone

Sigue `docs/protocolo_grabacion.md` y luego:

```bash
python scripts/extract_frames.py data/recorrido1          # 2 fps
python scripts/extract_features.py data/recorrido1        # Vision en Mac: embeddings + OCR
python scripts/run_pipeline.py data/recorrido1 data/recorrido2 data/recorrido3
python scripts/make_demo_video.py data/recorrido1         # video para el entregable D
```

**Calibra los umbrales con tus datos.** `run_pipeline.py` imprime un *similarity report*:
percentiles de similitud coseno entre frames de la misma sala y de salas distintas. Ajusta
`tau_same`, `tau_revisit` y `tau_stay` en `config.yaml` para separar esas distribuciones.
Los valores actuales se eligieron sobre el sintético y **no** valen para Vision.
Para no engañarte: ajusta con un recorrido y reporta métricas en los otros.

### Salidas (`results/`)

- `summary.md` — tabla comparativa de variantes + experimento magnético + nombres por OCR
- `<recorrido>/metrics.json`, `predictions_*.csv`, `events_*.csv`
- `<recorrido>/timeline.png` — real vs estimada, movimiento, cámara, anomalía magnética
- `<recorrido>/demo_segmentador.mp4`

### Variantes comparadas

| variante | qué prueba |
|---|---|
| `base_sin_memoria` | cambio cada vez que un frame se parece poco al anterior |
| `segmentador` | la propuesta completa |
| `sin_filtro_movimiento` | ablación: sin acelerómetro |
| `sin_magnetometro` | ablación: sin evidencia magnética de puerta |
| `bolsillo_simulado` | propuesta con la cámara apagada en tramos extra (`--mask` o automático) |

### Métricas

- **Precisión cuando responde**: % de frames con sala correcta, excluyendo "incierta".
  Como el sistema numera salas sin mapa, primero se emparejan ids predichos con salas reales
  (algoritmo húngaro); partir una sala en dos ids cuenta como error.
- **Cobertura**: % de frames en que el sistema se compromete con una sala.
- **P/R de cambios**: un cambio detectado es acierto si cae a ±3 s de uno real.
- **Latencia hasta anunciar**: desde el cruce real hasta que el sistema confirma el cambio.

## Resultados sobre el recorrido sintético (solo validación de lógica)

| variante | precisión (responde) | cobertura | P cambios | R cambios | falsos | salas pred/reales |
|---|---|---|---|---|---|---|
| base_sin_memoria | 0.44 | 0.88 | 0.14 | 0.44 | 25 | 30/5 |
| segmentador | 0.86 | 0.60 | 0.45 | 0.56 | 6 | 7/5 |
| sin_filtro_movimiento | 0.85 | 0.64 | 0.40 | 0.44 | 6 | 7/5 |
| sin_magnetometro | 0.71 | 0.62 | 0.38 | 0.33 | 5 | 5/5 |
| bolsillo_simulado | 0.90 | 0.58 | 0.44 | 0.44 | 5 | 7/5 |

Lectura honesta:

- La galería + histéresis reduce los falsos cambios de 25 a 6 frente a la línea base.
- **Sin magnetómetro, "Sala 1" y "Sala 2" (parecidas a propósito) se fusionan**: por
  apariencia no se distingue "pared nueva de la misma sala" de "sala parecida tras una
  puerta". La evidencia de puerta lo resuelve **en el sintético, donde los picos de puerta
  los puse yo**: es la hipótesis más importante a validar con datos reales.
- Un pico magnético *falso* (vitrina simulada) parte una sala en dos (#3/#4 a los ~52 s).
- Las escaleras aparecen como una "sala" intermedia.
- Durante el bolsillo el sistema no detecta los cruces (por diseño): marca "incierta" y
  al sacar el teléfono re-adquiere correctamente la revisita (~108 s).
- El filtro de movimiento aporta poco en el sintético una vez existe el prior de
  "quedarse"; en datos reales hay que volver a medirlo.
- Los parámetros se ajustaron mirando este mismo sintético → los números están inflados.

## Qué representa la simulación y qué no

| Representa razonablemente | NO representa (requiere validación real) |
|---|---|
| Estructura del problema: giros, caminar dentro de sala, umbrales de puerta, revisitas, bolsillo, cambio de piso | Similitudes reales de Apple Vision entre salas de un museo |
| Formato y sincronización de sensores (estilo Sensor Logger) | Que las puertas produzcan picos magnéticos detectables (inventado) |
| Que el OCR a veces lea el letrero de la sala vecina | Iluminación, gente, reflejos de vitrinas, desenfoque al caminar |
| Que la cámara no siempre está disponible | Consumo de batería y carga térmica de cámara + Vision a 2 fps |

## Hallazgos de diseño durante el desarrollo

1. **Deriva de la galería**: si cada frame "parecido" se agrega a la sala actual, la
   galería se arrastra a través de la puerta (cada frame mezclado se parece al anterior) y
   la sala siguiente acaba pareciendo la misma. Solución: caminando, las vistas entran a la
   galería con retraso (`commit_lag_s`) y se descartan si se confirma un cambio.
2. **Paredes nuevas vs salas parecidas** son ambiguas solo con apariencia → hace falta una
   señal de "cruce de puerta" independiente de la cámara (magnetómetro, o en el futuro
   patrón de marcha/giro).
3. **Letreros en puertas**: el texto visto al caminar pesa menos y el visto durante un
   candidato vota por la sala en la que se termina.

## Limitaciones y preguntas abiertas

- ¿Separan los feature prints de Vision salas reales de museo (mismo estilo de paredes,
  marcos, iluminación)? → *similarity report* con datos reales.
- ¿Hay picos magnéticos en puertas de edificios reales? Varía por construcción.
- iOS no permite usar la cámara en segundo plano: la detección visual requiere la app en
  primer plano. ⚠️ Lecturas de Core Motion en segundo plano: por verificar.
- Sin letrero legible ni mapa, la sala queda como "#n": útil para detectar cambios, no
  para saber qué obras hay alrededor. Siguiente paso: grafo/nombres de salas desde planos
  públicos del museo, y conocimiento compartido entre usuarios.
- Privacidad: todo el procesamiento es en el dispositivo; no se guardan imágenes.

## Estructura

```
config.yaml                 parámetros
roomdetect/
  io.py                     formato de los recorridos
  features.py               Apple Vision (pyobjc) / respaldo "hist"
  sensors.py                acelerómetro, barómetro, magnetómetro, sincronización
  segmenter.py              segmentador en línea sin mapa (la propuesta)
  baseline.py               línea base sin memoria
  magnetic.py               experimento: candidatos a puerta por campo magnético
  evaluate.py               métricas (húngaro, P/R de cambios, latencia, similitudes)
  viz.py                    línea de tiempo
scripts/
  make_synthetic.py         recorrido sintético con casos difíciles
  extract_frames.py         video → frames a 2 fps
  extract_features.py       frames → embeddings + OCR (+ detección de frames oscuros)
  run_pipeline.py           variantes + métricas + gráficas + summary.md
  make_demo_video.py        video de demostración
docs/protocolo_grabacion.md cómo grabar los recorridos reales
tests/                      pytest
```

## Pendientes de verificar (⚠️)

- Código de Vision vía pyobjc: escrito según la documentación, **no ejecutado** aún en
  macOS → correr `--selftest`.
- Nombres exactos de archivos/columnas de la app de sensores.
- Que la app de sensores siga registrando mientras se graba con la Cámara.
