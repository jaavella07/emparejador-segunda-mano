"""Lee los CSV de Marta. Una fila dañada deja un aviso, nunca detiene el programa."""

import csv
import hashlib
import io
import json
import re
import unicodedata
from dataclasses import astuple, dataclass
from datetime import date
from pathlib import Path

COLUMNAS_OFERTAS = [
    "oferta_id", "titulo", "descripcion", "categoria", "subcategoria", "estado",
    "precio_cop", "ciudad", "vendedor", "fecha_publicacion", "telefono_contacto",
    "direccion_retiro",
]
COLUMNAS_BUSQUEDAS = [
    "busqueda_id", "mensaje", "categoria_preferida", "ciudad", "presupuesto_max_cop",
    "notas", "fecha_recepcion",
]


class ErrorDeArchivo(Exception):
    """El archivo completo no se puede usar. El mensaje es para Marta."""


@dataclass
class Aviso:
    archivo: str
    fila: int | None  # la misma fila que se ve en Excel; None si no viene de una fila
    id: str
    tipo: str
    detalle: str


@dataclass
class Oferta:
    fila: int
    oferta_id: str
    titulo: str
    descripcion: str
    categoria: str
    subcategoria: str
    estado: str
    precio_cop: int | None
    ciudad: str
    vendedor: str
    fecha_publicacion: date | None
    telefono_contacto: str
    direccion_retiro: str
    # Lo que Marta confirmó en la pantalla. Al leer el CSV todavía no hay nada.
    ofrecer: bool = True
    precio_de_marta: bool = False
    estado_de_marta: bool = False

    @property
    def comparable(self) -> bool:
        return bool(self.titulo or self.descripcion)


@dataclass
class Busqueda:
    fila: int
    busqueda_id: str
    mensaje: str
    categoria_preferida: str
    ciudad: str
    presupuesto_max_cop: int | None
    notas: str
    fecha_recepcion: date | None

    @property
    def comparable(self) -> bool:
        return bool(self.mensaje)


def normalizar(texto: str) -> str:
    """Sin tildes, sin mayúsculas y sin espacios repetidos, para comparar textos."""
    sin_tildes = "".join(
        c for c in unicodedata.normalize("NFD", texto) if not unicodedata.combining(c)
    )
    return " ".join(sin_tildes.casefold().split())


def leer_monto(texto: str) -> int | None:
    """Convierte un precio escrito a mano en pesos. None si está vacío o no se entiende.

    Tras el último punto o coma, tres cifras son miles y una o dos son decimales.
    """
    limpio = re.sub(r"\s|\$|cop", "", texto, flags=re.IGNORECASE)
    partes = re.fullmatch(r"(\d+|\d{1,3}(?:[.,]\d{3})+)(?:[.,](\d{1,2}))?", limpio)
    if not partes:
        return None
    entero = int(re.sub(r"[.,]", "", partes[1]))
    decimales = (partes[2] or "0").ljust(2, "0")
    return entero + (int(decimales) >= 50)


def leer_fecha(texto: str) -> date | None:
    """Acepta D/M/AAAA y AAAA-MM-DD. None si no es una fecha real."""
    if partes := re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})", texto):
        dia, mes, anio = partes.groups()
    elif partes := re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", texto):
        anio, mes, dia = partes.groups()
    else:
        return None
    try:
        return date(int(anio), int(mes), int(dia))
    except ValueError:
        return None


def leer_texto(ruta: Path) -> str:
    try:
        contenido = ruta.read_bytes()
    except FileNotFoundError:
        raise ErrorDeArchivo(f"No encuentro el archivo {ruta}.") from None
    except OSError:
        raise ErrorDeArchivo(
            f"No puedo abrir {ruta}. Revisa que sea un archivo y que tengas permiso."
        ) from None
    try:
        return contenido.decode("utf-8-sig")
    except UnicodeDecodeError:
        return contenido.decode("cp1252", errors="replace")


def detectar_separador(texto: str) -> str:
    encabezado = texto.splitlines()[0]
    return ";" if encabezado.count(";") >= encabezado.count(",") else ","


def _separar_celdas(texto: str, separador: str) -> list[list[str]]:
    try:
        return list(csv.reader(io.StringIO(texto, newline=""), delimiter=separador, strict=True))
    except csv.Error:
        pass
    # Una comilla sin cerrar se tragaría las filas siguientes: se lee línea por línea
    # para que solo se dañe la fila que la tiene.
    filas = []
    for linea in texto.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        try:
            filas.append(next(csv.reader([linea], delimiter=separador), []))
        except csv.Error:
            filas.append([linea])
    return filas


def _leer_filas(ruta: Path, columnas: list[str], avisos: list[Aviso]):
    """Entrega (número de fila, celdas por columna) de cada fila sana y con ID único."""
    texto = leer_texto(ruta)
    if not texto.strip():
        raise ErrorDeArchivo(f"El archivo {ruta} está vacío.")
    filas = _separar_celdas(texto, detectar_separador(texto))

    nombres = [normalizar(celda) for celda in filas[0]]
    faltan = [columna for columna in columnas if columna not in nombres]
    if faltan:
        raise ErrorDeArchivo(f"Al archivo {ruta} le faltan estas columnas: {', '.join(faltan)}.")

    columna_id = columnas[0]
    vistos = set()
    for numero, celdas in enumerate(filas[1:], start=2):
        celdas = [celda.strip() for celda in celdas]
        if not any(celdas):
            continue  # líneas en blanco que Excel deja al final
        posicion_id = nombres.index(columna_id)
        identificador = celdas[posicion_id] if posicion_id < len(celdas) else ""
        sobrantes = celdas[len(nombres):]
        if len(celdas) < len(nombres) or any(sobrantes):
            avisos.append(Aviso(
                ruta.name, numero, identificador, "fila_danada",
                f"Tiene {len(celdas)} celdas y se esperaban {len(nombres)}. No se usó.",
            ))
            continue
        fila = {columna: celdas[nombres.index(columna)] for columna in columnas}
        if not identificador:
            avisos.append(Aviso(ruta.name, numero, "", "sin_id", "No tiene ID. No se usó."))
            continue
        if identificador in vistos:
            avisos.append(Aviso(
                ruta.name, numero, identificador, "id_repetido",
                "Este ID ya apareció antes. Se conservó la primera fila.",
            ))
            continue
        vistos.add(identificador)
        yield numero, fila


class _Revisor:
    """Convierte las celdas de una fila y anota lo que falta o no se entiende."""

    def __init__(self, archivo: str, numero: int, identificador: str, avisos: list[Aviso]):
        self.datos = (archivo, numero, identificador)
        self.avisos = avisos

    def avisar(self, tipo: str, detalle: str) -> None:
        self.avisos.append(Aviso(*self.datos, tipo, detalle))

    def vacios(self, fila: dict[str, str], columnas: list[str]) -> None:
        faltan = [columna for columna in columnas if not fila[columna]]
        if faltan:
            self.avisar("dato_vacio", f"Está vacío: {', '.join(faltan)}.")

    def monto(self, texto: str, nombre: str, tipo: str) -> int | None:
        monto = leer_monto(texto)
        if not texto:
            self.avisar(tipo, f"No tiene {nombre}.")
        elif monto is None:
            self.avisar(tipo, f"No se entiende el {nombre} «{texto}».")
        return monto

    def fecha(self, texto: str, hoy: date) -> date | None:
        fecha = leer_fecha(texto)
        if not texto:
            self.avisar("fecha_invalida", "No tiene fecha. La fila sí se usa.")
        elif fecha is None:
            self.avisar("fecha_invalida", f"No se entiende la fecha «{texto}». La fila sí se usa.")
        elif fecha > hoy:
            self.avisar("fecha_futura", f"La fecha {texto} todavía no llega. La fila sí se usa.")
        return fecha


def leer_ofertas(ruta: str | Path, hoy: date) -> tuple[list[Oferta], list[Aviso]]:
    ruta, ofertas, avisos = Path(ruta), [], []
    for numero, fila in _leer_filas(ruta, COLUMNAS_OFERTAS, avisos):
        revisor = _Revisor(ruta.name, numero, fila["oferta_id"], avisos)
        precio = revisor.monto(fila.pop("precio_cop"), "precio", "sin_precio")
        fecha = revisor.fecha(fila.pop("fecha_publicacion"), hoy)
        revisor.vacios(fila, list(fila))
        oferta = Oferta(fila=numero, precio_cop=precio, fecha_publicacion=fecha, **fila)
        if not oferta.comparable:
            revisor.avisar("sin_texto", "No tiene título ni descripción. No se compara.")
        ofertas.append(oferta)
    return ofertas, avisos


def leer_busquedas(ruta: str | Path, hoy: date) -> tuple[list[Busqueda], list[Aviso]]:
    ruta, busquedas, avisos = Path(ruta), [], []
    for numero, fila in _leer_filas(ruta, COLUMNAS_BUSQUEDAS, avisos):
        revisor = _Revisor(ruta.name, numero, fila["busqueda_id"], avisos)
        tope = revisor.monto(fila.pop("presupuesto_max_cop"), "presupuesto", "sin_presupuesto")
        fecha = revisor.fecha(fila.pop("fecha_recepcion"), hoy)
        revisor.vacios(fila, [c for c in fila if c not in ("notas", "mensaje")])
        busqueda = Busqueda(fila=numero, presupuesto_max_cop=tope, fecha_recepcion=fecha, **fila)
        if not busqueda.comparable:
            revisor.avisar("sin_texto", "No tiene mensaje. No se compara.")
        busquedas.append(busqueda)
    return busquedas, avisos


def huella(ofertas: list[Oferta], busquedas: list[Busqueda]) -> str:
    """Cambia si cambia cualquier fila leída. Se calcula antes de aplicar lo confirmado."""
    filas = [astuple(f) for f in (*ofertas, *busquedas)]
    return hashlib.sha256(json.dumps(filas, default=str).encode()).hexdigest()


def leer_ejecucion(carpeta: Path) -> dict | None:
    """Los datos de la última ejecución. None si no hay o quedó incompleta."""
    try:
        datos = json.loads((carpeta / "ejecucion.json").read_text("utf-8"))
    except (OSError, ValueError):
        return None
    claves = {"fecha", "ofertas", "busquedas", "huella", "confirmaciones"}
    return datos if isinstance(datos, dict) and claves <= set(datos) else None
