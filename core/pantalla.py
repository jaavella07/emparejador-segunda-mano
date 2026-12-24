"""Reúne lo que muestra cada pestaña de la pantalla de Marta. Sin Streamlit y sin IA."""

import csv
import io
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

from core.destacados import Semana, semanas_con_ofertas
from core.estado import (
    BORRADOR, Confirmacion, DatosTexto, Situacion, TextoGuardado, confirmacion_de, con_lo_confirmado,
    leer_confirmaciones, leer_textos, resumen_confirmacion, situacion,
)
from core.lectura import (
    Busqueda, ErrorDeArchivo, Oferta, huella, leer_busquedas, leer_ejecucion, leer_ofertas, leer_texto,
)
from core.reglas import pendientes_de_oferta, pesos
from core.resultados import COLUMNAS

RAIZ = Path(__file__).parent.parent
RUTA_RESULTADOS = RAIZ / "resultados"
RUTA_ESTADO = RAIZ / "estado"

SIN_RESULTADOS = ("Todavía no hay resultados preparados. En el archivo README.md está cómo "
                  "prepararlos, en la parte «Cómo ejecutarla».")
CSV_CAMBIADOS = ("Los archivos de ofertas o de búsquedas cambiaron después de preparar los textos. "
                 "Puedes leer, pero no corregir, aprobar ni copiar hasta que se preparen de nuevo.")
RESPUESTA_SIN_APLICAR = ("Cambiaste tu respuesta sobre esta oferta. No se puede aprobar ni copiar "
                         "hasta que se preparen los textos de nuevo.")

TITULOS_AVISOS = {
    "por_confirmar": "Datos por confirmar",
    "confirmacion_no_aplicada": "Respuestas tuyas que ya no valen, porque la oferta cambió",
    "no_ofrecer": "Ofertas que decidiste no ofrecer",
    "no_funciona": "Ofertas que parecen no funcionar",
    "medicamento": "Medicamentos",
    "posible_duplicado": "Ofertas que parecen repetidas",
    "trae_instrucciones": "Ofertas con un texto extraño",
    "pedir_presupuesto": "Personas a las que hay que preguntarles el presupuesto",
    "sin_borrador": "Textos que no se prepararon",
    "sin_evaluar": "Ofertas o búsquedas que faltó revisar",
    "sin_precio": "Ofertas sin precio claro",
    "sin_presupuesto": "Personas sin presupuesto claro",
    "sin_texto": "Filas sin descripción de lo que se vende o se busca",
    "dato_vacio": "Datos vacíos",
    "fecha_invalida": "Fechas que no se entienden",
    "fecha_futura": "Fechas que todavía no llegan",
    "fila_danada": "Filas dañadas que no se usaron",
    "sin_id": "Filas sin código que no se usaron",
    "id_repetido": "Códigos repetidos",
}
NO_SE_OFRECE = ("no_funciona", "medicamento")  # aunque Marta confirme el precio o el estado
_NOMBRES_COLUMNAS = {
    "oferta_id": "código", "busqueda_id": "código", "precio_cop": "precio", "titulo": "título",
    "descripcion": "descripción", "categoria": "categoría", "subcategoria": "subcategoría",
    "fecha_publicacion": "fecha", "fecha_recepcion": "fecha", "telefono_contacto": "teléfono",
    "direccion_retiro": "dirección", "categoria_preferida": "categoría",
    "presupuesto_max_cop": "presupuesto",
}
_TECNICO = ("OpenAI", ".env", "clave", "formato", "respuesta de la IA")
NOMBRES_DATOS = {"titulo": "título", "descripcion": "descripción", "estado_oferta": "estado",
                 "precio_cop": "precio", "ciudad": "ciudad", "notas": "notas de la persona"}


@dataclass
class Texto:
    borrador_id: str
    tipo: str
    propuesta: str
    avisos: list[str]
    datos: DatosTexto
    oferta: Oferta | None
    situacion: Situacion
    bloqueo: str = ""  # por qué no se puede aprobar ni copiar ahora

    @property
    def estado(self) -> str:
        return self.situacion.estado

    @property
    def actual(self) -> str:
        return self.situacion.guardado.texto if self.situacion.guardado else self.propuesta

    @property
    def datos_al_corregir(self) -> DatosTexto:
        """Corregir no borra el aviso de lo que cambió: eso solo lo hace aprobar."""
        s = self.situacion
        return s.guardado.datos if s.cambios else self.datos

    @property
    def cambios(self) -> list[str]:
        """«precio: antes $280.000, ahora $250.000»."""
        def leer(dato, valor):
            if valor in (None, ""):
                return "vacío"
            return pesos(valor) if dato == "precio_cop" else f"«{valor}»"
        return [f"{NOMBRES_DATOS[k]}: antes {leer(k, antes)}, ahora {leer(k, ahora)}"
                for k, (antes, ahora) in self.situacion.cambios.items()]


@dataclass
class Pareja:
    """Una oferta que le puede servir a una persona, vista desde cualquiera de los dos lados."""
    oferta_id: str
    oferta_titulo: str
    oferta_ciudad: str
    precio: str
    busqueda_id: str
    mensaje: str
    busqueda_ciudad: str
    tope: str
    motivo: str
    por_confirmar: list[str]
    avisos: list[str]
    otra_ciudad: bool
    orden_en_oferta: int
    orden_en_busqueda: int  # 0: no se muestra en Personas, porque hay una opción lista en su ciudad
    sin_mensaje: str = ""


@dataclass
class VistaOferta:
    oferta: Oferta
    personas: list[Pareja]
    textos: list[Texto]
    avisos: list[str]

    @property
    def por_aprobar(self) -> int:
        return sum(t.estado == BORRADOR for t in self.textos)


@dataclass
class VistaPersona:
    busqueda: Busqueda
    explicacion: str
    opciones: list[Pareja]
    texto: Texto | None  # el mensaje «todavía no hay nada»


@dataclass
class VistaDestacado:
    puesto: int
    oferta_id: str
    titulo: str
    justificacion: str
    avisos: list[str]
    publicacion: Texto | None


@dataclass
class VistaPorConfirmar:
    oferta: Oferta  # la del CSV, sin nada confirmado encima
    falta_precio: bool
    falta_estado: bool
    interesados: int
    respuesta: Confirmacion | None
    sin_aplicar: bool
    otros_motivos: list[str]


@dataclass
class Pantalla:
    ofertas: list[VistaOferta]
    personas: list[VistaPersona]
    semanas: list[Semana]
    destacados: dict[date, list[VistaDestacado]]  # por el lunes de su semana
    por_confirmar: list[VistaPorConfirmar]
    avisos: dict[str, list[str]]  # título del grupo -> avisos
    ya_no_aplican: list[TextoGuardado]
    csv_cambiados: bool
    preparados: datetime


# --- Leer resultados/ ---

def _tabla(carpeta: Path, nombre: str) -> list[dict[str, str]]:
    try:
        texto = leer_texto(carpeta / nombre)
    except ErrorDeArchivo:
        raise ErrorDeArchivo(SIN_RESULTADOS) from None
    # Git puede cambiar los saltos de línea que hay dentro de un texto.
    lector = csv.DictReader(io.StringIO(texto.replace("\r\n", "\n"), newline=""), delimiter=";")
    if not set(COLUMNAS[nombre]) <= set(lector.fieldnames or []):
        raise ErrorDeArchivo(SIN_RESULTADOS)
    return [{k: _sin_apostrofo(v or "") for k, v in fila.items() if k} for fila in lector]


def _sin_apostrofo(valor: str) -> str:
    """Quita el que se agrega para que Excel no ejecute un texto como fórmula."""
    return valor[1:] if valor[:1] == "'" and valor[1:2] in tuple("=+-@") else valor


def _partes(celda: str) -> list[str]:
    return [p for p in celda.split(" | ") if p]


def _monto(celda: str, vacio: str) -> str:
    return pesos(int(celda)) if celda else vacio


def _para_marta(aviso: dict) -> str:
    """El detalle de un aviso, sin nombres de columnas ni problemas técnicos."""
    detalle = aviso["detalle"]
    if aviso["tipo"] == "dato_vacio":
        for columna, nombre in _NOMBRES_COLUMNAS.items():
            detalle = detalle.replace(f" {columna},", f" {nombre},").replace(f" {columna}.", f" {nombre}.")
    if aviso["tipo"] in ("sin_borrador", "sin_evaluar"):
        que, _, motivo = detalle.partition(". ")
        if any(palabra in motivo for palabra in _TECNICO):
            detalle = f"{que}. Se intentará otra vez cuando se preparen los textos de nuevo."
    return detalle


def _pareja(fila: dict, avisos: list[dict]) -> Pareja:
    sin_mensaje = [_para_marta(a) for a in avisos if a["tipo"] == "sin_borrador"
                   and a["id"] == fila["busqueda_id"] and f"sobre {fila['oferta_id']}." in a["detalle"]]
    return Pareja(
        fila["oferta_id"], fila["oferta_titulo"], fila["oferta_ciudad"],
        _monto(fila["precio_cop"], "sin precio"), fila["busqueda_id"], fila["mensaje"],
        fila["busqueda_ciudad"], _monto(fila["presupuesto_max_cop"], "sin presupuesto"), fila["motivo"],
        _partes(fila["por_confirmar"]), _partes(fila["avisos"]), fila["otra_ciudad"] == "sí",
        int(fila["orden_en_oferta"]), int(fila["orden_en_busqueda"] or 0), " ".join(sin_mensaje))


# --- Armar las vistas ---

def datos_de(oferta: Oferta | None, busqueda: Busqueda | None) -> DatosTexto:
    datos = {}
    if oferta:
        datos |= dict(titulo=oferta.titulo, descripcion=oferta.descripcion, estado_oferta=oferta.estado,
                      precio_cop=oferta.precio_cop, ciudad=oferta.ciudad)
    if busqueda:
        datos |= dict(mensaje=busqueda.mensaje, notas=busqueda.notas)
    return DatosTexto(**datos)


def _recientes_primero(vistas: list, fecha) -> list:
    return sorted(vistas, key=lambda v: -(fecha(v) or date.min).toordinal())


def _ruta(texto: str) -> Path:
    return RAIZ / texto  # si es absoluta, queda igual


def _avisos_de_oferta(oferta: Oferta, avisos: list[dict]) -> list[str]:
    return [_para_marta(a) for a in avisos if a["id"] == oferta.oferta_id]


def cargar(resultados: Path, estado: Path) -> Pantalla:
    """Lee todo de nuevo. Lanza ErrorDeArchivo, con una frase para Marta, si algo no se puede usar."""
    ejecucion = leer_ejecucion(resultados)
    if not ejecucion:
        raise ErrorDeArchivo(SIN_RESULTADOS)
    parejas_csv = _tabla(resultados, "coincidencias.csv")
    resumenes = {r["busqueda_id"]: r for r in _tabla(resultados, "resumen_busquedas.csv")}
    borradores = _tabla(resultados, "borradores.csv")
    destacados = _tabla(resultados, "destacados.csv")
    avisos = _tabla(resultados, "avisos.csv")
    guardados, confirmaciones = leer_textos(estado), leer_confirmaciones(estado)

    hoy = date.today()
    del_csv = leer_ofertas(_ruta(ejecucion["ofertas"]), hoy)[0]
    busquedas = leer_busquedas(_ruta(ejecucion["busquedas"]), hoy)[0]
    csv_cambiados = huella(del_csv, busquedas) != ejecucion["huella"]
    aplicadas = {c["oferta_id"]: c for c in ejecucion["confirmaciones"]}
    # Los resultados se prepararon con lo confirmado hasta ese momento, no con lo de ahora.
    ofertas = [con_lo_confirmado(o, aplicadas.get(o.oferta_id)) for o in del_csv]
    respuestas = {o.oferta_id: confirmacion_de(confirmaciones, o) for o in del_csv}
    sin_aplicar = {i for i, r in respuestas.items() if resumen_confirmacion(r) != aplicadas.get(i)}

    parejas = [_pareja(f, avisos) for f in parejas_csv]
    ofertas_por_id = {o.oferta_id: o for o in ofertas}
    busquedas_por_id = {b.busqueda_id: b for b in busquedas}
    textos, vigentes = [], []
    for f in borradores:
        o, b = ofertas_por_id.get(f["oferta_id"]), busquedas_por_id.get(f["busqueda_id"])
        if (f["oferta_id"] and not o) or (f["busqueda_id"] and not b):
            continue  # su fila ya no está en el CSV
        datos = datos_de(o, b)
        s = situacion(guardados, f["borrador_id"], datos)
        vigentes.append(s.guardado)
        bloqueo = (CSV_CAMBIADOS if csv_cambiados
                   else RESPUESTA_SIN_APLICAR if f["oferta_id"] in sin_aplicar else "")
        textos.append(Texto(f["borrador_id"], f["tipo"], f["texto"], _partes(f["avisos"]), datos, o, s,
                            bloqueo))
    por_id = {t.borrador_id: t for t in textos}

    vistas_ofertas = []
    for o in ofertas:
        personas = sorted((p for p in parejas if p.oferta_id == o.oferta_id),
                          key=lambda p: p.orden_en_oferta)
        ids = [f"publicacion-{o.oferta_id}",
               *(f"mensaje-{o.oferta_id}-{p.busqueda_id}" for p in personas)]
        vistas_ofertas.append(VistaOferta(o, personas, [por_id[i] for i in ids if i in por_id],
                                          _avisos_de_oferta(o, avisos)))

    vistas_personas = []
    for b in busquedas:
        opciones = sorted((p for p in parejas if p.busqueda_id == b.busqueda_id and p.orden_en_busqueda),
                          key=lambda p: p.orden_en_busqueda)
        explicacion = resumenes.get(b.busqueda_id, {}).get("explicacion", "Todavía no se ha revisado.")
        vistas_personas.append(VistaPersona(b, explicacion, opciones,
                                            por_id.get(f"sin_opciones-{b.busqueda_id}")))

    por_semana: dict[date, list[VistaDestacado]] = {}
    for d in destacados:
        por_semana.setdefault(date.fromisoformat(d["semana_inicio"]), []).append(VistaDestacado(
            int(d["puesto"]), d["oferta_id"], d["oferta_titulo"], d["justificacion"],
            _partes(d["avisos"]), por_id.get(f"publicacion-{d['oferta_id']}")))

    por_confirmar = []
    for o in del_csv:
        pendientes = " ".join(pendientes_de_oferta(o))
        if not pendientes:
            continue
        por_confirmar.append(VistaPorConfirmar(
            o, "confirmar precio" in pendientes, "confirmar estado" in pendientes,
            sum(p.oferta_id == o.oferta_id for p in parejas), respuestas[o.oferta_id],
            o.oferta_id in sin_aplicar,
            [_para_marta(a) for a in avisos if a["id"] == o.oferta_id and a["tipo"] in NO_SE_OFRECE]))

    grupos: dict[str, list[str]] = {titulo: [] for titulo in TITULOS_AVISOS.values()}
    for a in avisos:
        lugar = f"{a['id'] or 'Sin código'} (fila {a['fila']} de {a['archivo']})"
        titulo = TITULOS_AVISOS.get(a["tipo"], "Otros avisos")
        grupos.setdefault(titulo, []).append(f"{lugar}: {_para_marta(a)}")

    preparados = datetime.fromisoformat(ejecucion["fecha"])
    return Pantalla(
        ofertas=_recientes_primero(vistas_ofertas, lambda v: v.oferta.fecha_publicacion),
        personas=_recientes_primero(vistas_personas, lambda v: v.busqueda.fecha_recepcion),
        semanas=semanas_con_ofertas(del_csv, preparados.date()),
        destacados=por_semana,
        por_confirmar=sorted(_recientes_primero(por_confirmar, lambda v: v.oferta.fecha_publicacion),
                             key=lambda v: not v.interesados),
        avisos={titulo: lista for titulo, lista in grupos.items() if lista},
        ya_no_aplican=[g for g in guardados if not any(g is v for v in vigentes)],
        csv_cambiados=csv_cambiados, preparados=preparados)
