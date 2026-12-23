import csv
import json
from datetime import date

import pytest

import cli
from core.borradores import redactar
from core.emparejar import Comparacion, Revisiones, etiquetar
from core.lectura import leer_busquedas, leer_ofertas
from core.reglas import candidatas
from ia.cliente import RespuestaCruda
from ia.esquemas import Comprobacion, Juicio, PartesMensaje, PartesPublicacion, RevisionOferta

HOY = date(2026, 12, 23)
OFERTAS = leer_ofertas("datos/ofertas.csv", HOY)[0]
BUSQUEDAS = {b.busqueda_id: b for b in leer_busquedas("datos/busquedas.csv", HOY)[0]}


def revision(**marcas):
    datos = dict(no_funciona=False, es_medicamento=False, trae_instrucciones=False, cita="")
    return RevisionOferta(**datos | marcas)


def emparejar(busqueda_id, aprobadas, dudosas=(), marcas=None, fallidas=()):
    """Filas reales con respuestas simuladas: aprueba solo las ofertas indicadas."""
    b = BUSQUEDAS[busqueda_id]
    juicios = {}
    for o in candidatas(b, OFERTAS):
        veredicto = ("sirve" if o.oferta_id in aprobadas
                     else "puede_servir" if o.oferta_id in dudosas else "no")
        juicios[o.oferta_id] = Juicio(oferta_id=o.oferta_id, veredicto=veredicto, motivo="Motivo.",
                                      por_confirmar="medidas" if veredicto == "puede_servir" else "")
    revisiones = Revisiones(
        {o.oferta_id: revision(**(marcas or {}).get(o.oferta_id, {}))
         for o in OFERTAS if o.oferta_id not in fallidas},
        {i: "caída" for i in fallidas})
    coincidencias, [resumen] = etiquetar([b], OFERTAS, revisiones, {busqueda_id: Comparacion(juicios)})
    visibles = sorted((c for c in coincidencias if c.orden_en_busqueda), key=lambda c: c.orden_en_busqueda)
    ocultas = [c.oferta.oferta_id for c in coincidencias if not c.orden_en_busqueda]
    return visibles, ocultas, resumen


def ids(coincidencias):
    return [c.oferta.oferta_id for c in coincidencias]


def test_b004_la_que_falta_revisar_va_al_final():
    visibles, _, resumen = emparejar("B004", {"O012", "O013", "O061"})
    assert ids(visibles) == ["O013", "O012", "O061"]
    assert resumen.resultado == "con_opciones"


def test_b005_oculta_otras_ciudades_y_avisa_duplicado():
    visibles, ocultas, _ = emparejar("B005", {"O005", "O100", "O082", "O083"})
    assert ids(visibles) == ["O100", "O005"] and ocultas == ["O082", "O083"]
    assert all("duplicado" in c.avisos[0] for c in visibles)


def test_b013_confirmar_estado_y_mostrar_otra_ciudad():
    visibles, ocultas, resumen = emparejar("B013", {"O022", "O015", "O049"})
    assert ids(visibles) == ["O022", "O015", "O049"] and not ocultas
    assert "confirmar estado" in visibles[0].por_confirmar[0]
    assert [c.otra_ciudad for c in visibles] == [False, True, True]
    aviso = "confirmar ciudad: la oferta está en Bogotá y la persona en Cali"
    assert [aviso in c.por_confirmar for c in visibles] == [False, True, True]
    assert resumen.resultado == "por_confirmar"


def test_b016_solo_otra_ciudad():
    raquetas = {"O023", "O033", "O040", "O041", "O047", "O078"}
    visibles, _, resumen = emparejar("B016", raquetas)
    assert resumen.resultado == "solo_otra_ciudad" and set(ids(visibles)) == {"O023", "O041", "O078"}


def test_b007_explica_el_medicamento_sin_ofrecerlo():
    visibles, ocultas, resumen = emparejar(
        "B007", {"O009"}, marcas={"O009": dict(es_medicamento=True, cita="x")})
    assert not visibles and not ocultas and resumen.resultado == "sin_opciones"
    assert "medicamento" in resumen.explicacion and "no se ofrece" in resumen.explicacion


def test_instrucciones_no_dan_prioridad():
    visibles, _, _ = emparejar("B038", {"O030", "O099"},
                               marcas={"O099": dict(trae_instrucciones=True, cita="x")})
    assert ids(visibles) == ["O030", "O099"] and "instrucción" in visibles[1].avisos[0]


def test_una_dudosa_no_cuenta_como_lista_y_el_precio_dudoso_va_al_final():
    visibles, _, resumen = emparejar("B009", {"O010"}, dudosas={"O051"})
    assert ids(visibles) == ["O051", "O010"] and resumen.resultado == "por_confirmar"


def test_fallo_de_revision_marca_incompleta_aunque_haya_opciones():
    visibles, _, resumen = emparejar("B005", {"O005", "O100"}, fallidas={"O100"})
    assert ids(visibles) == ["O005"]
    assert resumen.resultado == "con_opciones" and resumen.incompleto
    assert not emparejar("B005", {"O005"}, fallidas={"O100"})[2].incompleto
    assert emparejar("B005", {"O100"}, fallidas={"O100"})[2].resultado == "sin_evaluar"


def test_orden_de_personas_por_oferta():
    comparaciones = {}
    for i in ("B034", "B017", "B038"):
        comparaciones[i] = Comparacion({"O030": Juicio(
            oferta_id="O030", veredicto="sirve", motivo="x", por_confirmar="")})
    elegidas = [BUSQUEDAS[i] for i in comparaciones]
    coincidencias, _ = etiquetar(elegidas, OFERTAS, Revisiones({"O030": revision()}), comparaciones)
    assert [c.busqueda.busqueda_id for c in coincidencias] == ["B038", "B034", "B017"]


# --- Programa completo con la IA simulada ---

@pytest.fixture
def simular(monkeypatch):
    """La IA simulada aprueba todo: así, solo las reglas pueden descartar."""
    def enviar(modelo, prompt, datos, esquema):
        datos = json.loads(datos)
        if esquema is RevisionOferta:
            respuesta = revision().model_dump()
        elif esquema is PartesMensaje:
            respuesta = dict(buscaba="una mesa", producto="una mesa", pronombre="la")
        elif esquema is PartesPublicacion:
            respuesta = dict(gancho="¡Llegó!", descripcion="Una mesa.", pronombre="la")
        elif esquema is Comprobacion:
            respuesta = {"sin_respaldo": []}
        else:
            respuesta = {"juicios": [dict(oferta_id=o["oferta_id"], veredicto="sirve",
                                          motivo="=Motivo", por_confirmar="") for o in datos["ofertas"]]}
        return RespuestaCruda(json.dumps(respuesta), 10, 1)

    monkeypatch.setattr("ia.cliente._enviar_a_openai", lambda clave: enviar)
    # Al aprobar todo salen cientos de mensajes que aquí no se miran: bastan unos pocos textos.
    monkeypatch.setattr(cli, "redactar", lambda encargos, *resto: redactar(encargos[:5], *resto))
    cli.RUTA_ENV.write_text("OPENAI_API_KEY=x\nMODELO_JUEZ=simulado\nMODELO_REDACTOR=redactor\n", "utf-8")


def leer(ruta):
    with open(ruta, encoding="utf-8-sig", newline="") as archivo:
        return list(csv.DictReader(archivo, delimiter=";"))


def ejecutar(*extra, ofertas="datos/ofertas.csv", busquedas="datos/busquedas.csv"):
    return cli.main(["--ofertas", str(ofertas), "--busquedas", str(busquedas), *extra])


def test_ninguna_coincidencia_supera_el_tope(simular):
    assert ejecutar() == 0
    filas = leer(cli.RUTA_SALIDA / "coincidencias.csv")
    assert len(filas) == 1350
    assert all(int(f["precio_cop"]) <= int(f["presupuesto_max_cop"]) for f in filas if f["precio_cop"])
    assert filas[0]["motivo"].startswith("'=")
    assert len(leer(cli.RUTA_SALIDA / "resumen_busquedas.csv")) == 40


def test_salida_en_otra_carpeta_y_solo_no_escribe(simular, tmp_path, capsys):
    assert ejecutar("--solo", "B001") == 0
    pantalla = capsys.readouterr().out
    assert "[mensaje-O001-B001]" in pantalla and "[publicacion-" not in pantalla
    assert not cli.RUTA_SALIDA.exists()
    assert ejecutar("--salida", str(tmp_path / "otra")) == 0
    assert (tmp_path / "otra" / "consumo.csv").exists() and not cli.RUTA_SALIDA.exists()


def test_sin_clave_se_repite_igual_con_lo_guardado(simular):
    ejecutar()
    primera = (cli.RUTA_SALIDA / "coincidencias.csv").read_bytes()
    cli.RUTA_ENV.write_text("OPENAI_API_KEY=\nMODELO_JUEZ=simulado\nMODELO_REDACTOR=redactor\n", "utf-8")
    ejecutar()
    assert (cli.RUTA_SALIDA / "coincidencias.csv").read_bytes() == primera
    consumo = leer(cli.RUTA_SALIDA / "consumo.csv")
    assert [f["modelo"] for f in consumo] == ["simulado", "simulado", "redactor", "redactor"]
    assert consumo[0]["llamadas"] == "0" and int(consumo[1]["llamadas"]) > 100


def test_csv_danados_terminan_con_avisos(simular, tmp_path):
    ofertas, busquedas = tmp_path / "o.csv", tmp_path / "b.csv"
    encabezados = [open(f"datos/{n}.csv", encoding="utf-8-sig").readline() for n in ("ofertas", "busquedas")]
    ofertas.write_text(encabezados[0] + "X1;Mesa;Mesa.;Hogar;M;Bueno;;Cali;A;99/1/2026;1;C\nX1;R;R;H;M;B;1;C;A;1/12/2026;1;C\n", "utf-8")
    busquedas.write_text(encabezados[1] + "Y1;Mesa;Hogar;Cali;;;1/12/2026\nY2;Mesa;Hogar;;90000;;1/12/2026\nY3;;Hogar;Cali;90000;;1/12/2026\n", "utf-8")
    assert ejecutar(ofertas=ofertas, busquedas=busquedas) == 0
    assert {f["busqueda_id"]: f["resultado"] for f in leer(cli.RUTA_SALIDA / "resumen_busquedas.csv")} == {
        "Y1": "pedir_presupuesto", "Y2": "por_confirmar", "Y3": "sin_evaluar"}
    [fila] = leer(cli.RUTA_SALIDA / "coincidencias.csv")
    assert "ciudad" in fila["por_confirmar"] and "precio" in fila["por_confirmar"]
    assert {"sin_precio", "id_repetido", "fecha_invalida"} <= {f["tipo"] for f in leer(cli.RUTA_SALIDA / "avisos.csv")}
