from datetime import date

import pytest

from core.lectura import (
    COLUMNAS_BUSQUEDAS, COLUMNAS_OFERTAS, ErrorDeArchivo, leer_busquedas, leer_fecha,
    leer_monto, leer_ofertas,
)

HOY = date(2026, 12, 23)
ENCABEZADO = ";".join(COLUMNAS_OFERTAS)


def fila(id="O1", titulo="Sofá", descripcion="Sofá café.", precio="280000", fecha="1/12/2026"):
    return f"{id};{titulo};{descripcion};Hogar;Muebles;Bueno;{precio};Bogotá;Ana;{fecha};3110000000;Calle 1"


def leer(tmp_path, *filas, encabezado=ENCABEZADO, codificacion="utf-8"):
    ruta = tmp_path / "ofertas.csv"
    ruta.write_bytes("\r\n".join([encabezado, *filas]).encode(codificacion))
    return leer_ofertas(ruta, HOY)


@pytest.mark.parametrize("texto, esperado", [
    ("280000", 280000), ("280.000", 280000), ("$ 280.000", 280000), ("280000.0", 280000),
    ("280000,00", 280000), ("280,000", 280000), ("1.280.000,50", 1280001), ("150", 150),
    ("", None), ("-280000", None), ("a convenir", None), ("28.0000", None),
])
def test_montos(texto, esperado):
    assert leer_monto(texto) == esperado


@pytest.mark.parametrize("texto, esperado", [
    ("1/12/2026", date(2026, 12, 1)), ("2026-12-01", date(2026, 12, 1)),
    ("31/02/2026", None), ("12-2026", None), ("", None),
])
def test_fechas(texto, esperado):
    assert leer_fecha(texto) == esperado


def test_misma_lectura_en_tres_codificaciones(tmp_path):
    lecturas = [leer(tmp_path, fila(), codificacion=c) for c in ("utf-8-sig", "utf-8", "cp1252")]
    assert lecturas[0] == lecturas[1] == lecturas[2]
    assert lecturas[0][0][0].titulo == "Sofá"


def test_columnas_por_nombre_y_separador_coma(tmp_path):
    encabezado = ",".join(reversed(COLUMNAS_OFERTAS))
    datos = ",".join(reversed(fila(precio="280.000").split(";")))
    ofertas, avisos = leer(tmp_path, datos, encabezado=encabezado)
    assert (ofertas[0].oferta_id, ofertas[0].precio_cop, avisos) == ("O1", 280000, [])


def test_filas_danadas_dejan_aviso_y_las_demas_se_leen(tmp_path):
    ofertas, avisos = leer(
        tmp_path,
        fila("O1", precio=""),
        fila("O1", titulo="Repetida"),
        fila("O2", fecha="99/99/2026"),
        fila("O3", fecha="24/12/2026"),
        fila(""),
        "O4;solo tres;celdas",
        fila("O5", descripcion="con ; de más"),
        fila("O6", titulo="", descripcion=""),
        ";;;;;;;;;;;",
        fila("O7"),
    )
    assert [o.oferta_id for o in ofertas] == ["O1", "O2", "O3", "O6", "O7"]
    assert ofertas[0].titulo == "Sofá" and ofertas[0].precio_cop is None
    assert not ofertas[3].comparable
    assert [(a.fila, a.tipo) for a in avisos] == [
        (2, "sin_precio"), (3, "id_repetido"), (4, "fecha_invalida"), (5, "fecha_futura"),
        (6, "sin_id"), (7, "fila_danada"), (8, "fila_danada"), (9, "dato_vacio"),
        (9, "sin_texto"),
    ]


def test_comilla_sin_cerrar_solo_dana_su_fila(tmp_path):
    ofertas, avisos = leer(tmp_path, fila("O1"), fila("O2", titulo='"Mesa'), fila("O3"))
    assert [o.oferta_id for o in ofertas] == ["O1", "O3"]
    assert [(a.id, a.tipo) for a in avisos] == [("O2", "fila_danada")]


def test_archivo_que_falta_o_sin_columna(tmp_path):
    with pytest.raises(ErrorDeArchivo, match="No encuentro"):
        leer_ofertas(tmp_path / "nada.csv", HOY)
    with pytest.raises(ErrorDeArchivo, match="precio_cop"):
        leer(tmp_path, encabezado=ENCABEZADO.replace("precio_cop", "valor"))


def test_busqueda_sin_mensaje_ni_presupuesto(tmp_path):
    ruta = tmp_path / "busquedas.csv"
    ruta.write_text(";".join(COLUMNAS_BUSQUEDAS) + "\nB1;;Hogar;Cali;;;1/12/2026\n", "utf-8")
    busquedas, avisos = leer_busquedas(ruta, HOY)
    assert busquedas[0].presupuesto_max_cop is None and not busquedas[0].comparable
    assert [a.tipo for a in avisos] == ["sin_presupuesto", "sin_texto"]
