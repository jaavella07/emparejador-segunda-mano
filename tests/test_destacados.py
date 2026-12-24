from datetime import date

import pytest

import cli
from core.destacados import elegir_destacados, semana_de, semanas_con_ofertas
from core.emparejar import Comparacion, ResumenBusqueda, Revisiones, etiquetar
from core.lectura import Busqueda, Oferta
from ia.esquemas import Juicio, RevisionOferta

HOY = date(2026, 12, 23)
SEMANA = (date(2026, 12, 7), date(2026, 12, 13))


def oferta(id, fila, estado="Bueno", dia=8, ciudad="Bogotá", precio=300000, telefono="", mes=12):
    fecha = date(2026, mes, dia) if dia else None
    return Oferta(fila, id, "Mesa", "Mesa.", "Hogar", "Muebles", estado, precio, ciudad, "Ana",
                  fecha, telefono, "Calle 1 # 2-3")


def destacar(ofertas, interesados, marcas=None, incompleto=False):
    """interesados: oferta -> lista de (ciudad, veredicto), una persona por cada uno."""
    busquedas, comparaciones = [], {}
    for oferta_id, personas in interesados.items():
        for ciudad, veredicto in personas:
            id = f"B{len(busquedas)}"
            busquedas.append(Busqueda(2, id, "Una mesa", "Hogar", ciudad, 900000, "", HOY))
            comparaciones[id] = Comparacion({oferta_id: Juicio(
                oferta_id=oferta_id, veredicto=veredicto, motivo="x", por_confirmar="y")})
    sana = dict(no_funciona=False, es_medicamento=False, trae_instrucciones=False, cita="")
    revisiones = Revisiones({o.oferta_id: RevisionOferta(**sana | (marcas or {}).get(o.oferta_id, {}))
                             for o in ofertas})
    coincidencias, resumenes = etiquetar(busquedas, ofertas, revisiones, comparaciones)
    if incompleto:
        resumenes.append(ResumenBusqueda("B99", "sin_evaluar", "", 0, True))
    return elegir_destacados(ofertas, coincidencias, resumenes, revisiones, SEMANA)


def ids(destacados):
    return [d.oferta.oferta_id for d in destacados]


CERCA, LEJOS = ("Bogotá", "sirve"), ("Cali", "sirve")


def test_la_semana_va_de_lunes_a_domingo():
    assert semana_de(SEMANA[0]) == semana_de(SEMANA[1]) == SEMANA
    assert semana_de(date(2026, 12, 14))[0] == date(2026, 12, 14)


def test_semanas_de_la_mas_reciente_a_la_mas_antigua_sin_fechas_futuras():
    ofertas = [oferta("O1", 2, dia=1), oferta("O2", 3, dia=9), oferta("O3", 4, dia=30), oferta("O4", 5, dia=None)]
    anterior = semana_de(date(2026, 12, 1))
    assert semanas_con_ofertas(ofertas, HOY) == [SEMANA, anterior]
    assert semanas_con_ofertas(ofertas[2:], HOY) == []


def test_su_ciudad_gana_a_otras_ciudades_y_puede_servir_cuenta():
    ofertas = [oferta("O1", 2), oferta("O2", 3), oferta("O3", 4)]
    elegidos = destacar(ofertas, {"O1": [LEJOS] * 5, "O2": [CERCA], "O3": [CERCA, ("Bogotá", "puede_servir")]})
    assert ids(elegidos) == ["O3", "O2", "O1"]
    assert [(d.interesados_su_ciudad, d.interesados_otra_ciudad) for d in elegidos] == [(2, 0), (1, 0), (0, 5)]


def test_desempates_en_orden():
    ofertas = [oferta("O1", 2, "Usado", 13), oferta("O2", 3, "Bueno", 8), oferta("O3", 4, "Bueno", 9),
               oferta("O4", 5, "Bueno", 9), oferta("O5", 6, "Excelente", 7), oferta("O6", 7, "Nuevo", 7)]
    def mejores(n):
        return ids(destacar(ofertas[:n], {o.oferta_id: [CERCA] for o in ofertas[:n]}))
    assert mejores(6) == ["O6", "O5", "O3"]
    assert mejores(4) == ["O3", "O4", "O2"]  # la más reciente; luego la primera del archivo
    interesados = {"O1": [CERCA, LEJOS], "O6": [CERCA]}
    assert ids(destacar(ofertas, interesados)) == ["O1", "O6"]  # otras ciudades pesan más que el estado


def test_no_compiten_las_que_no_estan_listas_ni_se_rellena():
    ofertas = [oferta("O1", 2, precio=None), oferta("O2", 3, precio=150), oferta("O3", 4, "Por revisar"),
               oferta("O4", 5, dia=None), oferta("O5", 6, dia=14), oferta("O6", 7), oferta("O7", 8),
               oferta("O8", 9)]
    interesados = {o.oferta_id: [CERCA] for o in ofertas if o.oferta_id != "O6"}
    marcas = {"O7": dict(es_medicamento=True, cita="x")}
    assert ids(destacar(ofertas, interesados, marcas)) == ["O8"]


@pytest.mark.parametrize("personas, estado, frase", [
    ([CERCA] * 3, "Bueno", "3 personas en Bogotá buscan algo así, está en buen estado y cuesta $300.000."),
    ([CERCA, LEJOS], "Excelente", "1 persona en Bogotá busca algo así, está en excelente estado y cuesta $300.000."),
    ([LEJOS] * 2, "Nuevo", "2 personas de otras ciudades buscan algo así, su estado es nuevo y cuesta $300.000."),
    ([LEJOS], "Bueno", "1 persona de otra ciudad busca algo así, está en buen estado y cuesta $300.000."),
    ([("", "sirve")], "Bueno", "1 persona de otra ciudad o sin ciudad anotada busca algo así, "
                               "está en buen estado y cuesta $300.000."),
])
def test_justificacion(personas, estado, frase):
    [destacado] = destacar([oferta("O1", 2, estado)], {"O1": personas})
    assert destacado.justificacion == frase and destacado.avisos == []


def test_avisos():
    ofertas = [oferta("O1", 2, telefono="3110000000"), oferta("O2", 3, telefono="3110000000")]
    [destacado] = destacar(ofertas, {"O1": [CERCA]}, {"O1": dict(trae_instrucciones=True, cita="x")}, True)
    assert [a.split()[0] for a in destacado.avisos] == ["Posible", "El", "Faltó"]


@pytest.mark.parametrize("mala", ["ayer", "2026-13-40", "", "9999-12-31"])
def test_semana_invalida_se_explica(capsys, mala):
    cli.RUTA_ENV.write_text("MODELO_JUEZ=a\nMODELO_REDACTOR=b\n", "utf-8")
    assert cli.main(["--ofertas", "datos/ofertas.csv", "--busquedas", "datos/busquedas.csv",
                     "--semana", mala]) == 1
    assert "Escríbela así: 2026-11-18" in capsys.readouterr().err
    assert not cli.RUTA_SALIDA.exists()
