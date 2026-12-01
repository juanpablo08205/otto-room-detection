# Resultados

| recorrido | variante | precisión (cuando responde) | cobertura | cambios reales | cambios detectados | P cambios | R cambios | falsos cambios | latencia hasta anunciar (s, mediana) | salas pred/reales |
|---|---|---|---|---|---|---|---|---|---|---|
| sintetico | base_sin_memoria | 0.44 | 0.88 | 9 | 29 | 0.14 | 0.44 | 25 | -0.2 | 30/5 |
| sintetico | segmentador | 0.86 | 0.60 | 9 | 11 | 0.45 | 0.56 | 6 | 3.0 | 7/5 |
| sintetico | sin_filtro_movimiento | 0.85 | 0.64 | 9 | 10 | 0.40 | 0.44 | 6 | 2.5 | 7/5 |
| sintetico | sin_magnetometro | 0.71 | 0.62 | 9 | 8 | 0.38 | 0.33 | 5 | 3.0 | 5/5 |
| sintetico | bolsillo_simulado | 0.90 | 0.58 | 9 | 9 | 0.44 | 0.44 | 5 | 3.0 | 7/5 |

## Experimento magnético (candidatos a cruce de puerta mientras camina)

| recorrido | conjunto | TP | FP | FN | P | R |
|---|---|---|---|---|---|---|
| sintetico | todos_los_cambios | 9 | 1 | 0 | 0.90 | 1.00 |
| sintetico | solo_tramos_sin_camara | 2 | 0 | 0 | 1.00 | 1.00 |

## Nombres asignados por OCR (segmentador)

- **sintetico**: #1 → OCR 'None' (real: Entrada), #2 → OCR 'Sala 1' (real: Sala 1), #3 → OCR 'Sala 2' (real: sin emparejar), #4 → OCR 'Sala 1' (real: Sala 2), #5 → OCR 'Sala 3' (real: Sala 3), #6 → OCR 'None' (real: sin emparejar), #7 → OCR 'Sala 4' (real: Sala 4)
