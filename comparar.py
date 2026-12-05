"""Corre las cuatro variantes y redacta una tabla comparativa en CSV/Markdown."""

import argparse
from pathlib import Path

from paneles import comparar_instancias


METODOS = ("sin_gc", "cg_primal", "cg_dual", "cg_nativo")
DIRECTORIO_PROYECTO = Path(__file__).resolve().parent
INSTANCIAS_DEFAULT = (
    DIRECTORIO_PROYECTO / "instancias" / "instancia_chica.txt",
    DIRECTORIO_PROYECTO / "instancias" / "instancia_pesada.txt",
    DIRECTORIO_PROYECTO / "instancias" / "instancia_sin_solucion.txt",
)


def _formatear(valor, decimales=3):
    if valor is None:
        return "—"
    if decimales == 3 and 0 <= valor < 0.0005:
        return "<0.001"
    return f"{valor:.{decimales}f}"


def escribir_informe(filas, destino: Path, segundos: float) -> None:
    por_instancia = {}
    for fila in filas:
        por_instancia.setdefault(fila["instancia"], {})[fila["metodo"]] = fila

    lineas = [
        "# Comparación de generación de columnas",
        "",
        f"Límite por método e instancia: **{segundos:g} s**. "
        "El tiempo reportado cubre el algoritmo y la resolución, pero excluye "
        "la serialización de archivos; el CSV registra esa exportación por "
        "separado. El mejor tiempo se destaca sólo entre métodos con "
        "incumbente. Los archivos `.cip` y `.sol` se guardan en `resultados/`.",
        "",
    ]
    for nombre, resultados in por_instancia.items():
        referencia = resultados.get("sin_gc", {})
        lineas.extend(
            [
                f"## {nombre}",
                "",
                f"Restricciones de recursos: **{referencia.get('m_restricciones', '—')}**. "
                f"Cota dual de sin GC: **{_formatear(referencia.get('cota_dual'))}**.",
                "",
                "| Métrica | sin gc | cg primal | cg dual | cg nativo |",
                "|---|---:|---:|---:|---:|",
            ]
        )
        metricas = (
            ("Mejor objetivo", "objetivo", "max"),
            ("# cols IP final", "columnas_ip", "min"),
            ("Tiempo (s)", "tiempo_s", "min"),
        )
        for titulo, campo, sentido in metricas:
            valores = [resultados[m].get(campo) for m in METODOS]
            comparables = [
                v
                for metodo, v in zip(METODOS, valores)
                if v is not None
                and (
                    campo != "tiempo_s"
                    or resultados[metodo].get("objetivo") is not None
                )
            ]
            mejor = (
                (max(comparables) if sentido == "max" else min(comparables))
                if comparables
                else None
            )
            celdas = []
            for metodo, valor in zip(METODOS, valores):
                decimales = (
                    3 if campo == "tiempo_s"
                    else (0 if campo == "columnas_ip" else 2)
                )
                texto = _formatear(valor, decimales)
                es_comparable = (
                    campo != "tiempo_s"
                    or resultados[metodo].get("objetivo") is not None
                )
                if (
                    es_comparable
                    and valor is not None
                    and mejor is not None
                    and valor == mejor
                ):
                    texto = f"**{texto}**"
                celdas.append(texto)
            lineas.append(f"| {titulo} | " + " | ".join(celdas) + " |")
        lineas.extend(
            [
                "",
                "| Variante | Iteraciones | Estado IP | Estado LP | Pricing cerrado |",
                "|---|---:|---|---|---|",
            ]
        )
        for metodo in METODOS:
            resultado = resultados[metodo]
            lineas.append(
                f"| {metodo} | {int(resultado['iteraciones'])} | "
                f"{resultado['estado']} | {resultado.get('estado_lp', '—')} | "
                f"{resultado.get('pricing_cerrado', '—')} |"
            )

        primal = resultados["cg_primal"].get("traza_zlp", "")
        dual = resultados["cg_dual"].get("traza_zlp", "")
        if primal != dual:
            lineas.extend(
                [
                    "",
                    "**Evolución ZLP por iteración**",
                    "",
                    f"- Primal: `{primal or 'sin relajación resuelta'}`",
                    f"- Dual: `{dual or 'sin relajación resuelta'}`",
                ]
            )
        lineas.append("")

    lineas.extend(
        [
            "## CG primal vs CG dual",
            "",
            "En el enfoque primal se desactiva el presolve mientras se extraen "
            "duales; en el enfoque dual se conserva la configuración por defecto. "
            "La resolución entera final usa presolve en ambos.",
            "",
        ]
    )
    for nombre, resultados in por_instancia.items():
        primal = resultados["cg_primal"]
        dual = resultados["cg_dual"]
        trazas_iguales = primal.get("traza_zlp") == dual.get("traza_zlp")
        iteraciones_iguales = primal["iteraciones"] == dual["iteraciones"]
        if trazas_iguales and iteraciones_iguales:
            lineas.append(
                f"- **{nombre}:** ambas variantes usaron "
                f"{int(primal['iteraciones'])} "
                f"iteraciones; ZLP primal y dual: "
                f"`{primal.get('traza_zlp') or 'sin datos'}`."
            )
        else:
            lineas.extend(
                [
                    f"- **{nombre}:** {int(primal['iteraciones'])} iteraciones "
                    f"primal y {int(dual['iteraciones'])} dual.",
                    f"  - ZLP primal: `{primal.get('traza_zlp') or 'sin datos'}`",
                    f"  - ZLP dual: `{dual.get('traza_zlp') or 'sin datos'}`",
                ]
            )
    lineas.append("")

    observaciones = []
    for nombre, resultados in por_instancia.items():
        directo = resultados["sin_gc"]
        nativo = resultados["cg_nativo"]
        manual = resultados["cg_primal"]
        if directo["estado"] == "timelimit":
            if directo["objetivo"] is None:
                detalle = "no obtuvo un incumbente"
            else:
                detalle = (
                    f"incumbente {_formatear(directo['objetivo'], 2)}"
                )
            observaciones.append(
                f"- **{nombre}:** sin GC terminó con `timelimit`; {detalle}. "
                f"Cota dual: {_formatear(directo['cota_dual'], 3)}."
            )
        if (
            nativo["objetivo"] is not None
            and manual["objetivo"] is not None
            and nativo["objetivo"] > manual["objetivo"]
        ):
            observaciones.append(
                f"- **{nombre}:** CG nativo encontró un incumbente "
                f"{_formatear(nativo['objetivo'], 2)} superior al de CG manual "
                f"{_formatear(manual['objetivo'], 2)}; su estado "
                f"`{nativo['estado']}` y cota "
                f"{_formatear(nativo.get('cota_dual'), 3)} no certifican que sea "
                "el óptimo global."
            )
    if observaciones:
        lineas.extend(["## Observaciones de esta corrida", "", *observaciones, ""])

    lineas.extend(
        [
            "## Discusión",
            "",
            "El modelo sin GC entrega la referencia exacta cuando termina, pero "
            "mantiene todas las columnas válidas. Las variantes manuales reducen "
            "el IP final y permiten inspeccionar cada dual y la evolución de "
            "ZLP; su costo es administrar explícitamente la iteración y el "
            "tiempo remanente. Primal y dual deben alcanzar el mismo ZLP; una "
            "diferencia de trazas puede deberse a degeneración y a distintos "
            "caminos del solver.",
            "",
            "El pricer nativo delega el ciclo de pricing en SCIP y puede agregar "
            "un número distinto de columnas por el orden de llamadas. Su "
            "integración es más compacta conceptualmente, pero menos transparente "
            "para registrar iteraciones y precios. En estas instancias se "
            "priorizó usar el catálogo acumulado para obtener una solución "
            "entera final dentro del presupuesto.",
            "",
            "Los tiempos observados en las instancias pequeñas son del orden de "
            "milisegundos y no permiten afirmar una ventaja de rendimiento "
            "estable; conviene repetir con un límite mayor y varias semillas. "
            "La instancia exigente aumenta el universo de columnas, pero el "
            "resultado de `sin_gc` indica si el modelo completo fue resoluble "
            "para el equipo y límite utilizados.",
            "",
            "## Criterio y lectura",
            "",
            "El pricing genera patrones enteros con `0 <= a_i <= "
            "ceil(sqrt(b_i))`, `10 <= c <= 100` y `1 <= w <= 5`, sujetos al "
            "trade-off con promedios tecnológicos de la instancia inicial. "
            "El costo de infraestructura no se incluye (`beta = 0`). La cota "
            "dual corresponde al MIP directo sin GC sólo cuando `sin_gc` "
            "completó la enumeración; de lo contrario se informa como no "
            "disponible para el universo completo.",
            "",
            "La generación manual agrega el mayor costo reducido positivo; "
            "la variante nativa utiliza `includePricer`. En todos los casos, "
            "el IP final se resuelve con el catálogo acumulado y el tiempo "
            "remanente.",
            "",
            "El estado `optimal` del IP de una variante CG certifica el óptimo "
            "del catálogo generado, no necesariamente el entero del universo "
            "completo. `pricing_cerrado=True` certifica cierre de la relajación "
            "lineal completa para el dominio finito de patrones definido, pero "
            "no elimina "
            "esa diferencia entre el óptimo LP y el óptimo entero. En sin GC, "
            "sólo `optimal` certifica el entero completo; con `timelimit`, se "
            "reportan incumbente y cota dual por separado.",
            "",
        ]
    )
    (destino / "informe_comparacion.md").write_text(
        "\n".join(lineas), encoding="utf-8"
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "instancias",
        nargs="*",
        help=(
            "Rutas a instancias; si se omiten, usa instancia_chica.txt, "
            "instancia_pesada.txt e instancia_sin_solucion.txt."
        ),
    )
    parser.add_argument(
        "--segundos",
        type=float,
        default=10,
        help="Límite por método e instancia, en segundos (por defecto: 60).",
    )
    parser.add_argument("--salida", default="resultados")
    argumentos = parser.parse_args()

    rutas = argumentos.instancias or INSTANCIAS_DEFAULT
    destino = Path(argumentos.salida)
    filas = comparar_instancias(rutas, argumentos.segundos, str(destino))
    escribir_informe(filas, destino, argumentos.segundos)
    print(f"Resultados: {destino / 'comparacion.csv'}")
    print(f"Informe: {destino / 'informe_comparacion.md'}")


if __name__ == "__main__":
    main()
