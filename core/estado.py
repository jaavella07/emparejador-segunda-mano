"""Lee y guarda en estado/ lo que Marta decide, y dice qué sigue vigente cuando cambian los datos."""

import os
import threading
import time
from dataclasses import dataclass, field, replace
from datetime import datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from core.lectura import Aviso, ErrorDeArchivo, Oferta, normalizar

BORRADOR, APROBADO, DESCARTADO = "borrador", "aprobado", "descartado"
_CANDADO = threading.Lock()  # dos ventanas de la misma pantalla no guardan a la vez


class _Estricto(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class DatosTexto(_Estricto):
    """Lo que decían la oferta y la búsqueda cuando Marta decidió. None: el texto no usa ese dato."""
    titulo: str | None = None
    descripcion: str | None = None
    estado_oferta: str | None = None
    precio_cop: int | None = None
    ciudad: str | None = None
    mensaje: str | None = None
    notas: str | None = None


class TextoGuardado(_Estricto):
    borrador_id: str
    estado: Literal["borrador", "aprobado", "descartado"]
    texto: str
    datos: DatosTexto
    fecha: str


class DatosCsv(_Estricto):
    titulo: str
    descripcion: str
    precio_cop: int | None
    estado_oferta: str


class Confirmacion(_Estricto):
    oferta_id: str
    ofrecer: bool
    precio_cop: int | None = Field(ge=1)
    estado_oferta: Literal["Nuevo", "Excelente", "Bueno"] | None
    datos_csv: DatosCsv
    fecha: str


class _Textos(_Estricto):
    version: Literal[1] = 1
    textos: list[TextoGuardado] = []


class _Confirmaciones(_Estricto):
    version: Literal[1] = 1
    confirmaciones: list[Confirmacion] = []


# --- Archivos ---

def _leer(carpeta: Path, nombre: str, modelo: type[BaseModel]):
    ruta = carpeta / nombre
    try:
        return modelo.model_validate_json(ruta.read_bytes().removeprefix(b"\xef\xbb\xbf"))
    except FileNotFoundError:
        return modelo()
    except OSError:
        raise ErrorDeArchivo(f"No puedo abrir {ruta}. Revisa que tengas permiso.") from None
    except ValidationError:
        raise ErrorDeArchivo(
            f"El archivo {ruta} está dañado. Ahí está lo que ya se decidió en la pantalla, así que "
            "no se cambió nada. Restaura una copia o muévelo a otra carpeta para empezar de nuevo."
        ) from None


def _escribir(carpeta: Path, nombre: str, contenido: BaseModel) -> None:
    """Escribe aparte y reemplaza, para que una interrupción no dañe el archivo."""
    try:
        carpeta.mkdir(parents=True, exist_ok=True)
        temporal = carpeta / f"{nombre}.tmp"
        # exclude_unset: un dato que el texto no usa no se escribe.
        temporal.write_text(contenido.model_dump_json(indent=2, exclude_unset=True), "utf-8")
        for intento in range(5):
            try:
                os.replace(temporal, carpeta / nombre)
                return
            except PermissionError:  # en Windows, un antivirus puede tenerlo abierto un instante
                if intento == 4:
                    raise
                time.sleep(0.2)
    except OSError:
        raise ErrorDeArchivo(f"No se guardó. Revisa que se pueda escribir en {carpeta}.") from None


def leer_textos(carpeta: Path) -> list[TextoGuardado]:
    return _leer(carpeta, "textos.json", _Textos).textos


def leer_confirmaciones(carpeta: Path) -> list[Confirmacion]:
    return _leer(carpeta, "confirmaciones.json", _Confirmaciones).confirmaciones


def _ahora() -> str:
    return datetime.now().isoformat(timespec="seconds")


# --- Textos ---

@dataclass
class Situacion:
    """Lo que vale hoy para un texto. Sin nada guardado, es un borrador."""
    estado: str = BORRADOR
    guardado: TextoGuardado | None = None
    cambios: dict[str, tuple] = field(default_factory=dict)  # dato -> (antes, ahora)


def _simple(valor):
    return normalizar(valor) if isinstance(valor, str) else valor


def _cambios(antes: BaseModel, ahora: BaseModel) -> dict[str, tuple]:
    viejos, nuevos = antes.model_dump(), ahora.model_dump()
    return {k: (viejos[k], nuevos[k]) for k in nuevos if _simple(viejos[k]) != _simple(nuevos[k])}


def situacion(textos: list[TextoGuardado], borrador_id: str, datos: DatosTexto) -> Situacion:
    """Busca lo que Marta decidió sobre este mismo producto y esta misma búsqueda."""
    propios = []
    for guardado in textos:
        if guardado.borrador_id != borrador_id:
            continue
        cambios = _cambios(guardado.datos, datos)
        otro_producto = "titulo" in cambios and "descripcion" in cambios
        if not otro_producto and "mensaje" not in cambios:
            propios.append((guardado, cambios))
    if not propios:
        return Situacion()
    # El de datos iguales gana; si no hay, el último que se guardó.
    guardado, cambios = next((p for p in reversed(propios) if not p[1]), propios[-1])
    estado = BORRADOR if cambios and guardado.estado == APROBADO else guardado.estado
    return Situacion(estado, guardado, cambios)


def guardar_texto(carpeta: Path, borrador_id: str, estado: str, texto: str, datos: DatosTexto) -> None:
    """Reemplaza lo guardado de este texto. Lo de otro producto con el mismo ID se conserva."""
    with _CANDADO:
        archivo = _leer(carpeta, "textos.json", _Textos)
        anterior = situacion(archivo.textos, borrador_id, datos).guardado
        nuevo = TextoGuardado(borrador_id=borrador_id, estado=estado, texto=texto, datos=datos,
                              fecha=_ahora())
        textos = [t for t in archivo.textos if t is not anterior] + [nuevo]
        _escribir(carpeta, "textos.json", _Textos(version=1, textos=textos))


# --- Confirmaciones ---

def _datos_csv(oferta: Oferta) -> DatosCsv:
    return DatosCsv(titulo=oferta.titulo, descripcion=oferta.descripcion,
                    precio_cop=oferta.precio_cop, estado_oferta=oferta.estado)


def confirmacion_de(confirmaciones: list[Confirmacion], oferta: Oferta) -> Confirmacion | None:
    """Lo que Marta respondió de esta oferta, tal como está en el CSV."""
    datos = _datos_csv(oferta)
    return next((c for c in reversed(confirmaciones)
                 if c.oferta_id == oferta.oferta_id and not _cambios(c.datos_csv, datos)), None)


def _cambiar_confirmacion(carpeta: Path, oferta: Oferta, nueva: Confirmacion | None) -> None:
    with _CANDADO:
        archivo = _leer(carpeta, "confirmaciones.json", _Confirmaciones)
        anterior = confirmacion_de(archivo.confirmaciones, oferta)
        quedan = [c for c in archivo.confirmaciones if c is not anterior] + ([nueva] if nueva else [])
        _escribir(carpeta, "confirmaciones.json", _Confirmaciones(version=1, confirmaciones=quedan))


def guardar_confirmacion(carpeta: Path, oferta: Oferta, ofrecer: bool = True,
                         precio_cop: int | None = None, estado_oferta: str | None = None) -> None:
    """`oferta` es la del CSV, sin nada confirmado encima."""
    _cambiar_confirmacion(carpeta, oferta, Confirmacion(
        oferta_id=oferta.oferta_id, ofrecer=ofrecer, precio_cop=precio_cop,
        estado_oferta=estado_oferta, datos_csv=_datos_csv(oferta), fecha=_ahora()))


def borrar_confirmacion(carpeta: Path, oferta: Oferta) -> None:
    _cambiar_confirmacion(carpeta, oferta, None)


_NOMBRES = {"titulo": "el título", "descripcion": "la descripción", "precio_cop": "el precio",
            "estado_oferta": "el estado"}


def resumen_confirmacion(c: Confirmacion | None) -> dict | None:
    """Lo que se anota en ejecucion.json, para saber si Marta cambió su respuesta después."""
    return c and c.model_dump(include={"oferta_id", "ofrecer", "precio_cop", "estado_oferta"})


def con_lo_confirmado(o: Oferta, respuesta: dict | None) -> Oferta:
    if not respuesta:
        return o
    precio, estado = respuesta["precio_cop"], respuesta["estado_oferta"]
    return replace(o, ofrecer=respuesta["ofrecer"],
                   precio_cop=o.precio_cop if precio is None else precio,
                   precio_de_marta=precio is not None,
                   estado=estado or o.estado, estado_de_marta=estado is not None)


def aplicar_confirmaciones(ofertas: list[Oferta], confirmaciones: list[Confirmacion],
                           archivo: str) -> tuple[list[Oferta], list[dict], list[Aviso]]:
    """Devuelve las ofertas con lo confirmado encima, lo que se aplicó y los avisos."""
    resultado, aplicadas, avisos = [], [], []
    for o in ofertas:
        c = confirmacion_de(confirmaciones, o)
        if c:
            aplicadas.append(resumen_confirmacion(c))
            if not c.ofrecer:
                avisos.append(Aviso(archivo, o.fila, o.oferta_id, "no_ofrecer",
                                    "No se ofrece, porque así lo decidiste."))
            o = con_lo_confirmado(o, aplicadas[-1])
        elif viejas := [c for c in confirmaciones if c.oferta_id == o.oferta_id]:
            cambios = [_NOMBRES[k] for k in _cambios(viejas[-1].datos_csv, _datos_csv(o))]
            avisos.append(Aviso(archivo, o.fila, o.oferta_id, "confirmacion_no_aplicada",
                                "No se usó lo que habías confirmado, porque en el archivo cambió "
                                f"{', '.join(cambios)}."))
        resultado.append(o)
    return resultado, aplicadas, avisos
