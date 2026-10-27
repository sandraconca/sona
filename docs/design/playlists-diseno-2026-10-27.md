# Playlists · propuesta de presentación (27/10/2026)

**Estado: diseño aprobado y publicación autorizada por la propietaria el 27/10/2026.**

Referencia: `docs/design/fuentes-fase5/design-playlists/V3Playlists.dc.html`.

## Cambios

- Cabecera con cifras reales de listas creadas y listas disponibles.
- Tarjeta mensual compacta: mosaico de 120 px (88 en móvil), estado y acción.
- Selector mensual en diálogo: año con flechas, doce meses, marcas de creada y
  en curso, meses sin datos desactivados, cierre con Escape/clic exterior y foco
  de vuelta al botón. La selección conserva el parámetro `?m=` existente.
- Canciones plegadas por defecto; al abrir, 30 filas de 52 px, en dos columnas
  de arriba abajo (una en móvil), con el aviso de empate al final.
- Secciones «Por periodo», «Selecciones · Próximamente» y «Ya en tu Spotify».
  Esta última usa las listas, portadas y fechas reales, con desplazamiento horizontal.
- Armazón reutilizable para la futura anual y configuración de periodo año / límite 50.
  La lista anual todavía no se ofrece ni se calcula.
- Confirmación, comprobaciones y avisos de canciones pendientes dentro de un diálogo.
  Permanecen las mismas acciones, selección, orden, empates y congelado a las 72 horas.

La duración cuenta cada canción una vez (`minutos acumulados / escuchas`), no el
tiempo escuchado durante el mes. Se muestra aproximada porque las duraciones de
origen pueden ser estimadas. No se ha cambiado ningún esquema ni función SQL.

## Comprobación

- `npm test`: 79 pruebas correctas (incluidas duración y fecha en Madrid).
- `npm run typecheck`, `npm run lint` y `npm run build`: correctos.
- Navegador local: oscuro y claro a 1440 px; móvil a 390 px y comprobación adicional
  a 320 px, sin desbordamiento horizontal.
- Verificados: tres estados principales, navegación del selector, Escape, clic
  exterior, restauración de foco, filas de 52 px, mosaicos de 120/88 px y controles
  de 44 px como mínimo. Imágenes del mosaico de 300 px para teselas de 60 px.
- Comprobada la confirmación explícita de 29 canciones en marzo de 2020; se canceló.
  No se enviaron acciones de creación ni comprobación a Spotify.

## Capturas

En `data/playlists-review-2026-10-27/` (archivos locales, fuera de Git):

| Estado | Oscuro | Claro | Móvil |
|---|---|---|---|
| Plegada | `oscuro-plegada.jpg` | `claro-plegada.jpg` | `movil-plegada.jpg` |
| Selector | `oscuro-selector.jpg` | `claro-selector.jpg` | `movil-selector.jpg` |
| Desplegada | `oscuro-desplegada.jpg` | `claro-desplegada.jpg` | `movil-desplegada.jpg` |

Las capturas usan los componentes finales en una vista local temporal y un
snapshot leído de las API existentes, sin escribir en la base. El armazón de
navegación de esa vista es de revisión; los datos de tarjetas y estados son reales.
La ruta temporal, el exportador y el snapshot se retiraron tras la revisión.

Publicar este rediseño. Cualquier nuevo trabajo en 04 Géneros requiere consultar
antes a la propietaria (instrucción del 27/10/2026).
