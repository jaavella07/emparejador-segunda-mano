# Emparejador de segunda mano

Ayuda a Marta, que tiene una tienda de segunda mano. Lee las ofertas y las búsquedas en CSV, propone a quién le sirve cada oferta, redacta los textos y destaca lo mejor de cada semana. Marta corrige y aprueba en una pantalla. **La aplicación no publica ni envía nada.**

Para ver los resultados sin instalar nada, abre la carpeta `resultados/`: tiene los CSV, la página `borradores.html` y las capturas de la pantalla en `capturas/`.

## Qué instalar

Necesitas [Python](https://www.python.org/downloads/). Se probó con Python 3.13 en Windows 11. Abre una terminal en esta carpeta y ejecuta:

**Windows (PowerShell)**

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

**Mac o Linux**

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
cp .env.example .env
```

La instalación tarda unos minutos. En los comandos que siguen, en Mac o Linux escribe `.venv/bin/python` en vez de `.venv\Scripts\python`.

## Claves

Solo se usa una: `OPENAI_API_KEY`, en el archivo `.env`. Ese archivo no se sube al repositorio.

- **Con los datos incluidos no hace falta clave.** Las respuestas de la IA están guardadas en `cache/ia.json`, y repetir la ejecución no cuesta nada.
- **Con otros datos sí hace falta.** Sin clave, lo que no esté guardado queda como "sin evaluar" o "sin borrador", con su aviso.

Preparar todo desde cero con los datos incluidos (100 ofertas y 40 búsquedas) cuesta cerca de US$0,25. El costo de cada ejecución sale en la terminal y en `consumo.csv`.

## Cómo ejecutarla

**1. Preparar los resultados**

```powershell
.venv\Scripts\python cli.py --ofertas datos/ofertas.csv --busquedas datos/busquedas.csv
```

**2. Abrir la pantalla de Marta**

```powershell
.venv\Scripts\python -m streamlit run app_streamlit.py
```

Ejecuta los dos comandos desde esta carpeta. La pantalla se abre en el navegador, en `http://localhost:8501`, y solo funciona en este computador, porque muestra teléfonos de vendedores. Para cerrarla, pulsa `Ctrl + C` en la terminal.

### Con otros CSV

No hay que tocar el código. Estos pasos usan carpetas aparte, para no reemplazar los resultados incluidos.

1. **Prepara los archivos.** Crea la carpeta `datos_nuevos/` y copia ahí tus dos archivos, `ofertas.csv` y `busquedas.csv`. Si los tienes en Excel, usa "Guardar como" y elige "CSV UTF-8".
2. **Pon tu clave.** Escribe tu `OPENAI_API_KEY` en el archivo `.env`. Con datos nuevos sí hace falta.
3. **Prepara los resultados:**

   ```powershell
   .venv\Scripts\python cli.py --ofertas datos_nuevos/ofertas.csv --busquedas datos_nuevos/busquedas.csv --salida resultados_nuevos --estado estado_nuevo
   ```

4. **Revísalos en la pantalla:**

   ```powershell
   .venv\Scripts\python -m streamlit run app_streamlit.py -- --resultados resultados_nuevos --estado estado_nuevo
   ```

Cada ejecución usa solo los dos archivos que le indicas; no los suma a los anteriores. Para agregar ofertas, añádelas como filas al mismo archivo, cada una con un ID distinto, y repite el paso 3.

Los archivos deben tener estas columnas, en cualquier orden, separadas por coma o punto y coma:

- **Ofertas:** `oferta_id`, `titulo`, `descripcion`, `categoria`, `subcategoria`, `estado`, `precio_cop`, `ciudad`, `vendedor`, `fecha_publicacion`, `telefono_contacto`, `direccion_retiro`.
- **Búsquedas:** `busqueda_id`, `mensaje`, `categoria_preferida`, `ciudad`, `presupuesto_max_cop`, `notas`, `fecha_recepcion`.

Un dato vacío o una fila dañada deja un aviso y el programa sigue. Si falta un archivo o una columna, el programa explica cuál y se detiene.

## Dónde quedan los resultados

`cli.py` los escribe de nuevo en `resultados/` cada vez. Los CSV se abren en Excel; ciérralos antes de volver a ejecutar.

| Archivo | Qué tiene |
|---|---|
| `coincidencias.csv` | Qué oferta le sirve a quién, con su motivo y lo que falta confirmar |
| `resumen_busquedas.csv` | Qué encontró cada persona, o por qué no hay nada |
| `borradores.csv` y `borradores.html` | Los textos propuestos. No incluyen lo que Marta corrigió |
| `destacados.csv` | Lo mejor de cada semana, con su justificación |
| `avisos.csv` | Datos raros, vacíos o por confirmar |
| `consumo.csv` | Llamadas a la IA y su costo |
| `evaluacion.md` | Precisión y recall contra los casos resueltos a mano |
| `ejecucion.json` | Fecha y archivos de la última ejecución. Lo usa la pantalla |
| `capturas/` | Una imagen de cada pestaña |

**Lo que Marta decide queda en `estado/`**, aparte. Volver a ejecutar `cli.py` no lo borra ni lo cambia. Esa carpeta existe solo en este computador y no se sube al repositorio: cópiala de vez en cuando como respaldo.

## Cómo revisa Marta

1. **Ofertas.** Muestra a quién le puede servir cada oferta y por qué. Debajo están la publicación de Instagram y los mensajes. Marta corrige en el cuadro, y se guarda al salir de él.
2. **Aprobar.** Si el texto tiene algo raro, como un precio distinto al de la oferta, la pantalla lo avisa y Marta decide. Solo los textos aprobados tienen botón de copiar; aparece en la esquina derecha del texto al pasar el mouse.
3. **Personas.** Muestra qué hay para cada búsqueda. Si no hay nada, lo dice y trae un mensaje para avisarle a la persona.
4. **Destacados.** Muestra lo mejor de la semana que Marta elija.
5. **Por confirmar.** Muestra las ofertas con el precio o el estado dudoso, y el contacto del vendedor. Marta escribe la respuesta o elige "No ofrecerla".
6. **Avisos.** Reúne todo lo que conviene mirar en los archivos.

**Las respuestas de "Por confirmar" se tienen en cuenta al volver a ejecutar `cli.py`** (el comando del paso 1). Después hay que recargar la pantalla. Si aparecen textos nuevos, hace falta la clave para redactarlos.

Si cambia un dato de una oferta, el texto aprobado vuelve a borrador: Marta ve qué cambió y conserva lo que había escrito.

## Comprobarla

```powershell
.venv\Scripts\python -m pytest
.venv\Scripts\python -m evaluacion.medir
```

- El primer comando ejecuta las pruebas, sin conexión y sin clave. Tarda cerca de dos minutos.
- El segundo compara `resultados/` con los casos de `evaluacion/casos.csv` y escribe `evaluacion.md`. Mide lo mismo que ves en `resultados/`: si Marta confirmó datos, el reporte dice cuántos.

## Más información

- `DECISIONES.md`: qué se decidió y por qué.
- `FALLOS.md`: qué salió mal y cómo se corrigió.
- `specs/`: los planes aprobados antes de escribir el código.
