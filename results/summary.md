# Resultados

| recorrido | variante | precisión (cuando responde) | cobertura | cambios reales | cambios detectados | P cambios | R cambios | falsos cambios | latencia hasta anunciar (s, mediana) | salas pred/reales |
|---|---|---|---|---|---|---|---|---|---|---|
| recorrido1 | base_sin_memoria | 0.52 | 1.00 | 16 | 42 | 0.21 | 0.56 | 33 | -0.5 | 43/10 |
| recorrido1 | segmentador | 0.83 | 0.61 | 16 | 26 | 0.58 | 0.94 | 11 | 2.0 | 20/10 |
| recorrido1 | sin_filtro_movimiento | 0.48 | 0.83 | 16 | 9 | 0.56 | 0.31 | 4 | 0.5 | 9/10 |
| recorrido1 | con_magnetometro | 0.83 | 0.61 | 16 | 26 | 0.58 | 0.94 | 11 | 2.0 | 20/10 |
| recorrido1 | bolsillo_simulado | 0.85 | 0.59 | 16 | 19 | 0.47 | 0.56 | 10 | 1.0 | 16/10 |
| recorrido2 | base_sin_memoria | 0.48 | 1.00 | 16 | 36 | 0.22 | 0.50 | 28 | -1.0 | 37/10 |
| recorrido2 | segmentador | 0.78 | 0.67 | 16 | 20 | 0.55 | 0.69 | 9 | 2.5 | 19/10 |
| recorrido2 | sin_filtro_movimiento | 0.44 | 0.74 | 16 | 15 | 0.40 | 0.38 | 9 | 2.8 | 12/10 |
| recorrido2 | con_magnetometro | 0.77 | 0.67 | 16 | 21 | 0.52 | 0.69 | 10 | 2.5 | 20/10 |
| recorrido2 | bolsillo_simulado | 0.84 | 0.59 | 16 | 18 | 0.44 | 0.50 | 10 | 1.5 | 17/10 |
| recorrido3 | base_sin_memoria | 0.48 | 0.75 | 14 | 24 | 0.25 | 0.43 | 18 | 0.0 | 25/7 |
| recorrido3 | segmentador | 0.53 | 0.62 | 14 | 7 | 0.57 | 0.29 | 3 | 2.8 | 6/7 |
| recorrido3 | sin_filtro_movimiento | 0.60 | 0.63 | 14 | 10 | 0.50 | 0.36 | 5 | 4.0 | 8/7 |
| recorrido3 | con_magnetometro | 0.57 | 0.62 | 14 | 8 | 0.62 | 0.36 | 3 | 2.0 | 7/7 |
| recorrido3 | bolsillo_simulado | 0.62 | 0.59 | 14 | 7 | 0.43 | 0.21 | 4 | 4.0 | 6/7 |

## Experimento magnético (candidatos a cruce de puerta mientras camina)

| recorrido | conjunto | TP | FP | FN | P | R |
|---|---|---|---|---|---|---|
| recorrido1 | todos_los_cambios | 8 | 3 | 8 | 0.73 | 0.50 |
| recorrido1 | solo_tramos_sin_camara | no hay cambios reales sin cámara en este recorrido | | | | |
| recorrido2 | todos_los_cambios | 6 | 4 | 10 | 0.60 | 0.38 |
| recorrido2 | solo_tramos_sin_camara | no hay cambios reales sin cámara en este recorrido | | | | |
| recorrido3 | todos_los_cambios | 7 | 7 | 7 | 0.50 | 0.50 |
| recorrido3 | solo_tramos_sin_camara | 2 | 4 | 2 | 0.33 | 0.50 |

## Nombres asignados por OCR (segmentador)

- **recorrido1**: #1 → OCR 'None' (real: sin emparejar), #2 → OCR 'Sala 1' (real: sin emparejar), #3 → OCR 'None' (real: sin emparejar), #4 → OCR 'None' (real: recamara_uno), #5 → OCR 'None' (real: sin emparejar), #6 → OCR 'None' (real: pasillo_arriba), #7 → OCR 'None' (real: recamara_dos), #8 → OCR 'None' (real: recamara_tres), #9 → OCR 'None' (real: sin emparejar), #10 → OCR 'None' (real: sin emparejar), #11 → OCR 'None' (real: sin emparejar), #12 → OCR 'None' (real: sin emparejar), #13 → OCR 'Sala 3' (real: bano_arriba), #14 → OCR 'None' (real: escaleras), #15 → OCR 'None' (real: sin emparejar), #16 → OCR 'None' (real: pasillo_abajo), #17 → OCR 'None' (real: cuarto_abajo), #18 → OCR 'None' (real: sin emparejar), #19 → OCR 'None' (real: bano_abajo), #20 → OCR 'Sala 2' (real: cocina)
- **recorrido2**: #1 → OCR 'None' (real: sin emparejar), #2 → OCR 'Sala 2' (real: sin emparejar), #3 → OCR 'None' (real: cocina), #4 → OCR 'None' (real: pasillo_abajo), #5 → OCR 'None' (real: bano_abajo), #6 → OCR 'None' (real: sin emparejar), #7 → OCR 'None' (real: cuarto_abajo), #8 → OCR 'None' (real: escaleras), #9 → OCR 'None' (real: sin emparejar), #10 → OCR 'None' (real: sin emparejar), #11 → OCR 'None' (real: recamara_tres), #12 → OCR 'None' (real: pasillo_arriba), #13 → OCR 'None' (real: sin emparejar), #14 → OCR 'Sala 1' (real: recamara_uno), #15 → OCR 'None' (real: sin emparejar), #16 → OCR 'Sala 3' (real: bano_arriba), #17 → OCR 'None' (real: sin emparejar), #18 → OCR 'None' (real: sin emparejar), #19 → OCR 'None' (real: recamara_dos)
- **recorrido3**: #1 → OCR 'None' (real: pasillo_abajo), #2 → OCR 'None' (real: cocina), #3 → OCR 'None' (real: pasillo_arriba), #4 → OCR 'None' (real: cuarto_abajo), #5 → OCR 'Sala 1' (real: recamara_uno), #6 → OCR 'None' (real: recamara_tres)
