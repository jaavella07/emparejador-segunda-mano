"""Escribe en resultados/ los CSV, listos para abrir en Excel, la página y los datos de la ejecución."""

import csv
import json
import os
from datetime import datetime
from pathlib import Path

from core.borradores import Borrador
from core.destacados import Destacado, Semana
from core.emparejar import Coincidencia, ResumenBusqueda
from core.lectura import Aviso, ErrorDeArchivo
from core.pagina import armar_pagina
from ia.cliente import ClienteIA, Precios
from ia.prompts import (
    VERSION_COMPARACION, VERSION_COMPROBACION, VERSION_REDACCION, VERSION_REVISION,
)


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


def _fila_destacado(d: Destacado) -> dict:
    return {
        "semana_inicio": d.semana_inicio.isoformat(), "semana_fin": d.semana_fin.isoformat(),
        "puesto": d.puesto, "oferta_id": d.oferta.oferta_id, "oferta_titulo": d.oferta.titulo,
        "oferta_ciudad": d.oferta.ciudad, "precio_cop": d.oferta.precio_cop,
        "interesados_su_ciudad": d.interesados_su_ciudad,
        "interesados_otra_ciudad": d.interesados_otra_ciudad,
        "justificacion": d.justificacion, "avisos": " | ".join(d.avisos),
    }


def _fila_borrador(b: Borrador) -> dict:
    oferta, busqueda = b.encargo.oferta, b.encargo.busqueda
    return {
        "borrador_id": b.encargo.borrador_id, "tipo": b.encargo.tipo,
        "oferta_id": oferta.oferta_id if oferta else "",
        "busqueda_id": busqueda.busqueda_id if busqueda else "",
        "texto": b.texto, "estado": "borrador", "avisos": " | ".join(b.encargo.avisos),
    }


def _filas_consumo(ia: ClienteIA, precios: Precios) -> list[dict]:
    """Dos filas por modelo. Las del juez van primero: evaluacion/medir.py lee la primera."""
    filas = []
    for posicion, modelo in enumerate(precios):
        es_juez = modelo == ia.modelo
        redacta = posicion == len(precios) - 1  # el último; es también el juez si son el mismo
        for concepto, usos in (("esta ejecución", ia.gastado),
                               ("repetirla sin respuestas guardadas", ia.completo)):
            uso = usos[modelo]
            costo = uso.costo(precios[modelo])
            filas.append({
                "concepto": concepto, "fecha": datetime.now().strftime("%Y-%m-%d %H:%M"),
                "modelo": modelo, "version_revision": VERSION_REVISION if es_juez else "",
                "version_comparacion": VERSION_COMPARACION if es_juez else "",
                "version_redaccion": VERSION_REDACCION if redacta else "",
                "version_comprobacion": VERSION_COMPROBACION if es_juez else "",
                "llamadas": uso.llamadas,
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
    "borradores.csv": [
        "borrador_id", "tipo", "oferta_id", "busqueda_id", "texto", "estado", "avisos",
    ],
    "destacados.csv": [
        "semana_inicio", "semana_fin", "puesto", "oferta_id", "oferta_titulo", "oferta_ciudad",
        "precio_cop", "interesados_su_ciudad", "interesados_otra_ciudad", "justificacion", "avisos",
    ],
    "avisos.csv": ["archivo", "fila", "id", "tipo", "detalle"],
    "consumo.csv": [
        "concepto", "fecha", "modelo", "version_revision", "version_comparacion",
        "version_redaccion", "version_comprobacion", "llamadas", "tokens_entrada", "tokens_salida", "costo_estimado_usd",
    ],
}


def escribir_resultados(carpeta: Path, coincidencias: list[Coincidencia],
                        resumenes: list[ResumenBusqueda], avisos: list[Aviso],
                        borradores: list[Borrador], destacados: list[Destacado],
                        semana: Semana | None, de_la_semana: list[Destacado], ejecucion: dict,
                        ia: ClienteIA, precios: Precios) -> None:
    """`destacados` son los de todas las semanas; la página solo muestra `de_la_semana`."""
    contenido = {
        "coincidencias.csv": [_fila_coincidencia(c) for c in coincidencias],
        "resumen_busquedas.csv": [vars(r) | {"incompleto": _si_no(r.incompleto)} for r in resumenes],
        "borradores.csv": [_fila_borrador(b) for b in borradores],
        "destacados.csv": [_fila_destacado(d) for d in destacados],
        "avisos.csv": [vars(a) for a in avisos],
        "consumo.csv": _filas_consumo(ia, precios),
    }
    faltan = sum(a.tipo == "sin_borrador" for a in avisos)
    pagina = armar_pagina(borradores, faltan, de_la_semana, semana)
    try:
        carpeta.mkdir(parents=True, exist_ok=True)
        # Si alguno está abierto en Excel, se avisa antes de cambiar cualquiera de ellos.
        for nombre in (*contenido, "borradores.html", "ejecucion.json"):
            if (carpeta / nombre).exists():
                with open(carpeta / nombre, "r+b"):
                    pass
        # Sin ejecucion.json, los resultados se consideran incompletos: se borra primero y se
        # escribe al final.
        (carpeta / "ejecucion.json").unlink(missing_ok=True)
        for nombre, filas in contenido.items():
            temporal = carpeta / f"{nombre}.tmp"
            with open(temporal, "w", encoding="utf-8-sig", newline="") as archivo:
                escritor = csv.DictWriter(archivo, COLUMNAS[nombre], delimiter=";")
                escritor.writeheader()
                for fila in filas:
                    escritor.writerow({columna: _celda(valor) for columna, valor in fila.items()})
            os.replace(temporal, carpeta / nombre)
        temporal = carpeta / "borradores.html.tmp"
        temporal.write_text(pagina, "utf-8")
        os.replace(temporal, carpeta / "borradores.html")
        temporal = carpeta / "ejecucion.json.tmp"
        temporal.write_text(json.dumps(ejecucion, ensure_ascii=False, indent=2), "utf-8")
        os.replace(temporal, carpeta / "ejecucion.json")
    except OSError:
        raise ErrorDeArchivo(
            f"No puedo escribir en {carpeta}. Si tienes abierto alguno de esos archivos en Excel, "
            "ciérralo y vuelve a ejecutar. Las respuestas de la IA ya quedaron guardadas."
        ) from None
