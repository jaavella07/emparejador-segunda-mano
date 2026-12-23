# Fallos

| Fecha | Qué pasaba | Cómo se notó | Qué se cambió |
|---|---|---|---|
| 23/12/2026 | Con `--solo`, una oferta bloqueada decía "mira los avisos", pero ese aviso no se mostraba. | Al leer la salida de `--solo B001` y revisar qué avisos se filtraban. | `cli.py` muestra también los avisos de las ofertas que coinciden. Se comprobó con B007 y O009. |
| 23/12/2026 | Los motivos mezclaban el trato: 21 de 58 le hablaban a Marta como si ella buscara el producto ("como el que buscas"). | Al leer los motivos de la primera ejecución completa. | El prompt de comparación (v2) pide hablar siempre de "la persona". Quedaron 0 de 58 con tuteo. Un veredicto cambió: B012 con O011 pasó de `sirve` a `puede_servir`. |
| 23/12/2026 | Una oferta de otra ciudad quedaba con `por_confirmar` vacío y parecía lista para ofrecer, por ejemplo O015 (Bogotá) para B013 (Cali). | Jorge preguntó por la ciudad al validar los casos. | `core/emparejar.py` agrega "confirmar ciudad: la oferta está en… y la persona en…". Los veredictos y el orden no cambian. |
