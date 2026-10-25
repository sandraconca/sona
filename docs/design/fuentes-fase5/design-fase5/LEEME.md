# Sona · Fase 5 — fuentes de diseño (v3)

Mockups de las pantallas 04 Géneros, 05 Obsesión, 06 Descubrir y 07 Viaje en el tiempo,
aprobados por Sandra el 24/10/2026. Son ficheros del canvas de diseño (`.dc.html`): el HTML
es la maqueta y el bloque `<script type="text/x-dc">` contiene los tokens, los datos de
ejemplo y los cálculos de los gráficos. Las imágenes (`/_blob/...`) y todos los datos son
de ejemplo y no cargan fuera del canvas.

Cada fichero tiene modo oscuro y claro (`modo`). Los tokens son los de la guía v3.

## Paleta categórica de macrogéneros (fija en toda la app)

| Grupo | Oscuro | Claro |
|---|---|---|
| Indie y alternativa | #8E9BFF | #4F5BD5 |
| Pop | #FF6482 | #D81F41 |
| Electrónica y baile | #3FB8C9 | #0F7A8A |
| Folk, country y cantautor | #9CCB6B | #4C7A22 |
| Rock y punk | #F2B497 | #A9532C |
| Latina, urbana y flamenco | #B07CE8 | #8344C8 |
| Resto (hip hop, R&B, ambient, reggae, BSO, otros, sin género) | #8E8E93 | #6E6E73 |

Texto sobre los segmentos: #0B0B0D en oscuro y #FFFFFF en claro (≥ 4,5:1 en todos).

## Definiciones propuestas (a validar en el plan)

- Variedad = entropía de Shannon sobre macrogéneros del periodo, normalizada a 0–100.
- Obsesión típica = curva media de tus obsesiones pasadas alineadas en su primera escucha
  (duración media, días hasta el pico, días hasta caer a la mitad).
- En el radar = canciones con ratio 7 días / media semanal en subida, por debajo del umbral de obsesión.
- Estado de una obsesión: «Sigue sonando» (alguna escucha en 14 días), «Olvidada», «Ha vuelto».
- Enganche de un descubrimiento = escuchado en ≥ 3 días distintos.
- ¿Se quedan? = cohorte anual de descubrimientos: volvió otro día → sigue sonando el año
  siguiente → entró en el top 50 anual.
- Te echan de menos = artistas con muchas escuchas históricas y > 6 meses sin sonar.
- Han vuelto = artista que vuelve a sonar en el periodo tras ≥ 6 meses sin escucharlo.
- Joyas ocultas / índice mainstream = oyentes y escuchas globales de Last.fm (`artist.getInfo`).
- Eras = semestres agrupados por macrogénero y artistas dominantes, uniendo semestres seguidos parecidos.
- Año de lanzamiento = `release_date` del álbum en Spotify; nostalgia = escuchas de música con más de 10 años.
- «Llegó por» = contexto de recently-played (solo desde el 24/10/2026).
