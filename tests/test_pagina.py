"""El programa completo con textos simulados: borradores.csv y borradores.html."""

import csv
import json
import re
import shutil

import openai
import pytest

import cli
from core.lectura import leer_ejecucion, leer_ofertas
from core.reglas import pesos
from ia.cliente import RespuestaCruda, tapar
from ia.esquemas import (
    Comprobacion, JuiciosBusqueda, PartesMensaje, PartesPublicacion, PartesSinOpciones, RevisionOferta,
)
from tests.test_borradores import HOY, PEDIDO

OFERTAS = """oferta_id;titulo;descripcion;categoria;subcategoria;estado;precio_cop;ciudad;vendedor;fecha_publicacion;telefono_contacto;direccion_retiro
O1;Mesa <script>alert(1)</script>;Mesa.;Hogar;Muebles;Bueno;100000;Cali;Ana;8/12/2026;3110000000;Calle 1 # 2-3
O2;Silla;Silla.;Hogar;Muebles;Bueno;90000;Cali;Luis;9/12/2026;3120000000;Calle 4 # 5-6
"""
BUSQUEDAS = """busqueda_id;mensaje;categoria_preferida;ciudad;presupuesto_max_cop;notas;fecha_recepcion
B1;Busco una <b>mesa</b>;Hogar;Cali;200000;;1/12/2026
B2;Busco un cohete;Hogar;Cali;200000;;1/12/2026
"""


@pytest.fixture
def correr(tmp_path, monkeypatch):
    (tmp_path / "o.csv").write_text(OFERTAS, "utf-8")
    (tmp_path / "b.csv").write_text(BUSQUEDAS, "utf-8")
    cli.RUTA_ENV.write_text("OPENAI_API_KEY=x\nMODELO_JUEZ=juez\nMODELO_REDACTOR=redactor\n", "utf-8")

    def _correr(redactor_caido=False):
        llamadas = []

        def enviar(modelo, prompt, datos, esquema):
            llamadas.append(modelo)
            if modelo == "redactor" and redactor_caido:
                raise openai.APIConnectionError(request=PEDIDO)
            datos = json.loads(datos)
            respuesta = {
                RevisionOferta: lambda: dict(no_funciona=False, es_medicamento=False,
                                             trae_instrucciones=False, cita=""),
                JuiciosBusqueda: lambda: {"juicios": [dict(
                    oferta_id=o["oferta_id"], motivo="x", por_confirmar="",
                    veredicto="sirve" if o["oferta_id"] == "O1" and "mesa" in datos["busqueda"]["mensaje"]
                    else "no") for o in datos["ofertas"]]},
                PartesPublicacion: lambda: dict(gancho="¡Llegó! ✨", descripcion=datos["oferta"]["titulo"],
                                                pronombre="la"),
                PartesMensaje: lambda: dict(buscaba="una mesa", producto="una mesa", pronombre="la"),
                PartesSinOpciones: lambda: dict(buscaba="un cohete", pronombre="lo", pide_medicamento=False),
                Comprobacion: lambda: dict(sin_respaldo=[]),
            }[esquema]()
            return RespuestaCruda(json.dumps(respuesta), 1, 1)

        monkeypatch.setattr("ia.cliente._enviar_a_openai", lambda clave: enviar)
        assert cli.main(["--ofertas", str(tmp_path / "o.csv"), "--busquedas", str(tmp_path / "b.csv")]) == 0
        return llamadas
    return _correr


def leer(nombre):
    with open(cli.RUTA_SALIDA / nombre, encoding="utf-8-sig", newline="") as archivo:
        return list(csv.DictReader(archivo, delimiter=";"))


IDS = ["publicacion-O1", "publicacion-O2", "mensaje-O1-B1", "sin_opciones-B2"]


def test_borradores_y_pagina(correr):
    correr()
    filas = leer("borradores.csv")
    assert [f["borrador_id"] for f in filas] == IDS and {f["estado"] for f in filas} == {"borrador"}
    assert filas[0]["texto"].count("\n") == 5
    pagina = (cli.RUTA_SALIDA / "borradores.html").read_text("utf-8")
    assert "Nada se ha publicado ni enviado" in pagina and "No incluye lo que Marta corrigió" in pagina
    assert "<script" not in pagina and "&lt;script&gt;" in pagina and "&lt;b&gt;mesa" in pagina
    assert not re.search(r"https?:|src=|@import", pagina)
    assert pagina.index("1. Mesa") < pagina.index("Mensaje para B1") < pagina.index("<h3>B2")


def test_repetir_no_llama_y_conserva_todo(correr):
    correr()
    antes = leer("borradores.csv")
    assert correr() == [] and leer("borradores.csv") == antes


def test_redactor_caido_deja_destacados_y_avisa(correr):
    correr(redactor_caido=True)
    assert leer("borradores.csv") == [] and [d["oferta_id"] for d in leer("destacados.csv")] == ["O1"]
    avisos = [a for a in leer("avisos.csv") if a["tipo"] == "sin_borrador"]
    assert len(avisos) == len(IDS)
    assert "no se redactaron: 4" in (cli.RUTA_SALIDA / "borradores.html").read_text("utf-8")


def test_datos_reales_con_las_respuestas_guardadas():
    """Sin clave ni conexión, como en una carpeta limpia. Usa una copia de cache/."""
    cli.RUTA_CACHE.parent.mkdir()
    shutil.copy("cache/ia.json", cli.RUTA_CACHE)
    shutil.copy(".env.example", cli.RUTA_ENV)
    assert cli.main(["--ofertas", "datos/ofertas.csv", "--busquedas", "datos/busquedas.csv"]) == 0
    destacados = leer("destacados.csv")
    assert [d["semana_inicio"] for d in destacados] == sorted(
        (d["semana_inicio"] for d in destacados), reverse=True)
    assert [d["oferta_id"] for d in destacados[:3]] == ["O011", "O012", "O100"]
    assert leer_ejecucion(cli.RUTA_SALIDA)["ofertas"] == "datos/ofertas.csv"
    filas = leer("borradores.csv")
    faltan = [a["id"] for a in leer("avisos.csv") if a["tipo"] == "sin_borrador"]
    assert len(filas) + len(faltan) == 118 and "B007" in faltan
    assert not {"O004", "O009", "O010", "O022"} & {f["oferta_id"] for f in filas}
    ofertas = {o.oferta_id: o for o in leer_ofertas("datos/ofertas.csv", HOY)[0]}
    for f in filas:
        o = ofertas.get(f["oferta_id"])
        assert tapar(f["texto"]) == f["texto"] and f["estado"] == "borrador"
        if not o:
            assert "a tu presupuesto" in f["texto"]
            continue
        for dato in (o.vendedor, o.telefono_contacto, o.direccion_retiro):
            assert dato.casefold() not in f["texto"].casefold()
        assert pesos(o.precio_cop) in f["texto"] and o.ciudad in f["texto"]
        if f["tipo"] == "publicacion":
            assert f["texto"].endswith("apartamos 24 horas.\n#DeSegundaPeroDePrimera")
