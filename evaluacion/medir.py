"""Compara los resultados con los casos hechos a mano y reporta lo que salga."""

import argparse
import csv
import io
import re
import sys
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path

from core.lectura import (
    Busqueda, ErrorDeArchivo, Oferta, detectar_separador, leer_busquedas, leer_ejecucion, leer_ofertas,
    leer_texto,
)
from core.reglas import cabe_en_presupuesto, pesos

RAIZ = Path(__file__).parent.parent
RESULTADOS = RAIZ / "resultados"
EVALUACION = RAIZ / "evaluacion"
COLUMNAS_JUICIOS = ["busqueda_id", "oferta_id", "mensaje", "oferta", "veredicto", "motivo"]
VEREDICTOS_POSTERIORES = {"sirve", "revisar", "no", "otra_ciudad"}

Pareja = tuple[str, str]  # (busqueda_id, oferta_id)


@dataclass
class Conteo:
    aciertos: list[Pareja] = field(default_factory=list)
    errores: list[Pareja] = field(default_factory=list)
    perdidos: list[Pareja] = field(default_factory=list)
    esperados: int = 0

    @property
    def precision(self) -> str:
        return _porcentaje(len(self.aciertos), len(self.aciertos) + len(self.errores))

    @property
    def recall(self) -> str:
        """Lo esperado son los casos «sirve» y «revisar»."""
        return _porcentaje(len(self.aciertos), self.esperados)


def _porcentaje(parte: int, total: int) -> str:
    return f"{100 * parte / total:.0f} % ({parte} de {total})" if total else "no se puede calcular (0 casos)"


def leer_tabla(ruta: Path) -> list[dict[str, str]]:
    texto = leer_texto(ruta)
    if not texto.strip():
        return []
    filas = csv.DictReader(io.StringIO(texto, newline=""), delimiter=detectar_separador(texto))
    return [{k: (v or "").strip() for k, v in f.items() if k} for f in filas]


def contar(veredictos: dict[Pareja, str], propuestas: dict[Pareja, dict]) -> Conteo:
    conteo = Conteo()
    for pareja, veredicto in veredictos.items():
        propuesta = propuestas.get(pareja)
        if veredicto in ("sirve", "revisar"):
            conteo.esperados += 1
            if not propuesta:
                conteo.perdidos.append(pareja)
            elif veredicto == "sirve" or propuesta["por_confirmar"]:
                conteo.aciertos.append(pareja)
            else:
                conteo.errores.append(pareja)  # había que avisar y no se avisó
        elif veredicto == "no" and propuesta:
            conteo.errores.append(pareja)
    return conteo


def quien_descarto(pareja: Pareja, ofertas: dict[str, Oferta], busquedas: dict[str, Busqueda],
                   avisos: list[dict], incompletas: set[str]) -> str:
    busqueda, oferta = busquedas.get(pareja[0]), ofertas.get(pareja[1])
    if not busqueda or not oferta:
        return "no está en los datos"
    if any(a["tipo"] == "no_ofrecer" and a["id"] == oferta.oferta_id for a in avisos):
        return "Marta (decidió no ofrecerla)"
    if not cabe_en_presupuesto(oferta, busqueda):
        return "código (presupuesto)"
    tipos = {a["tipo"] for a in avisos if a["id"] == oferta.oferta_id}
    if tipos & {"no_funciona", "medicamento"}:
        return "IA (revisión de la oferta)"
    if "sin_evaluar" in tipos or busqueda.busqueda_id in incompletas:
        return "sin evaluar"
    return "IA (comparación)"


def agregar_por_juzgar(ruta: Path, nuevas: list[Pareja], ofertas: dict[str, Oferta],
                       busquedas: dict[str, Busqueda]) -> None:
    """Agrega filas al final. Lo que Jorge ya escribió queda igual, byte por byte."""
    filas = []
    for busqueda_id, oferta_id in nuevas:
        b, o = busquedas[busqueda_id], ofertas[oferta_id]
        precio = "sin precio" if o.precio_cop is None else pesos(o.precio_cop)
        filas.append({
            "busqueda_id": busqueda_id, "oferta_id": oferta_id,
            "mensaje": f"{b.mensaje} ({b.ciudad}, hasta {pesos(b.presupuesto_max_cop)})",
            "oferta": f"{o.titulo}. {o.descripcion} ({o.ciudad}, {precio}, estado: {o.estado or 'vacío'})",
            "veredicto": "", "motivo": "",
        })
    try:
        if not ruta.exists():
            ruta.write_text(";".join(COLUMNAS_JUICIOS) + "\r\n", "utf-8-sig", newline="")
        if not filas:
            return
        previo = ruta.read_bytes()
        try:
            previo.decode("utf-8")
            codificacion = "utf-8"
        except UnicodeDecodeError:
            codificacion = "cp1252"  # Excel pudo guardarlo así
        texto = leer_texto(ruta)
        separador = detectar_separador(texto)
        columnas = next(csv.reader([texto.splitlines()[0]], delimiter=separador))
        nuevo = io.StringIO(newline="")
        csv.DictWriter(nuevo, columnas, delimiter=separador, extrasaction="ignore").writerows(filas)
        salto = b"" if previo.endswith((b"\n", b"\r")) else b"\r\n"
        with open(ruta, "ab") as archivo:
            archivo.write(salto + nuevo.getvalue().encode(codificacion, errors="replace"))
    except PermissionError:
        raise ErrorDeArchivo(f"No puedo escribir en {ruta}. Ciérralo en Excel y repite.") from None


def _md(texto: str) -> str:
    return " ".join(texto.split()).replace("|", "/")


def _lista(parejas: list[Pareja]) -> str:
    return ", ".join(f"{b} con {o or 'ninguna'}" for b, o in parejas) or "ninguno"


def redactar(casos: list[dict], posteriores: dict[Pareja, str], propuestas: dict[Pareja, dict],
             resumenes: dict[str, dict], avisos: list[dict], consumo: dict,
             ofertas: dict[str, Oferta], busquedas: dict[str, Busqueda],
             sin_juzgar: list[Pareja], confirmadas: int, ahora: datetime) -> str:
    veredictos = {(c["busqueda_id"], c["oferta_id"]): c["veredicto"] for c in casos}
    principal = contar(veredictos, propuestas)
    ampliada = contar(posteriores | veredictos, propuestas)
    incompletas = {i for i, r in resumenes.items() if r["incompleto"] == "sí"}
    con_duda = [p for p in principal.aciertos
                if veredictos[p] == "sirve" and propuestas[p]["veredicto"] == "puede_servir"]

    filas_detalle, descartes = [], {}
    otras, ningunas = [], []
    for caso in casos:
        pareja = (caso["busqueda_id"], caso["oferta_id"])
        propuesta, veredicto = propuestas.get(pareja), caso["veredicto"]
        if veredicto == "ninguna":
            locales = [o for (b, o), p in propuestas.items()
                       if b == pareja[0] and p["otra_ciudad"] == "no"]
            if locales:
                salida = f"no cumple: propuso {', '.join(locales)} en su ciudad"
            elif pareja[0] in incompletas:
                salida = "sin evaluar"
            else:
                salida = "cumple: no propuso nada en su ciudad"
            ningunas.append(f"{pareja[0]}: {salida}")
        elif veredicto == "otra_ciudad":
            salida = ("aparece, " + ("marcada como otra ciudad" if propuesta["otra_ciudad"] == "sí"
                                     else "SIN marcar otra ciudad")) if propuesta else "no aparece"
            otras.append(bool(propuesta))
        elif veredicto == "no" and not propuesta:
            quien = quien_descarto(pareja, ofertas, busquedas, avisos, incompletas)
            descartes[quien] = descartes.get(quien, 0) + 1
            salida = f"bien: la descartó {quien}" if quien.startswith(("código", "IA", "Marta")) else quien
        elif pareja in principal.aciertos:
            salida = f"acierto ({propuesta['veredicto']})"
        elif pareja in principal.perdidos:
            salida = "no la encontró"
        else:
            salida = "error: la propuso" + (" sin aviso" if veredicto == "revisar" else "")
        filas_detalle.append(f"| {pareja[0]} | {pareja[1]} | {veredicto} | {_md(salida)} |")

    total_no = sum(c["veredicto"] == "no" for c in casos)
    lineas = [
        "# Evaluación", "",
        f"- Fecha de la medición: {ahora:%Y-%m-%d %H:%M}",
        f"- Resultados del: {consumo['fecha']}, con el modelo {consumo['modelo']}",
        f"- Versión de los prompts: revisión {consumo['version_revision']}, "
        f"comparación {consumo['version_comparacion']}",
        *([f"- Confirmaciones de Marta aplicadas: {confirmadas}. Eso cambia las propuestas y puede cambiar "
           "estas medidas."] if confirmadas else []),
        "", "Si vas a juzgar parejas en `evaluacion/juicios_posteriores.csv`, hazlo antes de leer "
        "los motivos del final, para que no influyan.",
        "", "## Resultado", "",
        "| Medida | Valor |", "|---|---|",
        f"| Precisión principal (solo casos hechos antes) | {principal.precision} |",
        f"| Recall | {principal.recall} |",
        f"| Precisión ampliada (con juicios posteriores) | {ampliada.precision} |", "",
        f"- Aciertos «sirve» que salieron como «puede servir»: {len(con_duda)}.",
        f"- No encontrados: {_lista(principal.perdidos)}.",
        f"- Propuestos por error: {_lista(principal.errores)}.",
        f"- La precisión ampliada usa {len(posteriores)} parejas que Jorge juzgó después de ver "
        f"resultados. Faltan {len(sin_juzgar)} por juzgar.",
        "", f"## Quién descartó los {total_no} casos «no»", "",
        *(f"- {quien}: {cantidad}" for quien, cantidad in sorted(descartes.items())),
        f"- Propuestos por error: {total_no - sum(descartes.values())}",
        "", "## Lo que no cuenta en la precisión", "",
        f"- Otra ciudad: aparecen {sum(otras)} de {len(otras)}.",
        *(f"- Ninguna. {n}." for n in ningunas),
        f"- Parejas propuestas sin juzgar: {len(sin_juzgar)}. {_lista(sin_juzgar)}.",
        "", "## Detalle de cada caso", "",
        "| Búsqueda | Oferta | Veredicto de Jorge | Qué hizo la aplicación |", "|---|---|---|---|",
        *filas_detalle, "", "## Motivos de las búsquedas evaluadas", "",
        "Para comprobar que ningún motivo afirme algo que no esté en la oferta.",
    ]
    for busqueda_id in dict.fromkeys(c["busqueda_id"] for c in casos):
        b = busquedas.get(busqueda_id)
        resumen = resumenes.get(busqueda_id)
        lineas += ["", f"### {busqueda_id}: {_md(b.mensaje) if b else 'no está en los datos'}", ""]
        if resumen:
            lineas += [_md(resumen["explicacion"]), ""]
        propias = [(o, p) for (bid, o), p in propuestas.items() if bid == busqueda_id]
        if not propias:
            continue
        lineas += ["| Oferta | Texto de la oferta | Veredicto | Motivo | Por confirmar |",
                   "|---|---|---|---|---|"]
        for oferta_id, p in sorted(propias, key=lambda x: int(x[1]["orden_en_busqueda"] or 9999)):
            o = ofertas.get(oferta_id)
            texto = f"{o.titulo}. {o.descripcion}" if o else p["oferta_titulo"]
            lineas.append(f"| {oferta_id} | {_md(texto)} | {p['veredicto']} | {_md(p['motivo'])} "
                          f"| {_md(p['por_confirmar'])} |")
    return "\n".join(lineas) + "\n"


def guardar_historial(texto: str, consumo: dict, ahora: datetime) -> Path:
    versiones = dict.fromkeys([consumo["version_revision"], consumo["version_comparacion"]])
    base = re.sub(r"[^\w.-]", "-", f"{ahora:%Y-%m-%d_%H%M%S}_{consumo['modelo']}_{'-'.join(versiones)}")
    carpeta = EVALUACION / "historial"
    carpeta.mkdir(parents=True, exist_ok=True)
    intento = 1
    while True:
        ruta = carpeta / (f"{base}.md" if intento == 1 else f"{base}_{intento}.md")
        try:
            with open(ruta, "x", encoding="utf-8") as archivo:
                archivo.write(texto)
            return ruta
        except FileExistsError:
            intento += 1


def medir(ruta_ofertas: str, ruta_busquedas: str) -> tuple[str, Path]:
    if not (RESULTADOS / "consumo.csv").exists():
        raise ErrorDeArchivo("Todavía no hay resultados. Primero ejecuta cli.py.")
    ahora = datetime.now()
    ofertas = {o.oferta_id: o for o in leer_ofertas(ruta_ofertas, date.today())[0]}
    busquedas = {b.busqueda_id: b for b in leer_busquedas(ruta_busquedas, date.today())[0]}
    confirmaciones = (leer_ejecucion(RESULTADOS) or {}).get("confirmaciones", [])
    for c in confirmaciones:
        if c["precio_cop"] is not None and c["oferta_id"] in ofertas:
            ofertas[c["oferta_id"]].precio_cop = c["precio_cop"]
    casos = leer_tabla(EVALUACION / "casos.csv")
    evaluadas = {c["busqueda_id"] for c in casos}
    propuestas = {(f["busqueda_id"], f["oferta_id"]): f
                  for f in leer_tabla(RESULTADOS / "coincidencias.csv")}
    resumenes = {f["busqueda_id"]: f for f in leer_tabla(RESULTADOS / "resumen_busquedas.csv")}
    avisos = leer_tabla(RESULTADOS / "avisos.csv")
    consumo = leer_tabla(RESULTADOS / "consumo.csv")[0]

    ruta_juicios = EVALUACION / "juicios_posteriores.csv"
    escritas = leer_tabla(ruta_juicios) if ruta_juicios.exists() else []
    con_caso = {(c["busqueda_id"], c["oferta_id"]) for c in casos}
    posteriores = {}
    for fila in escritas:
        pareja, veredicto = (fila["busqueda_id"], fila["oferta_id"]), fila["veredicto"].lower()
        if veredicto in VEREDICTOS_POSTERIORES and pareja not in con_caso:
            posteriores[pareja] = veredicto
        elif veredicto and veredicto not in VEREDICTOS_POSTERIORES:
            print(f"No entiendo el veredicto «{veredicto}» de {_lista([pareja])}. Usa: "
                  f"{', '.join(sorted(VEREDICTOS_POSTERIORES))}. Queda sin juzgar.")
    sin_caso = [p for p in propuestas if p[0] in evaluadas and p not in con_caso]
    sin_juzgar = [p for p in sin_caso if p not in posteriores]
    ya_escritas = {(f["busqueda_id"], f["oferta_id"]) for f in escritas}
    agregar_por_juzgar(ruta_juicios, [p for p in sin_juzgar if p not in ya_escritas and
                                     p[0] in busquedas and p[1] in ofertas], ofertas, busquedas)

    texto = redactar(casos, posteriores, propuestas, resumenes, avisos, consumo, ofertas,
                     busquedas, sin_juzgar, len(confirmaciones), ahora)
    (RESULTADOS / "evaluacion.md").write_text(texto, "utf-8")
    return texto, guardar_historial(texto, consumo, ahora)


def main(argumentos: list[str] | None = None) -> int:
    for salida in (sys.stdout, sys.stderr):
        if hasattr(salida, "reconfigure"):
            salida.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Mide los resultados contra los casos a mano.")
    parser.add_argument("--ofertas", default=RAIZ / "datos" / "ofertas.csv")
    parser.add_argument("--busquedas", default=RAIZ / "datos" / "busquedas.csv")
    args = parser.parse_args(argumentos)
    try:
        texto, copia = medir(args.ofertas, args.busquedas)
    except ErrorDeArchivo as error:
        print(error, file=sys.stderr)
        return 1
    print(texto.split("## Detalle de cada caso")[0])
    print(f"Reporte: {RESULTADOS / 'evaluacion.md'}\nCopia: {copia}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
