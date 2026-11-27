"""Ejecuta las etapas 3 y 4 sobre todas las instancias disponibles."""

import argparse
import glob
import os
import time

from etapa3 import (
    analizar_requisitos_modelos,
    resolver_GC_detallado,
    resolver_mejores_catalogos,
)
from etapa4 import resolver_GC_nativo_detallado


def listar_instancias(carpeta):
    patron = os.path.join(carpeta, "*.txt")
    return sorted(glob.glob(patron))


def ejecutar_run(nombre, funcion, instancia, segundos, **kwargs):
    inicio = time.monotonic()
    try:
        resultado = funcion(
            instancia,
            segundos,
            **kwargs,
        )
        ranking = resolver_mejores_catalogos(
            instancia,
            resultado["catalogo_modelos"],
            segundos,
        )
        resultado["mejores_catalogos"] = ranking["catalogos"]
        resultado["ranking_catalogos_completo"] = ranking["ranking_completo"]
        resultado["resoluciones_catalogos_optimas"] = ranking[
            "resoluciones_optimas"
        ]
        objetivo = resultado["objetivo"]
        restricciones = resultado["restricciones"]
        variables = resultado["variables"]
        estado = "ok"
        error = None
    except Exception as exc:
        objetivo = None
        restricciones = None
        variables = None
        estado = "error"
        error = str(exc)
    transcurrido = time.monotonic() - inicio

    print(
        f"{nombre:18} | objetivo={objetivo if objetivo is not None else '-'}"
        f" | restricciones={restricciones if restricciones is not None else '-'}"
        f" | variables_mip={variables if variables is not None else '-'}"
        f" | tiempo={transcurrido:.3f}s"
        f" | {estado}"
        + (f" | {error}" if error else "")
    )
    if estado == "ok":
        modelos_catalogo = resultado["modelos_catalogo"]
        catalogo = resultado["catalogo_modelos"]
        print(
            f"  Modelos en el catalogo generado={len(catalogo)}; "
            f"catalogos candidatos posibles={resultado['catalogos_posibles']} "
            "(subconjuntos no vacios)"
        )
        print(
            "  Catalogos ordenados por beneficio; los empates favorecen "
            "catálogos con más modelos."
        )
        imprimir_tabla_catalogo(
            modelos_catalogo,
            resultado["mejores_catalogos"],
            resultado["ranking_catalogos_completo"],
            resultado["resoluciones_catalogos_optimas"],
        )
        imprimir_insumos(
            "Insumos utilizados por el mejor catalogo:",
            resultado["recursos_utilizados"],
        )
        imprimir_insumos(
            "Insumos no utilizados:",
            resultado["recursos_no_utilizados"],
        )
    return estado == "ok"


def imprimir_tabla_catalogo(
    modelos_catalogo,
    mejores_catalogos,
    ranking_completo=True,
    resoluciones_optimas=True,
):
    if not modelos_catalogo:
        print("  No se genero ningun catalogo de modelos elegibles.")
        return
    if not mejores_catalogos:
        print("  No se pudo evaluar ningun candidato dentro del limite de tiempo.")
        return

    encabezados = ["Ranking"] + [
        f"Modelo {modelo['indice']} (paneles)" for modelo in modelos_catalogo
    ] + ["Beneficio total"]
    filas = []
    for ranking, candidato in enumerate(mejores_catalogos, start=1):
        incluidos = set(candidato["modelos"])
        filas.append(
            [str(ranking)]
            + [
                (
                    str(candidato["cantidades"].get(modelo["indice"], 0))
                    if modelo["indice"] in incluidos
                    else "-"
                )
                for modelo in modelos_catalogo
            ]
            + [f"{candidato['beneficio_total']:g}"]
        )
    anchos = [
        max(
            [len(encabezado)]
            + [len(fila[indice]) for fila in filas]
        )
        for indice, encabezado in enumerate(encabezados)
    ]

    def fila(celdas):
        return "  | " + " | ".join(
            valor.center(ancho)
            for valor, ancho in zip(celdas, anchos)
        ) + " |"

    print("  Mejores candidatos de catalogo (cantidad de paneles por modelo):")
    print(fila(encabezados))
    print("  |-" + "-|-".join("-" * ancho for ancho in anchos) + "-|")
    for valores in filas:
        print(fila(valores))
    if not ranking_completo:
        print("  Aviso: el limite de tiempo impidio evaluar suficientes catalogos.")
    if not resoluciones_optimas:
        print(
            "  Aviso: al menos un candidato no se resolvio hasta optimal; "
            "el ranking puede ser aproximado."
        )


def imprimir_insumos(etiqueta, valores, por_linea=8):
    print(f"  {etiqueta}")
    for inicio in range(0, len(valores), por_linea):
        tramo = valores[inicio:inicio + por_linea]
        print(
            "    "
            + ", ".join(
                f"r{inicio + i + 1}={valor:g}"
                for i, valor in enumerate(tramo)
            )
        )


def imprimir_evaluacion_modelos(modelos):
    print("  Evaluacion de requisitos tecnologicos por modelo:")
    for modelo in modelos:
        estado = "CUMPLE" if modelo["cumple"] else "NO CUMPLE"
        comparador = (
            ">="
            if modelo["esfuerzo_tecnico"] >= modelo["requerimiento_tecnico"]
            else "<"
        )
        print(
            f"  Modelo {modelo['indice']}: {estado} | "
            f"beneficio={modelo['beneficio']:g} | cota={modelo['cota']:g}"
        )
        consumos = ", ".join(
            f"r{i + 1}={valor:g}"
            for i, valor in enumerate(modelo["recursos"])
        )
        print(f"    Consumo unitario: {consumos}")
        print(
            "    Trade-off: sum(alpha*a) + gamma*w = "
            f"{modelo['esfuerzo_recursos']:.4f} + "
            f"{modelo['aporte_potencia']:.4f} "
            f"(gamma={modelo['gamma']:g} x w={modelo['potencia']:g}) = "
            f"{modelo['esfuerzo_tecnico']:.4f} {comparador} "
            f"k*c={modelo['requerimiento_tecnico']:.4f}"
        )
        if modelo["motivos"]:
            print("    Motivo(s): " + "; ".join(modelo["motivos"]))
        else:
            print("    Cumple todos los requisitos y puede ser candidato.")


def main():
    parser = argparse.ArgumentParser(
        description="Prueba las etapas 3 y 4 sobre instancias GC."
    )
    parser.add_argument(
        "--instancias",
        default="instancias",
        help="Directorio que contiene las instancias .txt.",
    )
    parser.add_argument(
        "--segundos",
        type=float,
        default=60.0,
        help="Limite de tiempo por ejecucion.",
    )
    parser.add_argument(
        "--etapa",
        choices=("3", "4", "ambas"),
        default="ambas",
        help="Etapa a ejecutar.",
    )
    parser.add_argument(
        "--variante",
        choices=("primal", "dual", "ambas"),
        default="ambas",
        help="Variante manual de la etapa 3.",
    )
    parser.add_argument(
        "--exportar",
        action="store_true",
        help="Exporta el modelo MIP y su solucion.",
    )
    args = parser.parse_args()

    if args.segundos < 0:
        parser.error("--segundos debe ser no negativo")

    instancias = listar_instancias(args.instancias)
    if not instancias:
        print(f"No se encontraron instancias .txt en '{args.instancias}'.")
        return 1

    print(
        f"Instancias: {len(instancias)} | "
        f"limite por run: {args.segundos:.3f}s | "
        f"etapa: {args.etapa}"
    )
    ejecuciones = 0
    exitos = 0

    for instancia in instancias:
        print(f"\n[{os.path.basename(instancia)}]")
        try:
            analisis = analizar_requisitos_modelos(instancia)
            imprimir_insumos(
                "Insumos disponibles antes de las etapas:",
                analisis["recursos_disponibles"],
            )
            imprimir_evaluacion_modelos(analisis["modelos"])
        except (OSError, ValueError) as exc:
            print(f"  No se pudieron leer los insumos: {exc}")

        if args.etapa in ("3", "ambas"):
            variantes = (
                ("primal", "dual")
                if args.variante == "ambas"
                else (args.variante,)
            )
            for variante in variantes:
                ejecuciones += 1
                exitos += ejecutar_run(
                    f"Etapa 3 {variante}",
                    resolver_GC_detallado,
                    instancia,
                    args.segundos,
                    variante=variante,
                    imprimir_archivo=args.exportar,
                )

        if args.etapa in ("4", "ambas"):
            ejecuciones += 1
            exitos += ejecutar_run(
                "Etapa 4 nativa",
                resolver_GC_nativo_detallado,
                instancia,
                args.segundos,
                imprimir_archivo=args.exportar,
            )

    print(f"\nResumen: {exitos}/{ejecuciones} ejecuciones completadas.")
    return 0 if exitos == ejecuciones else 1


if __name__ == "__main__":
    raise SystemExit(main())
