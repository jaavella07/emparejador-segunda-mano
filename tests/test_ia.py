import json
from datetime import date

import httpx2
import openai
import pytest

import cli
from core.emparejar import comparar, revisar_ofertas
from core.lectura import Busqueda, ErrorDeArchivo, Oferta
from ia.cliente import ClienteIA, ErrorIA, RespuestaCruda, Uso, tapar
from ia.esquemas import RevisionOferta, validar_revision

HOY = date(2026, 12, 23)
SANA = {"no_funciona": False, "es_medicamento": False, "trae_instrucciones": False, "cita": ""}
PEDIDO = httpx2.Request("POST", "https://prueba")


def oferta(id="O1", descripcion="Mesa café."):
    return Oferta(2, id, "Mesa", descripcion, "Hogar", "Muebles", "Bueno", 100000, "Bogotá",
                  "Ana Pérez", HOY, "3110000000", "Calle 1 # 2-3")


def busqueda(mensaje="Busco una mesa"):
    return Busqueda(2, "B1", mensaje, "Hogar", "Bogotá", 300000, "", HOY)


def error_429(codigo=None, espera=None):
    respuesta = httpx2.Response(429, request=PEDIDO, headers={"retry-after": espera} if espera else {})
    return openai.RateLimitError("429", response=respuesta, body={"code": codigo})


class Simulada:
    """Responde en orden lo que se le dé: un diccionario, un texto o un error."""

    def __init__(self, *respuestas):
        self.respuestas, self.enviados, self.modelos = list(respuestas), [], []

    def __call__(self, modelo, prompt, datos, esquema):
        self.enviados.append(datos)
        self.modelos.append(modelo)
        r = self.respuestas.pop(0)
        if isinstance(r, BaseException):
            raise r
        return RespuestaCruda(r if isinstance(r, str) else json.dumps(r), 100, 10)


@pytest.fixture
def crear(tmp_path):
    def _crear(*respuestas):
        esperas = []
        ia = ClienteIA("modelo", "", tmp_path / "c" / "ia.json", Simulada(*respuestas), esperas.append)
        ia.esperas = esperas
        return ia
    return _crear


def preguntar(ia, datos=None):
    return ia.preguntar("prompt", datos or {"a": 1}, RevisionOferta, lambda r: validar_revision(r, ["Mesa café, no abre"]))


def test_guarda_y_no_repite_la_llamada(crear):
    preguntar(crear(SANA))
    segunda = crear()
    preguntar(segunda)
    assert (segunda.gastado["modelo"], segunda.completo["modelo"]) == (Uso(), Uso(1, 100, 10))


def test_si_cambian_los_datos_se_pregunta_de_nuevo(crear):
    ia = crear(SANA, SANA)
    preguntar(ia)
    preguntar(ia, {"a": 2})
    assert ia.gastado["modelo"].llamadas == 2


def test_dos_modelos_comparten_cache_y_cuentan_aparte(crear):
    def con_redactor(ia):
        return ia.preguntar("prompt", {"a": 1}, RevisionOferta, lambda r: None, modelo="redactor")

    ia = crear(SANA, SANA)
    preguntar(ia)
    con_redactor(ia)
    assert ia.enviar.modelos == ["modelo", "redactor"]
    assert ia.gastado == {"modelo": Uso(1, 100, 10), "redactor": Uso(1, 100, 10)}
    segunda = crear()
    preguntar(segunda)
    con_redactor(segunda)
    assert segunda.completo == ia.completo and not any(u.llamadas for u in segunda.gastado.values())


def test_un_modelo_rechazado_no_detiene_al_otro(crear):
    respuesta = httpx2.Response(404, request=PEDIDO)
    ia = crear(openai.NotFoundError("404", response=respuesta, body=None), SANA)
    for datos in ({"a": 1}, {"a": 2}):
        with pytest.raises(ErrorIA, match="malo"):
            ia.preguntar("prompt", datos, RevisionOferta, lambda r: None, modelo="malo")
    preguntar(ia)
    assert ia.enviar.modelos == ["malo", "modelo"]


def test_lo_recibido_antes_de_interrumpir_queda_guardado(crear):
    ia = crear(SANA, KeyboardInterrupt())
    with pytest.raises(KeyboardInterrupt):
        revisar_ofertas([oferta("O1"), oferta("O2")], ia)
    assert len(json.loads(ia.ruta_cache.read_text("utf-8"))) == 1


def test_cache_danada_no_se_reemplaza(crear, tmp_path):
    ruta = tmp_path / "c" / "ia.json"
    ruta.parent.mkdir()
    ruta.write_text("{roto", "utf-8")
    with pytest.raises(ErrorDeArchivo):
        crear()
    assert ruta.read_text("utf-8") == "{roto"


def test_tres_429_y_se_completa_en_el_tercer_reintento(crear):
    ia = crear(error_429(), error_429(), error_429(espera="5"), SANA)
    preguntar(ia)
    assert ia.esperas == [2, 8, 5]


def test_cuatro_429_se_rinde(crear):
    with pytest.raises(ErrorIA):
        preguntar(crear(*[error_429()] * 4))


def test_sin_saldo_no_reintenta_ni_sigue_llamando(crear):
    ia = crear(error_429("insufficient_quota"))
    for datos in ({"a": 1}, {"a": 2}):
        with pytest.raises(ErrorIA, match="saldo"):
            preguntar(ia, datos)
    assert len(ia.enviar.enviados) == 1 and ia.esperas == []


@pytest.mark.parametrize("mala", [
    "no es json", {**SANA, "sobra": 1}, {**SANA, "no_funciona": True},
    {**SANA, "no_funciona": True, "cita": "está rota"}, openai.APITimeoutError(PEDIDO),
    openai.APIConnectionError(request=PEDIDO),
])
def test_una_mala_respuesta_se_reintenta_una_vez(crear, mala):
    assert preguntar(crear(mala, SANA)).cita == ""
    with pytest.raises(ErrorIA):
        preguntar(crear(mala, mala), {"a": 2})


def test_cita_con_otras_mayusculas_tildes_y_espacios(crear):
    assert preguntar(crear({**SANA, "no_funciona": True, "cita": "CAFE,  No Abre"})).no_funciona


def test_no_se_envian_datos_personales(crear):
    ia = crear(SANA, {"juicios": [{"oferta_id": "O1", "veredicto": "no", "motivo": "x", "por_confirmar": ""}]})
    o = oferta(descripcion="Pregunta por Ana. Ana pérez, 311 000 0000 o +57 3209998877, calle 1 # 2-3, Cra. 7 No. 12-30")
    revisar_ofertas([o], ia)
    comparar([busqueda("Llámame al 3105556677, vivo en Calle 9 # 8-7")], [o], ia)
    enviado = " ".join(ia.enviar.enviados)
    for dato in ("Ana", "pérez", "311", "320999", "310555", "alle 1", "Cra", "Calle 9", "100000", "Bogotá"):
        assert dato not in enviado
    assert "Mesa" in enviado


def test_tapar_no_toca_precios_ni_medidas():
    texto = "Vale $1.280.000, mide 120 x 60, 8 GB, modelo 2026"
    assert tapar(texto, "Vendedor 01", "3115550101", "Calle 45 # 12-30") == texto


@pytest.mark.parametrize("juicios", [
    [], [("O1", "sirve", "")], [("O1", "sirve", ""), ("O1", "no", "")],
    [("O1", "sirve", ""), ("O2", "no", ""), ("O3", "no", "")],
    [("O1", "puede_servir", ""), ("O2", "no", "")],
])
def test_juicios_incompletos_quedan_sin_evaluar(crear, juicios):
    mala = {"juicios": [dict(oferta_id=i, veredicto=v, motivo="x", por_confirmar=p) for i, v, p in juicios]}
    resultado = comparar([busqueda()], [oferta("O1"), oferta("O2")], crear(mala, mala))["B1"]
    assert resultado.juicios == {} and set(resultado.sin_evaluar) == {"O1", "O2"}


def test_ia_caida_nada_queda_como_no_sirve(crear):
    caida = openai.APIConnectionError(request=PEDIDO)
    revisiones = revisar_ofertas([oferta()], crear(caida, caida))
    comparacion = comparar([busqueda()], [oferta()], crear(caida, caida))["B1"]
    assert "O1" in revisiones.fallidas and not revisiones.por_oferta
    assert "O1" in comparacion.sin_evaluar and not comparacion.juicios


def test_lotes_de_20(crear):
    ofertas = [oferta(f"O{n}") for n in range(45)]
    lotes = [ofertas[:20], ofertas[20:40], ofertas[40:]]

    def enviar(modelo, prompt, datos, esquema):
        ids = [o["oferta_id"] for o in json.loads(datos)["ofertas"]]
        return RespuestaCruda(json.dumps({"juicios": [
            dict(oferta_id=i, veredicto="no", motivo="x", por_confirmar="") for i in ids]}), 1, 1)

    ia = crear()
    ia.enviar = enviar
    assert len(comparar([busqueda()], ofertas, ia)["B1"].juicios) == 45
    assert ia.gastado["modelo"].llamadas == len(lotes)


def ejecutar_cli(*extra):
    return cli.main(["--ofertas", "datos/ofertas.csv", "--busquedas", "datos/busquedas.csv", *extra])


def test_sin_env_lo_explica(capsys):
    assert ejecutar_cli() == 1
    assert capsys.readouterr().err.strip() == "Copia .env.example a .env"


def test_sin_modelo_redactor_dice_que_linea_agregar(capsys):
    cli.RUTA_ENV.write_text("OPENAI_API_KEY=\nMODELO_JUEZ=otro-modelo\n", "utf-8")
    assert ejecutar_cli() == 1
    assert "MODELO_REDACTOR=" in capsys.readouterr().err and not cli.RUTA_SALIDA.exists()


def test_sin_clave_ni_cache_termina_con_avisos(capsys):
    cli.RUTA_ENV.write_text("OPENAI_API_KEY=\nMODELO_JUEZ=otro-modelo\nMODELO_REDACTOR=redactor\n", "utf-8")
    assert ejecutar_cli("--solo", "B001") == 0
    salida = capsys.readouterr().out
    assert "otro-modelo" in salida and "sin_evaluar" in salida and "no se puede estimar" in salida
