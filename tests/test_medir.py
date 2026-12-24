import csv
import json
import shutil

import pytest

from evaluacion import medir

COINCIDENCIAS = ["busqueda_id", "oferta_id", "oferta_titulo", "veredicto", "motivo", "por_confirmar",
                 "otra_ciudad", "orden_en_busqueda"]


def escribir(ruta, columnas, filas):
    ruta.parent.mkdir(exist_ok=True)
    with open(ruta, "w", encoding="utf-8-sig", newline="") as archivo:
        escritor = csv.writer(archivo, delimiter=";")
        escritor.writerows([columnas, *filas])


@pytest.fixture
def carpetas():
    """Resultados inventados sobre los casos reales: 1 perdido, 1 error, 1 pareja sin caso."""
    medir.EVALUACION.mkdir()
    shutil.copy("evaluacion/casos.csv", medir.EVALUACION / "casos.csv")
    buenas = [("B002", "O003"), ("B003", "O002"), ("B005", "O005"), ("B005", "O100"),
              ("B006", "O006"), ("B010", "O001"), ("B010", "O011")]  # falta B011 con O012
    filas = [(b, o, "t", "sirve", "m", "", "no", 1) for b, o in buenas]
    filas += [("B009", "O010", "t", "sirve", "m", "confirmar precio", "no", 1),
              ("B013", "O022", "t", "sirve", "m", "", "no", 1),      # revisar sin aviso: error
              ("B011", "O013", "t", "puede_servir", "m", "x", "no", 1),  # caso «no» propuesto
              ("B016", "O023", "t", "sirve", "m", "", "sí", 1),
              ("B002", "O030", "t", "sirve", "m", "", "no", 2)]      # sin caso
    escribir(medir.RESULTADOS / "coincidencias.csv", COINCIDENCIAS, filas)
    escribir(medir.RESULTADOS / "resumen_busquedas.csv", ["busqueda_id", "explicacion", "incompleto"],
             [("B002", "Hay.", "no")])
    escribir(medir.RESULTADOS / "avisos.csv", ["id", "tipo"], [("O004", "no_funciona"), ("O009", "medicamento")])
    consumo(modelo="modelo-a")


def consumo(modelo):
    escribir(medir.RESULTADOS / "consumo.csv",
             ["fecha", "modelo", "version_revision", "version_comparacion"], [("hoy", modelo, "v1", "v1")])


def reporte():
    assert medir.main([]) == 0
    return (medir.RESULTADOS / "evaluacion.md").read_text("utf-8")


def test_formulas(carpetas):
    texto = reporte()
    assert "hechos antes) | 80 % (8 de 10)" in texto   # 8 / (8 + 1 «no» + 1 sin aviso)
    assert "Recall | 80 % (8 de 10)" in texto          # 8 de 10 esperados
    assert "No encontrados: B011 con O012." in texto
    assert "aparecen 1 de 7" in texto and "B016: cumple" in texto
    assert "código (presupuesto): 5" in texto and "revisión de la oferta): 2" in texto
    assert "comparación): 2" in texto and "Propuestos por error: 1\n" in texto


def test_juicios_posteriores_se_conservan_y_cambian_solo_la_ampliada(carpetas):
    texto = reporte()
    ruta = medir.EVALUACION / "juicios_posteriores.csv"
    assert "Faltan 1 por juzgar" in texto and "puede_servir" not in ruta.read_text("utf-8-sig")
    contenido = ruta.read_text("utf-8-sig").rstrip("\r\n")
    assert contenido.endswith(";;")
    ruta.write_text(contenido[:-1] + "no;está mal según año", "cp1252")  # como lo guardaría Excel
    juzgado = ruta.read_bytes()
    texto = reporte()
    assert ruta.read_bytes() == juzgado
    assert "hechos antes) | 80 % (8 de 10)" in texto and "posteriores) | 73 % (8 de 11)" in texto
    assert "Recall | 80 %" in texto and "Faltan 0 por juzgar" in texto


def test_historial_anota_el_modelo_de_los_resultados_y_no_se_sobrescribe(carpetas):
    reporte()
    consumo(modelo="modelo:b")
    reporte()
    reporte()
    nombres = [r.name for r in (medir.EVALUACION / "historial").iterdir()]
    assert len(nombres) == 3 and not any(":" in n for n in nombres)
    assert sum("modelo-a_v1" in n for n in nombres) == 1 and sum("modelo-b_v1" in n for n in nombres) == 2


def test_sin_resultados_lo_explica(capsys):
    assert medir.main([]) == 1
    assert "Primero ejecuta cli.py" in capsys.readouterr().err


def test_informa_las_confirmaciones_aplicadas(carpetas):
    assert "Confirmaciones de Marta" not in reporte()
    (medir.RESULTADOS / "ejecucion.json").write_text(json.dumps(dict(
        fecha="", ofertas="", busquedas="", huella="", confirmaciones=[
            dict(oferta_id="O010", ofrecer=True, precio_cop=250000, estado_oferta=None)])), "utf-8")
    assert "Confirmaciones de Marta aplicadas: 1." in reporte()
