"""La revisión al aprobar y los textos originales. Sin abrir la pantalla."""

from pathlib import Path

import pytest

from core.borradores import revisar_al_aprobar
from core.pantalla import cargar
from tests.test_borradores import oferta

BIEN = "¡Llegó! Mesa en buen estado.\n💰 $300.000\n📍 Entrega en Bogotá"


@pytest.mark.parametrize("texto, aviso", [
    (BIEN.replace("300", "250"), "dice $250.000 y la oferta cuesta $300.000"),
    (BIEN.replace("$300.000", "barata"), "no dice el precio"),
    (BIEN.replace("Bogotá", "tu casa"), "no dice la ciudad"),
    (BIEN + " Llama al 320 999 8877", "teléfono"),
    (BIEN + " Calle 80 # 12-30", "dirección"),
    (BIEN + " Pregunta por Ana", "nombre del vendedor"),
    (BIEN + " Con garantía.", "garantía"),
    (BIEN + " Ya la probamos.", "probó o revisó"),
    (BIEN.replace("buen", "excelente"), "el estado de la oferta es «Bueno»"),
])
def test_cada_problema_tiene_su_aviso(texto, aviso):
    [encontrado] = revisar_al_aprobar(texto, oferta())
    assert aviso in encontrado


def test_un_texto_correcto_no_produce_avisos():
    assert revisar_al_aprobar(BIEN, oferta()) == []
    assert revisar_al_aprobar(BIEN.replace("$300.000", "300 mil pesos").upper(), oferta()) == []


def test_sin_opciones_solo_mira_contacto_y_garantia():
    assert revisar_al_aprobar("Hola, ya la revisamos y cuesta $5.000", None) == []
    assert len(revisar_al_aprobar("Hola, 3209998877, con garantía", None)) == 2


def test_ninguno_de_los_117_originales_produce_avisos(tmp_path):
    p = cargar(Path("resultados"), tmp_path)
    textos = [t for v in p.ofertas for t in v.textos] + [v.texto for v in p.personas if v.texto]
    assert len(textos) == 117 and {t.estado for t in textos} == {"borrador"}
    assert [t.borrador_id for t in textos if revisar_al_aprobar(t.propuesta, t.oferta)] == []
