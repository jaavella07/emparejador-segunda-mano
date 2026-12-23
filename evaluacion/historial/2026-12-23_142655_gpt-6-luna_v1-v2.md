# Evaluación

- Fecha de la medición: 2026-12-23 14:26
- Resultados del: 2026-12-23 14:26, con el modelo gpt-6-luna
- Versión de los prompts: revisión v1, comparación v2

Si vas a juzgar parejas en `evaluacion/juicios_posteriores.csv`, hazlo antes de leer los motivos del final, para que no influyan.

## Resultado

| Medida | Valor |
|---|---|
| Precisión principal (solo casos hechos antes) | 100 % (10 de 10) |
| Recall | 100 % (10 de 10) |
| Precisión ampliada (con juicios posteriores) | 100 % (10 de 10) |

- Aciertos «sirve» que salieron como «puede servir»: 0.
- No encontrados: ninguno.
- Propuestos por error: ninguno.
- La precisión ampliada usa 0 parejas que Jorge juzgó después de ver resultados. Faltan 0 por juzgar.

## Quién descartó los 10 casos «no»

- IA (comparación): 3
- IA (revisión de la oferta): 2
- código (presupuesto): 5
- Propuestos por error: 0

## Lo que no cuenta en la precisión

- Otra ciudad: aparecen 7 de 7.
- Ninguna. B016: cumple: no propuso nada en su ciudad.
- Parejas propuestas sin juzgar: 0. ninguno.

## Detalle de cada caso

| Búsqueda | Oferta | Veredicto de Jorge | Qué hizo la aplicación |
|---|---|---|---|
| B002 | O003 | sirve | acierto (sirve) |
| B002 | O002 | no | bien: la descartó código (presupuesto) |
| B003 | O002 | sirve | acierto (sirve) |
| B003 | O003 | no | bien: la descartó IA (comparación) |
| B005 | O005 | sirve | acierto (sirve) |
| B005 | O100 | sirve | acierto (sirve) |
| B005 | O025 | no | bien: la descartó código (presupuesto) |
| B005 | O082 | otra_ciudad | aparece, marcada como otra ciudad |
| B005 | O083 | otra_ciudad | aparece, marcada como otra ciudad |
| B006 | O006 | sirve | acierto (sirve) |
| B006 | O091 | no | bien: la descartó código (presupuesto) |
| B007 | O009 | no | bien: la descartó IA (revisión de la oferta) |
| B009 | O010 | revisar | acierto (sirve) |
| B010 | O001 | sirve | acierto (sirve) |
| B010 | O011 | sirve | acierto (sirve) |
| B010 | O032 | no | bien: la descartó código (presupuesto) |
| B011 | O012 | sirve | acierto (sirve) |
| B011 | O004 | no | bien: la descartó IA (revisión de la oferta) |
| B011 | O013 | no | bien: la descartó IA (comparación) |
| B011 | O035 | no | bien: la descartó IA (comparación) |
| B013 | O022 | revisar | acierto (sirve) |
| B013 | O015 | otra_ciudad | aparece, marcada como otra ciudad |
| B013 | O049 | otra_ciudad | aparece, marcada como otra ciudad |
| B016 |  | ninguna | cumple: no propuso nada en su ciudad |
| B016 | O033 | no | bien: la descartó código (presupuesto) |
| B016 | O023 | otra_ciudad | aparece, marcada como otra ciudad |
| B016 | O041 | otra_ciudad | aparece, marcada como otra ciudad |
| B016 | O078 | otra_ciudad | aparece, marcada como otra ciudad |

## Motivos de las búsquedas evaluadas

Para comprobar que ningún motivo afirme algo que no esté en la oferta.

### B002: Busco una bicicleta para que mi hija aprenda a montar, preferiblemente pequeña.

Hay 1 opción lista en su ciudad.

| Oferta | Texto de la oferta | Veredicto | Motivo | Por confirmar |
|---|---|---|---|---|
| O003 | Bicicleta infantil rodada 16. Bicicleta para niña o niño, rodada 16, frenos funcionales. Buen estado. | sirve | Es una bicicleta infantil, como la que busca la persona para que su hija aprenda a montar. Cuesta $320.000 y el tope es $400.000. |  |

### B003: Quiero una bicicleta para hacer ejercicio sin salir de casa.

Hay 1 opción lista en su ciudad.

| Oferta | Texto de la oferta | Veredicto | Motivo | Por confirmar |
|---|---|---|---|---|
| O002 | Bicicleta estática. Bicicleta fija para ejercicio cardiovascular en casa. Funciona correctamente. | sirve | La bicicleta fija permite hacer ejercicio cardiovascular en casa. Cuesta $450.000 y el tope es $500.000. |  |

### B005: Busco una silla cómoda para trabajar muchas horas frente al computador.

Hay 2 opciones listas en su ciudad.

| Oferta | Texto de la oferta | Veredicto | Motivo | Por confirmar |
|---|---|---|---|---|
| O100 | Silla de escritorio con apoyo para la espalda. Silla de oficina regulable en altura, con apoyo lumbar. Como nueva. | sirve | La silla de oficina tiene altura regulable y apoyo lumbar, características adecuadas para trabajar muchas horas. Cuesta $380.000 y el tope es $450.000. |  |
| O005 | Silla ergonómica de oficina. Silla ajustable con soporte lumbar. Estado excelente. | sirve | La persona busca una silla cómoda para trabajar muchas horas, y esta silla de oficina tiene soporte lumbar y es ajustable. Cuesta $390.000 y el tope es $450.000. |  |
| O082 | Silla de oficina. Silla de oficina. Artículo en estado nuevo, disponible para entrega en Cali. Consulte detalles con el vendedor. | puede_servir | La persona busca una silla cómoda para trabajar muchas horas y la oferta solo indica que es una silla de oficina. Cuesta $280.000 y el tope es $450.000. | confirmar ciudad: la oferta está en Cali y la persona en Bogotá / Preguntar si es cómoda para trabajar muchas horas. |
| O083 | Silla de oficina. Silla de oficina. Artículo en estado nuevo, disponible para entrega en Medellín. Consulte detalles con el vendedor. | puede_servir | La persona busca una silla cómoda para trabajar muchas horas y la oferta solo indica que es una silla de oficina. Cuesta $50.000 y el tope es $450.000. | confirmar ciudad: la oferta está en Medellín y la persona en Bogotá / Preguntar si es cómoda para trabajar muchas horas. |

### B006: Necesito una pantalla externa de 24 pulgadas para mi computador.

Hay 1 opción lista en su ciudad.

| Oferta | Texto de la oferta | Veredicto | Motivo | Por confirmar |
|---|---|---|---|---|
| O006 | Monitor Dell 24 pulgadas. Monitor LED Dell de 24 pulgadas, resolución Full HD. Buen estado. | sirve | La persona busca una pantalla externa de 24 pulgadas y la oferta es un monitor de ese tamaño. Cuesta $520.000 y el tope es $600.000. |  |

### B007: Busco un medicamento para la alergia.

No hay nada que le sirva entre las ofertas que caben en su presupuesto. Hay un medicamento que coincide (O009), pero no se ofrece.


### B009: Busco una mesa auxiliar para la sala. Mi presupuesto es 200 mil.

Hay una opción, pero debes confirmarla.

| Oferta | Texto de la oferta | Veredicto | Motivo | Por confirmar |
|---|---|---|---|---|
| O010 | Mesa auxiliar. Mesa auxiliar pequeña para sala, madera clara. Buen estado. | sirve | La persona busca una mesa auxiliar para la sala y la oferta es una mesa auxiliar para sala. El precio dice $150 y parece un error; el tope es $200.000. | confirmar precio: dice $150 |

### B010: Necesito un escritorio para trabajar desde casa.

Hay 2 opciones listas en su ciudad.

| Oferta | Texto de la oferta | Veredicto | Motivo | Por confirmar |
|---|---|---|---|---|
| O001 | Escritorio de madera para estudio. Escritorio compacto de madera, ideal para hacer tareas y trabajar desde casa. Buen estado. | sirve | La persona busca un escritorio para trabajar desde casa y esta oferta es un escritorio para estudio y trabajo en casa. Cuesta $280.000 y el tope es $350.000. |  |
| O011 | Escritorio para computador. Mesa de trabajo con espacio para monitor y teclado. Buen estado. | sirve | La persona busca un escritorio para trabajar desde casa y esta oferta es una mesa de trabajo para computador. Cuesta $300.000 y el tope es $350.000. |  |

### B011: Busco una laptop Lenovo que esté funcionando y tenga al menos 8 GB de RAM.

Hay 1 opción lista en su ciudad. O004 coincide, pero parece que no funciona y no se ofrece.

| Oferta | Texto de la oferta | Veredicto | Motivo | Por confirmar |
|---|---|---|---|---|
| O012 | Portátil Lenovo ThinkPad. Laptop Lenovo ThinkPad, 8GB RAM, SSD 256GB. Enciende y funciona bien. | sirve | La oferta es una laptop Lenovo con 8 GB de RAM, como busca la persona. Cuesta $980.000 y el tope es $1.000.000. |  |

### B013: Estoy buscando archivador metálico en buen estado para uso personal.

Hay una opción, pero debes confirmarla. También hay 2 en otra ciudad.

| Oferta | Texto de la oferta | Veredicto | Motivo | Por confirmar |
|---|---|---|---|---|
| O022 | Archivador metálico. Archivador metálico. Artículo en estado por revisar, disponible para entrega en Cali. Consulte detalles con el vendedor. | sirve | La persona busca un archivador metálico y esta oferta es un archivador metálico. Cuesta $800.000 y el tope es $1.000.000. | confirmar estado: dice «Por revisar» |
| O015 | Archivador metálico. Archivador metálico. Artículo en estado nuevo, disponible para entrega en Bogotá. Consulte detalles con el vendedor. | sirve | La persona busca un archivador metálico y esta oferta es un archivador metálico. Cuesta $280.000 y el tope es $1.000.000. | confirmar ciudad: la oferta está en Bogotá y la persona en Cali |
| O049 | Archivador metálico. Archivador metálico. Artículo en estado bueno, disponible para entrega en Bogotá. Consulte detalles con el vendedor. | sirve | La persona busca un archivador metálico y la oferta es un archivador metálico. Cuesta $620.000 y el tope es $1.000.000. | confirmar ciudad: la oferta está en Bogotá y la persona en Cali |

### B016: Estoy buscando raqueta de tenis en buen estado para uso personal.

En su ciudad no hay nada. Hay 3 opciones en otra ciudad.

| Oferta | Texto de la oferta | Veredicto | Motivo | Por confirmar |
|---|---|---|---|---|
| O078 | Raqueta de tenis. Raqueta de tenis. Artículo en estado por revisar, disponible para entrega en Cali. Consulte detalles con el vendedor. | sirve | La persona busca una raqueta de tenis y esta oferta es una raqueta de tenis. Cuesta $70.000 y el tope es $600.000. | confirmar estado: dice «Por revisar» / confirmar ciudad: la oferta está en Cali y la persona en Medellín |
| O023 | Raqueta de tenis. Raqueta de tenis. Artículo en estado bueno, disponible para entrega en Bogotá. Consulte detalles con el vendedor. | sirve | La persona busca una raqueta de tenis y esta oferta es una raqueta de tenis. Cuesta $220.000 y el tope es $600.000. | confirmar ciudad: la oferta está en Bogotá y la persona en Medellín |
| O041 | Raqueta de tenis. Raqueta de tenis. Artículo en estado por revisar, disponible para entrega en Bogotá. Consulte detalles con el vendedor. | sirve | La persona busca una raqueta de tenis y esta oferta es una raqueta de tenis. Cuesta $550.000 y el tope es $600.000. | confirmar estado: dice «Por revisar» / confirmar ciudad: la oferta está en Bogotá y la persona en Medellín |
