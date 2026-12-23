from datetime import date

import pytest

from core.lectura import Busqueda, Oferta, leer_busquedas, leer_ofertas
from core.reglas import (
    candidatas, montos_del_mensaje, pendientes_de_oferta, posibles_duplicados,
    problema_de_presupuesto,
)

HOY = date(2026, 12, 23)


def oferta(id="O1", precio=100000, estado="Bueno", categoria="Hogar", telefono="3110000000"):
    return Oferta(2, id, "Mesa", "Mesa.", categoria, "Muebles", estado, precio, "Bogotá",
                  "Ana", HOY, telefono, "Calle 1")


def busqueda(tope=300000, mensaje="Busco una mesa"):
    return Busqueda(2, "B1", mensaje, "Hogar", "Bogotá", tope, "", HOY)


@pytest.fixture(scope="module")
def reales():
    return leer_ofertas("datos/ofertas.csv", HOY)[0], leer_busquedas("datos/busquedas.csv", HOY)[0]


def test_ninguna_candidata_real_supera_el_tope(reales):
    ofertas, busquedas = reales
    parejas = [(b, o) for b in busquedas for o in candidatas(b, ofertas)]
    assert parejas
    assert all(o.precio_cop <= b.presupuesto_max_cop for b, o in parejas)


def test_limite_del_presupuesto():
    ofertas = [oferta("igual", 300000), oferta("pasa", 300001), oferta("sin", None)]
    assert [o.oferta_id for o in candidatas(busqueda(), ofertas)] == ["igual", "sin"]


@pytest.mark.parametrize("tope", [None, 0])
def test_sin_presupuesto_no_hay_candidatas(tope):
    assert problema_de_presupuesto(busqueda(tope))
    assert candidatas(busqueda(tope), [oferta(), oferta(precio=None)]) == []


@pytest.mark.parametrize("mensaje, montos", [
    ("Mi presupuesto es 200 mil.", [200000]), ("Tengo $200.000.", [200000]),
    ("hasta 1 millón", [1000000]), ("hasta 1,5 millones de pesos", [1500000]),
    ("1 millón 200 mil", [1200000]), ("un millón y medio", [1500000]),
    ("entre 200 mil y 300 mil", [200000, 300000]), ("tengo 80000 pesos", [80000]),
    ("pantalla de 24 pulgadas, 8 GB, talla 39, 12.000 BTU", []),
])
def test_montos_del_mensaje(mensaje, montos):
    assert montos_del_mensaje(mensaje) == montos


def test_presupuesto_contradictorio():
    assert problema_de_presupuesto(busqueda(mensaje="entre 200 mil y 300 mil")) is None
    assert "$200.000" in problema_de_presupuesto(busqueda(mensaje="tengo 200 mil"))


@pytest.mark.parametrize("datos, cantidad", [
    ({}, 0), ({"precio": 5000}, 0), ({"precio": 4999}, 1), ({"precio": None}, 1),
    ({"estado": "por REVISAR"}, 1), ({"estado": "", "precio": 150}, 2),
])
def test_pendientes(datos, cantidad):
    assert len(pendientes_de_oferta(oferta(**datos))) == cantidad


def test_duplicados():
    base = oferta("A", 100000)
    assert posibles_duplicados([base, oferta("B", 90000, telefono="+57 311 000 0000")]) == {
        "A": ["B"], "B": ["A"]}
    assert posibles_duplicados([base, oferta("B", 89999)]) == {}
    assert posibles_duplicados([base, oferta("B", categoria="Deportes")]) == {}
    assert posibles_duplicados([oferta("A", telefono=""), oferta("B", telefono="")]) == {}


def test_reglas_en_los_datos_reales(reales):
    ofertas, busquedas = reales
    assert posibles_duplicados(ofertas) == {"O005": ["O100"], "O100": ["O005"]}
    por_estado = [o for o in ofertas if any("estado" in p for p in pendientes_de_oferta(o))]
    por_precio = [o.oferta_id for o in ofertas if any("precio" in p for p in pendientes_de_oferta(o))]
    assert len(por_estado) == 16 and por_precio == ["O010"]
    assert not any(problema_de_presupuesto(b) for b in busquedas)
