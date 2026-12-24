"""La pantalla completa, con los resultados reales copiados a una carpeta temporal. Sin IA."""

import csv
import json
import shutil
import sys

import pytest
from streamlit.testing.v1 import AppTest

from core import estado, pantalla
from core.estado import guardar_confirmacion, guardar_texto, leer_confirmaciones, leer_textos
from core.pantalla import cargar
from core.lectura import ErrorDeArchivo

ID = "mensaje-O001-B001"
PUB = "publicacion-O012"  # la primera oferta de la pantalla


@pytest.fixture(autouse=True)
def resultados(monkeypatch):
    shutil.copytree("resultados", pantalla.RUTA_RESULTADOS)
    monkeypatch.setattr(sys, "argv", ["app_streamlit.py"])


def abrir():
    app = AppTest.from_file("../app_streamlit.py", default_timeout=60).run()
    assert not app.exception
    return app


def todo(app, tipos=("text", "code", "error", "warning", "caption", "success", "text_area")):
    return "\n".join(str(e.value) for tipo in tipos for e in app.get(tipo))


def boton(app, clave):
    return next((b for b in app.button if b.key == clave), None)


def guardado(id=PUB):
    return next((t for t in leer_textos(pantalla.RUTA_ESTADO) if t.borrador_id == id), None)


def editar_ejecucion(**cambios):
    ruta = pantalla.RUTA_RESULTADOS / "ejecucion.json"
    ruta.write_text(json.dumps(json.loads(ruta.read_text("utf-8")) | cambios), "utf-8")


# --- Lo que se ve ---

def test_abre_con_39_ofertas_y_el_filtro_muestra_las_100():
    app = abrir()
    assert [t.label for t in app.tabs] == ["Ofertas", "Personas", "Destacados", "Por confirmar", "Avisos"]
    assert "39 ofertas" in todo(app.tabs[0]) and boton(app, f"aprobar-{PUB}")
    assert not app.tabs[0].code  # sin aprobar nada, nada se puede copiar
    assert not pantalla.RUTA_ESTADO.exists()  # abrir no escribe
    app.radio(key="filtro-ofertas").set_value("Todas").run()
    assert "100 ofertas" in todo(app.tabs[0]) and "nadie busca algo así" in todo(app.tabs[0])
    antes = len(app.tabs[0].text)
    boton(app, "mas-ofertas").click().run()
    assert len(app.tabs[0].text) > antes


def test_destacados_y_por_confirmar():
    app = abrir()
    semana = app.selectbox(key="semana")
    assert len(semana.options) == 7 and semana.options[0] == "Del 07/12/2026 al 13/12/2026"
    assert "3 personas en Bogotá" in todo(app.tabs[2]) and "Su publicación: en borrador" in todo(app.tabs[2])
    semana.select_index(6).run()
    assert "no tiene destacados" in todo(app.tabs[2])
    assert "17 ofertas" in todo(app.tabs[3])


def test_el_vendedor_solo_aparece_en_por_confirmar():
    app = abrir()
    app.radio(key="filtro-ofertas").set_value("Todas").run()
    app.session_state["cuantas-ofertas"] = 100
    app.run()
    assert "100 ofertas" in todo(app.tabs[0]) and boton(app, "mas-ofertas") is None
    for n, visible in enumerate([False, False, False, True, False]):
        visto = todo(app.tabs[n]) + "".join(str(h.proto) for h in app.tabs[n].get("html"))
        assert ("Vendedor " in visto) == ("311555" in visto) == visible
        assert "Calle " not in visto


def test_opciones_personas_y_motivo_con_dos_precios():
    p = cargar(pantalla.RUTA_RESULTADOS, pantalla.RUTA_ESTADO)
    assert [x.busqueda_id for v in p.ofertas if v.oferta.oferta_id == "O001" for x in v.personas] \
        == ["B001", "B010", "B012"]
    app = abrir()
    personas = todo(app.tabs[1])
    assert "Cuesta $280.000 y el tope es $350.000." in personas
    assert any(e.label == "Ver 1 más" for e in app.tabs[1].expander)
    explicaciones = {v.busqueda.busqueda_id: v.explicacion for v in p.personas}
    assert "otra ciudad" in explicaciones["B016"] and "No hay nada" in explicaciones["B024"]
    assert explicaciones["B016"] in personas and explicaciones["B024"] in personas


def test_los_avisos_no_usan_palabras_tecnicas():
    ruta = pantalla.RUTA_RESULTADOS / "avisos.csv"
    with open(ruta, "a", encoding="utf-8", newline="") as archivo:
        csv.writer(archivo, delimiter=";").writerows([
            ("ofertas.csv", 9, "O008", "dato_vacio", "Está vacío: titulo, telefono_contacto."),
            ("ofertas.csv", 9, "O008", "sin_borrador",
             "No se redactó la publicación. No hay clave de OpenAI y esta respuesta no está guardada.")])
    visto = todo(abrir().tabs[4])
    assert "Está vacío: título, teléfono." in visto
    assert "No se redactó la publicación. Se intentará otra vez" in visto and "OpenAI" not in visto


def test_textos_raros_se_ven_como_texto():
    raro = "<script>alert(1)</script> **negrita** $1 y $2 :smile:"
    for nombre in ("destacados.csv", "coincidencias.csv"):
        ruta = pantalla.RUTA_RESULTADOS / nombre
        ruta.write_text(ruta.read_text("utf-8-sig").replace("Portátil Lenovo ThinkPad", raro), "utf-8-sig")
    app = abrir()
    assert raro in todo(app.tabs[1])
    html = "".join(str(h.proto) for h in app.tabs[2].get("html"))
    assert "&lt;script&gt;" in html and "<script>" not in html
    assert not any(raro in m.value for m in app.markdown)


# --- Corregir, aprobar y descartar ---

def test_corregir_cerrar_y_abrir():
    app = abrir()
    propuesta = app.text_area(key=f"texto-{PUB}").value
    app.text_area(key=f"texto-{PUB}").set_value(propuesta + "\n¡Mía!").run()
    assert guardado().estado == "borrador"
    app = abrir()
    assert app.text_area(key=f"texto-{PUB}").value == propuesta + "\n¡Mía!"
    boton(app, f"propuesta-{PUB}").click().run()
    assert app.text_area(key=f"texto-{PUB}").value == propuesta == guardado().texto
    assert boton(app, f"propuesta-{PUB}") is None


def test_corregir_y_aprobar_en_el_mismo_clic_y_volver():
    app = abrir()
    nuevo = app.text_area(key=f"texto-{PUB}").value + "\n¡Mía!"
    app.text_area(key=f"texto-{PUB}").set_value(nuevo)
    boton(app, f"aprobar-{PUB}").click().run()
    assert (guardado().estado, guardado().texto) == ("aprobado", nuevo)
    assert [c.value for c in app.tabs[0].code] == [nuevo]
    assert not [t for t in app.text_area if t.key == f"texto-{PUB}"]
    boton(app, f"volver-{PUB}").click().run()
    assert app.text_area(key=f"texto-{PUB}").value == nuevo and not app.tabs[0].code


def test_descartar_y_recuperar():
    app = abrir()
    faltan = [c.value for c in app.tabs[0].caption if c.value.startswith("Falta")][0]
    boton(app, f"descartar-{PUB}").click().run()
    assert [c.value for c in app.tabs[0].caption if c.value.startswith("Falta")][0] != faltan
    boton(app, f"recuperar-{PUB}").click().run()
    assert guardado().estado == "borrador" and boton(app, f"aprobar-{PUB}")


def test_vacio_no_se_aprueba():
    app = abrir()
    app.text_area(key=f"texto-{PUB}").set_value("  ").run()
    boton(app, f"aprobar-{PUB}").click().run()
    assert "está vacío" in todo(app) and guardado().estado == "borrador"
    assert boton(app, f"igual-{PUB}") is None


def test_avisa_y_deja_aprobar_de_todas_formas():
    app = abrir()
    texto = app.text_area(key=f"texto-{PUB}").value.replace("$980.000", "$900.000")
    app.text_area(key=f"texto-{PUB}").set_value(texto).run()
    boton(app, f"aprobar-{PUB}").click().run()
    assert "El texto dice $900.000 y la oferta cuesta $980.000." in todo(app)
    assert guardado().estado == "borrador"
    boton(app, f"seguir-{PUB}").click().run()
    assert boton(app, f"igual-{PUB}") is None
    boton(app, f"aprobar-{PUB}").click().run()
    boton(app, f"igual-{PUB}").click().run()
    assert guardado().estado == "aprobado"


def test_si_no_se_guarda_lo_dice_y_conserva_el_cuadro(monkeypatch):
    app = abrir()

    def falla(*_):
        raise PermissionError
    with monkeypatch.context() as m:
        m.setattr(estado.os, "replace", falla)
        m.setattr(estado.time, "sleep", lambda _: None)
        app.text_area(key=f"texto-{PUB}").set_value("Lo mío").run()
        assert "No se guardó" in todo(app) and app.text_area(key=f"texto-{PUB}").value == "Lo mío"
    app.run()
    assert guardado().texto == "Lo mío"


# --- Cambios en los datos ---

def datos_de(id):
    p = cargar(pantalla.RUTA_RESULTADOS, pantalla.RUTA_ESTADO)
    return next(t for v in p.ofertas for t in v.textos if t.borrador_id == id).datos


def test_si_cambio_el_precio_vuelve_a_borrador_y_corregir_no_borra_el_aviso():
    guardar_texto(pantalla.RUTA_ESTADO, PUB, "aprobado", "Mi texto",
                  datos_de(PUB).model_copy(update={"precio_cop": 900000}))
    app = abrir()
    assert app.text_area(key=f"texto-{PUB}").value == "Mi texto"
    assert "precio: antes $900.000, ahora $980.000" in todo(app) and boton(app, f"propuesta-{PUB}")
    app.text_area(key=f"texto-{PUB}").set_value("Otro").run()
    app.run()
    assert "precio: antes $900.000, ahora $980.000" in todo(app)
    boton(app, f"aprobar-{PUB}").click().run()
    boton(app, f"igual-{PUB}").click().run()
    assert guardado().estado == "aprobado" and "antes $900.000" not in todo(app)


def test_un_aprobado_sin_borrador_se_lee_y_no_se_copia():
    guardar_texto(pantalla.RUTA_ESTADO, "mensaje-O001-B999", "aprobado", "Texto viejo", datos_de(ID))
    app = abrir()
    assert "Texto viejo" in todo(app.tabs[4]) and not app.code


def test_csv_cambiados_se_lee_pero_no_se_toca():
    guardar_texto(pantalla.RUTA_ESTADO, PUB, "aprobado", "Mi texto", datos_de(PUB))
    editar_ejecucion(huella="otra")
    app = abrir()
    assert pantalla.CSV_CAMBIADOS in [w.value for w in app.warning]
    assert not app.code and "Mi texto" in todo(app)
    assert all(b.disabled for b in app.button if b.key.startswith(("aprobar-", "volver-", "descartar-")))


# --- Por confirmar ---

def test_responder_o022_cambiar_y_borrar():
    app = abrir()
    boton(app, "guardar-O022").click().run()
    assert "Escribe o elige una respuesta" in todo(app)
    app.radio(key="estado-O022").set_value("Bueno")
    boton(app, "guardar-O022").click().run()
    assert "Guardado. Se tendrá en cuenta" in todo(app.tabs[3]) and "estado Bueno" in todo(app.tabs[3])
    boton(app, "no-ofrecer-O022").click().run()
    [c] = leer_confirmaciones(pantalla.RUTA_ESTADO)
    assert not c.ofrecer
    boton(app, "borrar-O022").click().run()
    assert leer_confirmaciones(pantalla.RUTA_ESTADO) == [] and "Guardado." not in todo(app.tabs[3])


def test_responder_un_precio():
    app = abrir()
    app.text_input(key="precio-O010").set_value("mucho")
    boton(app, "guardar-O010").click().run()
    assert "No entiendo ese precio" in todo(app) and not pantalla.RUTA_ESTADO.exists()
    app.text_input(key="precio-O010").set_value("$150.000")
    boton(app, "guardar-O010").click().run()
    assert leer_confirmaciones(pantalla.RUTA_ESTADO)[0].precio_cop == 150000


def test_o004_dice_que_confirmar_no_basta():
    visto = todo(abrir().tabs[3])
    assert "Aunque confirmes estos datos, no se va a ofrecer." in visto and "no funciona" in visto


def test_cambiar_una_respuesta_ya_aplicada_bloquea_sus_textos():
    o = next(v.oferta for v in cargar(pantalla.RUTA_RESULTADOS, pantalla.RUTA_ESTADO).ofertas
             if v.oferta.oferta_id == "O012")
    guardar_texto(pantalla.RUTA_ESTADO, PUB, "aprobado", "Mi texto", datos_de(PUB))
    guardar_confirmacion(pantalla.RUTA_ESTADO, o, estado_oferta="Bueno")
    aplicada = dict(oferta_id="O012", ofrecer=True, precio_cop=None, estado_oferta="Bueno")
    editar_ejecucion(confirmaciones=[aplicada])
    assert [c.value for c in abrir().tabs[0].code] == ["Mi texto"]
    guardar_confirmacion(pantalla.RUTA_ESTADO, o, estado_oferta="Excelente")
    app = abrir()
    assert not app.code and pantalla.RESPUESTA_SIN_APLICAR in todo(app.tabs[0])


# --- Fallos ---

def test_sin_resultados_o_incompletos():
    (pantalla.RUTA_RESULTADOS / "ejecucion.json").unlink()
    app = abrir()
    assert "Todavía no hay resultados preparados" in todo(app) and not app.tabs


def test_sin_un_csv_dice_cual_falta():
    editar_ejecucion(ofertas="datos/no_existe.csv")
    assert "no_existe.csv" in todo(abrir())


def test_estado_danado_se_explica_y_se_conserva():
    pantalla.RUTA_ESTADO.mkdir()
    ruta = pantalla.RUTA_ESTADO / "textos.json"
    ruta.write_text("{roto", "utf-8")
    app = abrir()
    assert "dañado" in todo(app) and ruta.read_text("utf-8") == "{roto"


def test_error_inesperado_sin_detalles_tecnicos(monkeypatch, capsys):
    def falla(*_):
        raise RuntimeError("detalle interno")
    monkeypatch.setattr(pantalla, "cargar", falla)
    app = abrir()
    assert "Algo salió mal" in todo(app) and "detalle interno" not in todo(app)
    assert "detalle interno" in capsys.readouterr().err


def test_otras_carpetas(monkeypatch, tmp_path):
    shutil.move(pantalla.RUTA_RESULTADOS, tmp_path / "otros")
    monkeypatch.setattr(sys, "argv", ["app_streamlit.py", "--resultados", str(tmp_path / "otros"),
                                      "--estado", str(tmp_path / "otro_estado")])
    app = abrir()
    boton(app, f"descartar-{PUB}").click().run()
    assert (tmp_path / "otro_estado" / "textos.json").exists() and not pantalla.RUTA_ESTADO.exists()


def test_cargar_sin_carpeta(tmp_path):
    with pytest.raises(ErrorDeArchivo, match="README"):
        cargar(tmp_path / "nada", tmp_path)
