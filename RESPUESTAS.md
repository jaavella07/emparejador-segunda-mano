# Respuestas

## 1. ¿Cómo funciona tu aplicación? ¿Qué partes resolviste con IA, cuáles sin IA y por qué?

Marta entrega dos archivos, uno de ofertas y otro de búsquedas. La aplicación los lee, descarta las ofertas que la persona no puede pagar y le pregunta a la IA cuáles de las que quedan le sirven y por qué. Después redacta las publicaciones y los mensajes, y elige los destacados de la semana. Todo queda como borrador: Marta lo corrige y aprueba en una pantalla, y la aplicación no publica ni envía nada.

- **Sin IA, con reglas fijas:** leer los archivos, descartar lo que supera el presupuesto, avisar si la oferta está en otra ciudad, detectar precios anómalos (la O010 dice $150) y posibles duplicados (O005 y O100), y no enviarle a la IA teléfonos, direcciones ni vendedores. Son reglas que tienen que cumplirse siempre, y un modelo de IA no lo garantiza; por eso lo hice sin IA.
- **Con IA:** entender lo que la persona quiere decir (un LLM que decide si una oferta le sirve, con una explicación), detectar contradicciones como la O004 ("Funciona perfectamente, solo que no prende") y redactar los textos con el estilo de Marta usando sus ejemplos. El precio, la ciudad y el cierre los pone el código, para que la IA no pueda cambiarlos.

Un límite: para procesar archivos nuevos o aplicar lo que Marta confirma, alguien debe ejecutar un comando en la terminal.

## 2. ¿Qué no estaba claro en lo que pidió Marta y cómo lo resolviste?

Trabajé con supuestos y los dejé en `DECISIONES.md`. Estos son los que más cambian el resultado:

- **Ciudad distinta.** Marta entrega en Bogotá, Medellín y Cali, pero no dice si puede llevar un artículo de una ciudad a otra. No descarto esas ofertas: bajan de prioridad, llevan el aviso "confirmar ciudad" y no tienen mensaje. Lo pregunté por correo el 23 de diciembre y, mientras tanto, trabajé con este supuesto, porque 8 búsquedas solo tienen opciones en otra ciudad. La B017, por ejemplo, pide patines en Cali y solo hay en Bogotá y Medellín.
- **"Lo mejor que llegó".** No dice mejor en qué. Lo tomé como lo que más personas buscan, en semanas de lunes a domingo. En la del 30 de noviembre quedó primero el escritorio O001, que buscan 3 personas.
- **Datos dudosos.** Marta llena el Excel a la carrera. Una oferta con precio menor de $5.000 (por ejemplo la O010, que dice $150) o con estado "Por revisar" (son 16) no se ofrece hasta que ella la confirme. Ofrecerla sin revisar puede terminar en vender un producto en mal estado.
- **Medicamentos.** Marta no dijo qué hacer con ellos. No los ofrezco, para proteger la salud del cliente. Por eso la B007, que busca uno para la alergia, no recibe la O009.

## 3. ¿Qué modelos usaste, por qué esos y cómo comprobaste que los resultados son correctos?

Usé OpenAI porque ya tenía una cuenta activa. `gpt-6-luna`, el económico, revisa las ofertas, las compara con las búsquedas y comprueba los textos; `gpt-6.1-terra` redacta. Juzgar son cientos de consultas sencillas, y redactar son pocos textos que va a leer un cliente. Preparar todo desde cero cuesta unos US$0,25. No usé embeddings porque, después del presupuesto, quedan unas 34 ofertas por búsqueda y el modelo puede leerlas todas.

- **Casos de referencia.** Son 28 respuestas sobre 10 búsquedas, y las 28 las resolví y validé yo, todo antes de ver resultados. La aplicación encontró las 10 ofertas que debía y descartó las 10 que no: 100 % de precisión y de recall. Es una muestra pequeña: las otras 30 búsquedas no tienen respuesta de referencia.
- **Pruebas automáticas.** Una confirma que ninguna oferta supera el presupuesto.
- **Textos.** El código comprueba el estado del producto y una segunda IA busca afirmaciones inventadas.
- **Mi revisión.** Leí la carpeta de resultados y recorrí las cinco pestañas de la pantalla. Al validar los casos apareció el fallo de la pregunta 4.

## 4. Cuenta algo que falló o que la IA te dio mal (código o prompt): qué pasaba, cómo lo notaste y qué cambiaste.

El código que generó Claude mostraba como listas las ofertas de otra ciudad. La B013 busca un archivador en Cali, y la O015, que está en Bogotá, salía como "sirve" y sin nada por confirmar. Ninguna de las 29 coincidencias de otra ciudad lo avisaba, y Marta podía ofrecer algo que quizá no puede entregar. Me di cuenta al validar los casos: no me quedó claro si Marta debía revisar la ciudad o si la aplicación daba por hecho que se podía enviar entre ciudades. Es la misma duda que envié por correo. La medición no lo mostraba: precisión y recall ya daban 100 %, porque las ofertas de otra ciudad no cuentan ahí. Durante la iteración de la spec 01 pedí agregar un aviso "confirmar ciudad: la oferta está en Bogotá y la persona en Cali". Ahora lo llevan las 29, y una prueba automática lo comprueba con la B013.

## 5. Explícale a Marta, sin palabras técnicas y con un ejemplo de sus datos, cómo decide tu aplicación que una oferta le sirve a quien busca algo, y cuándo se puede equivocar.

Básicamente la aplicación toma los dos archivos de Excel y hace lo que hoy ya haces, leer qué necesita cada persona y mirar qué tienes que le sirva. Por ejemplo, alguien te escribió: "Necesito una mesa donde mi hija pueda hacer las tareas del colegio", y puede pagar hasta $350.000. Primero aparta todo lo que cuesta más. Después lee lo que escribió cada vendedor y se fija en para qué sirve cada cosa, no solo en cómo se llama. Así encontró un escritorio de $280.000, "ideal para hacer tareas", aunque el vendedor nunca escribió "mesa". Te muestra el escritorio, la razón y el mensaje, y tú decides si se envía. Se puede equivocar cuando falta un dato. Te propone unos patines para una persona de Bogotá, pero ni ella ni el vendedor dijeron la talla. Tampoco conoce lo que no le hemos dicho ya sabe que no debe ofrecer medicamentos, pero si llega otra cosa que no quieras vender, te la va a proponer. Por eso, antes de aprobar, lee la razón y pregunta lo que falte.

## 6. ¿Qué cambiarías si Marta pasara de unas 100 ofertas a 10.000 al mes, en muchas más ciudades?

Hoy la IA lee todas las ofertas que caben en el presupuesto, unas 34 por búsqueda con los datos actuales. Con 10.000 serían unas 3.400: es lento y caro. Yo sugeriría lo siguiente:

- **Embeddings.** Guardaría las ofertas en una base de datos con sus vectores, por ejemplo PostgreSQL con pgvector. Filtro por presupuesto y ciudad, traigo las 20 o 30 más parecidas y la IA juzga solo esas. Así comparo más rápido, y el modelo sigue haciendo falta porque parecido no significa que sirva.
- **Ciudades.** Mostrar todo lo que está en otra ciudad sería ruido. Mostraría solo las ciudades entre las que Marta pueda entregar.
- **Solo lo nuevo.** Hoy cada ejecución recorre los dos archivos completos. Procesaría cada oferta al llegar.
- **La revisión de Marta.** Hoy hay 82 publicaciones por cada 100 ofertas; serían miles al mes. Prepararía primero las que ya tienen interesados, y nada saldría sin su aprobación.
- **Medición.** 10 búsquedas ya no bastarían. Revisaría una muestra cada semana, para saber si el filtro dejó fuera alguna oferta buena.