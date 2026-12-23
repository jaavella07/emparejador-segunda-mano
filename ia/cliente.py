"""Única puerta hacia OpenAI: tapa datos personales, guarda respuestas, reintenta y cuenta tokens."""

import hashlib
import json
import os
import re
import threading
import time
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import openai
from openai import OpenAI
from pydantic import BaseModel, ValidationError

from core.lectura import ErrorDeArchivo
from ia.esquemas import RespuestaInvalida

TIEMPO_MAXIMO_S = 60
ESPERAS_429_S = (2, 8, 30)
ESPERA_MAXIMA_S = 120
TAPADO = "[dato oculto]"

# Por modelo: dólares por millón de tokens de entrada y de salida, o None si no se sabe.
Precios = dict[str, tuple[float, float] | None]

_CELULAR_O_FIJO = re.compile(r"(?<!\d)(?:\+?57[\s.-]?)?\(?(?:3\d{2}|60\d)\)?[\s.-]?\d{3}[\s.-]?\d{2}[\s.-]?\d{2}(?!\d)")
_DIRECCION = re.compile(
    r"\b(?:calle|cll?|carrera|cra|kra?|avenida|av|diagonal|dg|transversal|tv)\b\.?\s*"
    r"\d+\s?[a-z]?(?:\s+(?:bis|sur|norte|este|oeste))*\s*(?:#|n[°ºo]\.?|con)\s*"
    r"\d+\s?[a-z]?(?:\s*-\s*\d+)?",
    re.IGNORECASE,
)


class ErrorIA(Exception):
    """No se obtuvo respuesta. Lo consultado queda «sin evaluar»."""


@dataclass
class RespuestaCruda:
    texto: str
    tokens_entrada: int
    tokens_salida: int


@dataclass
class Uso:
    llamadas: int = 0
    tokens_entrada: int = 0
    tokens_salida: int = 0

    def sumar(self, entrada: int, salida: int) -> None:
        self.llamadas += 1
        self.tokens_entrada += entrada
        self.tokens_salida += salida

    def costo(self, precios: tuple[float, float] | None) -> float | None:
        """Dólares, con precios por millón de tokens. None si falta algún precio."""
        if precios is None:
            return None
        return (self.tokens_entrada * precios[0] + self.tokens_salida * precios[1]) / 1_000_000


def tapar(texto: str, vendedor: str = "", telefono: str = "", direccion: str = "") -> str:
    """Oculta teléfonos, direcciones y el nombre del vendedor escritos dentro de un texto."""
    for dato in (direccion, telefono, vendedor):
        if dato.strip():
            patron = r"\s+".join(re.escape(parte) for parte in dato.split())
            texto = re.sub(rf"(?<!\w){patron}(?!\w)", TAPADO, texto, flags=re.IGNORECASE)
    for parte in vendedor.split():
        if parte.isalpha() and len(parte) >= 3:  # «pregunta por Ana» si se llama «Ana Pérez»
            texto = re.sub(rf"\b{re.escape(parte)}\b", TAPADO, texto)
    return _DIRECCION.sub(TAPADO, _CELULAR_O_FIJO.sub(TAPADO, texto))


def _enviar_a_openai(clave: str) -> Callable[..., RespuestaCruda]:
    cliente = OpenAI(api_key=clave, timeout=TIEMPO_MAXIMO_S, max_retries=0)

    def enviar(modelo: str, prompt: str, datos: str, esquema: type[BaseModel]) -> RespuestaCruda:
        respuesta = cliente.responses.create(
            model=modelo, instructions=prompt, input=datos, store=False,
            text={"format": {"type": "json_schema", "name": esquema.__name__, "strict": True,
                             "schema": esquema.model_json_schema()}},
        )
        uso = respuesta.usage
        return RespuestaCruda(respuesta.output_text, uso.input_tokens if uso else 0,
                              uso.output_tokens if uso else 0)

    return enviar


class ClienteIA:
    def __init__(self, modelo: str, clave: str, ruta_cache: Path,
                 enviar: Callable[..., RespuestaCruda] | None = None,
                 dormir: Callable[[float], None] = time.sleep):
        self.modelo = modelo  # el que se usa si la consulta no indica otro
        self.ruta_cache = ruta_cache
        self.enviar = enviar or (_enviar_a_openai(clave) if clave else None)
        self.dormir = dormir
        # Consumo por modelo: lo pagado en esta ejecución y lo que costaría repetirla sin caché.
        self.gastado: dict[str, Uso] = defaultdict(Uso)
        self.completo: dict[str, Uso] = defaultdict(Uso)
        self._detenido = "" if self.enviar else "No hay clave de OpenAI y esta respuesta no está guardada."
        self._modelos_detenidos: dict[str, str] = {}
        self._candado = threading.Lock()
        self._por_consulta: dict[str, threading.Lock] = defaultdict(threading.Lock)
        self._cache = self._leer_cache()

    def preguntar(self, prompt: str, datos: dict, esquema: type[BaseModel],
                  validar: Callable[[BaseModel], None], modelo: str | None = None) -> BaseModel:
        """Devuelve una respuesta ya validada, guardada o nueva. Lanza ErrorIA si no la consigue."""
        modelo = modelo or self.modelo
        texto = json.dumps(datos, ensure_ascii=False, indent=1)
        clave = hashlib.sha256(json.dumps([modelo, prompt, texto]).encode()).hexdigest()
        with self._candado:
            candado = self._por_consulta[clave]
        with candado:  # dos consultas iguales a la vez: la segunda espera y usa la respuesta guardada
            return self._resolver(clave, modelo, prompt, texto, esquema, validar)

    def _resolver(self, clave: str, modelo: str, prompt: str, texto: str, esquema: type[BaseModel],
                  validar: Callable[[BaseModel], None]) -> BaseModel:
        if guardada := self._cache.get(clave):
            try:
                respuesta = esquema.model_validate(guardada["respuesta"])
                validar(respuesta)
                with self._candado:
                    self.completo[modelo].sumar(guardada["tokens_entrada"], guardada["tokens_salida"])
                return respuesta
            except (ValidationError, RespuestaInvalida, KeyError, TypeError):
                pass  # una respuesta guardada que ya no sirve se vuelve a pedir

        esperas = iter(ESPERAS_429_S)
        problema = ""
        for _ in range(2):
            try:
                cruda = self._enviar_con_espera(modelo, prompt, texto, esquema, esperas)
            except (openai.APIConnectionError, openai.InternalServerError):
                problema = "No hubo respuesta de OpenAI."
                continue
            except openai.APIStatusError as error:
                if error.status_code == 401:
                    self._detenido = "OpenAI no aceptó la clave. Revisa OPENAI_API_KEY en .env."
                    raise ErrorIA(self._detenido) from None
                if error.status_code in (403, 404):  # el otro modelo puede seguir funcionando
                    self._modelos_detenidos[modelo] = (
                        f"OpenAI no permite usar el modelo {modelo}. Revisa su nombre en .env.")
                    raise ErrorIA(self._modelos_detenidos[modelo]) from None
                raise ErrorIA(f"OpenAI rechazó la consulta (código {error.status_code}).") from None
            with self._candado:
                self.gastado[modelo].sumar(cruda.tokens_entrada, cruda.tokens_salida)
            try:
                respuesta = esquema.model_validate_json(cruda.texto)
                validar(respuesta)
            except ValidationError:
                problema = "La IA respondió con un formato que no se puede usar."
                continue
            except RespuestaInvalida as error:
                problema = f"La respuesta de la IA se rechazó: {error}."
                continue
            self._guardar(clave, modelo, respuesta, cruda)
            return respuesta
        raise ErrorIA(problema)

    def _enviar_con_espera(self, modelo, prompt, texto, esquema, esperas) -> RespuestaCruda:
        while True:
            if problema := self._detenido or self._modelos_detenidos.get(modelo):
                raise ErrorIA(problema)
            try:
                return self.enviar(modelo, prompt, texto, esquema)
            except openai.RateLimitError as error:
                if error.code == "insufficient_quota":
                    self._detenido = "La cuenta de OpenAI no tiene saldo."
                    raise ErrorIA(self._detenido) from None
                espera = next(esperas, None)
                if espera is None:
                    raise ErrorIA("OpenAI está ocupado y no respondió tras 3 reintentos.") from None
                espera = _espera_indicada(error) or espera
                if espera > ESPERA_MAXIMA_S:
                    raise ErrorIA("OpenAI pide esperar demasiado. Intenta más tarde.") from None
                self.dormir(espera)

    def _leer_cache(self) -> dict:
        try:
            contenido = json.loads(self.ruta_cache.read_text("utf-8"))
        except FileNotFoundError:
            return {}
        except (OSError, ValueError):
            contenido = None
        if not isinstance(contenido, dict):
            # No se reemplaza: puede tener respuestas ya pagadas.
            raise ErrorDeArchivo(f"No puedo leer las respuestas guardadas en {self.ruta_cache}. "
                                 "Restaura ese archivo o muévelo a otra carpeta.")
        return contenido

    def _guardar(self, clave: str, modelo: str, respuesta: BaseModel, cruda: RespuestaCruda) -> None:
        with self._candado:
            self.completo[modelo].sumar(cruda.tokens_entrada, cruda.tokens_salida)
            self._cache[clave] = {
                "modelo": modelo, "respuesta": respuesta.model_dump(),
                "tokens_entrada": cruda.tokens_entrada, "tokens_salida": cruda.tokens_salida,
            }
            # Se escribe aparte y se reemplaza, para que una interrupción no dañe el archivo.
            self.ruta_cache.parent.mkdir(parents=True, exist_ok=True)
            temporal = self.ruta_cache.with_suffix(".tmp")
            temporal.write_text(
                json.dumps(self._cache, ensure_ascii=False, indent=1, sort_keys=True), "utf-8")
            for intento in range(5):
                try:
                    os.replace(temporal, self.ruta_cache)
                    return
                except PermissionError:  # en Windows, un antivirus puede tenerlo abierto un instante
                    if intento == 4:
                        raise
                    time.sleep(0.2)


def _espera_indicada(error: openai.RateLimitError) -> float | None:
    try:
        return float(error.response.headers["retry-after"])
    except (KeyError, ValueError):
        return None
