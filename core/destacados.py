"""Elige y justifica lo mejor de la semana, sin IA."""

from dataclasses import dataclass
from datetime import date, timedelta

from core.emparejar import Coincidencia, ResumenBusqueda, Revisiones, avisos_de_oferta
from core.lectura import Oferta, normalizar
from core.reglas import pendientes_de_oferta, pesos, posibles_duplicados

MAXIMO_DESTACADOS = 3
ORDEN_ESTADOS = ("nuevo", "excelente", "bueno")
FRASES_ESTADO = {"excelente": "está en excelente estado", "bueno": "está en buen estado"}

Semana = tuple[date, date]  # lunes y domingo


@dataclass
class Destacado:
    semana_inicio: date
    semana_fin: date
    puesto: int
    oferta: Oferta
    interesados_su_ciudad: int
    interesados_otra_ciudad: int
    justificacion: str
    avisos: list[str]


def semana_de(dia: date) -> Semana:
    lunes = dia - timedelta(days=dia.weekday())
    return lunes, lunes + timedelta(days=6)


def ultima_semana(ofertas: list[Oferta], hoy: date) -> Semana | None:
    """La última semana con ofertas, sin contar fechas futuras. None si no hay ninguna."""
    fechas = [o.fecha_publicacion for o in ofertas if o.fecha_publicacion and o.fecha_publicacion <= hoy]
    return semana_de(max(fechas)) if fechas else None


def _misma_ciudad(c: Coincidencia) -> bool:
    """Si falta una de las dos ciudades, no se afirma que sea la misma."""
    return bool(c.oferta.ciudad and c.busqueda.ciudad) and not c.otra_ciudad


def _justificar(oferta: Oferta, cerca: int, lejos: int, falta_ciudad: bool) -> str:
    cantidad = cerca or lejos
    if cerca:
        lugar = f"en {oferta.ciudad}"
    elif falta_ciudad:
        lugar = "de otra ciudad o sin ciudad anotada"
    else:
        lugar = "de otra ciudad" if cantidad == 1 else "de otras ciudades"
    personas = (f"1 persona {lugar} busca" if cantidad == 1 else f"{cantidad} personas {lugar} buscan")
    estado = FRASES_ESTADO.get(normalizar(oferta.estado), f"su estado es {oferta.estado.lower()}")
    return f"{personas} algo así, {estado} y cuesta {pesos(oferta.precio_cop)}."


def elegir_destacados(ofertas: list[Oferta], coincidencias: list[Coincidencia],
                      resumenes: list[ResumenBusqueda], revisiones: Revisiones,
                      semana: Semana) -> list[Destacado]:
    """Hasta 3 ofertas listas de la semana, solo si alguien las busca."""
    interesados: dict[str, list[Coincidencia]] = {}
    for c in coincidencias:  # aquí nunca hay ofertas bloqueadas ni sin revisar
        interesados.setdefault(c.oferta.oferta_id, []).append(c)

    competidoras = []
    for o in ofertas:
        propias = interesados.get(o.oferta_id)
        en_semana = o.fecha_publicacion and semana[0] <= o.fecha_publicacion <= semana[1]
        if propias and en_semana and not pendientes_de_oferta(o):
            cerca = sum(_misma_ciudad(c) for c in propias)
            competidoras.append((o, propias, cerca, len(propias) - cerca))

    def orden(competidora):
        o, _, cerca, lejos = competidora
        estado = normalizar(o.estado)
        lugar_estado = ORDEN_ESTADOS.index(estado) if estado in ORDEN_ESTADOS else len(ORDEN_ESTADOS)
        return -cerca, -lejos, lugar_estado, -o.fecha_publicacion.toordinal(), o.fila

    duplicados = posibles_duplicados(ofertas)
    incompletas = any(r.incompleto for r in resumenes)
    destacados = []
    for puesto, (o, propias, cerca, lejos) in enumerate(
            sorted(competidoras, key=orden)[:MAXIMO_DESTACADOS], start=1):
        avisos = avisos_de_oferta(o, revisiones.por_oferta[o.oferta_id], duplicados)
        if incompletas:
            avisos.append("Faltó evaluar algunas búsquedas: puede haber más personas interesadas")
        falta_ciudad = any(not c.oferta.ciudad or not c.busqueda.ciudad for c in propias)
        destacados.append(Destacado(*semana, puesto, o, cerca, lejos,
                                    _justificar(o, cerca, lejos, falta_ciudad), avisos))
    return destacados
