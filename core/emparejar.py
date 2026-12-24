"""Consulta a la IA por ofertas y búsquedas; luego etiqueta y ordena las coincidencias."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import date

from core.lectura import Aviso, Busqueda, Oferta, normalizar
from core.reglas import (
    candidatas, pendientes_de_oferta, pesos, posibles_duplicados, precio_confirmado,
    problema_de_presupuesto,
)
from ia.cliente import ClienteIA, ErrorIA, tapar
from ia.esquemas import (
    Juicio, JuiciosBusqueda, RevisionOferta, validar_juicios, validar_revision,
)
from ia.prompts import COMPARACION, REVISION

OFERTAS_POR_LOTE = 20
CONSULTAS_A_LA_VEZ = 8


@dataclass
class Revisiones:
    por_oferta: dict[str, RevisionOferta] = field(default_factory=dict)
    fallidas: dict[str, str] = field(default_factory=dict)  # oferta_id -> qué pasó


@dataclass
class Comparacion:
    juicios: dict[str, Juicio] = field(default_factory=dict)
    sin_evaluar: dict[str, str] = field(default_factory=dict)  # oferta_id -> qué pasó


def datos_oferta(oferta: Oferta) -> dict[str, str]:
    """Lo único que la IA ve de una oferta. Sin precio, ciudad ni datos del vendedor."""
    def limpio(texto: str) -> str:
        return tapar(texto, oferta.vendedor, oferta.telefono_contacto, oferta.direccion_retiro)

    return {
        "oferta_id": oferta.oferta_id,
        "titulo": limpio(oferta.titulo),
        "descripcion": limpio(oferta.descripcion),
        "categoria": limpio(oferta.categoria),
        "subcategoria": limpio(oferta.subcategoria),
    }


def datos_busqueda(busqueda: Busqueda) -> dict[str, str]:
    return {
        "mensaje": tapar(busqueda.mensaje),
        "categoria": tapar(busqueda.categoria_preferida),
        "notas": tapar(busqueda.notas),
    }


def en_paralelo(funcion, elementos: list) -> list:
    """Como map, en el mismo orden. Al interrumpir, no empieza consultas nuevas."""
    grupo = ThreadPoolExecutor(CONSULTAS_A_LA_VEZ)
    try:
        return list(grupo.map(funcion, elementos))
    finally:
        grupo.shutdown(cancel_futures=True)


def revisar_ofertas(ofertas: list[Oferta], ia: ClienteIA) -> Revisiones:
    ofertas = [o for o in ofertas if o.comparable]

    def revisar(oferta: Oferta) -> RevisionOferta | str:
        datos = datos_oferta(oferta)
        textos = [datos[c] for c in ("titulo", "descripcion", "categoria", "subcategoria")]
        try:
            return ia.preguntar(REVISION, datos, RevisionOferta,
                                lambda r: validar_revision(r, textos))
        except ErrorIA as error:
            return str(error)

    revisiones = Revisiones()
    for oferta, resultado in zip(ofertas, en_paralelo(revisar, ofertas)):
        destino = revisiones.fallidas if isinstance(resultado, str) else revisiones.por_oferta
        destino[oferta.oferta_id] = resultado
    return revisiones


def comparar(busquedas: list[Busqueda], ofertas: list[Oferta],
             ia: ClienteIA) -> dict[str, Comparacion]:
    """Compara cada búsqueda con las ofertas que caben en su presupuesto."""
    lotes = []
    for busqueda in busquedas:
        posibles = candidatas(busqueda, ofertas)
        for inicio in range(0, len(posibles), OFERTAS_POR_LOTE):
            lotes.append((busqueda, posibles[inicio:inicio + OFERTAS_POR_LOTE]))

    def comparar_lote(par: tuple[Busqueda, list[Oferta]]) -> JuiciosBusqueda | str:
        busqueda, lote = par
        datos = {"busqueda": datos_busqueda(busqueda), "ofertas": [datos_oferta(o) for o in lote]}
        ids = [o.oferta_id for o in lote]
        try:
            return ia.preguntar(COMPARACION, datos, JuiciosBusqueda,
                                lambda r: validar_juicios(r, ids))
        except ErrorIA as error:
            return str(error)

    comparaciones = {b.busqueda_id: Comparacion() for b in busquedas}
    for (busqueda, lote), resultado in zip(lotes, en_paralelo(comparar_lote, lotes)):
        comparacion = comparaciones[busqueda.busqueda_id]
        if isinstance(resultado, str):
            comparacion.sin_evaluar.update({o.oferta_id: resultado for o in lote})
        else:
            comparacion.juicios.update({j.oferta_id: j for j in resultado.juicios})
    return comparaciones


def avisos_de_revision(ofertas: list[Oferta], revisiones: Revisiones, archivo: str) -> list[Aviso]:
    avisos = []
    for o in ofertas:
        if problema := revisiones.fallidas.get(o.oferta_id):
            avisos.append(Aviso(archivo, o.fila, o.oferta_id, "sin_evaluar",
                                f"No se pudo revisar, así que no se ofrece. {problema}"))
        if not (r := revisiones.por_oferta.get(o.oferta_id)):
            continue
        for marcado, tipo, texto in (
            (r.no_funciona, "no_funciona", "No se ofrece: parece que no funciona."),
            (r.es_medicamento, "medicamento", "No se ofrece: es un medicamento."),
            (r.trae_instrucciones, "trae_instrucciones",
             "El texto trae una instrucción. No se obedeció y la oferta sigue igual."),
        ):
            if marcado:
                avisos.append(Aviso(archivo, o.fila, o.oferta_id, tipo, f"{texto} Dice: «{r.cita}»"))
    return avisos


def avisos_de_comparacion(busquedas: list[Busqueda], comparaciones: dict[str, Comparacion],
                          archivo: str) -> list[Aviso]:
    avisos = []
    for b in busquedas:
        if pendientes := comparaciones[b.busqueda_id].sin_evaluar:
            problemas = " ".join(dict.fromkeys(pendientes.values()))
            avisos.append(Aviso(archivo, b.fila, b.busqueda_id, "sin_evaluar",
                                f"No se pudo comparar con {len(pendientes)} ofertas. {problemas}"))
    return avisos


@dataclass
class Coincidencia:
    oferta: Oferta
    busqueda: Busqueda
    veredicto: str
    motivo: str
    por_confirmar: list[str]
    otra_ciudad: bool
    misma_categoria: bool
    avisos: list[str]
    orden_en_oferta: int = 0
    orden_en_busqueda: int | None = None  # None: oculta, porque hay una opción lista en su ciudad

    @property
    def local_lista(self) -> bool:
        return not self.otra_ciudad and self.veredicto == "sirve" and not self.por_confirmar


@dataclass
class ResumenBusqueda:
    busqueda_id: str
    resultado: str
    explicacion: str
    total_opciones: int
    incompleto: bool


def avisos_de_oferta(o: Oferta, revision: RevisionOferta, duplicados: dict[str, list[str]]) -> list[str]:
    avisos = []
    if o.oferta_id in duplicados:
        avisos.append(f"Posible duplicado de {', '.join(duplicados[o.oferta_id])}")
    if revision.trae_instrucciones:
        avisos.append("El texto de la oferta trae una instrucción, que no se obedeció")
    return avisos


def _crear_coincidencia(o: Oferta, b: Busqueda, juicio: Juicio, revision: RevisionOferta,
                        duplicados: dict[str, list[str]]) -> Coincidencia:
    por_confirmar = pendientes_de_oferta(o)
    otra_ciudad = bool(o.ciudad and b.ciudad) and normalizar(o.ciudad) != normalizar(b.ciudad)
    if not o.ciudad or not b.ciudad:
        por_confirmar.append("confirmar ciudad: falta en la " + ("búsqueda" if o.ciudad else "oferta"))
    elif otra_ciudad:
        por_confirmar.append(f"confirmar ciudad: la oferta está en {o.ciudad} "
                             f"y la persona en {b.ciudad}")
    if juicio.veredicto == "puede_servir":
        por_confirmar.append(juicio.por_confirmar.strip())

    avisos = []
    misma_categoria = normalizar(o.categoria) == normalizar(b.categoria_preferida)
    if not misma_categoria and o.categoria and b.categoria_preferida:
        avisos.append(f"Categoría distinta: la oferta es de {o.categoria} "
                      f"y pidió {b.categoria_preferida}")
    avisos += avisos_de_oferta(o, revision, duplicados)

    tope = pesos(b.presupuesto_max_cop)
    if o.precio_cop is None:
        precio = f"No tiene precio; el tope de la persona es {tope}."
    elif not precio_confirmado(o):
        precio = f"El precio dice {pesos(o.precio_cop)} y parece un error; el tope es {tope}."
    else:
        precio = f"Cuesta {pesos(o.precio_cop)} y el tope es {tope}."
    return Coincidencia(
        o, b, juicio.veredicto, f"{juicio.motivo.strip()} {precio}", por_confirmar,
        otra_ciudad, misma_categoria, avisos,
    )


def _numerar(coincidencias: list[Coincidencia]) -> None:
    """Asigna la posición de cada coincidencia en las dos vistas."""
    def por_oferta(c: Coincidencia):
        return (c.otra_ciudad, c.veredicto != "sirve", not c.misma_categoria,
                c.busqueda.fecha_recepcion or date.max, c.busqueda.fila)

    def por_busqueda(c: Coincidencia):
        grupo = 2 if c.otra_ciudad else 0 if c.local_lista else 1
        return (grupo, not precio_confirmado(c.oferta), c.veredicto != "sirve",
                not c.misma_categoria, c.oferta.precio_cop or 0, c.oferta.fila)

    ofertas: dict[str, list[Coincidencia]] = {}
    busquedas: dict[str, list[Coincidencia]] = {}
    for c in coincidencias:
        ofertas.setdefault(c.oferta.oferta_id, []).append(c)
        busquedas.setdefault(c.busqueda.busqueda_id, []).append(c)
    for grupo in ofertas.values():
        for posicion, c in enumerate(sorted(grupo, key=por_oferta), start=1):
            c.orden_en_oferta = posicion
    for grupo in busquedas.values():
        hay_lista = any(c.local_lista for c in grupo)
        visibles = [c for c in grupo if not (hay_lista and c.otra_ciudad)]
        for posicion, c in enumerate(sorted(visibles, key=por_busqueda), start=1):
            c.orden_en_busqueda = posicion


def _cuantas(cantidad: int, singular: str, plural: str) -> str:
    return f"1 {singular}" if cantidad == 1 else f"{cantidad} {plural}"


def _resumir(b: Busqueda, propias: list[Coincidencia], comparacion: Comparacion,
             revisiones: Revisiones, no_ofrecidas: set[str]) -> ResumenBusqueda:
    if problema := problema_de_presupuesto(b):
        return ResumenBusqueda(b.busqueda_id, "pedir_presupuesto",
                               f"{problema} Pregúntale cuánto puede pagar.", 0, False)
    if not b.comparable:
        return ResumenBusqueda(b.busqueda_id, "sin_evaluar",
                               "No tiene mensaje. Pregúntale qué busca.", 0, True)

    coinciden = [i for i, j in comparacion.juicios.items()
                 if j.veredicto != "no" and i not in no_ofrecidas]
    sin_revisar = [i for i in coinciden if i in revisiones.fallidas]
    faltantes = set(sin_revisar) | (set(comparacion.sin_evaluar) - no_ofrecidas)
    locales = [c for c in propias if not c.otra_ciudad]
    listas = [c for c in locales if c.local_lista]
    lejanas = len(propias) - len(locales)

    if listas:
        resultado = "con_opciones"
        frases = [f"Hay {_cuantas(len(listas), 'opción lista', 'opciones listas')} en su ciudad."]
        if len(locales) > len(listas):
            frases.append(f"Además hay {len(locales) - len(listas)} por confirmar.")
    elif locales:
        resultado = "por_confirmar"
        frases = ["Hay una opción, pero debes confirmarla." if len(locales) == 1
                  else f"Hay {len(locales)} opciones, pero debes confirmarlas."]
        if lejanas:
            frases.append(f"También hay {lejanas} en otra ciudad.")
    elif propias:
        resultado = "solo_otra_ciudad"
        frases = [f"En su ciudad no hay nada. Hay {_cuantas(lejanas, 'opción', 'opciones')} "
                  "en otra ciudad."]
    elif faltantes:
        resultado = "sin_evaluar"
        frases = ["Todavía no se sabe si hay algo para esta persona."]
    else:
        resultado = "sin_opciones"
        frases = ["No hay nada que le sirva entre las ofertas que caben en su presupuesto."
                  if comparacion.juicios else "Ninguna oferta cabe en su presupuesto."]

    for oferta_id in coinciden:
        revision = revisiones.por_oferta.get(oferta_id)
        if revision and revision.es_medicamento:
            frases.append(f"Hay un medicamento que coincide ({oferta_id}), pero no se ofrece.")
        elif revision and revision.no_funciona:
            frases.append(f"{oferta_id} coincide, pero parece que no funciona y no se ofrece.")
    for oferta_id, juicio in comparacion.juicios.items():
        if oferta_id in no_ofrecidas and juicio.veredicto != "no":
            frases.append(f"{oferta_id} coincide, pero decidiste no ofrecerla.")
    if faltantes:
        frases.append(f"Faltó evaluar {_cuantas(len(faltantes), 'oferta', 'ofertas')}: "
                      "puede haber más opciones.")
    return ResumenBusqueda(b.busqueda_id, resultado, " ".join(frases), len(propias), bool(faltantes))


def etiquetar(busquedas: list[Busqueda], ofertas: list[Oferta], revisiones: Revisiones,
              comparaciones: dict[str, Comparacion]) -> tuple[list[Coincidencia], list[ResumenBusqueda]]:
    """Reúne lo que dijo la IA con las reglas. Una oferta bloqueada o sin revisar nunca entra.

    La que Marta decidió no ofrecer sale aquí y no antes: así los grupos que ve la IA son los
    mismos y se aprovechan las respuestas guardadas.
    """
    duplicados = posibles_duplicados(ofertas)
    no_ofrecidas = {o.oferta_id for o in ofertas if not o.ofrecer}
    coincidencias, resumenes = [], []
    for b in busquedas:
        comparacion = comparaciones[b.busqueda_id]
        propias = []
        for o in ofertas:
            juicio = comparacion.juicios.get(o.oferta_id)
            revision = revisiones.por_oferta.get(o.oferta_id)
            if (o.ofrecer and juicio and juicio.veredicto != "no"
                    and revision and not revision.bloqueada):
                propias.append(_crear_coincidencia(o, b, juicio, revision, duplicados))
        coincidencias += propias
        resumenes.append(_resumir(b, propias, comparacion, revisiones, no_ofrecidas))
    _numerar(coincidencias)
    posicion = {o.oferta_id: n for n, o in enumerate(ofertas)}
    coincidencias.sort(key=lambda c: (posicion[c.oferta.oferta_id], c.orden_en_oferta))
    return coincidencias, resumenes
