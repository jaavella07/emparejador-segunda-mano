"""Arma borradores.html: una página para leer, sin JavaScript ni archivos externos."""

from datetime import datetime
from html import escape

from core.borradores import Borrador
from core.destacados import Destacado, Semana
from core.reglas import pesos

_ESTILO = """
body { font: 16px/1.5 system-ui, sans-serif; max-width: 46rem; margin: 0 auto; padding: 1.5rem 1rem;
       color: #222; background: #faf8f5; }
h1 { margin-bottom: .25rem; } h2 { margin-top: 2.5rem; } h3 { margin: 0; }
nav a { margin-right: 1rem; color: #8a3b12; }
.nota { background: #fff3cd; border-left: 4px solid #d39e00; padding: .6rem .9rem; }
article { background: #fff; border: 1px solid #ddd6cc; border-radius: 8px; padding: 1rem; margin: 1rem 0; }
.dato { color: #666; margin: 0 0 .75rem; }
.texto { white-space: pre-line; overflow-wrap: anywhere; border-left: 3px solid #c8623a;
         padding-left: .8rem; margin: .4rem 0 .8rem; }
.aviso { color: #7a4b00; margin: .2rem 0; font-size: .95rem; }
h4 { margin: 1rem 0 0; }
"""


def _avisos(avisos: list[str]) -> str:
    return "".join(f'<p class="aviso">⚠️ {escape(a)}</p>\n' for a in avisos)


def _texto(b: Borrador) -> str:
    return f'<p class="texto">{escape(b.texto)}</p>\n{_avisos(b.encargo.avisos)}'


def _pide(b: Borrador) -> str:
    return f"{escape(b.encargo.busqueda.busqueda_id)}: «{escape(b.encargo.busqueda.mensaje)}»"


def _destacados(destacados: list[Destacado], semana: Semana | None) -> str:
    if not semana:
        return "<p>No hay, porque ninguna oferta tiene una fecha válida que ya haya llegado.</p>\n"
    partes = [f"<p>Semana del {semana[0]:%d/%m/%Y} al {semana[1]:%d/%m/%Y}.</p>\n"]
    if not destacados:
        partes.append("<p>No hay: ninguna oferta lista de esa semana tiene personas interesadas.</p>\n")
    for d in destacados:
        partes.append(f"<article><h3>{d.puesto}. {escape(d.oferta.titulo)} ({escape(d.oferta.oferta_id)})</h3>\n"
                      f"<p>{escape(d.justificacion)}</p>\n{_avisos(d.avisos)}</article>\n")
    return "".join(partes)


def _ofertas(borradores: list[Borrador]) -> str:
    por_oferta: dict[str, list[Borrador]] = {}
    for b in borradores:
        if b.encargo.oferta:
            por_oferta.setdefault(b.encargo.oferta.oferta_id, []).append(b)
    if not por_oferta:
        return "<p>No hay textos de ofertas.</p>\n"
    partes = []
    for propios in sorted(por_oferta.values(), key=lambda bs: bs[0].encargo.oferta.fila):
        o = propios[0].encargo.oferta
        partes.append(f"<article><h3>{escape(o.titulo or 'Sin título')} ({escape(o.oferta_id)})</h3>\n"
                      f'<p class="dato">{escape(o.ciudad)} · {pesos(o.precio_cop)} · {escape(o.estado)}</p>\n')
        publicaciones = [b for b in propios if b.encargo.tipo == "publicacion"]
        partes.append("<h4>Publicación de Instagram</h4>\n")
        partes += [_texto(b) for b in publicaciones] or ["<p>No se redactó. El motivo está en avisos.csv.</p>\n"]
        for b in propios:
            if b.encargo.tipo == "mensaje":
                partes.append(f"<h4>Mensaje para {_pide(b)}</h4>\n{_texto(b)}")
        partes.append("</article>\n")
    return "".join(partes)


def armar_pagina(borradores: list[Borrador], faltan: int, destacados: list[Destacado],
                 semana: Semana | None) -> str:
    sin_opciones = [b for b in borradores if b.encargo.tipo == "sin_opciones"]
    finales = "".join(f"<article><h3>{_pide(b)}</h3>\n{_texto(b)}</article>\n" for b in sin_opciones)
    aviso_faltan = (f"<p>Textos que no se redactaron: {faltan}. El motivo de cada uno está en avisos.csv.</p>\n"
                    if faltan else "")
    return f"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Borradores para revisar</title>
<style>{_ESTILO}</style>
</head>
<body>
<h1>Borradores para revisar</h1>
<p class="dato">Preparados el {datetime.now():%d/%m/%Y a las %H:%M}. Son {len(borradores)} textos.</p>
<p class="nota"><strong>Nada se ha publicado ni enviado.</strong> Todo es un borrador hasta que lo revises.</p>
<p class="dato">Esta página muestra las propuestas de la aplicación. No incluye lo que Marta corrigió o aprobó en su pantalla.</p>
{aviso_faltan}<nav><a href="#destacados">Destacados</a><a href="#ofertas">Ofertas</a><a href="#sin-opciones">Todavía no hay nada</a></nav>
<h2 id="destacados">Destacados de la semana</h2>
{_destacados(destacados, semana)}<h2 id="ofertas">Ofertas</h2>
{_ofertas(borradores)}<h2 id="sin-opciones">Personas a las que todavía no les tenemos nada</h2>
{finales or "<p>No hay mensajes de este tipo.</p>"}
</body>
</html>
"""
