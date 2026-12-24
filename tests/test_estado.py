"""Guardar lo que Marta decide, qué sigue vigente si cambian los datos, y cómo lo usa cli.py."""

import csv
import json
import os

import pytest

import cli
from core import estado
from core.estado import (
    DatosTexto, borrar_confirmacion, confirmacion_de, guardar_confirmacion, guardar_texto,
    leer_confirmaciones, leer_textos, situacion,
)
from core.lectura import ErrorDeArchivo, leer_ejecucion, leer_ofertas
from ia.cliente import RespuestaCruda
from ia.esquemas import (
    Comprobacion, JuiciosBusqueda, PartesMensaje, PartesPublicacion, PartesSinOpciones, RevisionOferta,
)
from tests.test_borradores import HOY

ID = "mensaje-O1-B1"
DATOS = dict(titulo="Mesa café", descripcion="Mesa pequeña.", estado_oferta="Bueno", precio_cop=280000,
             ciudad="Bogotá", mensaje="Busco una mesa", notas="")


def datos(**cambios):
    return DatosTexto(**DATOS | cambios)


def vigente(carpeta, **cambios):
    s = situacion(leer_textos(carpeta), ID, datos(**cambios))
    return s.estado, s.guardado and s.guardado.texto, set(s.cambios)


# --- Textos y la tabla «Cuando cambian los datos» ---

def test_sin_nada_guardado_es_borrador_y_leer_no_crea_la_carpeta(tmp_path):
    assert vigente(tmp_path / "e") == ("borrador", None, set())
    assert not (tmp_path / "e").exists()


@pytest.mark.parametrize("cambios, esperado", [
    ({}, ("aprobado", "Mi texto", set())),
    (dict(titulo="MESA  cafe", ciudad="bogota"), ("aprobado", "Mi texto", set())),
    (dict(precio_cop=250000), ("borrador", "Mi texto", {"precio_cop"})),
    (dict(precio_cop=None), ("borrador", "Mi texto", {"precio_cop"})),
    (dict(estado_oferta="Excelente"), ("borrador", "Mi texto", {"estado_oferta"})),
    (dict(ciudad="Cali"), ("borrador", "Mi texto", {"ciudad"})),
    (dict(notas="Urgente"), ("borrador", "Mi texto", {"notas"})),
    (dict(titulo="Mesa de centro"), ("borrador", "Mi texto", {"titulo"})),
    (dict(descripcion="Mesa grande."), ("borrador", "Mi texto", {"descripcion"})),
    (dict(titulo="Silla", descripcion="Silla roja."), ("borrador", None, set())),
    (dict(mensaje="Busco una nevera"), ("borrador", None, set())),
])
def test_texto_aprobado_cuando_cambian_los_datos(tmp_path, cambios, esperado):
    guardar_texto(tmp_path, ID, "aprobado", "Mi texto", datos())
    assert vigente(tmp_path, **cambios) == esperado


def test_descartado_sigue_descartado_y_dice_que_cambio(tmp_path):
    guardar_texto(tmp_path, ID, "descartado", "Mi texto", datos())
    assert vigente(tmp_path, precio_cop=1) == ("descartado", "Mi texto", {"precio_cop"})


def test_aprobar_de_nuevo_acepta_los_datos_nuevos_sin_duplicar(tmp_path):
    guardar_texto(tmp_path, ID, "aprobado", "Viejo", datos())
    guardar_texto(tmp_path, ID, "aprobado", "Nuevo", datos(precio_cop=250000))
    assert vigente(tmp_path, precio_cop=250000) == ("aprobado", "Nuevo", set())
    assert len(leer_textos(tmp_path)) == 1


def test_lo_de_otro_producto_se_conserva_y_vuelve_con_el_csv_original(tmp_path):
    otro = dict(titulo="Silla", descripcion="Silla roja.")
    guardar_texto(tmp_path, ID, "aprobado", "De la mesa", datos())
    guardar_texto(tmp_path, ID, "descartado", "De la silla", datos(**otro))
    assert vigente(tmp_path) == ("aprobado", "De la mesa", set())
    assert vigente(tmp_path, **otro) == ("descartado", "De la silla", set())


def test_un_dato_que_el_texto_no_usa_no_se_escribe(tmp_path):
    guardar_texto(tmp_path, "sin_opciones-B1", "borrador", "Hola 👋", DatosTexto(mensaje="x", notas=""))
    [texto] = json.loads((tmp_path / "textos.json").read_text("utf-8"))["textos"]
    assert texto["datos"] == {"mensaje": "x", "notas": ""} and texto["texto"] == "Hola 👋"


# --- Archivos dañados o que no se pueden escribir ---

@pytest.mark.parametrize("contenido", [
    "", "{roto", "[]", '{"version": 2, "textos": []}', '{"version": 1, "textos": [{"borrador_id": "x"}]}'])
def test_archivo_danado_se_explica_y_no_se_reemplaza(tmp_path, contenido):
    ruta = tmp_path / "textos.json"
    ruta.write_text(contenido, "utf-8")
    with pytest.raises(ErrorDeArchivo, match="dañado"):
        leer_textos(tmp_path)
    with pytest.raises(ErrorDeArchivo, match="dañado"):
        guardar_texto(tmp_path, ID, "aprobado", "x", datos())
    assert ruta.read_text("utf-8") == contenido


def test_si_no_se_puede_guardar_queda_lo_anterior(tmp_path, monkeypatch):
    guardar_texto(tmp_path, ID, "borrador", "Antes", datos())

    def falla(*_):
        raise PermissionError
    monkeypatch.setattr(os, "replace", falla)
    monkeypatch.setattr(estado.time, "sleep", lambda _: None)
    with pytest.raises(ErrorDeArchivo, match="No se guardó"):
        guardar_texto(tmp_path, ID, "borrador", "Después", datos())
    assert vigente(tmp_path)[1] == "Antes"


# --- Confirmaciones ---

OFERTAS = {o.oferta_id: o for o in leer_ofertas("datos/ofertas.csv", HOY)[0]}


def test_responder_cambiar_y_borrar(tmp_path):
    o = OFERTAS["O022"]
    guardar_confirmacion(tmp_path, o, estado_oferta="Bueno")
    guardar_confirmacion(tmp_path, o, ofrecer=False)
    [c] = leer_confirmaciones(tmp_path)
    assert not c.ofrecer and c.estado_oferta is None
    contenido = (tmp_path / "confirmaciones.json").read_text("utf-8")
    assert not any(dato in contenido for dato in (o.vendedor, o.telefono_contacto, o.direccion_retiro))
    borrar_confirmacion(tmp_path, o)
    assert confirmacion_de(leer_confirmaciones(tmp_path), o) is None


# --- cli.py con los datos reales de cuatro ofertas y dos búsquedas, y la IA simulada ---

@pytest.fixture
def correr(tmp_path, monkeypatch):
    def enviar(modelo, prompt, entrada, esquema):
        d = json.loads(entrada)
        if esquema is RevisionOferta:
            rota = "no prende" in d["descripcion"]
            r = dict(no_funciona=rota, es_medicamento=False, trae_instrucciones=False,
                     cita="no prende" if rota else "")
        elif esquema is JuiciosBusqueda:
            def sirve(o):
                return any(p in d["busqueda"]["mensaje"].lower() and p in o["titulo"].lower()
                           for p in ("archivador", "mesa auxiliar"))
            r = {"juicios": [dict(oferta_id=o["oferta_id"], veredicto="sirve" if sirve(o) else "no",
                                  motivo="Motivo.", por_confirmar="") for o in d["ofertas"]]}
        elif esquema is Comprobacion:
            r = dict(sin_respaldo=[])
        elif esquema is PartesPublicacion:
            r = dict(gancho="¡Llegó!", descripcion=d["oferta"]["titulo"], pronombre="lo")
        elif esquema is PartesMensaje:
            r = dict(buscaba="un mueble", producto="un mueble", pronombre="lo")
        else:
            assert esquema is PartesSinOpciones
            r = dict(buscaba="un mueble", pronombre="lo", pide_medicamento=False)
        return RespuestaCruda(json.dumps(r), 1, 1)

    monkeypatch.setattr("ia.cliente._enviar_a_openai", lambda clave: enviar)
    cli.RUTA_ENV.write_text("OPENAI_API_KEY=x\nMODELO_JUEZ=juez\nMODELO_REDACTOR=redactor\n", "utf-8")

    def _correr(*extra, cambiar=("", "")):
        for nombre, ids in (("ofertas", ("O001", "O004", "O010", "O022")), ("busquedas", ("B009", "B013"))):
            lineas = open(f"datos/{nombre}.csv", encoding="utf-8-sig").read().splitlines()
            texto = "\n".join([lineas[0], *(f for f in lineas if f.startswith(ids))])
            (tmp_path / f"{nombre}.csv").write_text(texto.replace(*cambiar), "utf-8")
        return cli.main(["--ofertas", str(tmp_path / "ofertas.csv"),
                         "--busquedas", str(tmp_path / "busquedas.csv"), *extra])
    return _correr


def leer(nombre):
    with open(cli.RUTA_SALIDA / nombre, encoding="utf-8-sig", newline="") as archivo:
        return list(csv.DictReader(archivo, delimiter=";"))


def textos():
    return {f["borrador_id"]: f["texto"] for f in leer("borradores.csv")}


def parejas():
    return {(f["busqueda_id"], f["oferta_id"]): f for f in leer("coincidencias.csv")}


def avisos(oferta_id):
    return {a["tipo"] for a in leer("avisos.csv") if a["id"] == oferta_id}


def test_sin_confirmar_no_hay_textos_y_no_se_crea_estado(correr):
    assert correr() == 0
    assert set(textos()) == {"publicacion-O001"}
    assert "confirmar estado" in parejas()["B013", "O022"]["por_confirmar"]
    assert leer_ejecucion(cli.RUTA_SALIDA)["confirmaciones"] == [] and not cli.RUTA_ESTADO.exists()


def test_o022_confirmada_tiene_publicacion_y_mensaje_y_estado_no_cambia(correr):
    guardar_confirmacion(cli.RUTA_ESTADO, OFERTAS["O022"], estado_oferta="Bueno")
    antes = (cli.RUTA_ESTADO / "confirmaciones.json").read_bytes()
    assert correr() == 0
    assert {"publicacion-O022", "mensaje-O022-B013"} <= set(textos())
    assert parejas()["B013", "O022"]["por_confirmar"] == "" and avisos("O022") == set()
    assert (cli.RUTA_ESTADO / "confirmaciones.json").read_bytes() == antes
    assert os.listdir(cli.RUTA_ESTADO) == ["confirmaciones.json"]
    [aplicada] = leer_ejecucion(cli.RUTA_SALIDA)["confirmaciones"]
    assert (aplicada["oferta_id"], aplicada["estado_oferta"]) == ("O022", "Bueno")


@pytest.mark.parametrize("precio, propuesta", [(250000, False), (150000, True), (4000, True)])
def test_o010_respeta_el_tope_de_b009(correr, precio, propuesta):
    guardar_confirmacion(cli.RUTA_ESTADO, OFERTAS["O010"], precio_cop=precio)
    correr()
    assert (("B009", "O010") in parejas()) == propuesta == ("mensaje-O010-B009" in textos())
    assert "publicacion-O010" in textos() and "por_confirmar" not in avisos("O010")


def test_no_ofrecerla_la_saca_de_todo(correr):
    guardar_confirmacion(cli.RUTA_ESTADO, OFERTAS["O022"], ofrecer=False)
    correr()
    assert not any("O022" in str(fila) for nombre in ("coincidencias.csv", "borradores.csv", "destacados.csv")
                   for fila in leer(nombre))
    assert avisos("O022") == {"no_ofrecer"}
    resumenes = {r["busqueda_id"]: r for r in leer("resumen_busquedas.csv")}
    assert resumenes["B013"]["resultado"] == "sin_opciones"
    assert "O022 coincide, pero decidiste no ofrecerla." in resumenes["B013"]["explicacion"]
    assert "O022" not in resumenes["B009"]["explicacion"]


def test_no_se_aplica_si_el_csv_trae_otro_precio(correr):
    guardar_confirmacion(cli.RUTA_ESTADO, OFERTAS["O022"], estado_oferta="Bueno")
    correr(cambiar=("800000", "700000"))
    assert "publicacion-O022" not in textos()
    assert avisos("O022") == {"confirmacion_no_aplicada", "por_confirmar"}


def test_o004_no_funciona_aunque_se_confirme_su_estado(correr):
    guardar_confirmacion(cli.RUTA_ESTADO, OFERTAS["O004"], estado_oferta="Bueno")
    correr()
    assert "publicacion-O004" not in textos() and avisos("O004") == {"no_funciona"}


def test_solo_usa_lo_confirmado_y_otra_carpeta_de_estado(correr, tmp_path, capsys):
    guardar_confirmacion(tmp_path / "otro", OFERTAS["O022"], estado_oferta="Bueno")
    correr("--solo", "B013")
    assert "[mensaje-O022-B013]" not in capsys.readouterr().out
    correr("--solo", "B013", "--estado", str(tmp_path / "otro"))
    assert "[mensaje-O022-B013]" in capsys.readouterr().out


@pytest.mark.parametrize("nombre", ["textos.json", "confirmaciones.json"])
def test_estado_danado_detiene_sin_tocar_resultados(correr, capsys, nombre):
    cli.RUTA_ESTADO.mkdir()
    (cli.RUTA_ESTADO / nombre).write_text("{roto", "utf-8")
    assert correr() == 1
    assert "dañado" in capsys.readouterr().err and not cli.RUTA_SALIDA.exists()
    assert (cli.RUTA_ESTADO / nombre).read_text("utf-8") == "{roto"


def test_la_huella_cambia_solo_con_los_csv(correr):
    correr()
    primera = leer_ejecucion(cli.RUTA_SALIDA)["huella"]
    guardar_confirmacion(cli.RUTA_ESTADO, OFERTAS["O022"], estado_oferta="Bueno")
    correr()
    assert leer_ejecucion(cli.RUTA_SALIDA)["huella"] == primera
    correr(cambiar=("800000", "700000"))
    assert leer_ejecucion(cli.RUTA_SALIDA)["huella"] != primera


def test_si_falla_al_escribir_los_resultados_quedan_incompletos(correr, monkeypatch):
    correr()
    monkeypatch.setattr("core.resultados.os.replace", lambda *_: (_ for _ in ()).throw(PermissionError()))
    assert correr() == 1
    assert leer_ejecucion(cli.RUTA_SALIDA) is None
