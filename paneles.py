"""Modelos de producción y generación de columnas para el TP de paneles."""

from __future__ import annotations

import csv
import math
import time
from collections import deque
from dataclasses import dataclass, replace
from itertools import product
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from pyscipopt import Model, Pricer, SCIP_RESULT, quicksum
from generate_instance import (
    MAX_BENEFICIO_C,
    MAX_POTENCIA_W,
    MIN_BENEFICIO_C,
    MIN_POTENCIA_W,
)

TOLERANCIA = 1e-7
TIEMPO_MINIMO_SOLVER = 0.01
RESERVA_TIEMPO_SEGUNDOS = 0.25
FRACCION_TIEMPO_GENERACION = 0.75


@dataclass(frozen=True)
class Diseno:
    indice: int
    beneficio: int
    potencia: int
    cota: int
    recursos: Tuple[int, ...]
    alpha: Tuple[float, ...]
    k: float


@dataclass(frozen=True)
class Instancia:
    n: int
    m: int
    beta: float
    disponibilidad: Tuple[int, ...]
    disenos: Tuple[Diseno, ...]
    gamma: float
    limite_recursos: Tuple[int, ...]
    alpha_promedio: Tuple[float, ...]
    k_promedio: float
    cota_produccion_generada: int

    @property
    def disenos_validos(self) -> Tuple[Diseno, ...]:
        """Diseños que cumplen los dominios y el trade-off tecnológico."""
        return tuple(
            diseno
            for diseno in self.disenos
            if all(
                0 <= consumo <= self.limite_recursos[i]
                for i, consumo in enumerate(diseno.recursos)
            )
            and sum(
                diseno.alpha[i] * diseno.recursos[i]
                for i in range(self.m)
            )
            + self.gamma * diseno.potencia
            + TOLERANCIA
            >= diseno.k * diseno.beneficio
        )


def _entero(valor: str, campo: str) -> int:
    try:
        numero = int(valor)
    except (TypeError, ValueError) as error:
        raise ValueError(f"{campo} debe ser un entero: {valor!r}") from error
    return numero


def leer_instancia(path_instancia: str) -> Instancia:
    """Lee el formato de texto del generador y calcula ceil(sqrt(b_i))."""
    ruta = Path(path_instancia)
    if not ruta.is_file():
        raise FileNotFoundError(f"No existe la instancia: {ruta}")

    n = m = None
    beta = gamma = None
    disponibilidad: Dict[int, int] = {}
    datos_disenos: Dict[int, Tuple[int, int, int]] = {}
    recursos: Dict[Tuple[int, int], int] = {}
    alpha: Dict[Tuple[int, int], float] = {}
    dificultad: Dict[int, float] = {}

    with ruta.open("r", encoding="utf-8") as archivo:
        for numero_linea, linea in enumerate(archivo, start=1):
            partes = linea.split("#", 1)[0].split()
            if not partes:
                continue
            tipo, *valores = partes
            try:
                if tipo == "N" and len(valores) == 1:
                    n = _entero(valores[0], "N")
                elif tipo == "M" and len(valores) == 1:
                    m = _entero(valores[0], "M")
                elif tipo == "BETA" and len(valores) == 1:
                    beta = float(valores[0])
                elif tipo == "GAMMA" and len(valores) == 1:
                    gamma = float(valores[0])
                elif tipo == "B" and len(valores) == 2:
                    i, b = map(int, valores)
                    if i in disponibilidad:
                        raise ValueError(f"B duplicado para recurso {i}")
                    disponibilidad[i] = b
                elif tipo == "DISENO" and len(valores) == 4:
                    j, c, w, u = map(int, valores)
                    if j in datos_disenos:
                        raise ValueError(f"DISENO duplicado: {j}")
                    datos_disenos[j] = (c, w, u)
                elif tipo == "A" and len(valores) == 3:
                    i, j, a = map(int, valores)
                    if (i, j) in recursos:
                        raise ValueError(f"A duplicado para ({i}, {j})")
                    recursos[i, j] = a
                elif tipo == "ALPHA" and len(valores) == 3:
                    i, j = map(int, valores[:2])
                    if (i, j) in alpha:
                        raise ValueError(f"ALPHA duplicado para ({i}, {j})")
                    alpha[i, j] = float(valores[2])
                elif tipo == "K" and len(valores) == 2:
                    j = int(valores[0])
                    if j in dificultad:
                        raise ValueError(f"K duplicado para diseño {j}")
                    dificultad[j] = float(valores[1])
                else:
                    raise ValueError(f"registro desconocido o mal formado: {linea.strip()}")
            except (ValueError, OverflowError) as error:
                raise ValueError(
                    f"Error en {ruta}, línea {numero_linea}: {error}"
                ) from error

    if n is None or m is None or beta is None or gamma is None:
        raise ValueError("La instancia debe contener N, M, BETA y GAMMA")
    if n <= 0 or m <= 0 or beta < 0 or not math.isfinite(beta):
        raise ValueError("N y M deben ser positivos y BETA debe ser finito y no negativo")
    if not math.isfinite(gamma) or gamma < 0:
        raise ValueError("GAMMA debe ser finito y no negativo")

    indices_recursos = set(range(1, m + 1))
    indices_disenos = set(range(1, n + 1))
    if set(disponibilidad) != indices_recursos:
        raise ValueError("Faltan recursos B o sus índices no son consecutivos")
    if set(datos_disenos) != indices_disenos:
        raise ValueError("Faltan registros DISENO o sus índices no son consecutivos")
    if set(recursos) != {
        (i, j) for i in indices_recursos for j in indices_disenos
    }:
        raise ValueError("La matriz A está incompleta o contiene índices inválidos")
    if set(alpha) != {(i, j) for i in indices_recursos for j in indices_disenos}:
        raise ValueError("La matriz ALPHA está incompleta o contiene índices inválidos")
    if set(dificultad) != indices_disenos:
        raise ValueError("Faltan valores K o sus índices no son consecutivos")
    if any(b < 0 for b in disponibilidad.values()):
        raise ValueError("Las disponibilidades B deben ser no negativas")

    disenos = []
    for j in range(1, n + 1):
        c, w, u = datos_disenos[j]
        if c < 0 or w < 0 or u < 0:
            raise ValueError(f"Los datos del diseño {j} deben ser no negativos")
        parametros_alpha = tuple(alpha[i, j] for i in range(1, m + 1))
        k = dificultad[j]
        if not all(math.isfinite(valor) for valor in parametros_alpha + (k,)):
            raise ValueError(f"ALPHA y K deben ser finitos para el diseño {j}")
        disenos.append(
            Diseno(
                indice=j,
                beneficio=c,
                potencia=w,
                cota=u,
                recursos=tuple(recursos[i, j] for i in range(1, m + 1)),
                alpha=parametros_alpha,
                k=k,
            )
        )

    disponibilidades = tuple(disponibilidad[i] for i in range(1, m + 1))
    limites = tuple(math.ceil(math.sqrt(b)) for b in disponibilidades)
    alpha_promedio = tuple(
        sum(alpha[i, j] for j in range(1, n + 1)) / n
        for i in range(1, m + 1)
    )
    k_promedio = sum(d.k for d in disenos) / n
    cota_produccion = math.floor(
        sum(d.cota for d in disenos) / n + 0.5
    )
    return Instancia(
        n=n,
        m=m,
        beta=beta,
        disponibilidad=disponibilidades,
        disenos=tuple(disenos),
        gamma=gamma,
        limite_recursos=limites,
        alpha_promedio=alpha_promedio,
        k_promedio=k_promedio,
        cota_produccion_generada=cota_produccion,
    )


def _clave_eficiencia(diseno: Diseno) -> Tuple[float, int, int]:
    return (
        diseno.beneficio / (1 + sum(diseno.recursos)),
        diseno.beneficio,
        -diseno.indice,
    )


def _patron(diseno: Diseno) -> Tuple[Tuple[int, ...], int]:
    """Datos del diseño que determinan su columna en el maestro."""
    return diseno.recursos, diseno.beneficio


def _reparar_diseno(instancia: Instancia, diseno: Diseno) -> Optional[Diseno]:
    """Adapta un diseño al dominio del pricing; devuelve None si no es posible.

    Lleva los consumos a sus cotas y agrega recursos hasta cumplir el trade-off.
    Si el beneficio es inalcanzable incluso con todos los recursos en su cota,
    lo reduce conservando los consumos, para no colapsar los diseños reparados
    en un mismo patrón. Usa los parámetros promedio de la instancia, por lo que
    el resultado pertenece al mismo universo que los paneles generados.
    """
    if instancia.cota_produccion_generada < 1:
        return None
    limites = instancia.limite_recursos
    alpha = instancia.alpha_promedio
    k = instancia.k_promedio
    recursos = [
        min(max(consumo, 0), limites[i])
        for i, consumo in enumerate(diseno.recursos)
    ]

    def esfuerzo(consumos: Sequence[int]) -> float:
        return (
            sum(alpha[i] * consumos[i] for i in range(instancia.m))
            + instancia.gamma * MAX_POTENCIA_W
            + TOLERANCIA
        )

    esfuerzo_maximo = esfuerzo(
        [
            limites[i] if alpha[i] > 0 else recursos[i]
            for i in range(instancia.m)
        ]
    )
    beneficio = min(max(diseno.beneficio, MIN_BENEFICIO_C), MAX_BENEFICIO_C)
    if k > 0 and k * beneficio > esfuerzo_maximo:
        beneficio = max(MIN_BENEFICIO_C, math.floor(esfuerzo(recursos) / k))

    while esfuerzo(recursos) < k * beneficio:
        ampliables = [
            i
            for i in range(instancia.m)
            if alpha[i] > 0 and recursos[i] < limites[i]
        ]
        if not ampliables:
            return None
        # Mayor aporte al trade-off por fracción de capacidad consumida.
        elegido = max(
            ampliables,
            key=lambda i: (alpha[i] * instancia.disponibilidad[i], -i),
        )
        recursos[elegido] += 1

    return Diseno(
        indice=diseno.indice,
        beneficio=beneficio,
        potencia=MAX_POTENCIA_W,
        cota=instancia.cota_produccion_generada,
        recursos=tuple(recursos),
        alpha=alpha,
        k=k,
    )


def _completar_catalogo(
    instancia: Instancia, seleccionados: List[Diseno]
) -> List[Diseno]:
    """Completa el catálogo hasta m diseños distintos, si es posible."""
    catalogo = list(seleccionados)
    patrones = {_patron(diseno) for diseno in catalogo}
    siguiente_indice = instancia.n + 1

    def agregar(diseno: Diseno) -> None:
        catalogo.append(diseno)
        patrones.add(_patron(diseno))

    indices = {diseno.indice for diseno in catalogo}
    validos = instancia.disenos_validos
    for diseno in sorted(validos, key=_clave_eficiencia, reverse=True):
        if len(catalogo) >= instancia.m:
            return catalogo
        if diseno.indice not in indices and _patron(diseno) not in patrones:
            agregar(diseno)

    indices_validos = {diseno.indice for diseno in validos}
    reparados = [
        reparado
        for reparado in (
            _reparar_diseno(instancia, diseno)
            for diseno in instancia.disenos
            if diseno.indice not in indices_validos
        )
        if reparado is not None
    ]
    for diseno in sorted(reparados, key=_clave_eficiencia, reverse=True):
        if len(catalogo) >= instancia.m:
            return catalogo
        if _patron(diseno) not in patrones:
            agregar(replace(diseno, indice=siguiente_indice))
            siguiente_indice += 1

    # Con pocos diseños base, deriva variantes con una unidad más de un recurso.
    pendientes = deque(catalogo)
    while pendientes and len(catalogo) < instancia.m:
        base = pendientes.popleft()
        for i in range(instancia.m):
            if len(catalogo) >= instancia.m:
                break
            recursos = list(base.recursos)
            recursos[i] += 1
            if recursos[i] > instancia.limite_recursos[i]:
                continue
            variante = _reparar_diseno(
                instancia, replace(base, recursos=tuple(recursos))
            )
            if variante is None or _patron(variante) in patrones:
                continue
            variante = replace(variante, indice=siguiente_indice)
            siguiente_indice += 1
            agregar(variante)
            pendientes.append(variante)
    return catalogo


def catalogo_inicial(path_instancia: str) -> List[Diseno]:
    """Selecciona diseños válidos diversos y completa hasta m si es posible.

    Devuelve menos de m diseños sólo si la instancia no admite más patrones
    válidos, por ejemplo cuando el beneficio mínimo es inalcanzable.
    """
    instancia = leer_instancia(path_instancia)
    candidatos = instancia.disenos_validos
    seleccionados: Dict[int, Diseno] = {}
    if candidatos:
        for i in range(instancia.m):
            mejor = min(
                candidatos,
                key=lambda d: (
                    d.recursos[i],
                    -d.beneficio / (1 + sum(d.recursos)),
                    d.indice,
                ),
            )
            seleccionados[mejor.indice] = mejor
        mejor_eficiencia = max(candidatos, key=_clave_eficiencia)
        seleccionados[mejor_eficiencia.indice] = mejor_eficiencia

    catalogo = _completar_catalogo(instancia, list(seleccionados.values()))
    return sorted(catalogo, key=lambda diseno: diseno.indice)


class Maestro:
    """Maestro restringido primal o dual y su catálogo acumulado."""

    def __init__(
        self,
        instancia: Instancia,
        catalogo: Iterable[int],
        variante: str = "primal",
        nombre: str = "maestro",
        deadline: Optional[float] = None,
    ):
        if variante not in {"primal", "dual"}:
            raise ValueError("variante debe ser 'primal' o 'dual'")
        self.instancia = instancia
        self.variante = variante
        self.candidatos = {d.indice: d for d in instancia.disenos_validos}
        self.catalogo: Dict[int, object] = {}
        self.disenos: Dict[int, Diseno] = {}
        self._resuelto = False
        self.deadline = deadline
        self.pricing_cerrado = False
        self.modelo = Model(nombre)
        self.modelo.hideOutput()
        if variante == "primal":
            self.modelo.setParam("presolving/maxrounds", 0)
            self.modelo.setMaximize()
            self.restricciones = [
                self.modelo.addCons(
                    quicksum([]) <= instancia.disponibilidad[i],
                    name=f"recurso_{i + 1}",
                    modifiable=True,
                    dynamic=False,
                    removable=False,
                )
                for i in range(instancia.m)
            ]
            self.variables_duales = None
        else:
            self.modelo.setMinimize()
            self.variables_duales = [
                self.modelo.addVar(
                    name=f"dual_recurso_{i + 1}",
                    vtype="C",
                    lb=0,
                    obj=instancia.disponibilidad[i],
                )
                for i in range(instancia.m)
            ]
            self.restricciones = None

        for indice in catalogo:
            self.agregar_columna(indice)

    def agregar_columna(self, diseno_o_indice) -> None:
        if isinstance(diseno_o_indice, Diseno):
            diseno = diseno_o_indice
        else:
            diseno = self.candidatos.get(int(diseno_o_indice))
            if diseno is None:
                raise ValueError(f"El diseño {diseno_o_indice} no es candidato válido")
        indice = diseno.indice
        if indice in self.catalogo:
            raise ValueError(f"El diseño {indice} ya pertenece al catálogo")
        if not _diseno_tecnologicamente_valido(self.instancia, diseno):
            raise ValueError(f"El diseño {indice} no cumple las condiciones tecnológicas")
        self.candidatos[indice] = diseno

        if self.variante == "primal":
            if self._resuelto:
                self.modelo.freeTransform()
                self._resuelto = False
            variable = self.modelo.addVar(
                name=f"x_{indice}",
                vtype="C",
                lb=0,
                ub=diseno.cota,
                obj=diseno.beneficio,
            )
            for i, restriccion in enumerate(self.restricciones):
                self.modelo.addConsCoeff(restriccion, variable, diseno.recursos[i])
        else:
            if self._resuelto:
                self.modelo.freeTransform()
                self._resuelto = False
            variable = self.modelo.addVar(
                name=f"dual_cota_{indice}",
                vtype="C",
                lb=0,
                obj=diseno.cota,
            )
            self.modelo.addCons(
                sum(
                    diseno.recursos[i] * self.variables_duales[i]
                    for i in range(self.instancia.m)
                )
                + variable
                >= diseno.beneficio,
                name=f"dual_diseno_{indice}",
            )
        self.catalogo[indice] = variable
        self.disenos[indice] = diseno


def _seleccionar_duales_equivalentes(modelo: Maestro):
    """Obtiene precios duales estables y verifica la dualidad fuerte."""
    maestro_dual = Maestro(
        modelo.instancia,
        list(modelo.disenos.values()),
        variante="dual",
        nombre="maestro_dual_respaldo",
    )
    if modelo.deadline is not None:
        restante = (
            modelo.deadline
            - time.monotonic()
            - RESERVA_TIEMPO_SEGUNDOS
        )
        if restante <= TIEMPO_MINIMO_SOLVER:
            return None, "timelimit"
        maestro_dual.modelo.setParam("limits/time", restante)

    maestro_dual.modelo.optimize()
    estado = str(maestro_dual.modelo.getStatus()).lower()
    if estado != "optimal" or maestro_dual.modelo.getNSols() == 0:
        return None, estado

    duales = [
        maestro_dual.modelo.getVal(variable)
        for variable in maestro_dual.variables_duales
    ]
    if any(not math.isfinite(valor) or abs(valor) >= 1e19 for valor in duales):
        raise RuntimeError("El maestro dual no devolvió precios válidos")
    if not math.isclose(
        maestro_dual.modelo.getObjVal(),
        modelo.modelo.getObjVal(),
        rel_tol=1e-7,
        abs_tol=1e-7,
    ):
        raise RuntimeError(
            "Los objetivos de los maestros primal y dual no coinciden"
        )
    return duales, estado


def resolver_GC_relajado(modelo: Maestro, catalogo=None) -> dict:
    """Resuelve el maestro LP y devuelve objetivo, catálogo y precios positivos."""
    modelo.modelo.optimize()
    modelo._resuelto = True
    estado = str(modelo.modelo.getStatus()).lower()
    tiene_solucion = modelo.modelo.getNSols() > 0
    if not tiene_solucion:
        return {
            "estado": estado,
            "objetivo_lp": None,
            "duales": None,
            "solucion": {},
        }

    if modelo.variante == "primal":
        # duales = [
        #     max(0.0, -modelo.modelo.getDualsolLinear(restriccion))
        #     for restriccion in modelo.restricciones
        # ]
        duales, estado_dual = _seleccionar_duales_equivalentes(modelo)
        if duales is None:
            return {
                "estado": estado_dual,
                "objetivo_lp": modelo.modelo.getObjVal(),
                "duales": None,
                "solucion": {
                    indice: modelo.modelo.getVal(variable)
                    for indice, variable in modelo.catalogo.items()
                },
            }
    else:
        duales = [
            modelo.modelo.getVal(variable)
            for variable in modelo.variables_duales
        ]
    return {
        "estado": estado,
        "objetivo_lp": modelo.modelo.getObjVal(),
        "duales": duales,
        "solucion": {
            indice: modelo.modelo.getVal(variable)
            for indice, variable in modelo.catalogo.items()
        },
    }


def _diseno_tecnologicamente_valido(instancia: Instancia, diseno: Diseno) -> bool:
    return (
        len(diseno.recursos) == instancia.m
        and len(diseno.alpha) == instancia.m
        and all(
            0 <= a_i <= instancia.limite_recursos[i]
            for i, a_i in enumerate(diseno.recursos)
        )
        and sum(
            diseno.alpha[i] * diseno.recursos[i]
            for i in range(instancia.m)
        )
        + instancia.gamma * diseno.potencia
        + TOLERANCIA
        >= diseno.k * diseno.beneficio
    )


def _firma_diseno(diseno: Diseno):
    return diseno.recursos, diseno.beneficio, diseno.potencia



def _agregar_no_good_pricing(
    modelo,
    variables,
    valores,
    limites_inferiores,
    limites_superiores,
    nombre,
):
    """"Se asegura de que pricing no vuelva a generar exactamente el mismo panel, basandose en sus recursos y beneficio."""
    disyuncion = []
    for variable, valor, inferior, superior in zip(
        variables, valores, limites_inferiores, limites_superiores
    ):
        if valor > inferior:
            disyuncion.append(variable <= valor - 1)
        if valor < superior:
            disyuncion.append(variable >= valor + 1)
    if disyuncion:
        modelo.addConsDisjunction(disyuncion, name=nombre) #el solver debe cumplir al menos una de las desigualdades guardadas.
    else:
        modelo.addCons(quicksum([]) <= -1, name=nombre)#si ninguna variable tiene margen para cambiar, fuerza al modelo a que sea infactible.


def _resolver_subproblema_pricing(
    instancia: Instancia,
    valores_duales: Sequence[float],
    patrones_existentes: Iterable[Diseno],
    deadline: Optional[float],
    nuevo_indice: int,
):
    """Optimiza un panel nuevo en un MIP acotado, independiente del catálogo."""
    if len(valores_duales) != instancia.m:
        raise ValueError("Se requiere un valor dual por cada recurso")
    plazo = deadline if deadline is not None else time.monotonic() + 5.0

    modelo = Model("pricing_paneles")
    modelo.hideOutput()
    modelo.setMaximize()
    modelo.setParam("numerics/feastol", 1e-9)
    consumos = [
        modelo.addVar(
            name=f"a_{i + 1}",
            vtype="I",
            lb=0,
            ub=instancia.limite_recursos[i],
        )
        for i in range(instancia.m)
    ]
    beneficio = modelo.addVar(
        name="c",
        vtype="I",
        lb=MIN_BENEFICIO_C,
        ub=MAX_BENEFICIO_C,
    )
    modelo.addCons(
        quicksum(
            instancia.alpha_promedio[i] * consumos[i]
            for i in range(instancia.m)
        )
        + instancia.gamma * MAX_POTENCIA_W
        + TOLERANCIA
        >= instancia.k_promedio * beneficio,
        name="tradeoff_tecnologico",
    )
    modelo.setObjective(
        beneficio
        - quicksum(valores_duales[i] * consumos[i] for i in range(instancia.m)),
        "maximize",
    )

    variables = consumos + [beneficio]
    limites_inferiores = [0] * instancia.m + [
        MIN_BENEFICIO_C,
    ]
    limites_superiores = list(instancia.limite_recursos) + [
        MAX_BENEFICIO_C,
    ]
    for numero, patron in enumerate(patrones_existentes):
        if time.monotonic() >= plazo - RESERVA_TIEMPO_SEGUNDOS:
            return None, False
        if patron.cota < instancia.cota_produccion_generada:
            continue
        valores = list(patron.recursos) + [patron.beneficio]
        _agregar_no_good_pricing(
            modelo,
            variables,
            valores,
            limites_inferiores,
            limites_superiores,
            f"excluir_panel_{numero}",
        )

    numero_rechazados = 0
    while True:
        presupuesto = plazo - time.monotonic()
        if presupuesto <= TIEMPO_MINIMO_SOLVER:
            return None, False
        modelo.setParam(
            "limits/time",
            max(
                TIEMPO_MINIMO_SOLVER,
                presupuesto - RESERVA_TIEMPO_SEGUNDOS,
            ),
        )
        modelo.optimize()
        estado = str(modelo.getStatus()).lower()
        if modelo.getNSols() == 0:
            return None, estado in {"optimal", "infeasible"}
        if modelo.getObjVal() <= TOLERANCIA:
            return None, estado == "optimal"

        recursos = tuple(round(modelo.getVal(variable)) for variable in consumos)
        diseno = Diseno(
            indice=nuevo_indice,
            beneficio=round(modelo.getVal(beneficio)),
            potencia=MAX_POTENCIA_W,
            cota=instancia.cota_produccion_generada,
            recursos=recursos,
            alpha=instancia.alpha_promedio,
            k=instancia.k_promedio,
        )
        costo_reducido = diseno.beneficio - sum(
            valores_duales[i] * diseno.recursos[i]
            for i in range(instancia.m)
        )
        if (
            _diseno_tecnologicamente_valido(instancia, diseno)
            and costo_reducido > TOLERANCIA
        ):
            return diseno, False

        modelo.freeTransform()
        valores = list(diseno.recursos) + [diseno.beneficio]
        _agregar_no_good_pricing(
            modelo,
            variables,
            valores,
            limites_inferiores,
            limites_superiores,
            f"excluir_panel_redondeado_{numero_rechazados}",
        )
        numero_rechazados += 1


def resolver_GC_pricing(modelo: Maestro, valores_duales: Sequence[float]):
    """Resuelve un MIP de pricing y devuelve el nuevo panel o None."""
    siguiente_indice = max(modelo.candidatos, default=modelo.instancia.n) + 1
    diseno, modelo.pricing_cerrado = _resolver_subproblema_pricing(
        modelo.instancia,
        valores_duales,
        modelo.disenos.values(),
        modelo.deadline,
        siguiente_indice,
    )
    return diseno


def _modelo_entero(
    instancia: Instancia,
    catalogo: Iterable,
    nombre: str,
    deadline: Optional[float] = None,
):
    modelo = Model(nombre)
    modelo.hideOutput()
    modelo.setMaximize()
    restricciones = [
        modelo.addCons(
            quicksum([]) <= instancia.disponibilidad[i],
            name=f"recurso_{i + 1}",
        )
        for i in range(instancia.m)
    ]
    disponibles = {d.indice: d for d in instancia.disenos_validos}
    try:
        cantidad_catalogo = len(catalogo)
    except TypeError:
        cantidad_catalogo = None
    variables = {}
    completo = True
    for item in catalogo:
        if deadline is not None and time.monotonic() >= deadline:
            completo = False
            break
        diseno = item if isinstance(item, Diseno) else disponibles[int(item)]
        indice = diseno.indice
        variable = modelo.addVar(
            name=f"x_{indice}",
            vtype="I",
            lb=0,
            ub=diseno.cota,
            obj=diseno.beneficio,
        )
        variables[indice] = variable
        for i, restriccion in enumerate(restricciones):
            modelo.addConsCoeff(restriccion, variable, diseno.recursos[i])
    if cantidad_catalogo is not None:
        completo = completo and len(variables) == cantidad_catalogo
    return modelo, variables, completo


def _resolver_entero_detallado(
    instancia: Instancia,
    catalogo: Iterable,
    segundos: float,
    imprimir_archivo: bool = False,
    etiqueta: str = "cg",
    carpeta_salida: Optional[Path] = None,
) -> dict:
    if segundos < 0:
        raise ValueError("segundos debe ser no negativo")
    inicio = time.monotonic()
    modelo, variables, _ = _modelo_entero(instancia, catalogo, f"ip_{etiqueta}")
    restante = segundos - (time.monotonic() - inicio) - RESERVA_TIEMPO_SEGUNDOS
    if restante > TIEMPO_MINIMO_SOLVER:
        modelo.setParam(
            "limits/time",
            max(TIEMPO_MINIMO_SOLVER, restante - RESERVA_TIEMPO_SEGUNDOS),
        )
        modelo.optimize()
    tiempo = time.monotonic() - inicio

    fue_resuelto = restante > TIEMPO_MINIMO_SOLVER
    objetivo = modelo.getObjVal() if fue_resuelto and modelo.getNSols() else None
    estado = str(modelo.getStatus()).lower() if fue_resuelto else "timelimit"
    solucion = (
        {indice: modelo.getVal(variable) for indice, variable in variables.items()}
        if fue_resuelto and modelo.getNSols()
        else None
    )
    inicio_exportacion = time.monotonic()
    if imprimir_archivo:
        destino = carpeta_salida or Path("resultados")
        destino.mkdir(parents=True, exist_ok=True)
        prefijo = destino / f"{etiqueta}_{time.strftime('%Y%m%d_%H%M%S')}"
        modelo.writeProblem(str(prefijo.with_suffix(".cip")))
        if fue_resuelto and modelo.getNSols():
            modelo.writeBestSol(str(prefijo.with_suffix(".sol")))

    cota_dual = modelo.getDualbound() if fue_resuelto else None
    if cota_dual is not None and (
        not math.isfinite(cota_dual) or abs(cota_dual) >= 1e19
    ):
        cota_dual = None

    return {
        "objetivo": objetivo,
        "solucion": solucion,
        "estado": estado,
        "restricciones": instancia.m,
        "variables": len(variables),
        "cota_dual": cota_dual,
        "tiempo": tiempo,
        "tiempo_exportacion": time.monotonic() - inicio_exportacion,
        "modelo": modelo,
    }


def resolver_GC_entero(modelo: Maestro, catalogo, segundos: float):
    """Resuelve el IP del catálogo acumulado; devuelve (solución, objetivo)."""
    if catalogo is None:
        disenos = list(modelo.disenos.values())
    elif isinstance(catalogo, dict):
        valores = list(catalogo.values())
        if valores and isinstance(valores[0], Diseno):
            disenos = valores
        else:
            catalogo_original = {
                d.indice: d for d in modelo.instancia.disenos_validos
            }
            disenos = [
                modelo.disenos.get(indice, catalogo_original.get(indice))
                for indice in catalogo
            ]
    else:
        catalogo_original = {d.indice: d for d in modelo.instancia.disenos_validos}
        disenos = [
            item
            if isinstance(item, Diseno)
            else modelo.disenos.get(int(item), catalogo_original.get(int(item)))
            for item in catalogo
        ]
    if any(diseno is None for diseno in disenos):
        raise ValueError("El catálogo incluye un diseño que no pertenece a la instancia")
    resultado = _resolver_entero_detallado(
        modelo.instancia, disenos, segundos, etiqueta=f"cg_{modelo.variante}"
    )
    return resultado["solucion"], resultado["objetivo"]


def _resolver_gc_detallado(
    path_instancia: str,
    segundos: float,
    variante: str,
    imprimir_archivo: bool = False,
    carpeta_salida: Optional[Path] = None,
) -> dict:
    inicio_global = time.monotonic()
    instancia = leer_instancia(path_instancia)
    if segundos < 0:
        raise ValueError("segundos debe ser no negativo")

    catalogo = catalogo_inicial(path_instancia)
    limite_generacion = FRACCION_TIEMPO_GENERACION * segundos
    maestro = Maestro(
        instancia,
        catalogo,
        variante,
        f"maestro_{variante}",
        deadline=inicio_global + limite_generacion,
    )
    traza_lp = []
    iteraciones = 0
    estado_lp = "not_solved"
    pricing_cerrado = False

    while time.monotonic() - inicio_global < limite_generacion:
        restante = limite_generacion - (time.monotonic() - inicio_global)
        if restante <= TIEMPO_MINIMO_SOLVER:
            break
        maestro.modelo.setParam(
            "limits/time",
            max(TIEMPO_MINIMO_SOLVER, restante - RESERVA_TIEMPO_SEGUNDOS),
        )
        relajacion = resolver_GC_relajado(maestro)
        estado_lp = relajacion["estado"]
        if relajacion["objetivo_lp"] is None:
            break
        traza_lp.append(relajacion["objetivo_lp"])
        if estado_lp != "optimal":
            break
        candidato = resolver_GC_pricing(maestro, relajacion["duales"])
        if candidato is None:
            pricing_cerrado = maestro.pricing_cerrado
            break
        if time.monotonic() - inicio_global >= segundos:
            break
        maestro.agregar_columna(candidato)
        iteraciones += 1

    tiempo_cg = time.monotonic() - inicio_global
    restante = max(
        0.0,
        segundos - tiempo_cg - RESERVA_TIEMPO_SEGUNDOS,
    )
    indices = sorted(maestro.catalogo)
    disenos_catalogo = list(maestro.disenos.values())
    if restante > TIEMPO_MINIMO_SOLVER:
        mip = _resolver_entero_detallado(
            instancia,
            disenos_catalogo,
            restante,
            imprimir_archivo=imprimir_archivo,
            etiqueta=f"cg_{variante}_{Path(path_instancia).stem}",
            carpeta_salida=carpeta_salida,
        )
    else:
        mip = {
            "objetivo": None,
            "estado": "timelimit",
            "restricciones": instancia.m,
            "variables": len(indices),
            "cota_dual": None,
            "tiempo": 0.0,
            "tiempo_exportacion": 0.0,
        }

    return {
        **mip,
        "catalogo": indices,
        "iteraciones": iteraciones,
        "traza_lp": traza_lp,
        "estado_lp": estado_lp,
        "pricing_cerrado": pricing_cerrado,
        "tiempo_total": tiempo_cg + mip["tiempo"],
        "tiempo_exportacion": mip["tiempo_exportacion"],
    }


def resolver_GC(
    path_instancia: str,
    segundos: float,
    variante: str = "primal",
    imprimir_archivo: bool = False,
):
    """Resuelve por CG manual y retorna (mejor objetivo, restricciones, variables)."""
    if variante not in {"primal", "dual"}:
        raise ValueError("variante debe ser 'primal' o 'dual'")
    resultado = _resolver_gc_detallado(
        path_instancia, segundos, variante, imprimir_archivo
    )
    return (
        resultado["objetivo"],
        resultado["restricciones"],
        resultado["variables"],
    )


class PricerPaneles(Pricer):
    """Pricer nativo: incorpora columnas según el costo reducido."""

    def __init__(
        self,
        instancia: Instancia,
        restricciones,
        disenos_iniciales: Iterable[Diseno],
        deadline: Optional[float],
    ):
        Pricer.__init__(self)
        self.instancia = instancia
        self.restricciones = restricciones
        self.deadline = deadline
        self.disenos = {d.indice: d for d in disenos_iniciales}
        self.incorporados = set(self.disenos)
        self.iteraciones = 0
        self.pricing_interrumpido = False

    def pricerinit(self):
        self.restricciones = [
            self.model.getTransformedCons(restriccion)
            for restriccion in self.restricciones
        ]

    def _agregar_mejor(self, duales) -> bool:
        if self.pricing_interrumpido:
            return False
        indice = max(
            max(self.disenos, default=self.instancia.n),
            self.instancia.n,
        ) + 1
        nuevo, cerrado = _resolver_subproblema_pricing(
            self.instancia,
            duales,
            self.disenos.values(),
            self.deadline,
            indice,
        )
        if nuevo is None:
            if not cerrado:
                self.pricing_interrumpido = True
                self.model.interruptSolve()
            return False

        variable = self.model.addVar(
            name=f"x_{nuevo.indice}",
            vtype="I",
            lb=0,
            ub=nuevo.cota,
            # SCIP transforma el objetivo maximizante a minimizante para el pricer.
            obj=-nuevo.beneficio,
            pricedVar=True,
        )
        for i, restriccion in enumerate(self.restricciones):
            self.model.addConsCoeff(restriccion, variable, nuevo.recursos[i])
        self.disenos[nuevo.indice] = nuevo
        self.incorporados.add(nuevo.indice)
        self.iteraciones += 1
        return True

    def pricerredcost(self):
        duales = [
            max(0.0, -self.model.getDualsolLinear(restriccion))
            for restriccion in self.restricciones
        ]
        self._agregar_mejor(duales)
        return {
            "result": (
                SCIP_RESULT.SUCCESS
            )
        }

    def pricerfarkas(self):
        # Con consumos no negativos y cotas de capacidad superiores, agregar
        # columnas no puede restaurar la factibilidad de un nodo infactible.
        return {"result": SCIP_RESULT.SUCCESS}


def _diseno_semilla(instancia: Instancia, indice: int) -> Optional[Diseno]:
    """Construye un panel factible de baja exigencia para sembrar el MIP."""
    diseno = Diseno(
        indice=indice,
        beneficio=MIN_BENEFICIO_C,
        potencia=MAX_POTENCIA_W,
        cota=instancia.cota_produccion_generada,
        recursos=instancia.limite_recursos,
        alpha=instancia.alpha_promedio,
        k=instancia.k_promedio,
    )
    if (
        diseno.cota < 1
        or not _diseno_tecnologicamente_valido(instancia, diseno)
    ):
        return None
    return diseno


def _resolver_gc_nativo_detallado(
    path_instancia: str,
    segundos: float,
    imprimir_archivo: bool = False,
    carpeta_salida: Optional[Path] = None,
) -> dict:
    inicio = time.monotonic()
    instancia = leer_instancia(path_instancia)
    if segundos < 0:
        raise ValueError("segundos debe ser no negativo")
    disenos_base = catalogo_inicial(path_instancia)
    semilla = _diseno_semilla(
        instancia,
        max([instancia.n] + [d.indice for d in disenos_base]) + 1,
    )
    if semilla is not None and all(
        (d.recursos, d.beneficio, d.potencia, d.cota)
        != (
            semilla.recursos,
            semilla.beneficio,
            semilla.potencia,
            semilla.cota,
        )
        for d in disenos_base
    ):
        disenos_base.append(semilla)
    modelo = Model("paneles_cg_nativo")
    modelo.hideOutput()
    modelo.setMaximize()
    modelo.setParam("presolving/maxrounds", 0)
    restricciones = [
        modelo.addCons(
            quicksum([]) <= instancia.disponibilidad[i],
            name=f"recurso_{i + 1}",
            modifiable=True,
            dynamic=False,
            removable=False,
        )
        for i in range(instancia.m)
    ]

    columnas = {}
    for diseno in disenos_base:
        indice = diseno.indice
        variable = modelo.addVar(
            name=f"x_{indice}",
            vtype="I",
            lb=0,
            ub=diseno.cota,
            obj=diseno.beneficio,
        )
        columnas[indice] = variable
        for i, restriccion in enumerate(restricciones):
            modelo.addConsCoeff(restriccion, variable, diseno.recursos[i])

    deadline = inicio + segundos
    pricer = PricerPaneles(
        instancia, restricciones, disenos_base, deadline
    )
    modelo.includePricer(
        pricer,
        "PanelPricer",
        "Genera diseños de panel con costo reducido positivo",
        priority=1_000_000,
        delay=False,
    )
    deadline_pricing = inicio + FRACCION_TIEMPO_GENERACION * segundos
    tiempo_pricing = deadline_pricing - time.monotonic()
    resolvio = tiempo_pricing > TIEMPO_MINIMO_SOLVER
    if resolvio:
        modelo.setParam("limits/time", tiempo_pricing)
        if semilla is not None and semilla.indice in columnas:
            solucion_semilla = modelo.createSol()
            modelo.setSolVal(
                solucion_semilla, columnas[semilla.indice], 1.0
            )
            if not modelo.addSol(solucion_semilla):
                raise RuntimeError("SCIP rechazó la solución semilla factible")
        modelo.optimize()

    estado = str(modelo.getStatus()).lower() if resolvio else "timelimit"
    if pricer.pricing_interrumpido:
        estado = "pricing_incomplete"
    tiene_solucion = resolvio and modelo.getNSols() > 0
    objetivo = modelo.getObjVal() if tiene_solucion else None
    cota_dual = (
        modelo.getDualbound() if estado == "optimal" else None
    )
    if cota_dual is not None and (
        not math.isfinite(cota_dual) or abs(cota_dual) >= 1e19
    ):
        cota_dual = None
    tiempo_pricing_usado = time.monotonic() - inicio
    restante = max(0.0, segundos - tiempo_pricing_usado)
    mip = None
    if estado != "optimal" and restante > TIEMPO_MINIMO_SOLVER:
        mip = _resolver_entero_detallado(
            instancia,
            list(pricer.disenos.values()),
            restante,
            imprimir_archivo=imprimir_archivo,
            etiqueta=f"cg_nativo_{Path(path_instancia).stem}",
            carpeta_salida=carpeta_salida,
        )
        if mip["objetivo"] is not None and (
            objetivo is None or mip["objetivo"] > objetivo
        ):
            objetivo = mip["objetivo"]

    tiempo = tiempo_pricing_usado + (
        mip["tiempo"] if mip is not None else 0.0
    )
    inicio_exportacion = time.monotonic()
    if imprimir_archivo and mip is None:
        destino = carpeta_salida or Path("resultados")
        destino.mkdir(parents=True, exist_ok=True)
        prefijo = destino / f"cg_nativo_{Path(path_instancia).stem}"
        modelo.writeProblem(str(prefijo.with_suffix(".cip")))
        if tiene_solucion:
            modelo.writeBestSol(str(prefijo.with_suffix(".sol")))
    elif (
        imprimir_archivo
        and mip is not None
        and mip["objetivo"] is None
        and tiene_solucion
    ):
        destino = carpeta_salida or Path("resultados")
        destino.mkdir(parents=True, exist_ok=True)
        prefijo = destino / f"cg_nativo_{Path(path_instancia).stem}"
        modelo.writeBestSol(str(prefijo.with_suffix(".sol")))

    tiempo_exportacion = (
        mip["tiempo_exportacion"] if mip is not None else 0.0
    )
    if imprimir_archivo and mip is None:
        tiempo_exportacion = time.monotonic() - inicio_exportacion
    return {
        "objetivo": objetivo,
        "estado": estado,
        "restricciones": instancia.m,
        "variables": mip["variables"] if mip is not None else len(pricer.disenos),
        "cota_dual": cota_dual,
        "tiempo": tiempo,
        "tiempo_exportacion": tiempo_exportacion,
        "catalogo": sorted(pricer.incorporados),
        "iteraciones": pricer.iteraciones,
        "traza_lp": [],
        "estado_lp": "integrated_mip" if resolvio else "not_solved",
        "pricing_cerrado": (
            estado == "optimal"
            and not pricer.pricing_interrumpido
        ),
        "tiempo_total": tiempo,
    }


def resolver_GC_nativo(path_instancia, segundos, imprimir_archivo=False):
    """Resuelve branch-and-price con includePricer y retorna la tupla del TP."""
    resultado = _resolver_gc_nativo_detallado(
        path_instancia, segundos, imprimir_archivo
    )
    return (
        resultado["objetivo"],
        resultado["restricciones"],
        resultado["variables"],
    )


def _enumerar_patrones(
    instancia: Instancia,
    deadline: float,
) -> Tuple[List[Diseno], bool]:
    """Enumera el espacio completo de patrones hasta el plazo indicado."""
    patrones = []
    indice = instancia.n + 1
    rangos_recursos = [
        range(limite, -1, -1) for limite in instancia.limite_recursos
    ]
    for consumos in product(*rangos_recursos):
        if time.monotonic() >= deadline:
            return patrones, False
        esfuerzo_base = sum(
            instancia.alpha_promedio[i] * consumos[i]
            for i in range(instancia.m)
        )
        for c in range(MAX_BENEFICIO_C, MIN_BENEFICIO_C - 1, -1):
            for w in range(MAX_POTENCIA_W, MIN_POTENCIA_W - 1, -1):
                if (
                    esfuerzo_base + instancia.gamma * w + TOLERANCIA
                    < instancia.k_promedio * c
                ):
                    continue
                patrones.append(
                    Diseno(
                        indice=indice,
                        beneficio=c,
                        potencia=w,
                        cota=instancia.cota_produccion_generada,
                        recursos=tuple(consumos),
                        alpha=instancia.alpha_promedio,
                        k=instancia.k_promedio,
                    )
                )
                indice += 1
            if time.monotonic() >= deadline:
                return patrones, False
    return patrones, True


def resolver_sin_gc(
    path_instancia, segundos, imprimir_archivo=False, carpeta_salida="resultados"
):
    """Enumera todos los patrones válidos y resuelve el MIP directo."""
    if segundos < 0:
        raise ValueError("segundos debe ser no negativo")
    inicio = time.monotonic()
    instancia = leer_instancia(path_instancia)
    plazo_enumeracion = inicio + 0.4 * segundos
    patrones, enumeracion_completa = _enumerar_patrones(
        instancia, plazo_enumeracion
    )
    plazo_construccion = inicio + 0.65 * segundos
    modelo, variables, construccion_completa = _modelo_entero(
        instancia,
        patrones,
        "paneles_sin_gc",
        deadline=plazo_construccion,
    )
    espacio_completo = enumeracion_completa and construccion_completa
    restante_solver = (
        segundos - (time.monotonic() - inicio) - RESERVA_TIEMPO_SEGUNDOS
    )
    tiempo_transformacion_estimado = (
        0.25 + 2e-5 * len(variables) * instancia.m
    )
    tiempo_exportacion_estimado = (
        0.25 + 2e-5 * len(variables) * instancia.m
        if imprimir_archivo
        else 0.0
    )
    fue_resuelto = restante_solver > max(
        TIEMPO_MINIMO_SOLVER,
        tiempo_transformacion_estimado + tiempo_exportacion_estimado,
    )
    if fue_resuelto:
        limite_solver = max(
            TIEMPO_MINIMO_SOLVER,
            restante_solver
            - tiempo_transformacion_estimado
            - tiempo_exportacion_estimado,
        )
        modelo.setParam("presolving/maxrounds", 0)
        modelo.setParam(
            "limits/time",
            limite_solver,
        )
        modelo.optimize()
    cota_dual = modelo.getDualbound() if fue_resuelto and espacio_completo else None
    if cota_dual is not None and (
        not math.isfinite(cota_dual) or abs(cota_dual) >= 1e19
    ):
        cota_dual = None
    resultado = {
        "objetivo": modelo.getObjVal() if fue_resuelto and modelo.getNSols() else None,
        "estado": (
            str(modelo.getStatus()).lower()
            if fue_resuelto and espacio_completo
            else "timelimit"
        ),
        "restricciones": instancia.m,
        "variables": len(variables),
        "cota_dual": cota_dual,
        "iteraciones": 0,
        "traza_lp": [],
        "catalogo": [d.indice for d in patrones],
        "estado_lp": "not_applicable",
        "pricing_cerrado": espacio_completo,
    }
    tiempo_total = time.monotonic() - inicio
    inicio_exportacion = time.monotonic()
    if imprimir_archivo:
        destino = Path(carpeta_salida)
        destino.mkdir(parents=True, exist_ok=True)
        prefijo = destino / f"sin_gc_{Path(path_instancia).stem}"
        modelo.writeProblem(str(prefijo.with_suffix(".cip")))
        if fue_resuelto and modelo.getNSols():
            modelo.writeBestSol(str(prefijo.with_suffix(".sol")))
    resultado["tiempo_total"] = tiempo_total
    resultado["tiempo_exportacion"] = time.monotonic() - inicio_exportacion
    return resultado


def comparar_instancias(
    rutas: Sequence[str], segundos: float, carpeta_salida: str = "resultados"
) -> List[dict]:
    """Ejecuta los cuatro métodos, exporta modelos/soluciones y escribe CSV."""
    if segundos < 0:
        raise ValueError("segundos debe ser no negativo")
    destino = Path(carpeta_salida)
    destino.mkdir(parents=True, exist_ok=True)
    filas = []
    for ruta in rutas:
        nombre = Path(ruta).stem
        metodos = {
            "sin_gc": lambda: resolver_sin_gc(
                ruta, segundos, True, carpeta_salida
            ),
            "cg_primal": lambda: _resolver_gc_detallado(
                ruta, segundos, "primal", True, destino
            ),
            "cg_dual": lambda: _resolver_gc_detallado(
                ruta, segundos, "dual", True, destino
            ),
            "cg_nativo": lambda: _resolver_gc_nativo_detallado(
                ruta, segundos, True, destino
            ),
        }
        for metodo, resolver in metodos.items():
            resultado = resolver()
            filas.append(
                {
                    "instancia": nombre,
                    "metodo": metodo,
                    "objetivo": resultado["objetivo"],
                    "m_restricciones": resultado["restricciones"],
                    "columnas_ip": resultado["variables"],
                    "cota_dual": resultado.get("cota_dual"),
                    "tiempo_s": resultado["tiempo_total"],
                    "tiempo_exportacion_s": resultado.get(
                        "tiempo_exportacion", 0.0
                    ),
                    "iteraciones": resultado["iteraciones"],
                    "estado": resultado["estado"],
                    "estado_lp": resultado.get("estado_lp"),
                    "pricing_cerrado": resultado.get("pricing_cerrado"),
                    "traza_zlp": ";".join(
                        f"{valor:.8g}" for valor in resultado["traza_lp"]
                    ),
                }
            )

    archivo_csv = destino / "comparacion.csv"
    with archivo_csv.open("w", newline="", encoding="utf-8") as archivo:
        escritor = csv.DictWriter(archivo, fieldnames=list(filas[0].keys()))
        escritor.writeheader()
        escritor.writerows(filas)
    return filas
