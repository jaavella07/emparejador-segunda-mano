# SPEC 03 — Pantalla de Marta

> **Estado:** Implementado.
> **Depende de:** SPEC 01, SPEC 02
> **Fecha:** 2026-12-23
> **Objetivo:** Darle a Marta una pantalla en Streamlit para ver a quién le sirve cada oferta, corregir y aprobar los textos, y confirmar datos, sin que se pierda nada al volver a ejecutar.

## Alcance

**Entra:**

- Pantalla `app_streamlit.py` con cinco pestañas: Ofertas, Personas, Destacados, Por confirmar y Avisos.
- Corregir, aprobar y descartar cada texto, y deshacerlo.
- Confirmar el precio o el estado de una oferta, o decir "No ofrecerla".
- Guardar todo en `estado/` al momento.
- Que `cli.py` use lo confirmado en la siguiente ejecución.
- Calcular los destacados de todas las semanas con ofertas.
- README completo y capturas en `resultados/capturas/`.

**No entra:**

- Botón para ejecutar la IA desde la pantalla.
- Resolver duplicados, responder las dudas de una pareja y escribir el presupuesto. La pantalla solo los avisa.
- Marcar textos como enviados o publicados, y descargar los aprobados.
- Cambiar los destacados a mano.
- `RESPUESTAS.md` y `conversaciones_ia/` (entrega).
- Publicar o enviar: no se hará en ningún spec.

## Cómo circula la información

1. `cli.py` lee los CSV y `estado/confirmaciones.json`, consulta a la IA y escribe `resultados/`. Nunca escribe en `estado/`.
2. La pantalla lee `resultados/`, los dos CSV y `estado/`. Solo escribe en `estado/`. Nunca consulta a la IA.
3. Lo que Marta confirma se aplica cuando alguien vuelve a ejecutar `cli.py`.

## Modelo de datos

### `estado/textos.json`

Una entrada por texto que Marta tocó. Los demás son borradores y no aparecen aquí.

```json
{
  "version": 1,
  "textos": [
    {
      "borrador_id": "mensaje-O001-B001",
      "estado": "aprobado",
      "texto": "¡Hola! Te escribe Marta 👋 …",
      "datos": {
        "titulo": "Escritorio de madera para estudio",
        "descripcion": "Escritorio compacto de madera…",
        "estado_oferta": "Bueno",
        "precio_cop": 280000,
        "ciudad": "Bogotá",
        "mensaje": "Necesito una mesa…",
        "notas": ""
      },
      "fecha": "2026-12-23T18:40:00"
    }
  ]
}
```

- `estado` es `borrador`, `aprobado` o `descartado`.
- `texto` es siempre el que Marta vio, lo haya corregido o no.
- `datos` es lo que decían la oferta y la búsqueda en ese momento, con lo confirmado ya aplicado. Una publicación no tiene `mensaje` ni `notas`; un mensaje sin opciones solo tiene esos dos.

### `estado/confirmaciones.json`

```json
{
  "version": 1,
  "confirmaciones": [
    {
      "oferta_id": "O022",
      "ofrecer": true,
      "precio_cop": null,
      "estado_oferta": "Bueno",
      "datos_csv": {"titulo": "…", "descripcion": "…", "precio_cop": 800000, "estado_oferta": "Por revisar"},
      "fecha": "2026-12-23T18:45:00"
    }
  ]
}
```

- `precio_cop` y `estado_oferta` quedan en `null` si Marta no los confirmó.
- `ofrecer: false` es "No ofrecerla".

No se guardan teléfonos, direcciones ni nombres de vendedores en campos propios de `estado/`.

### Cambios en `resultados/`

- **`ejecucion.json`** (nuevo): fecha, rutas de los dos CSV, una huella de las filas leídas y las confirmaciones aplicadas. Se escribe al final, cuando lo demás ya está completo. Una ruta dentro del proyecto se guarda relativa.
- **`destacados.csv`**: mismas columnas, ahora con todas las semanas que tienen ofertas, de la más reciente a la más antigua. `--semana` solo elige la que muestran la terminal y `borradores.html`.
- **`avisos.csv`**: se agregan los tipos `no_ofrecer` y `confirmacion_no_aplicada`.
- **`borradores.html`**: agrega una nota: muestra las propuestas, no las correcciones de Marta.
- **`evaluacion.md`**: si se aplicaron confirmaciones, dice cuántas, porque cambian la medición.

`borradores.csv` no cambia: sigue siendo la propuesta, siempre en `borrador`.

### Opciones nuevas

| Programa | Opción | Por defecto |
|---|---|---|
| `cli.py` | `--estado carpeta` | `estado/` |
| `app_streamlit.py` | `--resultados carpeta` y `--estado carpeta`, después de `--` | `resultados/` y `estado/` |

## Reglas

### Pestañas

**Ofertas** (principal)

- Abre con las ofertas que tienen personas: hoy 39. Un filtro permite ver las 100.
- Van de la más reciente a la más antigua. Las que no tienen fecha van al final. Se muestran de a 10.
- Cada oferta muestra título, descripción, ciudad, precio, estado, avisos y cuántos textos faltan por aprobar.
- Cada persona sale en el orden de `orden_en_oferta`, con lo que pidió, su tope, el motivo y lo que falta confirmar. Las de otra ciudad llevan su etiqueta.
- Debajo están la publicación y los mensajes de esa oferta.
- Si nadie la busca, lo dice. Si no tiene textos, dice por qué.

**Personas**

- Muestra cada búsqueda, de la más reciente a la más antigua, con su explicación de `resumen_busquedas.csv`.
- Muestra hasta 3 opciones, en el orden de `orden_en_busqueda`. "Ver N más" abre las demás.
- Las que no tienen opciones lo dicen, y muestran su mensaje "todavía no hay nada".

**Destacados**

- Marta elige la semana en una lista. Abre en la más reciente.
- Cada destacado muestra su justificación, sus avisos y la situación de su publicación.
- Si una semana no tiene destacados, lo dice.

**Por confirmar**

- Muestra las ofertas con precio o estado pendiente: hoy 17. Las que tienen personas interesadas van primero.
- Es el único lugar donde aparecen el nombre y el teléfono del vendedor. Se leen del CSV.
- Marta responde solo lo que falta: el precio, o el estado entre Nuevo, Excelente y Bueno. También puede elegir "No ofrecerla".
- Puede cambiar o borrar su respuesta.
- Mientras `cli.py` no la haya aplicado, dice "Guardado. Se tendrá en cuenta la próxima vez que se preparen los textos".
- Si además no se ofrece por otro motivo, lo dice. Ejemplo: O004 no funciona, así que confirmar su estado no basta.

**Avisos**

- Muestra lo de `avisos.csv`, agrupado y con títulos en palabras de Marta.
- Al final, "Textos guardados que ya no aplican": los que Marta tocó y ya no están entre los borradores. Se pueden leer, no copiar.

### Corregir, aprobar y descartar

- Un borrador se corrige en su cuadro. El cambio se guarda al salir del cuadro, sin pulsar nada más.
- Solo se corrigen los borradores. Para cambiar uno aprobado, "Volver a corregir" lo regresa a borrador con su texto.
- "Descartar" lo saca de los pendientes. "Recuperar" lo regresa a borrador con su texto.
- "Usar la propuesta" cambia el texto de Marta por el de la aplicación. Solo aparece si son distintos.
- El botón de copiar solo existe en los textos aprobados.
- Un texto vacío no se puede aprobar.

### Revisión al aprobar (código, sin IA)

Antes de aprobar se busca en el texto completo:

- un precio distinto al de la oferta, o que falte el precio;
- que falte la ciudad de la oferta;
- un teléfono, una dirección o el nombre del vendedor;
- una garantía, o que la tienda probó o revisó el producto;
- un estado distinto al de la oferta.

En los mensajes sin opciones solo se buscan teléfonos, direcciones y garantías.

Si aparece algo, la pantalla lo explica en una frase y ofrece "Aprobar de todas formas" o seguir corrigiendo. Ejemplo: "El texto dice $250.000 y la oferta cuesta $280.000".

### Cuando cambian los datos

Los textos se comparan sin distinguir mayúsculas, tildes ni espacios repetidos.

| Qué cambió desde que Marta decidió | Qué pasa |
|---|---|
| Nada, aunque la propuesta tenga otras palabras | Su texto y su decisión siguen igual |
| Precio, estado, ciudad, notas, o solo uno entre título y descripción | Ve su texto, la propuesta nueva y qué cambió. Si estaba aprobado, vuelve a borrador |
| Título y descripción a la vez | Es otro producto: empieza en borrador, con la propuesta nueva |
| El mensaje de la persona | Es otra búsqueda: empieza en borrador, con la propuesta nueva |

- Lo guardado para otro producto u otra búsqueda se conserva y vuelve si regresa el CSV original.
- Un texto descartado sigue descartado aunque cambie un dato, con el aviso de qué cambió.
- Un texto que ya no está en `borradores.csv` no se puede aprobar ni copiar. Así, uno aprobado no sale si la oferta ahora supera el presupuesto.
- Si Marta cambia la respuesta de una oferta que ya tiene textos, esos textos no se pueden aprobar ni copiar hasta volver a ejecutar.

### Cómo usa `cli.py` lo confirmado

- Una confirmación se aplica solo si título, descripción, precio y estado del CSV son los mismos que Marta vio. Si no, no se aplica y queda el aviso `confirmacion_no_aplicada`.
- El precio confirmado reemplaza al del CSV antes de revisar el presupuesto. Vale aunque sea menor de $5.000.
- El estado confirmado reemplaza a "Por revisar" o al vacío.
- Con "No ofrecerla", la oferta no entra en coincidencias, textos ni destacados, y queda el aviso `no_ofrecer`.
- Si Marta confirmó el estado, el código rechaza un texto que diga "por revisar", porque la descripción original todavía lo dice.
- `--solo` también usa lo confirmado.

### Si algo falla

| Situación | Qué ve Marta |
|---|---|
| No hay resultados o están incompletos | "Todavía no hay resultados preparados", y dónde mirar en el README |
| No se encuentran los CSV | Qué archivo falta |
| Los CSV cambiaron después de preparar los resultados | Aviso arriba. Puede leer, pero no aprobar ni copiar hasta volver a ejecutar |
| Un archivo de `estado/` está dañado | Lo explica y no lo reemplaza. `cli.py` también se detiene, sin tocar `resultados/` |
| No se puede guardar | "No se guardó", y su texto sigue en el cuadro |
| Un error inesperado | Una frase sin detalles técnicos. El detalle queda en la terminal |

- Cada archivo de `estado/` se escribe aparte y se reemplaza, para que una interrupción no lo dañe.
- Antes de guardar se vuelve a leer el archivo, para no borrar lo hecho en otra ventana.

### Seguridad y textos

- La pantalla solo se abre en el mismo computador (`localhost`), porque muestra teléfonos.
- Se apagan las estadísticas de uso de Streamlit y los detalles de error en pantalla.
- Los textos de los CSV y de la IA se muestran como texto simple. Si no, Streamlit convertiría dos precios con `$` en una fórmula.
- Los CSV de `resultados/` llevan un apóstrofo delante de los textos que parecen fórmula. La pantalla lo quita al leerlos.
- `estado/` no se sube al repositorio.

## Archivos

| Archivo | Cambio |
|---|---|
| `app_streamlit.py` | Nuevo. Solo muestra y recibe clics |
| `core/estado.py` | Nuevo. Lee y guarda `estado/`, y decide qué sigue vigente |
| `core/pantalla.py` | Nuevo. Reúne lo que muestra cada pestaña, sin Streamlit |
| `.streamlit/config.toml` | Nuevo. Solo `localhost`, sin estadísticas ni errores técnicos |
| `cli.py`, `core/lectura.py`, `core/reglas.py`, `core/emparejar.py` | Usar lo confirmado |
| `core/borradores.py` | Revisión al aprobar y rechazo de "por revisar" |
| `core/destacados.py`, `core/resultados.py`, `core/pagina.py` | Todas las semanas, `ejecucion.json` y nota en la página |
| `evaluacion/medir.py` | Informar las confirmaciones aplicadas |
| `tests/test_estado.py`, `tests/test_pantalla.py`, `tests/test_app.py` | Nuevos |
| `tests/conftest.py` y tests existentes | Aislar `estado/` y cubrir los cambios |
| `requirements.txt`, `.gitignore` | Agregar `streamlit==1.69.0` y `estado/` |
| `README.md`, `DECISIONES.md`, `resultados/capturas/` | Documentación y capturas |

Dependencia nueva: `streamlit`. Sus pruebas usan `streamlit.testing`, que ya viene incluido.

## Plan de implementación

Los pasos se hacen en orden y cada uno muestra su salida ejecutada. El trabajo se detiene en tres revisiones de Jorge:

- **Revisión A:** después de los pasos 1, 2 y 3 (datos, sin pantalla).
- **Revisión B:** después de los pasos 4, 5 y 6 (pantalla completa).
- **Revisión C:** después de los pasos 7 y 8 (ejecución real y entrega).

1. **Resultados para la pantalla.** Escribir `ejecucion.json`, los destacados de todas las semanas y la nota de `borradores.html`. Prueba: la ejecución hace 0 llamadas, y `coincidencias.csv`, `resumen_busquedas.csv` y `borradores.csv` no cambian.
2. **Guardar decisiones.** Crear `core/estado.py` y `tests/test_estado.py`: guardar, leer, archivo dañado y la tabla "Cuando cambian los datos". Agregar `estado/` a `.gitignore`. Prueba: los tests recorren cada fila de la tabla.
3. **Usar lo confirmado.** Conectar `cli.py` con `--estado`, y `medir.py`. Prueba: con respuestas simuladas, confirmar O022 crea su publicación y el mensaje para B013; confirmar O010 en $250.000 la quita de B009, cuyo tope es $200.000.
4. **Pantalla de solo lectura.** Instalar Streamlit. Crear `core/pantalla.py`, `app_streamlit.py`, `.streamlit/config.toml` y sus tests, con las cinco pestañas. Prueba: `streamlit run app_streamlit.py` abre con 39 ofertas.
5. **Corregir, aprobar y descartar.** Agregar los botones, la revisión al aprobar y el botón de copiar. Prueba: corregir un texto, cerrar todo, abrir de nuevo y verlo igual.
6. **Por confirmar.** Agregar las respuestas, el contacto del vendedor y el bloqueo de textos con respuesta sin aplicar. Prueba: responder O022 y ver "Guardado".
7. **Recorrido real.** En carpetas temporales de estado y resultados, confirmar O022, ejecutar `cli.py` con la IA real y aprobar el mensaje nuevo. Informar el costo. Registrar los fallos reales en `FALLOS.md`. Prueba: `resultados/` queda sin confirmaciones aplicadas.
8. **README, capturas y decisiones.** Escribir el README, guardar una captura por pestaña y agregar las decisiones a `DECISIONES.md`. Prueba: seguir el README desde cero en una carpeta limpia, sin clave.

## Criterios de aceptación

**Pantalla**

- [x] `streamlit run app_streamlit.py` abre en la pestaña Ofertas con 39 ofertas, y el filtro muestra las 100.
- [x] La primera oferta es la más reciente de las que tienen personas.
- [x] O001 muestra a B001, B010 y B012, cada una con su motivo.
- [x] Una oferta sin personas dice que nadie la busca.
- [x] Una búsqueda con más de 3 opciones muestra 3 y "Ver N más".
- [x] B016 dice que solo hay algo en otra ciudad, y B024 que no hay nada.
- [x] La lista de destacados tiene 7 semanas y abre en la del 7 al 13 de diciembre, con O011, O012 y O100.
- [x] "Por confirmar" muestra 17 ofertas.
- [x] Una prueba confirma que el nombre y el teléfono del vendedor solo aparecen en "Por confirmar".
- [x] El motivo de B001 con O001 muestra bien sus dos precios.
- [x] Un título con `<script>` o con formato Markdown se ve como texto.

**Decisiones de Marta**

- [x] Sin nada en `estado/`, los 117 textos son borradores y ninguno tiene botón de copiar.
- [x] Un texto corregido sigue corregido después de cerrar la pantalla y el programa.
- [x] Un texto aprobado tiene botón de copiar y no se puede editar sin "Volver a corregir".
- [x] Un texto descartado deja de contar como pendiente y se puede recuperar con su texto.
- [x] Un texto vacío no se puede aprobar.
- [x] Un precio cambiado, un teléfono y una garantía producen cada uno su aviso, y "Aprobar de todas formas" funciona.
- [x] Una prueba confirma que ninguno de los 117 textos originales produce avisos al aprobar.
- [x] Ejecutar `cli.py` no cambia ningún archivo de `estado/`.
- [x] Si solo cambia la redacción de la propuesta, un texto aprobado sigue aprobado.
- [x] Si cambia el precio en el CSV, un texto aprobado vuelve a borrador, conserva el texto de Marta y muestra la propuesta nueva.
- [x] Con otro producto en O001, no se aplica lo guardado; al volver al CSV original, sí.
- [x] Un texto aprobado que ya no está en `borradores.csv` se puede leer y no copiar.

**Confirmaciones**

- [x] Al confirmar O022 como "Bueno" y ejecutar `cli.py`, aparecen su publicación y el mensaje para B013, y ninguno dice "por revisar".
- [x] O010 confirmada en $250.000 no se propone a B009; confirmada en $150.000, sí.
- [x] Una oferta con "No ofrecerla" no aparece en coincidencias, borradores ni destacados.
- [x] Una confirmación no se aplica si el CSV trae otro precio, y queda el aviso.
- [x] Si Marta cambia una respuesta ya aplicada, los textos de esa oferta no se pueden copiar hasta volver a ejecutar.
- [x] O004 no se ofrece aunque se confirme su estado.

**Fallos y límites**

- [x] `python -m pytest` pasa sin conexión y sin clave, y no cambia `resultados/`, `cache/` ni `estado/`.
- [x] Una prueba abre y recarga la pantalla con la IA prohibida, y no falla.
- [x] Sin resultados, sin CSV o con `estado/` dañado, la pantalla muestra una frase clara y ningún error de Python.
- [x] Un archivo dañado de `estado/` conserva su contenido después de abrir la pantalla y ejecutar `cli.py`.
- [x] Si los CSV cambiaron después de la ejecución, la pantalla avisa y no deja aprobar.
- [x] La pantalla no responde desde otro equipo de la red.
- [x] Con `--resultados` y `--estado`, la pantalla usa esas carpetas y no toca las de siempre.

**Entrega**

- [x] Sin confirmaciones, `coincidencias.csv`, `resumen_busquedas.csv` y `borradores.csv` son iguales a los de la spec 02, con 0 llamadas.
- [x] `evaluacion.md` dice cuántas confirmaciones se aplicaron, si hubo.
- [x] `resultados/capturas/` tiene una imagen por pestaña.
- [x] Siguiendo el README en una carpeta limpia y sin clave, se generan los resultados y abre la pantalla.
- [x] El README explica qué instalar, las claves, cómo usar otros CSV, dónde quedan los resultados y cómo revisa Marta.
- [x] `estado/` no aparece en `git status`.
- [x] Jorge recorrió las cinco pestañas y no encontró palabras técnicas.

## Decisiones

### Tomadas por Jorge el 23/12/2026

- **Sí:** Marta confirma precio y estado. **No:** duplicados, dudas de una pareja ni presupuesto; se quedan como avisos.
- **Sí:** lo confirmado se aplica al volver a ejecutar `cli.py`. **No:** un botón en la pantalla, para mantener la decisión 12.
- **Sí:** borrador, aprobado y descartado. **No:** "ya lo envié", porque Marta no pidió seguimiento de ventas.
- **Sí:** si cambian los datos, se conserva su texto y se aprueba de nuevo. **No:** dejarlo aprobado, porque podría salir un precio viejo.
- **Sí:** abrir con las ofertas que tienen personas, las recientes primero. **No:** las 100, porque 61 no tienen interesados.
- **Sí:** avisar al aprobar y que Marta decida. **No:** bloquearla, porque a veces ella sí sabe algo más.
- **Sí:** elegir la semana de los destacados. **No:** cambiarlos a mano.
- **Sí:** contacto del vendedor solo en "Por confirmar". **No:** en todas las ofertas, para no copiarlo por error.
- **Sí:** "No ofrecerla", solo en ofertas por confirmar. **No:** en cualquier oferta, para no ampliar el alcance.
- **Sí:** lo guardado no se aplica a otro producto con el mismo ID, pero se conserva.
- **Sí:** copiar solo los textos aprobados. **No:** descargarlos en un archivo.
- **Sí:** README y capturas en este spec. **No:** `RESPUESTAS.md`.

### Propuestas por la IA, sin consultar: revisar antes de aprobar

- **`estado/` fuera del repositorio.** Quien evalúe empieza con todo en borrador.
- **Las capturas y el recorrido real usan carpetas temporales.** Las confirmaciones cambian las coincidencias y la medición; `resultados/` se entrega con los datos originales.
- **Si cambia solo el título o solo la descripción, es el mismo producto con datos cambiados.** Así, corregir una letra no esconde el texto de Marta.
- **Si cambia el mensaje de la persona, es otra búsqueda.** Es el único dato que la identifica, porque el CSV no trae nombre ni teléfono.
- **Un texto descartado sigue descartado aunque cambien los datos.** Evita que regrese lo que Marta ya sacó.
- **No se puede copiar un texto si hay cambios sin aplicar en la oferta o en los CSV.** Evita enviar datos viejos.
- **Guardar al salir del cuadro.** Marta no tiene que acordarse de un botón.
- **Mostrar 10 ofertas a la vez.** Con todas, la pantalla sería larga y lenta.
- **Solo `localhost`.** Por defecto, Streamlit también se abre a otros equipos de la red.

## Riesgos

| Riesgo | Mitigación |
|---|---|
| Marta confirma algo y espera el texto de inmediato | El mensaje dice que se aplica en la próxima preparación |
| Alguien debe usar la terminal por Marta | El README da un solo comando. Es el costo de la decisión 12, y se cuenta en `RESPUESTAS.md` |
| Confirmar un precio cambia los grupos de ofertas que se comparan y repite consultas | Comparar todo de nuevo cuesta centavos: toda la parte del modelo juez costó US$0,06 |
| Sin clave, confirmar un dato no produce textos nuevos | Queda el aviso `sin_borrador` o "sin evaluar", y lo demás sigue igual |
| Se mide después de confirmar O010 u O022, que son casos `revisar`, y baja el resultado | `evaluacion.md` informa las confirmaciones aplicadas |
| La descripción de O022 dice "por revisar" aunque Marta confirme "Bueno" | El código rechaza esa frase y pide otra redacción |
| `estado/` existe solo en un computador | El README dice que hay que copiar esa carpeta como respaldo |

## Lo que **no** está en este spec

- Ejecutar la IA desde la pantalla.
- Resolver duplicados, dudas de pareja o presupuestos.
- Seguimiento de ventas, usuarios o acceso desde otro equipo.
- `RESPUESTAS.md` y `conversaciones_ia/`: entrega.
- Envío o publicación real: no se hará en ningún spec.
