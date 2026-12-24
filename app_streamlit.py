"""La pantalla de Marta. Solo muestra y recibe clics: las reglas están en core/."""

import argparse
import sys
import traceback
from html import escape
from pathlib import Path

import streamlit as st

from core import pantalla
from core.borradores import revisar_al_aprobar
from core.estado import (
    APROBADO, BORRADOR, DESCARTADO, borrar_confirmacion, guardar_confirmacion, guardar_texto,
)
from core.lectura import ErrorDeArchivo, leer_monto
from core.reglas import pesos

OFERTAS_A_LA_VEZ = 10
OPCIONES_POR_PERSONA = 3
ESTADOS = ("Nuevo", "Excelente", "Bueno")
ETIQUETAS = {BORRADOR: ("Borrador", "orange"), APROBADO: ("Aprobado", "green"),
             DESCARTADO: ("Descartado", "gray")}


# Lo que viene de los CSV o de la IA se muestra siempre con st.text, st.html con escape o st.code.
# Con st.markdown o st.write, dos precios con «$» se convertirían en una fórmula.

def titulo(texto: str) -> None:
    st.html(f'<div style="font-size:1.25rem;font-weight:600">{escape(texto)}</div>')


def notas(avisos: list[str], icono: str = "⚠️") -> None:
    for aviso in avisos:
        st.text(f"{icono} {aviso}")


def error(frase: str, detalle: str = "") -> None:
    st.error(frase)
    if detalle:
        st.text(detalle)


def intentar(accion, *args, **kwargs) -> bool:
    """Guarda. Si no se puede, lo dice y deja todo como estaba en la pantalla."""
    try:
        accion(*args, **kwargs)
        return True
    except ErrorDeArchivo as problema:
        error("No se guardó. Tu texto sigue aquí.", str(problema))
        return False


# --- Un texto: corregir, aprobar, descartar y copiar ---

def mostrar_texto(t: pantalla.Texto, estado: Path) -> None:
    nombre, color = ETIQUETAS[t.estado]
    st.badge(nombre, color=color)
    notas(t.avisos)
    if t.cambios:
        st.warning("La oferta o la búsqueda cambió desde que trabajaste en este texto. "
                   + ("Sigue descartado." if t.estado == DESCARTADO else "Revísalo y apruébalo de nuevo."))
        notas(t.cambios, "•")
    if t.estado == BORRADOR:
        _borrador(t, estado)
    elif t.estado == APROBADO:
        _aprobado(t, estado)
    else:
        st.text(t.actual)
        if st.button("Recuperar", key=f"recuperar-{t.borrador_id}", disabled=_solo_lectura(t)):
            _cambiar_estado(t, estado, BORRADOR)
    if t.bloqueo:
        st.caption(t.bloqueo)


def _solo_lectura(t: pantalla.Texto) -> bool:
    return t.bloqueo == pantalla.CSV_CAMBIADOS


def _cambiar_estado(t: pantalla.Texto, estado: Path, nuevo: str) -> None:
    if intentar(guardar_texto, estado, t.borrador_id, nuevo, t.actual, t.datos_al_corregir):
        st.rerun()


def _aprobado(t: pantalla.Texto, estado: Path) -> None:
    if t.bloqueo:
        st.text(t.actual)
    else:
        st.caption("Para copiarlo, usa el botón de la esquina derecha del texto.")
        st.code(t.actual, language=None, wrap_lines=True)
    if st.button("Volver a corregir", key=f"volver-{t.borrador_id}", disabled=_solo_lectura(t)):
        _cambiar_estado(t, estado, BORRADOR)


def _borrador(t: pantalla.Texto, estado: Path) -> None:
    cuadro, base, revision = (f"{p}-{t.borrador_id}" for p in ("texto", "base", "revision"))
    memoria = st.session_state
    # El cuadro toma lo guardado, salvo que tenga algo escrito que todavía no se pudo guardar.
    if cuadro not in memoria or base not in memoria or memoria[cuadro] == memoria[base]:
        memoria[cuadro] = memoria[base] = t.actual
    texto = st.text_area("Texto", key=cuadro, height=200, label_visibility="collapsed",
                         disabled=_solo_lectura(t))
    if texto != memoria[base] and not _solo_lectura(t):
        if intentar(guardar_texto, estado, t.borrador_id, BORRADOR, texto, t.datos_al_corregir):
            memoria[base] = texto
            st.caption("Guardado.")

    def decidir(nuevo: str, contenido: str, datos) -> None:
        if intentar(guardar_texto, estado, t.borrador_id, nuevo, contenido, datos):
            memoria.pop(base, None)
            memoria.pop(revision, None)
            st.rerun()

    if texto != t.propuesta:
        with st.expander("Ver la propuesta de la aplicación", expanded=bool(t.cambios)):
            st.text(t.propuesta)
    with st.container(horizontal=True):
        aprobar = st.button("Aprobar", key=f"aprobar-{t.borrador_id}", type="primary",
                            disabled=bool(t.bloqueo))
        descartar = st.button("Descartar", key=f"descartar-{t.borrador_id}", disabled=_solo_lectura(t))
        propuesta = texto != t.propuesta and st.button(
            "Usar la propuesta", key=f"propuesta-{t.borrador_id}", disabled=_solo_lectura(t))
    if descartar:
        decidir(DESCARTADO, texto, t.datos_al_corregir)
    if propuesta:
        decidir(BORRADOR, t.propuesta, t.datos)
    if aprobar and not texto.strip():
        st.warning("El texto está vacío. Escribe algo antes de aprobarlo.")
    elif aprobar:
        if not revisar_al_aprobar(texto, t.oferta):
            decidir(APROBADO, texto, t.datos)
        else:
            memoria[revision] = texto
    if memoria.get(revision) == texto and texto.strip() and not t.bloqueo:
        st.warning("Antes de aprobarlo, mira esto:")
        notas(revisar_al_aprobar(texto, t.oferta), "•")
        with st.container(horizontal=True):
            if st.button("Aprobar de todas formas", key=f"igual-{t.borrador_id}"):
                decidir(APROBADO, texto, t.datos)
            if st.button("Seguir corrigiendo", key=f"seguir-{t.borrador_id}"):
                memoria.pop(revision)
                st.rerun()


# --- Pestañas ---

def precio_de(oferta) -> str:
    return "sin precio" if oferta.precio_cop is None else pesos(oferta.precio_cop)


def ficha(oferta) -> None:
    titulo(f"{oferta.titulo or 'Sin título'} ({oferta.oferta_id})")
    st.text(oferta.descripcion)
    fecha = f"{oferta.fecha_publicacion:%d/%m/%Y}" if oferta.fecha_publicacion else "sin fecha"
    st.text(f"{oferta.ciudad or 'Sin ciudad'} · {precio_de(oferta)} · "
            f"Estado: {oferta.estado or 'sin anotar'} · {fecha}")


def pestana_ofertas(p: pantalla.Pantalla, estado: Path) -> None:
    con_personas = [v for v in p.ofertas if v.personas]
    cuales = st.radio("Qué ofertas ver", ["Con personas interesadas", "Todas"], horizontal=True,
                      key="filtro-ofertas")
    vistas = con_personas if cuales == "Con personas interesadas" else p.ofertas
    st.caption(f"{len(vistas)} ofertas, de la más reciente a la más antigua.")
    cuantas = st.session_state.setdefault("cuantas-ofertas", OFERTAS_A_LA_VEZ)
    for v in vistas[:cuantas]:
        with st.container(border=True):
            _oferta(v, estado)
    if len(vistas) > cuantas and st.button(f"Ver {min(OFERTAS_A_LA_VEZ, len(vistas) - cuantas)} más",
                                           key="mas-ofertas"):
        st.session_state["cuantas-ofertas"] = cuantas + OFERTAS_A_LA_VEZ
        st.rerun()


def _oferta(v: pantalla.VistaOferta, estado: Path) -> None:
    ficha(v.oferta)
    notas(v.avisos)
    if v.textos:
        faltan = v.por_aprobar
        st.caption("No falta ningún texto por aprobar." if not faltan else
                   "Falta 1 texto por aprobar." if faltan == 1 else f"Faltan {faltan} textos por aprobar.")
    st.markdown("**A quién le puede servir**")
    if not v.personas:
        st.text("Por ahora nadie busca algo así.")
    for persona in v.personas:
        with st.container(border=True):
            if persona.otra_ciudad:
                st.badge("Otra ciudad", color="blue")
            st.text(f"{persona.busqueda_id} ({persona.busqueda_ciudad or 'sin ciudad'}, "
                    f"hasta {persona.tope}): «{persona.mensaje}»")
            st.text(f"Por qué: {persona.motivo}")
            notas([f"Falta {nota}" if nota.startswith("confirmar") else f"Falta confirmar: {nota}"
                   for nota in persona.por_confirmar], "❓")
            notas(persona.avisos)
            notas([persona.sin_mensaje] if persona.sin_mensaje else [])
    st.markdown("**Textos**")
    if not v.textos:
        st.text("No tiene textos. " + ("El motivo está arriba, en los avisos de esta oferta." if v.avisos
                                      else "Todavía no se han preparado."))
    mensajes = {f"mensaje-{x.oferta_id}-{x.busqueda_id}": x for x in v.personas}
    for t in v.textos:
        with st.container(border=True):
            st.text("Publicación de Instagram" if t.tipo == "publicacion"
                    else f"Mensaje para {mensajes[t.borrador_id].busqueda_id}")
            mostrar_texto(t, estado)


def pestana_personas(p: pantalla.Pantalla, estado: Path) -> None:
    st.caption(f"{len(p.personas)} búsquedas, de la más reciente a la más antigua.")
    for v in p.personas:
        b = v.busqueda
        with st.container(border=True):
            titulo(f"{b.busqueda_id}: «{b.mensaje or 'sin mensaje'}»")
            tope = "sin presupuesto" if b.presupuesto_max_cop is None else f"hasta {pesos(b.presupuesto_max_cop)}"
            fecha = f"{b.fecha_recepcion:%d/%m/%Y}" if b.fecha_recepcion else "sin fecha"
            st.text(f"{b.ciudad or 'Sin ciudad'} · {tope} · {fecha}")
            if b.notas:
                st.text(f"Notas: {b.notas}")
            st.text(v.explicacion)
            for opcion in v.opciones[:OPCIONES_POR_PERSONA]:
                _opcion(opcion)
            if demas := v.opciones[OPCIONES_POR_PERSONA:]:
                with st.expander(f"Ver {len(demas)} más"):
                    for opcion in demas:
                        _opcion(opcion)
            if v.texto:
                st.text("Mensaje para avisarle que todavía no hay nada")
                mostrar_texto(v.texto, estado)


def _opcion(o: pantalla.Pareja) -> None:
    lugar = f"{o.oferta_ciudad or 'sin ciudad'}{', otra ciudad' if o.otra_ciudad else ''}"
    st.text(f"{o.orden_en_busqueda}. {o.oferta_titulo} ({o.oferta_id}) · {lugar} · {o.precio}\n"
            f"    {o.motivo}")
    notas([f"Falta {n}" if n.startswith("confirmar") else f"Falta confirmar: {n}"
           for n in o.por_confirmar], "    ❓")


def pestana_destacados(p: pantalla.Pantalla) -> None:
    if not p.semanas:
        st.text("No hay semanas para mostrar: ninguna oferta tiene una fecha que ya haya llegado.")
        return
    semana = st.selectbox("Semana", p.semanas, key="semana",
                          format_func=lambda s: f"Del {s[0]:%d/%m/%Y} al {s[1]:%d/%m/%Y}")
    destacados = p.destacados.get(semana[0], [])
    if not destacados:
        st.text("Esta semana no tiene destacados: ninguna oferta lista tiene personas interesadas.")
    for d in destacados:
        with st.container(border=True):
            titulo(f"{d.puesto}. {d.titulo} ({d.oferta_id})")
            st.text(d.justificacion)
            notas(d.avisos)
            situacion = {BORRADOR: "en borrador", APROBADO: "aprobada", DESCARTADO: "descartada"}[
                d.publicacion.estado] if d.publicacion else "no se preparó"
            st.text(f"Su publicación: {situacion}. Está en la pestaña Ofertas.")


def pestana_por_confirmar(p: pantalla.Pantalla, estado: Path) -> None:
    st.caption(f"{len(p.por_confirmar)} ofertas con el precio o el estado por confirmar. "
               "Primero, las que tienen personas interesadas.")
    for v in p.por_confirmar:
        with st.container(border=True):
            _por_confirmar(v, estado)


def _por_confirmar(v: pantalla.VistaPorConfirmar, estado: Path) -> None:
    o, r, id = v.oferta, v.respuesta, v.oferta.oferta_id
    ficha(o)
    interesados = {0: "Por ahora nadie busca algo así.", 1: "Le interesa a 1 persona."}
    st.text(interesados.get(v.interesados, f"Les interesa a {v.interesados} personas."))
    st.text(f"Vendedor: {o.vendedor or 'sin nombre'} · Teléfono: {o.telefono_contacto or 'sin teléfono'}")
    if v.otros_motivos:
        notas(["Aunque confirmes estos datos, no se va a ofrecer.", *v.otros_motivos])
    if r:
        partes = ["No ofrecerla"] if not r.ofrecer else [
            f"cuesta {pesos(r.precio_cop)}" if r.precio_cop is not None else "",
            f"estado {r.estado_oferta}" if r.estado_oferta else ""]
        st.text(f"Tu respuesta: {', '.join(filter(None, partes))}.")
    if v.sin_aplicar:
        st.success(("Guardado. " if r else "Borraste tu respuesta. ")
                   + "Se tendrá en cuenta la próxima vez que se preparen los textos.")
    elif r:
        st.caption("Esta respuesta ya se tuvo en cuenta.")

    precio = estado_nuevo = None
    if v.falta_precio:
        precio = st.text_input("¿Cuánto cuesta?", key=f"precio-{id}", placeholder="Por ejemplo: 150.000",
                               value=pesos(r.precio_cop) if r and r.precio_cop is not None else "")
    if v.falta_estado:
        estado_nuevo = st.radio("¿En qué estado está?", ESTADOS, key=f"estado-{id}", horizontal=True,
                                index=ESTADOS.index(r.estado_oferta) if r and r.estado_oferta else None)
    with st.container(horizontal=True):
        guardar = st.button("Guardar respuesta", key=f"guardar-{id}", type="primary")
        no_ofrecer = st.button("No ofrecerla", key=f"no-ofrecer-{id}")
        borrar = bool(r) and st.button("Borrar mi respuesta", key=f"borrar-{id}")
    if guardar:
        monto = leer_monto(precio.strip()) if precio else None
        if precio and precio.strip() and not monto:
            st.warning("No entiendo ese precio. Escríbelo en números, por ejemplo 150.000.")
        elif not monto and not estado_nuevo:
            st.warning("Escribe o elige una respuesta antes de guardar.")
        elif intentar(guardar_confirmacion, estado, o, precio_cop=monto, estado_oferta=estado_nuevo):
            st.rerun()
    if no_ofrecer and intentar(guardar_confirmacion, estado, o, ofrecer=False):
        st.rerun()
    if borrar and intentar(borrar_confirmacion, estado, o):
        st.rerun()


def pestana_avisos(p: pantalla.Pantalla) -> None:
    if not p.avisos:
        st.text("No hay avisos.")
    for nombre, avisos in p.avisos.items():
        with st.expander(f"{nombre} ({len(avisos)})", expanded=True):
            notas(avisos, "•")
    if p.ya_no_aplican:
        st.subheader("Textos guardados que ya no aplican")
        st.caption("Trabajaste en ellos, pero su oferta o su búsqueda cambió o ya no está. "
                   "Se guardan solo para leerlos.")
        for t in p.ya_no_aplican:
            with st.container(border=True):
                que = " y ".join(t.borrador_id.split("-")[1:])
                st.text(f"{t.datos.titulo or t.datos.mensaje or ''} ({que}) · {ETIQUETAS[t.estado][0]}")
                st.text(t.texto)


def main() -> None:
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--resultados", type=Path, default=pantalla.RUTA_RESULTADOS)
    parser.add_argument("--estado", type=Path, default=pantalla.RUTA_ESTADO)
    args = parser.parse_known_args(sys.argv[1:])[0]

    st.set_page_config(page_title="La tienda de Marta", page_icon="🛋️")
    st.title("La tienda de Marta")
    try:
        p = pantalla.cargar(args.resultados, args.estado)
    except ErrorDeArchivo as problema:
        error("No se puede abrir la pantalla todavía.", str(problema))
        return
    st.caption(f"Textos preparados el {p.preparados:%d/%m/%Y a las %H:%M}. "
               "Aquí nada se publica ni se envía: solo se revisa.")
    if p.csv_cambiados:
        st.warning(pantalla.CSV_CAMBIADOS)
    ofertas, personas, destacados, por_confirmar, avisos = st.tabs(
        ["Ofertas", "Personas", "Destacados", "Por confirmar", "Avisos"])
    with ofertas:
        pestana_ofertas(p, args.estado)
    with personas:
        pestana_personas(p, args.estado)
    with destacados:
        pestana_destacados(p)
    with por_confirmar:
        pestana_por_confirmar(p, args.estado)
    with avisos:
        pestana_avisos(p)


try:
    main()
except Exception:  # st.rerun() no pasa por aquí: no es un error
    traceback.print_exc()  # el detalle, para quien mire la terminal
    st.error("Algo salió mal y no se pudo mostrar todo. Lo que ya guardaste no se perdió. "
             "Vuelve a cargar la página; si sigue igual, pide ayuda con lo que dice la terminal.")
