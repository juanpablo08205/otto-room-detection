# Resultados

| recorrido | variante | precisión (cuando responde) | cobertura | cambios reales | cambios detectados | P cambios | R cambios | falsos cambios | latencia hasta anunciar (s, mediana) | salas pred/reales |
|---|---|---|---|---|---|---|---|---|---|---|
| recorrido1 | base_sin_memoria | 0.52 | 1.00 | 16 | 42 | 0.21 | 0.56 | 33 | -0.5 | 43/10 |
| recorrido1 | segmentador | 0.83 | 0.61 | 16 | 26 | 0.58 | 0.94 | 11 | 2.0 | 20/10 |
| recorrido1 | sin_filtro_movimiento | 0.48 | 0.83 | 16 | 9 | 0.56 | 0.31 | 4 | 0.5 | 9/10 |
| recorrido1 | con_magnetometro | 0.83 | 0.61 | 16 | 26 | 0.58 | 0.94 | 11 | 2.0 | 20/10 |
| recorrido1 | bolsillo_simulado | 0.85 | 0.59 | 16 | 19 | 0.47 | 0.56 | 10 | 1.0 | 16/10 |

## Experimento magnético (candidatos a cruce de puerta mientras camina)

| recorrido | conjunto | TP | FP | FN | P | R |
|---|---|---|---|---|---|---|
| recorrido1 | todos_los_cambios | 8 | 3 | 8 | 0.73 | 0.50 |
| recorrido1 | solo_tramos_sin_camara | no hay cambios reales sin cámara en este recorrido | | | | |

## Nombres asignados por OCR (segmentador)

- **recorrido1**: #1 → OCR 'None' (real: sin emparejar), #2 → OCR 'Sala 1' (real: sin emparejar), #3 → OCR 'None' (real: sin emparejar), #4 → OCR 'None' (real: recamara_uno), #5 → OCR 'None' (real: sin emparejar), #6 → OCR 'None' (real: pasillo_arriba), #7 → OCR 'None' (real: recamara_dos), #8 → OCR 'None' (real: recamara_tres), #9 → OCR 'None' (real: sin emparejar), #10 → OCR 'None' (real: sin emparejar), #11 → OCR 'None' (real: sin emparejar), #12 → OCR 'None' (real: sin emparejar), #13 → OCR 'Sala 3' (real: bano_arriba), #14 → OCR 'None' (real: escaleras), #15 → OCR 'None' (real: sin emparejar), #16 → OCR 'None' (real: pasillo_abajo), #17 → OCR 'None' (real: cuarto_abajo), #18 → OCR 'None' (real: sin emparejar), #19 → OCR 'None' (real: bano_abajo), #20 → OCR 'Sala 2' (real: cocina)
