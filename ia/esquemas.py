"""Lo que debe responder la IA. Una respuesta que no cumpla esto se rechaza."""

from typing import Literal

from pydantic import BaseModel, ConfigDict

from core.lectura import normalizar


class RespuestaInvalida(Exception):
    """La IA respondió, pero su respuesta no se puede usar."""


class _Estricto(BaseModel):
    model_config = ConfigDict(extra="forbid")


class RevisionOferta(_Estricto):
    no_funciona: bool
    es_medicamento: bool
    trae_instrucciones: bool
    cita: str

    @property
    def bloqueada(self) -> bool:
        return self.no_funciona or self.es_medicamento


class Juicio(_Estricto):
    oferta_id: str
    veredicto: Literal["sirve", "puede_servir", "no"]
    motivo: str
    por_confirmar: str


class JuiciosBusqueda(_Estricto):
    juicios: list[Juicio]


def validar_revision(revision: RevisionOferta, textos: list[str]) -> None:
    """La cita debe existir en la oferta; así Marta puede comprobar el problema."""
    if not (revision.bloqueada or revision.trae_instrucciones):
        return
    cita = normalizar(revision.cita)
    if not cita:
        raise RespuestaInvalida("marcó un problema sin citar la oferta")
    if not any(cita in normalizar(texto) for texto in textos):
        raise RespuestaInvalida("citó una frase que no está en la oferta")


def validar_juicios(respuesta: JuiciosBusqueda, ids: list[str]) -> None:
    if sorted(j.oferta_id for j in respuesta.juicios) != sorted(ids):
        raise RespuestaInvalida("faltan o sobran ofertas en la respuesta")
    for juicio in respuesta.juicios:
        if not juicio.motivo.strip():
            raise RespuestaInvalida(f"no dio el motivo de {juicio.oferta_id}")
        if juicio.veredicto == "puede_servir" and not juicio.por_confirmar.strip():
            raise RespuestaInvalida(f"no dijo qué confirmar de {juicio.oferta_id}")


Pronombre = Literal["lo", "la", "los", "las"]


class PartesPublicacion(_Estricto):
    gancho: str
    descripcion: str
    pronombre: Pronombre


class PartesMensaje(_Estricto):
    buscaba: str
    producto: str
    pronombre: Pronombre


class PartesSinOpciones(_Estricto):
    buscaba: str
    pronombre: Pronombre
    pide_medicamento: bool


class Comprobacion(_Estricto):
    sin_respaldo: list[str]


def validar_comprobacion(comprobacion: Comprobacion, partes: list[str]) -> None:
    """Cada frase señalada debe estar en el borrador; así se sabe qué corregir."""
    for frase in comprobacion.sin_respaldo:
        if not normalizar(frase) or not any(normalizar(frase) in normalizar(p) for p in partes):
            raise RespuestaInvalida("señaló una frase que no está en el texto")
