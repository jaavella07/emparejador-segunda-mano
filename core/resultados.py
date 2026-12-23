"""Escribe los cuatro CSV de resultados, listos para abrir en Excel."""

import csv
import os
from datetime import datetime
from pathlib import Path

from core.emparejar import Coincidencia, ResumenBusqueda
from core.lectura import Aviso, ErrorDeArchivo
from ia.cliente import ClienteIA
from ia.prompts import VERSION_COMPARACION, VERSION_REVISION


def _si_no(valor: bool) -> str:
    return "sí" if valor else "no"


def _celda(valor):
    """Un texto que empieza como fórmula se escribe con apóstrofo, para que Excel no lo ejecute."""
    if valor is None:
        return ""
    if isinstance(valor, str) and valor.startswith(("=", "+", "-", "@")):
        return "'" + valor
    return valor


def _fila_coincidencia(c: Coincidencia) -> dict:
    return {
        "oferta_id": c.oferta.oferta_id, "oferta_titulo": c.oferta.titulo,
        "oferta_ciudad": c.oferta.ciudad, "precio_cop": c.oferta.precio_cop,
        "busqueda_id": c.busqueda.busqueda_id, "mensaje": c.busqueda.mensaje,
        "busqueda_ciudad": c.busqueda.ciudad,
        "presupuesto_max_cop": c.busqueda.presupuesto_max_cop,
        "veredicto": c.veredicto, "motivo": c.motivo,
        "por_confirmar": " | ".join(c.por_confirmar), "otra_ciudad": _si_no(c.otra_ciudad),
        "avisos": " | ".join(c.avisos), "orden_en_oferta": c.orden_en_oferta,
        "orden_en_busqueda": c.orden_en_busqueda,
    }


def _filas_consumo(ia: ClienteIA, precios: tuple[float, float] | None) -> list[dict]:
    filas = []
    for concepto, uso in (("esta ejecución", ia.gastado),
                          ("repetirla sin respuestas guardadas", ia.completo)):
        costo = uso.costo(precios)
        filas.append({
            "concepto": concepto, "fecha": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "modelo": ia.modelo, "version_revision": VERSION_REVISION,
            "version_comparacion": VERSION_COMPARACION, "llamadas": uso.llamadas,
            "tokens_entrada": uso.tokens_entrada, "tokens_salida": uso.tokens_salida,
            "costo_estimado_usd": "" if costo is None else f"{costo:.4f}".replace(".", ","),
        })
    return filas


COLUMNAS = {
    "coincidencias.csv": [
        "oferta_id", "oferta_titulo", "oferta_ciudad", "precio_cop", "busqueda_id", "mensaje",
        "busqueda_ciudad", "presupuesto_max_cop", "veredicto", "motivo", "por_confirmar",
        "otra_ciudad", "avisos", "orden_en_oferta", "orden_en_busqueda",
    ],
    "resumen_busquedas.csv": [
        "busqueda_id", "resultado", "explicacion", "total_opciones", "incompleto",
    ],
    "avisos.csv": ["archivo", "fila", "id", "tipo", "detalle"],
    "consumo.csv": [
        "concepto", "fecha", "modelo", "version_revision", "version_comparacion", "llamadas",
        "tokens_entrada", "tokens_salida", "costo_estimado_usd",
    ],
}


def escribir_resultados(carpeta: Path, coincidencias: list[Coincidencia],
                        resumenes: list[ResumenBusqueda], avisos: list[Aviso],
                        ia: ClienteIA, precios: tuple[float, float] | None) -> None:
    contenido = {
        "coincidencias.csv": [_fila_coincidencia(c) for c in coincidencias],
        "resumen_busquedas.csv": [vars(r) | {"incompleto": _si_no(r.incompleto)} for r in resumenes],
        "avisos.csv": [vars(a) for a in avisos],
        "consumo.csv": _filas_consumo(ia, precios),
    }
    try:
        carpeta.mkdir(parents=True, exist_ok=True)
        # Si alguno está abierto en Excel, se avisa antes de cambiar cualquiera de los cuatro.
        for nombre in contenido:
            if (carpeta / nombre).exists():
                with open(carpeta / nombre, "r+b"):
                    pass
        for nombre, filas in contenido.items():
            temporal = carpeta / f"{nombre}.tmp"
            with open(temporal, "w", encoding="utf-8-sig", newline="") as archivo:
                escritor = csv.DictWriter(archivo, COLUMNAS[nombre], delimiter=";")
                escritor.writeheader()
                for fila in filas:
                    escritor.writerow({columna: _celda(valor) for columna, valor in fila.items()})
            os.replace(temporal, carpeta / nombre)
    except OSError:
        raise ErrorDeArchivo(
            f"No puedo escribir en {carpeta}. Si tienes abierto alguno de esos archivos en Excel, "
            "ciérralo y vuelve a ejecutar. Las respuestas de la IA ya quedaron guardadas."
        ) from None
