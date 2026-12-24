"""Reglas que se deciden con código, antes de preguntarle a la IA."""

import re
from itertools import combinations

from core.lectura import Aviso, Busqueda, Oferta, leer_monto, normalizar

PRECIO_MINIMO_CREIBLE = 5_000
DIFERENCIA_MAXIMA_DUPLICADO = 0.10

_NUMERO = r"\d+(?:[.,]\d+)*"
_MILLONES = re.compile(
    rf"\b(?P<cantidad>{_NUMERO}|un|medio)\s*millon(?:es)?\b"
    rf"(?:\s+(?:y\s+)?(?:(?P<miles>\d{{1,3}})\s*mil\b|(?P<medio>medio)\b))?"
)
_MILES = re.compile(rf"(?P<cantidad>{_NUMERO})\s*mil\b")
_PESOS = re.compile(rf"\$\s*(?P<con_signo>{_NUMERO})|(?P<con_palabra>{_NUMERO})\s*(?:pesos|cop)\b")


def pesos(monto: int) -> str:
    return "$" + f"{monto:,}".replace(",", ".")


def montos_del_mensaje(mensaje: str) -> list[int]:
    """Montos en pesos escritos en el mensaje: «200 mil», «$200.000», «1 millón».

    Un número suelto («24 pulgadas», «8 GB») no es un monto.
    """
    texto = normalizar(mensaje)
    montos = []

    def millones(m: re.Match) -> str:
        cantidad = {"un": 1.0, "medio": 0.5}.get(m["cantidad"])
        if cantidad is None:
            try:
                cantidad = float(m["cantidad"].replace(",", "."))
            except ValueError:
                return " "
        extra = int(m["miles"] or 0) * 1_000 + (500_000 if m["medio"] else 0)
        montos.append(round(cantidad * 1_000_000) + extra)
        return " "

    def miles(m: re.Match) -> str:
        if (cantidad := leer_monto(m["cantidad"])) is not None:
            montos.append(cantidad * 1_000)
        return " "

    # Cada monto encontrado se borra del texto para no contarlo dos veces.
    texto = _MILLONES.sub(millones, texto)
    texto = _MILES.sub(miles, texto)
    for m in _PESOS.finditer(texto):
        if (monto := leer_monto(m["con_signo"] or m["con_palabra"])) is not None:
            montos.append(monto)
    return montos


def problema_de_presupuesto(busqueda: Busqueda) -> str | None:
    """Por qué hay que pedirle el presupuesto a la persona. None si está claro."""
    tope = busqueda.presupuesto_max_cop
    if not tope:
        return "No hay un presupuesto claro."
    montos = montos_del_mensaje(busqueda.mensaje)
    if montos and tope not in montos:
        escritos = " y ".join(pesos(monto) for monto in montos)
        return f"El mensaje dice {escritos}, pero el presupuesto registrado es {pesos(tope)}."
    return None


def cabe_en_presupuesto(oferta: Oferta, busqueda: Busqueda) -> bool:
    """Una oferta sin precio cabe, pero queda por confirmar."""
    if problema_de_presupuesto(busqueda):
        return False
    return oferta.precio_cop is None or oferta.precio_cop <= busqueda.presupuesto_max_cop


def candidatas(busqueda: Busqueda, ofertas: list[Oferta]) -> list[Oferta]:
    """Ofertas que se le pueden preguntar a la IA para esta búsqueda."""
    if not busqueda.comparable:
        return []
    return [o for o in ofertas if o.comparable and cabe_en_presupuesto(o, busqueda)]


def precio_confirmado(oferta: Oferta) -> bool:
    return oferta.precio_cop is not None and (
        oferta.precio_de_marta or oferta.precio_cop >= PRECIO_MINIMO_CREIBLE)


def pendientes_de_oferta(oferta: Oferta) -> list[str]:
    """Lo que Marta debe confirmar de la oferta antes de ofrecerla."""
    pendientes = []
    if oferta.precio_cop is None:
        pendientes.append("confirmar precio: no tiene")
    elif not precio_confirmado(oferta):
        pendientes.append(f"confirmar precio: dice {pesos(oferta.precio_cop)}")
    if not oferta.estado:
        pendientes.append("confirmar estado: no tiene")
    elif normalizar(oferta.estado) == "por revisar":
        pendientes.append("confirmar estado: dice «Por revisar»")
    return pendientes


def _telefono(texto: str) -> str:
    """Los últimos 10 dígitos, para que «+57 311…» y «311…» sean iguales."""
    texto = re.sub(r"\.0$", "", texto)
    if not re.fullmatch(r"[\d\s+().-]+", texto):
        return ""
    digitos = re.sub(r"\D", "", texto)
    return digitos[-10:] if len(digitos) >= 7 else ""


def posibles_duplicados(ofertas: list[Oferta]) -> dict[str, list[str]]:
    """Mismo teléfono, misma categoría y precios que difieren hasta 10 %."""
    duplicados: dict[str, list[str]] = {}
    for a, b in combinations(ofertas, 2):
        telefono, categoria = _telefono(a.telefono_contacto), normalizar(a.categoria)
        if not telefono or not categoria or not (precio_confirmado(a) and precio_confirmado(b)):
            continue
        if telefono != _telefono(b.telefono_contacto) or categoria != normalizar(b.categoria):
            continue
        mayor = max(a.precio_cop, b.precio_cop)
        if abs(a.precio_cop - b.precio_cop) <= mayor * DIFERENCIA_MAXIMA_DUPLICADO:
            duplicados.setdefault(a.oferta_id, []).append(b.oferta_id)
            duplicados.setdefault(b.oferta_id, []).append(a.oferta_id)
    return duplicados


def avisos_de_reglas(
    ofertas: list[Oferta], busquedas: list[Busqueda], archivo_ofertas: str, archivo_busquedas: str
) -> list[Aviso]:
    avisos = []
    duplicados = posibles_duplicados(ofertas)
    for o in ofertas:
        for pendiente in pendientes_de_oferta(o) if o.ofrecer else []:
            avisos.append(Aviso(archivo_ofertas, o.fila, o.oferta_id, "por_confirmar",
                                pendiente[0].upper() + pendiente[1:] + "."))
        if o.oferta_id in duplicados:
            avisos.append(Aviso(archivo_ofertas, o.fila, o.oferta_id, "posible_duplicado",
                                f"Se parece a {', '.join(duplicados[o.oferta_id])}: mismo teléfono, "
                                "misma categoría y precio casi igual."))
    for b in busquedas:
        if problema := problema_de_presupuesto(b):
            avisos.append(Aviso(archivo_busquedas, b.fila, b.busqueda_id, "pedir_presupuesto",
                                f"{problema} Hay que preguntarle a la persona."))
    return avisos
