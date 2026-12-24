"""Punto de entrada: lee los CSV de Marta y deja en resultados/ qué le sirve a quién."""

import argparse
import sys
from collections import Counter
from datetime import date, datetime
from pathlib import Path

from dotenv import dotenv_values

from core.borradores import (
    Borrador, Encargo, avisos_sin_borrador, por_redactar, redactar,
)
from core.destacados import Destacado, Semana, elegir_destacados, semana_de, semanas_con_ofertas
from core.emparejar import (
    Coincidencia, ResumenBusqueda, avisos_de_comparacion, avisos_de_revision, comparar,
    etiquetar, revisar_ofertas,
)
from core.estado import aplicar_confirmaciones, leer_confirmaciones, leer_textos
from core.lectura import (
    Aviso, Busqueda, ErrorDeArchivo, huella, leer_busquedas, leer_fecha, leer_ofertas, leer_texto,
)
from core.reglas import avisos_de_reglas, candidatas, pesos
from core.resultados import escribir_resultados
from ia.cliente import ClienteIA, Precios, Uso

RAIZ = Path(__file__).parent
RUTA_ENV = RAIZ / ".env"
RUTA_CACHE = RAIZ / "cache" / "ia.json"
RUTA_SALIDA = RAIZ / "resultados"
RUTA_ESTADO = RAIZ / "estado"
RUTA_EJEMPLOS = RAIZ / "datos" / "publicaciones_de_marta.txt"


def leer_configuracion() -> dict[str, str]:
    valores = {k: (v or "").strip() for k, v in dotenv_values(RUTA_ENV).items()}
    if not valores.get("MODELO_JUEZ"):
        raise ErrorDeArchivo("Copia .env.example a .env")
    if not valores.get("MODELO_REDACTOR"):
        raise ErrorDeArchivo("Falta el modelo que redacta los textos. "
                             "Agrega esta línea a .env: MODELO_REDACTOR=gpt-6.1-terra")
    return valores


def leer_precios(configuracion: dict[str, str]) -> Precios:
    """El juez va primero. Si los dos modelos son el mismo, queda una sola entrada."""
    precios: Precios = {}
    for papel in ("JUEZ", "REDACTOR"):
        try:
            precio = (float(configuracion[f"PRECIO_{papel}_ENTRADA_USD"]),
                      float(configuracion[f"PRECIO_{papel}_SALIDA_USD"]))
        except (KeyError, ValueError):
            precio = None
        precios.setdefault(configuracion[f"MODELO_{papel}"], precio)
    return precios


def leer_semana(texto: str) -> Semana:
    if fecha := leer_fecha(texto.strip()):
        try:
            return semana_de(fecha)
        except OverflowError:
            pass
    raise ErrorDeArchivo(f"No entiendo la fecha «{texto}» de --semana. Escríbela así: 2026-11-18.")


def ruta_guardable(ruta: str) -> str:
    """Relativa si está dentro del proyecto, para que sirva en otro computador."""
    completa = Path(ruta).resolve()
    return (completa.relative_to(RAIZ) if completa.is_relative_to(RAIZ) else completa).as_posix()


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


def mostrar_destacados(destacados: list[Destacado], semana: Semana | None) -> None:
    if not semana:
        print("\nDestacados: no hay, porque ninguna oferta tiene una fecha válida que ya haya llegado.")
        return
    print(f"\nDestacados de la semana del {semana[0]:%d/%m/%Y} al {semana[1]:%d/%m/%Y}")
    if not destacados:
        print("  No hay: ninguna oferta lista de esa semana tiene personas interesadas.")
    for d in destacados:
        print(f"  {d.puesto}. {d.oferta.oferta_id} {d.oferta.titulo} — {d.justificacion}")
        for nota in d.avisos:
            print(f"      Aviso: {nota}")


def mostrar_encargos(encargos: list[Encargo]) -> None:
    cantidad = Counter(e.tipo for e in encargos)
    print(f"\nTextos por redactar: {cantidad['publicacion']} publicaciones, {cantidad['mensaje']} mensajes "
          f"y {cantidad['sin_opciones']} de «todavía no hay nada»", flush=True)


def mostrar_borradores(borradores: list[Borrador]) -> None:
    print(f"\nBorradores: {len(borradores)}. Nada se ha publicado ni enviado.")
    for b in borradores:
        print(f"\n[{b.encargo.borrador_id}]\n{b.texto}")
        for nota in b.encargo.avisos:
            print(f"  Aviso: {nota}")


def mostrar_consumo(ia: ClienteIA, precios: Precios) -> None:
    def linea(nombre: str, uso: Uso, modelo: str) -> str:
        costo = uso.costo(precios[modelo])
        dolares = ("no se puede estimar el costo: falta el precio en .env" if costo is None
                   else f"US${costo:.4f}")
        return (f"  {nombre}: {uso.llamadas} llamadas, {uso.tokens_entrada} tokens de entrada, "
                f"{uso.tokens_salida} de salida, {dolares}")

    for modelo in precios:
        print(f"\nConsumo con {modelo}")
        print(linea("Esta ejecución", ia.gastado[modelo], modelo))
        print(linea("Repetirla sin respuestas guardadas", ia.completo[modelo], modelo))


def ejecutar(args: argparse.Namespace) -> None:
    configuracion = leer_configuracion()
    semana = leer_semana(args.semana) if args.semana is not None else None
    ejemplos = leer_texto(RUTA_EJEMPLOS)
    estado = Path(args.estado) if args.estado else RUTA_ESTADO
    confirmaciones = leer_confirmaciones(estado)
    leer_textos(estado)  # no se usan aquí, pero si están dañados es mejor saberlo antes de seguir
    hoy = date.today()
    ofertas, avisos = leer_ofertas(args.ofertas, hoy)
    busquedas, avisos_busquedas = leer_busquedas(args.busquedas, hoy)
    avisos += avisos_busquedas
    archivo_ofertas, archivo_busquedas = Path(args.ofertas).name, Path(args.busquedas).name
    huella_csv = huella(ofertas, busquedas)
    ofertas, aplicadas, avisos_confirmaciones = aplicar_confirmaciones(
        ofertas, confirmaciones, archivo_ofertas)
    avisos += avisos_confirmaciones
    parejas = sum(len(candidatas(b, ofertas)) for b in busquedas)
    print(f"Ofertas leídas: {len(ofertas)}")
    print(f"Búsquedas leídas: {len(busquedas)}")
    print(f"Confirmaciones de Marta aplicadas: {len(aplicadas)}")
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
    encargos, faltantes = por_redactar(ofertas, busquedas, coincidencias, resumenes, revisiones,
                                       comparaciones)

    if args.solo:
        mostrar_busqueda(busquedas[0], coincidencias, resumenes[0])
        borradores, fallidos = redactar([e for e in encargos if e.tipo != "publicacion"], ejemplos, ia,
                                        configuracion["MODELO_REDACTOR"], hoy)
        faltantes = [f for f in faltantes if f.encargo.tipo != "publicacion"] + fallidos
        avisos += avisos_sin_borrador(faltantes, archivo_ofertas, archivo_busquedas)
        mostrar_borradores(borradores)
        if borradores:
            print("\nSi un producto le sirve a más personas, el aviso solo sale en la ejecución completa.")
        nombradas = {i for i, j in comparaciones[args.solo].juicios.items() if j.veredicto != "no"}
        mostrar_avisos([a for a in avisos if a.tipo == "sin_evaluar" or a.id in {args.solo, *nombradas}])
    else:
        salida = Path(args.salida) if args.salida else RUTA_SALIDA
        def elegir(semana: Semana) -> list[Destacado]:
            return elegir_destacados(ofertas, coincidencias, resumenes, revisiones, semana)

        semanas = semanas_con_ofertas(ofertas, hoy)
        destacados = [d for s in semanas for d in elegir(s)]
        semana = semana or (semanas[0] if semanas else None)
        de_la_semana = elegir(semana) if semana else []
        mostrar_encargos(encargos)
        print("Redactando y comprobando los textos…", flush=True)
        borradores, fallidos = redactar(encargos, ejemplos, ia, configuracion["MODELO_REDACTOR"], hoy)
        faltantes += fallidos
        avisos += avisos_sin_borrador(faltantes, archivo_ofertas, archivo_busquedas)
        ejecucion = {"version": 1, "fecha": datetime.now().isoformat(timespec="seconds"),
                     "ofertas": ruta_guardable(args.ofertas),
                     "busquedas": ruta_guardable(args.busquedas),
                     "huella": huella_csv, "confirmaciones": aplicadas}
        escribir_resultados(salida, coincidencias, resumenes, avisos, borradores, destacados, semana,
                            de_la_semana, ejecucion, ia, precios)
        print(f"\nCoincidencias: {len(coincidencias)}")
        for resultado, cantidad in Counter(r.resultado for r in resumenes).most_common():
            print(f"  {resultado}: {cantidad} búsquedas")
        if incompletas := sum(r.incompleto for r in resumenes):
            print(f"  Incompletas: {incompletas}. Vuelve a ejecutar para completar lo que faltó.")
        mostrar_destacados(de_la_semana, semana)
        print(f"\nBorradores: {len(borradores)}. Nada se ha publicado ni enviado.")
        if faltantes:
            print(f"  Sin borrador: {len(faltantes)}. El motivo de cada uno está en avisos.csv.")
        print(f"\nAvisos: {len(avisos)}")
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
    parser.add_argument("--semana", metavar="FECHA",
                        help="muestra los destacados de la semana que contiene ese día, por ejemplo "
                             "2026-11-18 (por defecto, la última con ofertas)")
    parser.add_argument("--salida", help="carpeta donde quedan los resultados (por defecto, resultados)")
    parser.add_argument("--estado", help="carpeta con lo que Marta decidió en la pantalla; aquí solo "
                                         "se lee (por defecto, estado)")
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
