# Otto Engineering Challenge — detección de sala en museos solo con el iPhone

Prototipo **offline** para responder: *¿puede una app de iPhone saber en qué sala de un
museo está el usuario y cuándo cambia de sala, sin instalar nada en el museo, sin convenio
y sin mapa previo?*

Restricciones (dadas por Otto): funcionar en cualquier museo, sin hardware, sin que el museo
participe; pensado para iOS. Por eso se descartaron beacons BLE, Wi‑Fi fingerprinting
(iOS no ofrece API de escaneo Wi‑Fi — Apple TN3111) y la calibración previa por sala.

> **Estado:** `config.yaml` está **ajustado con el recorrido 1** (casa, 2 pisos) y queda
> congelado (tag `v-congelado`) antes de grabar los recorridos 2 y 3, que solo se evalúan.
> Todos los recorridos son en la misma casa: los resultados **no** están validados en otros
> edificios ni en un museo.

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
python scripts/tune.py data/recorrido1 --write-config     # SOLO con el recorrido de ajuste
python scripts/run_pipeline.py data/recorrido1 data/recorrido2 data/recorrido3
python scripts/make_demo_video.py data/recorrido1         # video para el entregable D
```

**Protocolo de ajuste y evaluación.** `tune.py` hace una búsqueda en rejilla sobre un
solo recorrido con reglas fijadas antes de ver resultados (4 parámetros, objetivo
`F1 de cambios + precisión cuando responde` con cobertura ≥ 0.60; la línea base recibe su
propio umbral con el mismo objetivo). Después se congela todo y los demás recorridos solo
se evalúan:

```bash
git add -A && git commit -m "Umbrales ajustados en recorrido1" && git tag v-congelado
# grabar recorrido2 y recorrido3, extraer features y luego, SIN tocar config ni código:
python scripts/run_pipeline.py data/recorrido1 data/recorrido2 data/recorrido3
git diff v-congelado --stat -- config.yaml roomdetect/ scripts/   # debe salir vacío
```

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
| `con_magnetometro` / `sin_magnetometro` | la opción contraria a `magnetic.use_evidence` (el magnetómetro siempre se reporta) |
| `bolsillo_simulado` | propuesta con la cámara apagada en tramos extra (`--mask` o automático) |

### Métricas

- **Precisión cuando responde**: % de frames con sala correcta, excluyendo "incierta".
  Como el sistema numera salas sin mapa, primero se emparejan ids predichos con salas reales
  (algoritmo húngaro); partir una sala en dos ids cuenta como error.
- **Cobertura**: % de frames en que el sistema se compromete con una sala.
- **P/R de cambios**: un cambio detectado es acierto si cae a ±3 s de uno real.
- **Latencia hasta anunciar**: desde el cruce real hasta que el sistema confirma el cambio.

## Recorrido 1 — casa de 2 pisos (recorrido de AJUSTE)

10 espacios (3 recámaras, 2 baños, 2 pasillos, escaleras, cuarto, cocina), 240 s, 16 cambios
reales, letreros "SALA 1/2/3" en tres espacios. Apple Vision: 481 frames, 768 dimensiones.

### Diagnósticos (antes de ajustar)

| diagnóstico | resultado | decisión |
|---|---|---|
| Acelerómetro: desv. estándar de \|a\| en ±1 s de cada cruce vs. centro de tramos | caminando p5 = 0.23, p50 = 0.34; umbral del sintético (0.35) detectaba ~½ de los cruces | `std_threshold` 0.23 (índice de Youden: 95 % de cruces), `motion_window_s` 6 s |
| Separación de embeddings (AUC misma vs distinta sala) | crudo 0.63 · suavizado 3 frames 0.67 · 5 frames 0.71 · centrado 0.60 | suavizado causal de 3 frames; centrado descartado |
| Sala de los 3 vecinos más parecidos (fuera de ±5 s) | crudo 31 % · suavizado 3 frames 38 % | la apariencia global identifica mal los cuartos de una casa |

### Antes y después del ajuste (mismo recorrido; los números de "después" son optimistas)

| | precisión (responde) | cobertura | P cambios | R cambios | falsos | salas pred/reales |
|---|---|---|---|---|---|---|
| antes (umbrales del sintético) | 0.52 | 0.72 | 0.56 | 0.31 | 4 | 6/10 |
| después — segmentador | 0.83 | 0.61 | 0.58 | 0.94 | 11 | 20/10 |
| después — línea base (umbral propio 0.93) | 0.52 | 1.00 | 0.21 | 0.56 | 33 | 43/10 |
| después — sin filtro de movimiento | 0.48 | 0.83 | 0.56 | 0.31 | 4 | 9/10 |
| después — con magnetómetro | 0.83 | 0.61 | 0.58 | 0.94 | 11 | 20/10 |

Umbrales elegidos: `tau_same` 0.85, `tau_stay` 0.80, `tau_revisit` 0.85, `confirm_seconds` 3.0.

Lectura honesta:

- Las fusiones desaparecieron: la planta alta ya se separa en sus cuartos. La causa era el
  detector de movimiento (no veía 2–3 pasos → la regla "quieto = giró" metía la recámara
  nueva en la galería del pasillo) más `tau_stay` por debajo de la similitud entre salas.
- **Ahora el error es el contrario: sobre-segmenta** (20 ids para 10 espacios). La
  recámara uno se parte en 5 fragmentos en los primeros 25 s (arranque en frío: la galería
  aún tiene pocas vistas) y varias revisitas al pasillo no se reconocen.
- El óptimo queda justo en el límite de cobertura (0.61). La 2ª combinación (`tau_same`
  0.80, `confirm_seconds` 2.0) logra casi el mismo objetivo con cobertura 0.75: si los
  recorridos 2–3 caen mucho, es una señal de sobreajuste.
- 4 parámetros ajustados con 16 cambios: los números de este recorrido están inflados por
  construcción. Los que cuentan son los de los recorridos 2 y 3.
- **Magnetómetro:** con el detector de movimiento corregido, los picos coinciden con 8 de
  16 puertas (P 0.73), no con 3 de 16 como en la primera corrida: el resultado anterior
  estaba contaminado por el filtro de movimiento. Aun así, activar la evidencia magnética
  no cambia ninguna métrica del segmentador, así que sigue desactivada y se reporta como
  variante `con_magnetometro`.

## Resultados sobre el recorrido sintético (solo validación de lógica)

Generados con `config_sintetico.yaml` (los parámetros previos a tener datos reales):
`python scripts/run_pipeline.py data/sintetico --config config_sintetico.yaml --out results_sintetico`

| variante | precisión (responde) | cobertura | P cambios | R cambios | falsos | salas pred/reales |
|---|---|---|---|---|---|---|
| base_sin_memoria | 0.44 | 0.88 | 0.14 | 0.44 | 25 | 30/5 |
| segmentador | 0.85 | 0.60 | 0.45 | 0.56 | 6 | 7/5 |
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
4. **(recorrido 1) "Quieto = giró" es peligrosa si el detector de movimiento falla**: unos
   pocos pasos no detectados bastan para fusionar dos cuartos. Ahora las vistas tomadas
   quieto también entran a la galería con retraso y se descartan si se confirma un cambio.
5. **(recorrido 1) Los umbrales del sintético no transfieren**: con Vision la similitud
   entre salas distintas (p50 0.54) ya superaba el `tau_stay` del sintético (0.50).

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
config.yaml                 parámetros vigentes (ajustados en recorrido1)
config_sintetico.yaml       parámetros con los que se generó el resultado sintético
roomdetect/
  io.py                     formato de los recorridos
  features.py               Apple Vision (pyobjc) / respaldo "hist"
  preprocess.py             suavizado (y centrado, desactivado) causal de embeddings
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
  tune.py                   búsqueda en rejilla sobre el recorrido de ajuste
  make_demo_video.py        video de demostración
docs/protocolo_grabacion.md cómo grabar los recorridos reales
tests/                      pytest
```

## Pendientes de verificar (⚠️)

- ~~Código de Vision vía pyobjc~~ → funcionó en macOS (recorrido 1).
- ~~Nombres de archivos/columnas de Sensor Logger~~ → coinciden (iOS, app 1.70).
- Generalización a otros edificios y a un museo real: **no probada**.
