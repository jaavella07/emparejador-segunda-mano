"""Ningún test usa la clave, la conexión ni los archivos reales del proyecto."""

import pytest

import cli
import core.pantalla
import evaluacion.medir
import ia.cliente


@pytest.fixture(autouse=True)
def aislado(tmp_path, monkeypatch):
    def prohibido(*args, **kwargs):
        raise AssertionError("Un test intentó conectarse a OpenAI")

    monkeypatch.setattr(ia.cliente, "OpenAI", prohibido)
    monkeypatch.setattr(cli, "RUTA_ENV", tmp_path / ".env")
    monkeypatch.setattr(cli, "RUTA_CACHE", tmp_path / "cache" / "ia.json")
    monkeypatch.setattr(cli, "RUTA_SALIDA", tmp_path / "resultados")
    monkeypatch.setattr(cli, "RUTA_ESTADO", tmp_path / "estado")
    monkeypatch.setattr(core.pantalla, "RUTA_RESULTADOS", tmp_path / "resultados")
    monkeypatch.setattr(core.pantalla, "RUTA_ESTADO", tmp_path / "estado")
    monkeypatch.setattr(evaluacion.medir, "RESULTADOS", tmp_path / "resultados")
    monkeypatch.setattr(evaluacion.medir, "EVALUACION", tmp_path / "evaluacion")
