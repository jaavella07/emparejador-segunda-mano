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

## Cambios en los casos de evaluación

- 23/12/2026: B007 con O009 pasa de `revisar` a `no`, porque la decisión 4 excluye los medicamentos. Se cambió antes de que existieran resultados de la aplicación.
