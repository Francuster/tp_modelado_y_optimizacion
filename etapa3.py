"""Generacion manual y nativa de columnas para las etapas 3 y 4."""

import os
import time
from copy import deepcopy
from itertools import combinations
from weakref import WeakKeyDictionary

from pyscipopt import Model, Pricer, SCIP_PARAMSETTING, SCIP_RESULT

from leer_instancia import leer_instancia_gc_completo


_CONTEXTOS = WeakKeyDictionary()
_TOLERANCIA_COSTO_REDUCIDO = 1e-7


def _leer_datos(path_instancia):
    analisis = analizar_requisitos_modelos(path_instancia)
    if any(valor < 0 for valor in analisis["recursos_disponibles"]):
        raise ValueError("Las disponibilidades de recursos deben ser no negativas")
    modelos_paneles = [
        {
            "indice": modelo["indice"],
            "beneficio": modelo["beneficio"],
            "recursos": modelo["recursos"],
            "cota": modelo["cota"],
        }
        for modelo in analisis["modelos"]
        if modelo["cumple"]
    ]
    return {
        "n": analisis["n"],
        "m": analisis["m"],
        "b": analisis["recursos_disponibles"],
        "modelos_paneles": modelos_paneles,
    }


def analizar_requisitos_modelos(path_instancia):
    """Evalua y explica la elegibilidad tecnologica de cada modelo."""
    n, m, b, c, w, u, a, alpha, gamma, k = leer_instancia_gc_completo(
        path_instancia
    )
    modelos = []
    for j in range(n):
        recursos = tuple(a[i][j] for i in range(m))
        esfuerzo_recursos = sum(
            alpha[i][j] * recursos[i] for i in range(m)
        )
        aporte_potencia = gamma * w[j]
        esfuerzo_tecnico = esfuerzo_recursos + aporte_potencia
        requerimiento_tecnico = k[j] * c[j]
        motivos = []
        consumos_negativos = [
            f"r{i + 1}={valor}"
            for i, valor in enumerate(recursos)
            if valor < 0
        ]
        if consumos_negativos:
            motivos.append(
                "consumo negativo de recursos: "
                + ", ".join(consumos_negativos)
            )
        if c[j] < 0:
            motivos.append("beneficio unitario negativo")
        if w[j] < 0:
            motivos.append("potencia negativa")
        if u[j] < 0:
            motivos.append("cota de produccion negativa")
        if esfuerzo_tecnico < requerimiento_tecnico:
            motivos.append(
                "trade-off tecnologico insuficiente "
                f"({esfuerzo_tecnico:.4f} < {requerimiento_tecnico:.4f})"
            )
        modelos.append({
            "indice": j + 1,
            "beneficio": c[j],
            "recursos": recursos,
            "potencia": w[j],
            "gamma": gamma,
            "cota": u[j],
            "esfuerzo_recursos": esfuerzo_recursos,
            "aporte_potencia": aporte_potencia,
            "esfuerzo_tecnico": esfuerzo_tecnico,
            "requerimiento_tecnico": requerimiento_tecnico,
            "cumple": not motivos,
            "motivos": motivos,
        })
    return {
        "n": n,
        "m": m,
        "recursos_disponibles": b,
        "modelos": modelos,
    }


def _catalogo_normalizado(datos, catalogo):
    por_indice = {d["indice"]: d for d in datos["modelos_paneles"]}
    resultado = []
    vistos = set()
    for entrada in catalogo:
        indice = entrada["indice"] if isinstance(entrada, dict) else int(entrada)
        if indice not in por_indice:
            raise ValueError(f"El modelo {indice} no es valido para esta instancia")
        if indice not in vistos:
            resultado.append(deepcopy(por_indice[indice]))
            vistos.add(indice)
    return resultado


def catalogo_inicial(path_instancia):
    """Retorna el modelo tecnicamente valido de mayor beneficio como catalogo base."""
    datos = _leer_datos(path_instancia)
    if not datos["modelos_paneles"]:
        return []
    return [deepcopy(max(datos["modelos_paneles"], key=lambda d: d["beneficio"]))]


def _crear_modelo(path_instancia, variante, catalogo, mip=False, modificable=False):
    if variante not in {"primal", "dual"}:
        raise ValueError("variante debe ser 'primal' o 'dual'")
    datos = _leer_datos(path_instancia)
    catalogo = _catalogo_normalizado(datos, catalogo)
    model = Model("generacion_columnas")
    model.setParam("display/verblevel", 0)
    if variante == "primal":
        model.setPresolve(SCIP_PARAMSETTING.OFF)
        if modificable:
            model.setParam("separating/maxrounds", 0)
        variables = {}
        holguras = [
            model.addVar(name=f"holgura_{i + 1}", lb=0, obj=0)
            for i in range(datos["m"])
        ]
        restricciones = [
            model.addCons(
                holguras[i] <= datos["b"][i],
                name=f"recurso_{i + 1}",
                modifiable=modificable,
            )
            for i in range(datos["m"])
        ]
        for modelo_panel in catalogo:
            tipo = "INTEGER" if mip else "CONTINUOUS"
            variable = model.addVar(
                name=f"x_{modelo_panel['indice']}",
                vtype=tipo,
                lb=0,
                ub=modelo_panel["cota"],
                obj=modelo_panel["beneficio"],
            )
            variables[modelo_panel["indice"]] = variable
            for i, consumo in enumerate(modelo_panel["recursos"]):
                if consumo:
                    model.addConsCoeff(restricciones[i], variable, consumo)
        model.setObjective(
            sum(
                d["beneficio"] * variables[d["indice"]]
                for d in catalogo
            ),
            "maximize",
        )
        contexto = {
            "datos": datos,
            "variante": variante,
            "catalogo": catalogo,
            "variables": variables,
            "restricciones": restricciones,
            "resuelto": False,
        }
    else:
        variables = [
            model.addVar(name=f"y_{i + 1}", lb=0, obj=datos["b"][i])
            for i in range(datos["m"])
        ]
        variables_z = {}
        restricciones = {}
        for modelo_panel in catalogo:
            z = model.addVar(
                name=f"z_{modelo_panel['indice']}",
                lb=0,
                obj=modelo_panel["cota"],
            )
            variables_z[modelo_panel["indice"]] = z
            restricciones[modelo_panel["indice"]] = model.addCons(
                sum(
                    modelo_panel["recursos"][i] * variables[i]
                    for i in range(datos["m"])
                ) + z >= modelo_panel["beneficio"],
                name=f"modelo_panel_{modelo_panel['indice']}",
            )
        model.setObjective(
            sum(datos["b"][i] * variables[i] for i in range(datos["m"]))
            + sum(
                d["cota"] * variables_z[d["indice"]]
                for d in catalogo
            ),
            "minimize",
        )
        contexto = {
            "datos": datos,
            "variante": variante,
            "catalogo": catalogo,
            "variables": variables,
            "variables_z": variables_z,
            "restricciones": restricciones,
            "resuelto": False,
        }
    _CONTEXTOS[model] = contexto
    return model


def crear_modelo_gc(path_instancia, variante="primal", catalogo=None):
    """Crea el maestro relajado para uso y prueba de las funciones de GC."""
    if catalogo is None:
        catalogo = catalogo_inicial(path_instancia)
    return _crear_modelo(path_instancia, variante, catalogo)


def _incorporar_modelo_panel(modelo, contexto, modelo_panel):
    if any(d["indice"] == modelo_panel["indice"] for d in contexto["catalogo"]):
        return
    if contexto["resuelto"]:
        modelo.freeTransform()
        contexto["resuelto"] = False

    if contexto["variante"] == "primal":
        variable = modelo.addVar(
            name=f"x_{modelo_panel['indice']}",
            vtype="CONTINUOUS",
            lb=0,
            ub=modelo_panel["cota"],
            obj=modelo_panel["beneficio"],
        )
        for i, consumo in enumerate(modelo_panel["recursos"]):
            if consumo:
                modelo.addConsCoeff(
                    contexto["restricciones"][i], variable, consumo
                )
        contexto["variables"][modelo_panel["indice"]] = variable
    else:
        z = modelo.addVar(
            name=f"z_{modelo_panel['indice']}",
            lb=0,
            obj=modelo_panel["cota"],
        )
        contexto["variables_z"][modelo_panel["indice"]] = z
        contexto["restricciones"][modelo_panel["indice"]] = modelo.addCons(
            sum(
                modelo_panel["recursos"][i] * contexto["variables"][i]
                for i in range(contexto["datos"]["m"])
            ) + z >= modelo_panel["beneficio"],
            name=f"modelo_panel_{modelo_panel['indice']}",
        )
    contexto["catalogo"].append(deepcopy(modelo_panel))


def _resolver_dual_explicito(datos, catalogo, segundos):
    """Obtiene duales aun si SCIP resuelve el primal sin conservar sus filas LP."""
    if segundos <= 0:
        return None
    modelo = Model("dual_auxiliar_gc")
    modelo.setParam("display/verblevel", 0)
    modelo.setParam("limits/time", segundos)
    y = [
        modelo.addVar(name=f"y_{i + 1}", lb=0, obj=datos["b"][i])
        for i in range(datos["m"])
    ]
    z = []
    for modelo_panel in catalogo:
        variable_z = modelo.addVar(
            name=f"z_{modelo_panel['indice']}", lb=0, obj=modelo_panel["cota"]
        )
        z.append(variable_z)
        modelo.addCons(
            sum(
                modelo_panel["recursos"][i] * y[i]
                for i in range(datos["m"])
            ) + variable_z >= modelo_panel["beneficio"]
        )
    modelo.setObjective(
        sum(datos["b"][i] * y[i] for i in range(datos["m"]))
        + sum(
            modelo_panel["cota"] * z[j]
            for j, modelo_panel in enumerate(catalogo)
        ),
        "minimize",
    )
    modelo.optimize()
    if str(modelo.getStatus()) != "optimal":
        return None
    return [float(modelo.getVal(variable)) for variable in y]


def resolver_GC_relajado(modelo, catalogo):
    """Resuelve el maestro LP y retorna duales, estado, solución y objetivo."""
    if modelo not in _CONTEXTOS:
        raise ValueError("El modelo no fue creado por crear_modelo_gc")
    contexto = _CONTEXTOS[modelo]
    for modelo_panel in _catalogo_normalizado(contexto["datos"], catalogo):
        _incorporar_modelo_panel(modelo, contexto, modelo_panel)

    inicio = time.monotonic()
    limite = float(modelo.getParam("limits/time"))
    modelo.optimize()
    contexto["resuelto"] = True
    estado = str(modelo.getStatus())
    objetivo = None
    solucion = {}
    valores_duales = None
    if estado == "optimal":
        objetivo = float(modelo.getObjVal())
        if contexto["variante"] == "primal":
            solucion = {
                indice: float(modelo.getVal(variable))
                for indice, variable in contexto["variables"].items()
            }
            restante = max(0.0, limite - (time.monotonic() - inicio))
            valores_duales = _resolver_dual_explicito(
                contexto["datos"], contexto["catalogo"], restante
            )
        else:
            solucion = {
                indice: float(modelo.getVal(variable))
                for indice, variable in contexto["variables_z"].items()
            }
            valores_duales = [
                float(modelo.getVal(variable))
                for variable in contexto["variables"]
            ]
    return {
        "estado": estado,
        "objetivo": objetivo,
        "solucion": solucion,
        "valores_duales": valores_duales,
        "restricciones": modelo.getNConss(),
        "variables": modelo.getNVars(),
    }


def resolver_GC_pricing(modelo, valores_duales):
    """Retorna el modelo no usado de mayor costo reducido positivo, o None."""
    if modelo not in _CONTEXTOS:
        raise ValueError("El modelo no fue creado por crear_modelo_gc")
    contexto = _CONTEXTOS[modelo]
    datos = contexto["datos"]
    if valores_duales is None:
        raise ValueError("No hay valores duales disponibles para el pricing")
    if isinstance(valores_duales, dict):
        duales = [
            float(valores_duales[i + 1])
            for i in range(datos["m"])
        ]
    else:
        duales = [float(valor) for valor in valores_duales]
    if len(duales) != datos["m"]:
        raise ValueError("Se requiere un valor dual por cada recurso")

    usados = {d["indice"] for d in contexto["catalogo"]}
    mejor = None
    for modelo_panel in datos["modelos_paneles"]:
        if modelo_panel["indice"] in usados:
            continue
        costo_reducido = modelo_panel["beneficio"] - sum(
            duales[i] * modelo_panel["recursos"][i]
            for i in range(datos["m"])
        )
        if costo_reducido > _TOLERANCIA_COSTO_REDUCIDO and (
            mejor is None or costo_reducido > mejor["costo_reducido"]
        ):
            mejor = deepcopy(modelo_panel)
            mejor["costo_reducido"] = costo_reducido
    return mejor


def _resolver_mip(datos, catalogo, segundos, imprimir_archivo=False, nombre="gc"):
    inicio = time.monotonic()
    catalogo = _catalogo_normalizado(datos, catalogo)
    model = Model(f"{nombre}_entero")
    model.setParam("display/verblevel", 0)
    variables = []
    variable_cero = None
    if not catalogo:
        variable_cero = model.addVar(
            name="gc_cero", vtype="INTEGER", lb=0, ub=0, obj=0
        )
    for modelo_panel in catalogo:
        variables.append(model.addVar(
            name=f"x_{modelo_panel['indice']}",
            vtype="INTEGER",
            lb=0,
            ub=modelo_panel["cota"],
            obj=modelo_panel["beneficio"],
        ))
    for i in range(datos["m"]):
        expresion = sum(
            modelo_panel["recursos"][i] * variables[j]
            for j, modelo_panel in enumerate(catalogo)
        )
        if variable_cero is not None:
            expresion += variable_cero
        model.addCons(
            expresion <= datos["b"][i],
            name=f"recurso_{i + 1}",
        )
    model.setObjective(
        sum(
            d["beneficio"] * variables[j]
            for j, d in enumerate(catalogo)
        ),
        "maximize",
    )
    restante = max(0.0, float(segundos) - (time.monotonic() - inicio))
    model.setParam("limits/time", restante)

    if restante > 0:
        model.optimize()
    estado = str(model.getStatus())
    objetivo = None
    solucion = None
    if model.getNSols() > 0:
        sol = model.getBestSol()
        solucion = {
            d["indice"]: int(round(float(model.getSolVal(sol, variables[j]))))
            for j, d in enumerate(catalogo)
        }
        objetivo = sum(
            d["beneficio"] * solucion[d["indice"]]
            for d in catalogo
        )
    else:
        solucion = {d["indice"]: 0 for d in catalogo}
        objetivo = 0

    if imprimir_archivo:
        base = os.path.splitext(os.path.abspath(nombre))[0]
        model.writeProblem(base + "_gc.lp")
        if model.getNSols() > 0:
            model.writeBestSol(base + "_gc.sol")
        else:
            sol = model.createSol()
            for variable in variables:
                model.setSolVal(sol, variable, 0)
            if variable_cero is not None:
                model.setSolVal(sol, variable_cero, 0)
            model.writeSol(sol, base + "_gc.sol")

    modelos_catalogo = [
        {
            "indice": modelo_panel["indice"],
            "cantidad": solucion[modelo_panel["indice"]],
            "beneficio_unitario": modelo_panel["beneficio"],
            "beneficio_total": (
                modelo_panel["beneficio"] * solucion[modelo_panel["indice"]]
            ),
            "recursos_unitarios": list(modelo_panel["recursos"]),
        }
        for modelo_panel in catalogo
    ]

    return {
        "estado": estado if restante > 0 else "not_started",
        "objetivo": objetivo,
        "solucion": solucion,
        "modelos_catalogo": modelos_catalogo,
        "modelos_producidos": [
            modelo for modelo in modelos_catalogo if modelo["cantidad"] > 0
        ],
        "catalogo_modelos": [modelo_panel["indice"] for modelo_panel in catalogo],
        "catalogos_posibles": (1 << len(catalogo)) - 1,
        "recursos_disponibles": list(datos["b"]),
        "recursos_utilizados": [
            sum(
                modelo_panel["recursos"][i]
                * solucion.get(modelo_panel["indice"], 0)
                for modelo_panel in catalogo
            )
            for i in range(datos["m"])
        ],
        "recursos_no_utilizados": [
            datos["b"][i] - sum(
                modelo_panel["recursos"][i]
                * solucion.get(modelo_panel["indice"], 0)
                for modelo_panel in catalogo
            )
            for i in range(datos["m"])
        ],
        "restricciones": datos["m"],
        "variables": len(catalogo),
    }


def resolver_mejores_catalogos(
    path_instancia, catalogo_modelos, segundos, limite=10
):
    """Rankea subconjuntos por beneficio y desempata favoreciendo catálogos grandes."""
    if limite < 1:
        raise ValueError("limite debe ser positivo")
    if segundos < 0:
        raise ValueError("segundos debe ser no negativo")

    datos = _leer_datos(path_instancia)
    catalogo = _catalogo_normalizado(datos, catalogo_modelos)
    catalogo.sort(key=lambda modelo: modelo["indice"])
    candidatos = []
    inicio = time.monotonic()
    ranking_completo = not catalogo
    resoluciones_optimas = True

    for cantidad_modelos in range(len(catalogo), 0, -1):
        nivel_completo = True
        for subconjunto in combinations(catalogo, cantidad_modelos):
            restante = segundos - (time.monotonic() - inicio)
            if restante <= 0:
                nivel_completo = False
                break
            resultado = _resolver_mip(datos, subconjunto, restante)
            candidatos.append({
                "modelos": [modelo["indice"] for modelo in subconjunto],
                "cantidades": resultado["solucion"],
                "beneficio_total": resultado["objetivo"],
                "estado": resultado["estado"],
            })
            resoluciones_optimas &= resultado["estado"] == "optimal"

        if not nivel_completo:
            break
        candidatos.sort(
            key=lambda candidato: (
                -candidato["beneficio_total"],
                -len(candidato["modelos"]),
                candidato["modelos"],
            )
        )
        if len(candidatos) >= limite:
            # Cualquier catalogo menor puede extenderse a uno ya evaluado
            # sin reducir su beneficio, por lo que no puede superar el top.
            ranking_completo = True
            break
    else:
        ranking_completo = True

    return {
        "catalogos": candidatos[:limite],
        "ranking_completo": ranking_completo,
        "resoluciones_optimas": resoluciones_optimas,
    }


def resolver_GC_entero(modelo, catalogo, segundos):
    """Resuelve el maestro MIP con las columnas acumuladas."""
    if modelo not in _CONTEXTOS:
        raise ValueError("El modelo no fue creado por crear_modelo_gc")
    return _resolver_mip(
        _CONTEXTOS[modelo]["datos"],
        catalogo,
        segundos,
    )


def resolver_GC_detallado(
    path_instancia, segundos, variante="primal", imprimir_archivo=False
):
    """Retorna objetivo, solucion y atributos de los modelos producidos."""
    if variante not in {"primal", "dual"}:
        raise ValueError("variante debe ser 'primal' o 'dual'")
    if segundos < 0:
        raise ValueError("segundos debe ser no negativo")
    inicio = time.monotonic()
    catalogo = catalogo_inicial(path_instancia)
    modelo = crear_modelo_gc(path_instancia, variante, catalogo)
    datos = _CONTEXTOS[modelo]["datos"]

    while True:
        restante = segundos - (time.monotonic() - inicio)
        if restante <= 0:
            break
        modelo.setParam("limits/time", restante)
        relajado = resolver_GC_relajado(modelo, catalogo)
        if (
            relajado["estado"] != "optimal"
            or relajado["valores_duales"] is None
        ):
            break
        candidato = resolver_GC_pricing(modelo, relajado["valores_duales"])
        if candidato is None:
            break
        catalogo.append(candidato)

    restante = max(0.0, segundos - (time.monotonic() - inicio))
    mip = _resolver_mip(
        datos,
        catalogo,
        restante,
        imprimir_archivo=imprimir_archivo,
        nombre=path_instancia,
    )
    return mip


def resolver_GC(path_instancia, segundos, variante="primal", imprimir_archivo=False):
    """Resuelve mediante generación manual primal o dual."""
    if segundos < 0:
        raise ValueError("segundos debe ser no negativo")
    resultado = resolver_GC_detallado(
        path_instancia, segundos, variante, imprimir_archivo
    )
    return (
        resultado["objetivo"],
        resultado["restricciones"],
        resultado["variables"],
    )


