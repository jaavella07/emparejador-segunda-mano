"""Decide qué textos se redactan, los arma y los comprueba. La IA solo escribe las partes creativas."""

import hashlib
import re
from dataclasses import dataclass, field
from datetime import date

from pydantic import BaseModel

from core.emparejar import (
    Coincidencia, Comparacion, ResumenBusqueda, Revisiones, avisos_de_oferta, datos_busqueda,
    datos_oferta, en_paralelo,
)
from core.lectura import Aviso, Busqueda, Oferta, normalizar
from core.reglas import montos_del_mensaje, pendientes_de_oferta, pesos, posibles_duplicados
from ia.cliente import ClienteIA, ErrorIA, tapar
from ia.esquemas import (
    Comprobacion, PartesMensaje, PartesPublicacion, PartesSinOpciones, RespuestaInvalida,
    validar_comprobacion,
)
from ia.prompts import (
    COMPROBACION, ESTILOS_GANCHO, REDACCION_MENSAJE, REDACCION_PUBLICACION, REDACCION_SIN_OPCIONES,
)

DIAS_PARA_HACE_UNOS_DIAS = 2
HASHTAG = "#DeSegundaPeroDePrimera"
PIDE_MEDICAMENTO = "Pide un medicamento, y la tienda no los ofrece."

_POR_TIPO = {
    "publicacion": (REDACCION_PUBLICACION, PartesPublicacion),
    "mensaje": (REDACCION_MENSAJE, PartesMensaje),
    "sin_opciones": (REDACCION_SIN_OPCIONES, PartesSinOpciones),
}
_NUMEROS = {palabra: str(n) for n, palabra in enumerate(
    "dos tres cuatro cinco seis siete ocho nueve diez once doce trece catorce quince dieciseis "
    "diecisiete dieciocho diecinueve veinte".split(), start=2)}
_PROMESAS = re.compile(
    r"\bgarant\w*|\b(?:prob|comprob|revis|verific|inspeccion|teste|cheque)"
    r"(?:amos|aremos|aron|ad[oa]s?|o|e)\b")

# Lo que contradice cada estado del CSV. La segunda IA no lo nota: «bueno» suena parecido a «excelente».
_OTRO_ESTADO = {
    "nuevo": re.compile(r"\b(?:buen|excelente) estado\b"),
    "excelente": re.compile(r"\bbuen estado\b|\bestan? nuev[oa]s?\b"),
    "bueno": re.compile(r"\bexcelente estado\b|\bestan? nuev[oa]s?\b"),
}


@dataclass
class Encargo:
    """Un texto por redactar."""
    tipo: str
    oferta: Oferta | None = None
    busqueda: Busqueda | None = None
    avisos: list[str] = field(default_factory=list)

    @property
    def borrador_id(self) -> str:
        ids = [self.oferta and self.oferta.oferta_id, self.busqueda and self.busqueda.busqueda_id]
        return "-".join([self.tipo, *filter(None, ids)])


@dataclass
class Borrador:
    encargo: Encargo
    texto: str


@dataclass
class SinBorrador:
    encargo: Encargo
    motivo: str


def _lista(ids: list[str]) -> str:
    return ids[0] if len(ids) == 1 else f"{', '.join(ids[:-1])} y {ids[-1]}"


def por_redactar(ofertas: list[Oferta], busquedas: list[Busqueda], coincidencias: list[Coincidencia],
                 resumenes: list[ResumenBusqueda], revisiones: Revisiones,
                 comparaciones: dict[str, Comparacion]) -> tuple[list[Encargo], list[SinBorrador]]:
    """Los textos que se pueden redactar y los que se descartan sin preguntarle a la IA."""
    duplicados = posibles_duplicados(ofertas)
    encargos, descartados = [], []
    for o in ofertas:
        revision = revisiones.por_oferta.get(o.oferta_id)
        if not o.ofrecer or not revision or revision.bloqueada or pendientes_de_oferta(o):
            continue
        encargo = Encargo("publicacion", o, avisos=avisos_de_oferta(o, revision, duplicados))
        if o.ciudad:
            encargos.append(encargo)
        else:
            descartados.append(SinBorrador(encargo, "Falta la ciudad de la oferta."))

    listas = [c for c in coincidencias if c.local_lista]
    for c in listas:
        personas = [x.busqueda.busqueda_id for x in listas if x.oferta is c.oferta and x is not c]
        productos = [x.oferta.oferta_id for x in listas if x.busqueda is c.busqueda and x is not c]
        avisos = list(c.avisos)
        if personas:
            avisos.append(f"Este producto también le sirve a {_lista(personas)}: "
                          "ofrécelo a una persona a la vez")
        if productos:
            avisos.append(f"A esta persona también le sirve {_lista(productos)}: "
                          "no le escribas dos veces")
        encargos.append(Encargo("mensaje", c.oferta, c.busqueda, avisos))

    por_id = {b.busqueda_id: b for b in busquedas}
    medicamentos = {i for i, r in revisiones.por_oferta.items() if r.es_medicamento}
    for r in resumenes:
        if r.resultado != "sin_opciones" or r.incompleto:
            continue
        encargo = Encargo("sin_opciones", busqueda=por_id[r.busqueda_id])
        juicios = comparaciones[r.busqueda_id].juicios
        if any(j.veredicto != "no" and i in medicamentos for i, j in juicios.items()):
            descartados.append(SinBorrador(encargo, PIDE_MEDICAMENTO))
        else:
            encargos.append(encargo)
    return encargos, descartados


# --- Armar el texto ---

def _limpio(texto: str) -> str:
    return " ".join(texto.split())


def _dentro_de_frase(texto: str) -> str:
    return _limpio(texto).rstrip(" .,;")


def armar(encargo: Encargo, partes: BaseModel, hoy: date) -> str:
    """Pone alrededor de las partes de la IA todo lo que es fijo o sale del CSV."""
    o, b, pronombre = encargo.oferta, encargo.busqueda, partes.pronombre
    plural = pronombre.endswith("s")
    if encargo.tipo == "publicacion":
        return (f"{_limpio(partes.gancho)}\n{_limpio(partes.descripcion)}\n"
                f"💰 {pesos(o.precio_cop)}\n📍 Entrega en {o.ciudad}\n"
                f"¿{pronombre.capitalize()} quieres? Escríbenos por DM y te {pronombre} "
                f"apartamos 24 horas.\n{HASHTAG}")

    buscaba = _dentro_de_frase(partes.buscaba)
    if encargo.tipo == "mensaje":
        recibida, publicada = b.fecha_recepcion, o.fecha_publicacion
        hace_dias = recibida and (hoy - recibida).days >= DIAS_PARA_HACE_UNOS_DIAS
        contaste = "Hace unos días nos contaste" if hace_dias else "Nos contaste"
        if recibida and publicada and publicada >= recibida:
            llego = "Nos llegaron" if plural else "Nos llegó"
        else:
            llego = "Tenemos"
        return (f"¡Hola! Te escribe Marta 👋 {contaste} que buscabas {buscaba}. "
                f"{llego} {_dentro_de_frase(partes.producto)}, por {pesos(o.precio_cop)}, "
                f"para entregar en {o.ciudad}. ¿Te {pronombre} aparto 24 horas mientras lo piensas?")

    ha, ajuste, llegue = (("han", "ajusten", "lleguen") if plural else ("ha", "ajuste", "llegue"))
    uno = {"lo": "uno", "la": "una", "los": "unos", "las": "unas"}[pronombre]
    return (f"¡Hola! Te escribe Marta 👋 Todavía no nos {ha} llegado {buscaba} que se {ajuste} "
            f"a tu presupuesto, pero te tengo en la lista y te escribo apenas {llegue} {uno}. "
            "¡Gracias por la paciencia!")


# --- Comprobar las partes ---

def fuente_de(encargo: Encargo) -> dict[str, dict[str, str]]:
    """Lo único que la IA ve, y lo único que respalda el texto."""
    fuente = {}
    if o := encargo.oferta:
        datos = datos_oferta(o)
        del datos["oferta_id"]
        datos["estado"] = tapar(o.estado, o.vendedor, o.telefono_contacto, o.direccion_retiro)
        fuente["oferta"] = datos
    if encargo.busqueda:
        fuente["busqueda"] = datos_busqueda(encargo.busqueda)
    return fuente


def _textos(partes: BaseModel) -> dict[str, str]:
    """Las partes que son texto libre."""
    return {k: v for k, v in partes.model_dump().items() if isinstance(v, str) and k != "pronombre"}


def _numeros(texto: str) -> set[str]:
    texto = normalizar(texto)
    return (set(re.findall(r"\d+(?:[.,]\d+)*", texto))
            | {_NUMEROS[p] for p in re.findall(r"[a-z]+", texto) if p in _NUMEROS})


def validar_partes(encargo: Encargo, partes: BaseModel, fuente: dict) -> None:
    if getattr(partes, "pide_medicamento", False):
        return  # no se va a usar
    textos = _textos(partes)
    if vacias := [k for k, v in textos.items() if not _dentro_de_frase(v)]:
        raise RespuestaInvalida(f"dejó vacía la parte «{vacias[0]}»")
    texto = " \n ".join(textos.values())
    simple = normalizar(texto)
    o = encargo.oferta
    datos_vendedor = (o.vendedor, o.telefono_contacto, o.direccion_retiro) if o else ()
    if "dato oculto" in simple or tapar(texto, *datos_vendedor) != texto:
        raise RespuestaInvalida("escribió datos personales")
    if "$" in texto or "#" in texto:
        raise RespuestaInvalida("escribió un precio o un hashtag")
    ciudad = normalizar((o or encargo.busqueda).ciudad)
    if ciudad and re.search(rf"\b{re.escape(ciudad)}\b", simple):
        raise RespuestaInvalida("mencionó la ciudad")
    respaldo = " ".join(valor for datos in fuente.values() for valor in datos.values())
    if ajenos := _numeros(texto) - _numeros(respaldo):
        raise RespuestaInvalida(f"escribió un número que no está en los datos ({sorted(ajenos)[0]})")
    if promesa := _PROMESAS.search(simple):
        raise RespuestaInvalida(f"habló de garantía o de haber probado el producto («{promesa[0]}»)")
    otro_estado = _OTRO_ESTADO.get(normalizar(o.estado)) if o else None
    if otro_estado and (dicho := otro_estado.search(simple)):
        raise RespuestaInvalida(f"escribió «{dicho[0]}» y el estado es «{o.estado}»")
    if o and o.estado_de_marta and "por revisar" in simple:  # la descripción original aún lo dice
        raise RespuestaInvalida(f"escribió «por revisar» y Marta confirmó el estado «{o.estado}»")


def revisar_al_aprobar(texto: str, oferta: Oferta | None) -> list[str]:
    """Lo que Marta debería mirar antes de aprobar. Ella decide si lo aprueba igual."""
    simple, avisos = normalizar(texto), []
    if oferta:
        montos = montos_del_mensaje(texto)
        if otros := [m for m in montos if m != oferta.precio_cop]:
            avisos.append(f"El texto dice {pesos(otros[0])} y la oferta cuesta {pesos(oferta.precio_cop)}.")
        elif not montos:
            avisos.append(f"El texto no dice el precio, que es {pesos(oferta.precio_cop)}.")
        if not re.search(rf"\b{re.escape(normalizar(oferta.ciudad))}\b", simple):
            avisos.append(f"El texto no dice la ciudad, que es {oferta.ciudad}.")
    # El saludo de Marta no es un dato del vendedor, aunque tengan el mismo nombre.
    sin_saludo = texto.replace("Te escribe Marta", "")
    datos_vendedor = (oferta.vendedor, oferta.telefono_contacto, oferta.direccion_retiro) if oferta else ()
    if tapar(sin_saludo, *datos_vendedor) != sin_saludo:
        avisos.append("El texto tiene un teléfono, una dirección o el nombre del vendedor.")
    promesas = [p[0] for p in _PROMESAS.finditer(simple)]
    if dichas := [p for p in promesas if p.startswith("garant")]:
        avisos.append(f"El texto habla de garantía («{dichas[0]}»), y la oferta no dice nada de eso.")
    if not oferta:
        return avisos
    if dichas := [p for p in promesas if not p.startswith("garant")]:
        avisos.append(f"El texto dice «{dichas[0]}»: parece que la tienda probó o revisó el producto.")
    otro_estado = _OTRO_ESTADO.get(normalizar(oferta.estado))
    dicho = (otro_estado and otro_estado.search(simple)) or (
        oferta.estado_de_marta and re.search("por revisar", simple))
    if dicho:
        avisos.append(f"El texto dice «{dicho[0]}» y el estado de la oferta es «{oferta.estado}».")
    return avisos


def estilo_gancho(oferta: Oferta) -> str:
    """Depende solo del ID: agregar otras ofertas no cambia el texto de esta."""
    numero = int(hashlib.sha256(oferta.oferta_id.encode()).hexdigest(), 16)
    return ESTILOS_GANCHO[numero % len(ESTILOS_GANCHO)]


def _redactar_uno(encargo: Encargo, ejemplos: str, ia: ClienteIA, modelo: str,
                  hoy: date) -> Borrador | SinBorrador:
    prompt, esquema = _POR_TIPO[encargo.tipo]
    fuente = fuente_de(encargo)
    datos = {"ejemplos_de_marta": ejemplos, **fuente}
    if encargo.tipo == "publicacion":
        datos["estilo_gancho"] = estilo_gancho(encargo.oferta)
    try:
        for _ in range(2):  # el texto y, si la segunda IA señala algo, una sola reescritura
            partes = ia.preguntar(prompt, datos, esquema,
                                  lambda p: validar_partes(encargo, p, fuente), modelo)
            if getattr(partes, "pide_medicamento", False):
                return SinBorrador(encargo, PIDE_MEDICAMENTO)
            textos = _textos(partes)
            senaladas = ia.preguntar(
                COMPROBACION, {"fuente": fuente, "borrador": textos}, Comprobacion,
                lambda c: validar_comprobacion(c, list(textos.values()))).sin_respaldo
            if not senaladas:
                return Borrador(encargo, armar(encargo, partes, hoy))
            datos["correccion"] = {"texto_anterior": textos, "frases_sin_respaldo": senaladas}
    except ErrorIA as error:
        return SinBorrador(encargo, str(error))
    frases = ", ".join(f"«{_limpio(f)}»" for f in senaladas)
    return SinBorrador(encargo, f"La IA escribió algo que no está en los datos: {frases}.")


def redactar(encargos: list[Encargo], ejemplos: str, ia: ClienteIA, modelo: str,
             hoy: date) -> tuple[list[Borrador], list[SinBorrador]]:
    """Redacta y comprueba cada texto. Un fallo en uno no afecta a los demás."""
    ejemplos = tapar("\n".join(ejemplos.splitlines()).strip())  # igual con saltos de Windows o Linux
    resultados = en_paralelo(lambda e: _redactar_uno(e, ejemplos, ia, modelo, hoy), encargos)
    return ([r for r in resultados if isinstance(r, Borrador)],
            [r for r in resultados if isinstance(r, SinBorrador)])


def avisos_sin_borrador(faltantes: list[SinBorrador], archivo_ofertas: str,
                        archivo_busquedas: str) -> list[Aviso]:
    avisos = []
    for f in faltantes:
        o, b = f.encargo.oferta, f.encargo.busqueda
        if f.encargo.tipo == "publicacion":
            archivo, fila, id, que = archivo_ofertas, o.fila, o.oferta_id, "la publicación"
        else:
            archivo, fila, id = archivo_busquedas, b.fila, b.busqueda_id
            que = f"el mensaje sobre {o.oferta_id}" if o else "el mensaje «todavía no hay nada»"
        avisos.append(Aviso(archivo, fila, id, "sin_borrador", f"No se redactó {que}. {f.motivo}"))
    return avisos
