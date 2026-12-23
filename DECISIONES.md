# Decisiones

Las tomé yo (Jorge). "No se ofrece" significa que la aplicación no propone la oferta a nadie ni redacta textos para ella; Marta sí ve el aviso.

| # | Tema | Decisión | Motivo | Caso real |
|---|---|---|---|---|
| 1 | Precio sospechoso | Con precio menor de $5.000 no se ofrece hasta que Marta lo confirme. No hay regla para precios altos. | Solo cae O010 ($150); el siguiente precio más bajo es $25.000. O071 ($1.490.000) ya queda fuera porque ningún tope pasa de $1.000.000. | O010, O071 |
| 2 | Estado "Por revisar" | Marta debe revisarla antes de que se ofrezca. | Ofrecerla sin revisar puede llevar a vender un producto en mal estado. | O022 para B013 |
| 3 | La oferta dice que no funciona | No se ofrece y se avisa a Marta. | Sin motivo aparte: la tomé tras analizar los archivos. | O004 |
| 4 | Medicamentos | No se ofrecen. | Pueden ser dañinos; se protege la salud del cliente. | O009 para B007 |
| 5 | Posible duplicado | Se avisa a Marta y ella decide. | Tal vez se registró dos veces por la carrera; es mejor supervisarlo. | O005 y O100 |
| 6 | Semana de los destacados | De lunes a domingo. Por defecto, la última semana con ofertas, con opción de elegir otra. | Sin motivo aparte: la tomé tras analizar los archivos. | 7 al 13 de diciembre de 2026 |
| 7 | Máximo por búsqueda | 3 ofertas, indicando si hay más. | Sin motivo aparte: la tomé tras analizar los archivos. | |
| 8 | Cuándo decir "no hay nada" | Cuando ninguna oferta pasa las reglas, o la IA no aprueba ninguna de las que pasan. Se distingue de "solo en otra ciudad". | Sin motivo aparte: la tomé tras analizar los archivos. | B024 (nada); B016 (solo en otra ciudad) |
| 9 | Modelos | Sin embeddings. OpenAI: `gpt-6-luna` juzga y `gpt-6.1-terra` redacta. | Sin motivo aparte: la tomé tras analizar los archivos. | |
| 10 | Búsquedas que cuentan para los destacados | Todas las del archivo, no solo las de esa semana. | Elegí la opción recomendada por la IA: quien escribió antes sigue siendo un posible comprador. | Semana del 7 al 13 de diciembre |
| 11 | Lo único disponible espera revisión | Marta ve "Hay una opción, pero debes confirmarla". No se redacta el mensaje hasta que confirme. | Elegí la opción recomendada por la IA: cumple la regla y no se pierde la oportunidad. | B013 con O022; B009 con O010 |
| 12 | Pantalla de revisión de Marta | Streamlit (`app_streamlit.py`). Solo para revisar, corregir y aprobar; los resultados se generan aparte con `cli.py`. | Estaba en mi esqueleto inicial. La IA lo olvido. | |
| 13 | Qué ofertas tienen publicación | Todas las listas, tengan interesados o no. | Las que nadie busca son las que más necesitan publicarse. | 82 ofertas |
| 14 | Quién recibe mensaje | Solo coincidencias listas de su misma ciudad, un mensaje por pareja. Si el producto le sirve a varias personas, o la persona tiene varias opciones, cada mensaje lo avisa. | No se sabe si Marta puede llevar artículos a otra ciudad. Si una persona dice que no, ya está el siguiente mensaje. | O001 para B001, B010 y B012 |
| 15 | Mensaje "todavía no hay nada" | Para las búsquedas sin opciones, salvo medicamentos. Dice "que se ajuste a tu presupuesto". | A veces sí hay una opción, pero más cara. | B014; B007 queda fuera |
| 16 | Quién escribe qué | La IA escribe lo creativo; el código pone precio, ciudad, cierre y hashtag, y ajusta "Nos llegó" y "Hace unos días" según las fechas. | Lo fijo no se puede inventar y no hay que comprobarlo. | B038 con O030 dice "Tenemos" |
| 17 | Comprobación de los textos | Con código y con una segunda IA. Si falla dos veces, no hay borrador y queda un aviso. | El código no detecta adjetivos inventados. | O017: "resistente" |
| 18 | Funcionamiento del producto | El estado se dice directo; el funcionamiento, "según su dueño". | Nadie comprobó el funcionamiento. | O002, O012 |
| 19 | Orden de los destacados | Interesados de su ciudad, luego de otras ciudades, mejor estado y más reciente. Hasta 3, sin rellenar. La justificación la arma el código. | La IA puede inventar razones. | O011, O012 y O100 |
| 20 | Ganchos de las publicaciones | El código reparte cinco estilos según el ID de la oferta. | Elegí la opción recomendada por la IA: con un solo estilo, casi todas empezaban igual. | |
| 21 | Dónde quedan las correcciones de Marta | `borradores.csv` se genera completo en cada ejecución. Lo que Marta corrija irá en `estado/` (spec 03). | Propuesta de la IA que aprobé con la spec 02. | |
| 22 | Oferta sin ciudad | No tiene publicación y queda un aviso. | Propuesta de la IA que aprobé en la Revisión C de la spec 02: si no, la publicación diría "Entrega en" sin nada. | No pasa en estos datos |

## Cambios en los casos de evaluación

- 23/12/2026: B007 con O009 pasa de `revisar` a `no`, porque la decisión 4 excluye los medicamentos. Se cambió antes de que existieran resultados de la aplicación.
