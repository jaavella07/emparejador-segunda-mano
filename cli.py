"""Punto de entrada: lee los CSV de Marta y deja en resultados/ qué le sirve a quién."""

import argparse
import sys
from collections import Counter
from datetime import date
from pathlib import Path

from dotenv import dotenv_values

from core.emparejar import (
    Coincidencia, ResumenBusqueda, avisos_de_comparacion, avisos_de_revision, comparar,
    etiquetar, revisar_ofertas,
)
from core.lectura import Aviso, Busqueda, ErrorDeArchivo, leer_busquedas, leer_ofertas
from core.reglas import avisos_de_reglas, candidatas, pesos
from core.resultados import escribir_resultados
from ia.cliente import ClienteIA, Uso

RAIZ = Path(__file__).parent
RUTA_ENV = RAIZ / ".env"
RUTA_CACHE = RAIZ / "cache" / "ia.json"
RUTA_SALIDA = RAIZ / "resultados"


def leer_configuracion() -> dict[str, str]:
    valores = {k: (v or "").strip() for k, v in dotenv_values(RUTA_ENV).items()}
    if not valores.get("MODELO_JUEZ"):
        raise ErrorDeArchivo("Copia .env.example a .env")
    return valores


def leer_precios(configuracion: dict[str, str]) -> tuple[float, float] | None:
    try:
        return (float(configuracion["PRECIO_JUEZ_ENTRADA_USD"]),
                float(configuracion["PRECIO_JUEZ_SALIDA_USD"]))
    except (KeyError, ValueError):
        return None


def mostrar_avisos(avisos: list[Aviso]) -> None:
    print(f"\nAvisos: {len(avisos)}")
    for tipo, cantidad in Counter(a.tipo for a in avisos).items():
        print(f"\n  {tipo} ({cantidad})")
        for a in (a for a in avisos if a.tipo == tipo):
            print(f"    {a.archivo}, fila {a.fila}, {a.id or 'sin ID'}: {a.detalle}")


def mostrar_busqueda(b: Busqueda, coincidencias: list[Coincidencia], resumen: ResumenBusqueda) -> None:
    tope = "sin tope" if b.presupuesto_max_cop is None else pesos(b.presupuesto_max_cop)
    print(f"\n{b.busqueda_id} ({b.ciudad}, {tope}): {b.mensaje}")
    print(f"  {resumen.resultado}: {resumen.explicacion}")
    for c in sorted(coincidencias, key=lambda c: c.orden_en_busqueda or len(coincidencias) + 1):
        lugar = f"{c.orden_en_busqueda}." if c.orden_en_busqueda else "Oculta:"
        ciudad = f"{c.oferta.ciudad}, otra ciudad" if c.otra_ciudad else c.oferta.ciudad
        print(f"  {lugar} {c.oferta.oferta_id} {c.oferta.titulo} ({ciudad}) — {c.veredicto}")
        print(f"      {c.motivo}")
        for nota in c.por_confirmar:
            print(f"      Pendiente: {nota}")
        for nota in c.avisos:
            print(f"      Aviso: {nota}")


def mostrar_consumo(ia: ClienteIA, precios: tuple[float, float] | None) -> None:
    def linea(nombre: str, uso: Uso) -> str:
        costo = uso.costo(precios)
        dolares = ("no se puede estimar el costo: falta el precio en .env" if costo is None
                   else f"US${costo:.4f}")
        return (f"  {nombre}: {uso.llamadas} llamadas, {uso.tokens_entrada} tokens de entrada, "
                f"{uso.tokens_salida} de salida, {dolares}")

    print(f"\nConsumo con {ia.modelo}")
    print(linea("Esta ejecución", ia.gastado))
    print(linea("Repetirla sin respuestas guardadas", ia.completo))


def ejecutar(args: argparse.Namespace) -> None:
    configuracion = leer_configuracion()
    hoy = date.today()
    ofertas, avisos = leer_ofertas(args.ofertas, hoy)
    busquedas, avisos_busquedas = leer_busquedas(args.busquedas, hoy)
    avisos += avisos_busquedas
    archivo_ofertas, archivo_busquedas = Path(args.ofertas).name, Path(args.busquedas).name
    parejas = sum(len(candidatas(b, ofertas)) for b in busquedas)
    print(f"Ofertas leídas: {len(ofertas)}")
    print(f"Búsquedas leídas: {len(busquedas)}")
    print(f"Parejas que pasan el presupuesto: {parejas} de {len(ofertas) * len(busquedas)}")

    if args.solo:
        busquedas = [b for b in busquedas if b.busqueda_id == args.solo]
        if not busquedas:
            raise ErrorDeArchivo(f"No hay ninguna búsqueda {args.solo} en {args.busquedas}.")

    ia = ClienteIA(configuracion["MODELO_JUEZ"], configuracion.get("OPENAI_API_KEY", ""), RUTA_CACHE)
    print("Revisando las ofertas con la IA…", flush=True)
    revisiones = revisar_ofertas(ofertas, ia)
    print("Comparando las búsquedas con las ofertas…", flush=True)
    comparaciones = comparar(busquedas, ofertas, ia)
    coincidencias, resumenes = etiquetar(busquedas, ofertas, revisiones, comparaciones)
    avisos += avisos_de_reglas(ofertas, busquedas, archivo_ofertas, archivo_busquedas)
    avisos += avisos_de_revision(ofertas, revisiones, archivo_ofertas)
    avisos += avisos_de_comparacion(busquedas, comparaciones, archivo_busquedas)
    precios = leer_precios(configuracion)

    if args.solo:
        mostrar_busqueda(busquedas[0], coincidencias, resumenes[0])
        nombradas = {i for i, j in comparaciones[args.solo].juicios.items() if j.veredicto != "no"}
        mostrar_avisos([a for a in avisos if a.tipo == "sin_evaluar" or a.id in {args.solo, *nombradas}])
    else:
        salida = Path(args.salida) if args.salida else RUTA_SALIDA
        escribir_resultados(salida, coincidencias, resumenes, avisos, ia, precios)
        print(f"\nCoincidencias: {len(coincidencias)}")
        for resultado, cantidad in Counter(r.resultado for r in resumenes).most_common():
            print(f"  {resultado}: {cantidad} búsquedas")
        if incompletas := sum(r.incompleto for r in resumenes):
            print(f"  Incompletas: {incompletas}. Vuelve a ejecutar para completar lo que faltó.")
        print(f"Avisos: {len(avisos)}")
        print(f"Resultados en {salida}")
    mostrar_consumo(ia, precios)


def main(argumentos: list[str] | None = None) -> int:
    for salida in (sys.stdout, sys.stderr):
        if hasattr(salida, "reconfigure"):
            salida.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Empareja las ofertas con las búsquedas.")
    parser.add_argument("--ofertas", required=True, help="CSV de ofertas")
    parser.add_argument("--busquedas", required=True, help="CSV de búsquedas")
    parser.add_argument("--solo", metavar="ID",
                        help="muestra en pantalla una sola búsqueda, sin escribir resultados")
    parser.add_argument("--salida", help="carpeta donde quedan los resultados (por defecto, resultados)")
    args = parser.parse_args(argumentos)
    try:
        ejecutar(args)
    except ErrorDeArchivo as error:
        print(error, file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("Interrumpido. Las respuestas ya recibidas quedaron guardadas.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
