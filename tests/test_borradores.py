import json
from datetime import date

import httpx2
import openai
import pytest

from core.borradores import (
    Encargo, armar, avisos_sin_borrador, estilo_gancho, fuente_de, por_redactar, redactar,
    validar_partes,
)
from core.emparejar import Comparacion, Revisiones, etiquetar
from core.lectura import Busqueda, Oferta
from ia.cliente import ClienteIA, RespuestaCruda
from ia.esquemas import (
    Comprobacion, Juicio, PartesMensaje, PartesPublicacion, PartesSinOpciones, RespuestaInvalida,
    RevisionOferta,
)
from ia.prompts import ESTILOS_GANCHO

HOY = date(2026, 12, 23)
PEDIDO = httpx2.Request("POST", "https://prueba")
SANA = dict(no_funciona=False, es_medicamento=False, trae_instrucciones=False, cita="")


def oferta(id="O1", fila=2, dia=8, estado="Bueno", precio=300000, ciudad="Bogotá", **cambios):
    datos = dict(titulo="Estantería metálica", descripcion="Estantería metálica de 2 puertas.",
                 categoria="Hogar", subcategoria="Muebles", vendedor="Ana Pérez",
                 telefono_contacto="3110000000", direccion_retiro="Calle 1 # 2-3")
    return Oferta(fila=fila, oferta_id=id, estado=estado, precio_cop=precio, ciudad=ciudad,
                  fecha_publicacion=date(2026, 12, dia) if dia else None, **datos | cambios)


def busqueda(id="B1", dia=1, ciudad="Bogotá", mensaje="Busco una estantería"):
    return Busqueda(2, id, mensaje, "Hogar", ciudad, 900000, "", date(2026, 12, dia) if dia else None)


def publicacion(**c):
    return PartesPublicacion(
        **dict(gancho="¡Llegó! ✨", descripcion="Estantería metálica.", pronombre="la") | c)


def mensaje(**c):
    return PartesMensaje(
        **dict(buscaba="una estantería", producto="una estantería metálica", pronombre="la") | c)


# --- Qué se redacta ---

def planear(ofertas, busquedas, veredictos, marcas=None, fallidas=()):
    """veredictos: (búsqueda, oferta) -> veredicto. Lo que falte es «no»."""
    comparaciones = {b.busqueda_id: Comparacion({o.oferta_id: Juicio(
        oferta_id=o.oferta_id, veredicto=veredictos.get((b.busqueda_id, o.oferta_id), "no"),
        motivo="x", por_confirmar="y") for o in ofertas}) for b in busquedas}
    revisiones = Revisiones(
        {o.oferta_id: RevisionOferta(**SANA | (marcas or {}).get(o.oferta_id, {}))
         for o in ofertas if o.oferta_id not in fallidas}, {i: "caída" for i in fallidas})
    coincidencias, resumenes = etiquetar(busquedas, ofertas, revisiones, comparaciones)
    return por_redactar(ofertas, busquedas, coincidencias, resumenes, revisiones, comparaciones)


def test_solo_ofertas_y_coincidencias_listas():
    ofertas = [oferta("O1"), oferta("O2", precio=None), oferta("O3", estado="Por revisar"), oferta("O4"),
               oferta("O5"), oferta("O6", ciudad="Cali"), oferta("O7", precio=150)]
    todas = {("B1", o.oferta_id): "sirve" for o in ofertas} | {("B2", "O1"): "puede_servir"}
    encargos, descartados = planear(ofertas, [busqueda("B1"), busqueda("B2")], todas,
                                    {"O4": dict(no_funciona=True)}, fallidas=["O5"])
    assert [e.borrador_id for e in encargos] == ["publicacion-O1", "publicacion-O6", "mensaje-O1-B1"]
    assert descartados == []


def test_sin_ciudad_no_hay_publicacion_y_se_avisa():
    encargos, descartados = planear([oferta(ciudad="")], [], {})
    [aviso] = avisos_sin_borrador(descartados, "o.csv", "b.csv")
    assert encargos == [] and (aviso.id, aviso.tipo) == ("O1", "sin_borrador")
    assert "ciudad" in aviso.detalle


def test_sin_opciones_salvo_medicamentos():
    encargos, descartados = planear([oferta()], [busqueda("B1"), busqueda("B2")],
                                    {("B2", "O1"): "sirve"}, {"O1": dict(es_medicamento=True)})
    assert [e.borrador_id for e in encargos] == ["sin_opciones-B1"]
    [aviso] = avisos_sin_borrador(descartados, "o.csv", "b.csv")
    assert (aviso.archivo, aviso.id) == ("b.csv", "B2") and "medicamento" in aviso.detalle


def test_avisos_de_varias_personas_y_varios_productos():
    ofertas = [oferta("O1", telefono_contacto="1"), oferta("O2", telefono_contacto="2")]
    personas = [busqueda(i) for i in ("B1", "B2", "B3")]
    veredictos = {(b.busqueda_id, "O1"): "sirve" for b in personas} | {("B1", "O2"): "sirve"}
    encargos, _ = planear(ofertas, personas, veredictos, {"O2": dict(trae_instrucciones=True)})
    avisos = {e.borrador_id: e.avisos for e in encargos}
    assert avisos["mensaje-O1-B1"] == [
        "Este producto también le sirve a B2 y B3: ofrécelo a una persona a la vez",
        "A esta persona también le sirve O2: no le escribas dos veces"]
    assert len(avisos["mensaje-O1-B2"]) == 1
    assert "instrucción" in avisos["publicacion-O2"][0] and "instrucción" in avisos["mensaje-O2-B1"][0]


# --- Plantillas ---

def test_publicacion_completa():
    partes = publicacion(descripcion="Estantería \n metálica. ")
    assert armar(Encargo("publicacion", oferta()), partes, HOY) == (
        "¡Llegó! ✨\nEstantería metálica.\n💰 $300.000\n📍 Entrega en Bogotá\n"
        "¿La quieres? Escríbenos por DM y te la apartamos 24 horas.\n#DeSegundaPeroDePrimera")


@pytest.mark.parametrize("pronombre, llego, no_llega, final", [
    ("lo", "Nos llegó", "no nos ha llegado x que se ajuste a tu presupuesto", "apenas llegue uno."),
    ("la", "Nos llegó", "no nos ha llegado x que se ajuste a tu presupuesto", "apenas llegue una."),
    ("los", "Nos llegaron", "no nos han llegado x que se ajusten a tu presupuesto", "apenas lleguen unos."),
    ("las", "Nos llegaron", "no nos han llegado x que se ajusten a tu presupuesto", "apenas lleguen unas."),
])
def test_los_cuatro_pronombres(pronombre, llego, no_llega, final):
    p = armar(Encargo("publicacion", oferta()), publicacion(pronombre=pronombre), HOY)
    assert f"¿{pronombre.capitalize()} quieres?" in p and f"te {pronombre} apartamos" in p
    m = armar(Encargo("mensaje", oferta(), busqueda()), mensaje(producto="x.", pronombre=pronombre), HOY)
    assert f"{llego} x, por $300.000, para entregar en Bogotá. ¿Te {pronombre} aparto 24 horas" in m
    s = armar(Encargo("sin_opciones", busqueda=busqueda()),
              PartesSinOpciones(buscaba="x", pronombre=pronombre, pide_medicamento=False), HOY)
    assert no_llega in s and final in s


@pytest.mark.parametrize("publicada, recibida, contaste, llego", [
    (8, 1, "👋 Hace unos días nos contaste", "Nos llegó"), (1, 1, "👋 Hace unos días", "Nos llegó"),
    (1, 21, "👋 Hace unos días", "Tenemos"), (30, 22, "👋 Nos contaste", "Nos llegó"),
    (30, 23, "👋 Nos contaste", "Nos llegó"), (1, 28, "👋 Nos contaste", "Tenemos"),
    (None, 1, "👋 Hace unos días", "Tenemos"), (8, None, "👋 Nos contaste", "Tenemos"),
])
def test_frases_segun_las_fechas(publicada, recibida, contaste, llego):
    texto = armar(Encargo("mensaje", oferta(dia=publicada), busqueda(dia=recibida)), mensaje(), HOY)
    assert contaste in texto and f". {llego} una estantería" in texto


# --- Rechazos del código ---

@pytest.mark.parametrize("descripcion", [
    "", " . ", "Tiene 5 niveles.", "Tiene cinco niveles.", "Vale $ poco.", "Linda #oferta",
    "Escribe al 3209998877", "Está en la Calle 1 # 2-3", "La vende Ana.", "Es de [dato oculto].",
    "Con garantía.", "Garantizada.", "Nosotros la probamos.", "Ya está revisada.",
    "La probaremos antes.", "Marta la revisó.", "Se entrega en BOGOTA.",
])
def test_partes_rechazadas(descripcion):
    encargo = Encargo("publicacion", oferta())
    with pytest.raises(RespuestaInvalida):
        validar_partes(encargo, publicacion(descripcion=descripcion), fuente_de(encargo))


@pytest.mark.parametrize("descripcion", [
    "Tiene 2 puertas y está en buen estado.", "Tiene dos puertas.", "Según su dueño funciona bien.",
    "Es una de las que más buscan.",
])
def test_partes_aceptadas(descripcion):
    encargo = Encargo("publicacion", oferta())
    validar_partes(encargo, publicacion(descripcion=descripcion), fuente_de(encargo))


@pytest.mark.parametrize("estado, dicho, vale", [
    ("Excelente", "Está en buen estado.", False), ("Excelente", "Está en excelente estado.", True),
    ("Bueno", "Está en excelente estado.", False), ("Bueno", "Está nueva.", False),
    ("BUENO", "Está en buen estado.", True), ("Nuevo", "Está en buen estado.", False),
    ("Nuevo", "Está nueva.", True), ("Usado", "Está en buen estado.", True),
])
def test_el_estado_debe_ser_el_del_csv(estado, dicho, vale):
    encargo = Encargo("publicacion", oferta(estado=estado))
    if vale:
        return validar_partes(encargo, publicacion(descripcion=dicho), fuente_de(encargo))
    with pytest.raises(RespuestaInvalida, match="el estado es"):
        validar_partes(encargo, publicacion(descripcion=dicho), fuente_de(encargo))


def test_si_marta_confirmo_el_estado_no_dice_por_revisar():
    partes = publicacion(descripcion="Artículo en estado por revisar.")
    for confirmado in (False, True):
        encargo = Encargo("publicacion", oferta(estado_de_marta=confirmado))
        if confirmado:
            with pytest.raises(RespuestaInvalida, match="por revisar"):
                validar_partes(encargo, partes, fuente_de(encargo))
        else:
            validar_partes(encargo, partes, fuente_de(encargo))


# --- Redacción y segunda IA, simuladas ---

class Simulada:
    """Entrega las partes en orden y, como segunda IA, señala las frases prohibidas."""

    def __init__(self, *partes, prohibidas=()):
        self.partes, self.prohibidas, self.enviados = list(partes), prohibidas, []

    def __call__(self, modelo, prompt, datos, esquema):
        self.enviados.append((modelo, json.loads(datos)))
        if esquema is Comprobacion:
            escrito = " ".join(json.loads(datos)["borrador"].values())
            respuesta = Comprobacion(sin_respaldo=[f for f in self.prohibidas if f in escrito])
        else:
            respuesta = self.partes.pop(0) if len(self.partes) > 1 else self.partes[0]
        return RespuestaCruda(respuesta.model_dump_json(), 10, 1)


@pytest.fixture
def correr(tmp_path):
    def _correr(encargos, simulada):
        ia = ClienteIA("juez", "", tmp_path / "ia.json", simulada, lambda s: None)
        return redactar(encargos, "EJEMPLOS\r\nDE MARTA", ia, "redactor", HOY), ia
    return _correr


INVENTO = "resistente y con varios niveles"
MALA = publicacion(descripcion=f"Estantería metálica, {INVENTO}.")


def test_texto_bueno(correr):
    simulada = Simulada(publicacion())
    ([borrador], faltantes), _ = correr([Encargo("publicacion", oferta())], simulada)
    assert borrador.texto.startswith("¡Llegó! ✨\n") and faltantes == []
    assert [m for m, _ in simulada.enviados] == ["redactor", "juez"]


def test_un_invento_se_reescribe_una_vez(correr):
    simulada = Simulada(MALA, publicacion(), prohibidas=[INVENTO])
    ([borrador], _), _ = correr([Encargo("publicacion", oferta())], simulada)
    assert INVENTO not in borrador.texto
    assert simulada.enviados[2][1]["correccion"]["frases_sin_respaldo"] == [INVENTO]


def test_dos_inventos_y_no_hay_borrador(correr):
    simulada = Simulada(MALA, prohibidas=[INVENTO])
    (borradores, [faltante]), _ = correr([Encargo("publicacion", oferta())], simulada)
    assert borradores == [] and INVENTO in faltante.motivo


def test_un_fallo_no_afecta_a_los_demas_y_el_medicamento_se_detecta(correr):
    def enviar(modelo, prompt, datos, esquema):
        if "Busco algo para la tos" in datos:
            r = PartesSinOpciones(buscaba="", pronombre="lo", pide_medicamento=True)
        elif "Estantería rota" in datos:
            raise openai.APIConnectionError(request=PEDIDO)
        else:
            r = Comprobacion(sin_respaldo=[]) if esquema is Comprobacion else publicacion()
        return RespuestaCruda(r.model_dump_json(), 1, 1)

    encargos = [Encargo("publicacion", oferta("O1", titulo="Estantería rota")),
                Encargo("publicacion", oferta("O2")),
                Encargo("sin_opciones", busqueda=busqueda(mensaje="Busco algo para la tos"))]
    (borradores, faltantes), _ = correr(encargos, enviar)
    assert [b.encargo.borrador_id for b in borradores] == ["publicacion-O2"]
    assert "OpenAI" in faltantes[0].motivo and "medicamento" in faltantes[1].motivo


def test_consultas_iguales_a_la_vez_se_pagan_una_sola_vez(correr):
    encargos = [Encargo("mensaje", oferta(f"O{n}"), busqueda()) for n in range(8)]
    (borradores, _), ia = correr(encargos, Simulada(mensaje()))
    assert len(borradores) == 8
    assert ia.gastado["redactor"].llamadas == ia.gastado["juez"].llamadas == 1


def test_el_estilo_del_gancho_depende_solo_del_id():
    estilos = [estilo_gancho(oferta(f"O{n:03}")) for n in range(1, 101)]
    assert set(estilos) == set(ESTILOS_GANCHO)
    assert estilo_gancho(oferta("O001", titulo="Otra", precio=1)) == estilos[0]


def test_no_se_envian_datos_del_vendedor(correr):
    o = oferta(descripcion="Pregunta por Ana al 311 000 0000, Calle 1 # 2-3", estado="Bueno, dice Ana")
    simulada = Simulada(mensaje())
    correr([Encargo("mensaje", o, busqueda(mensaje="Mi celular es 3209998877"))], simulada)
    assert len(simulada.enviados) == 2
    for _, datos in simulada.enviados:
        for dato in ("Ana", "311", "320999", "Calle", "300000", "O1", "B1"):
            assert dato not in json.dumps(datos, ensure_ascii=False)


def test_frase_senalada_que_no_esta_en_el_texto_se_rechaza(correr):
    def enviar(modelo, prompt, datos, esquema):
        r = Comprobacion(sin_respaldo=["otra cosa"]) if esquema is Comprobacion else publicacion()
        return RespuestaCruda(r.model_dump_json(), 1, 1)

    (borradores, [faltante]), _ = correr([Encargo("publicacion", oferta())], enviar)
    assert borradores == [] and "señaló" in faltante.motivo
