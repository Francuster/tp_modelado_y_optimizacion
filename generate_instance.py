# -*- coding: utf-8 -*-
"""Generador original de instancias del trabajo práctico."""

import os
from typing import List, Optional, Tuple

import numpy as np

DIR_INSTANCIAS = "instancias"
PATH_INSTANCIA_CHICA = os.path.join(DIR_INSTANCIAS, "instancia_chica.txt")
DEFAULT_N = 5
DEFAULT_M = 3
DEFAULT_SEED = 42

PATH_INSTANCIA_PESADA = os.path.join(DIR_INSTANCIAS, "instancia_pesada.txt")
PESADA_N = 80
PESADA_M = 25
PESADA_SEED = 777

PATH_INSTANCIA_SIN_SOL = os.path.join(DIR_INSTANCIAS, "instancia_sin_solucion.txt")
SINSOL_N = 120
SINSOL_M = 40
SINSOL_SEED = 999

MIN_BETA, MAX_BETA = 0.5, 3.5
MIN_RECURSO_B, MAX_RECURSO_B = 50, 150
MIN_BENEFICIO_C, MAX_BENEFICIO_C = 10, 100
MIN_POTENCIA_W, MAX_POTENCIA_W = 1, 5
MIN_COTA_U, MAX_COTA_U = 20, 50
MIN_REQ_A, MAX_REQ_A = -2, 30


def generar_parametros_tecnologicos(
    n: int,
    m: int,
    b: List[int],
    U: int,
    c: List[int],
    k0: float = 1.0,
    delta: float = 1.2,
    seed: Optional[int] = 42,
) -> Tuple[np.ndarray, float, np.ndarray]:
    if seed is not None:
        np.random.seed(seed)

    b_bar = np.mean(b)
    xi = np.random.uniform(0.8, 1.2, size=(m, n))
    alpha = np.zeros((m, n))
    for i in range(m):
        alpha[i, :] = (b_bar / b[i]) * xi[i, :]

    gamma = 1.0 / U if U > 0 else 1.0
    c_bar = np.mean(c) if c else 1.0
    k = k0 * (np.array(c, dtype=float) / c_bar) ** delta
    return alpha, gamma, k


def generar_instancia(
    filename: str,
    N: int,
    M: int,
    seed: Optional[int] = None,
    restrictiva: bool = False,
    incluir_tradeoff: bool = False,
    k0: float = 1.0,
    delta: float = 1.2,
) -> None:
    if seed is not None:
        np.random.seed(seed)

    beta = round(np.random.uniform(MIN_BETA, MAX_BETA), 2)
    divisor_b = 2 if restrictiva else 1
    b = [
        np.random.randint(MIN_RECURSO_B, MAX_RECURSO_B + 1) // divisor_b
        for _ in range(M)
    ]

    c: List[int] = []
    w: List[int] = []
    u: List[int] = []
    a: List[List[int]] = [[0] * N for _ in range(M)]
    for j in range(N):
        c.append(np.random.randint(MIN_BENEFICIO_C, MAX_BENEFICIO_C + 1))
        w.append(np.random.randint(MIN_POTENCIA_W, MAX_POTENCIA_W + 1))
        u.append(np.random.randint(MIN_COTA_U, MAX_COTA_U + 1))
        for i in range(M):
            a[i][j] = np.random.randint(MIN_REQ_A, MAX_REQ_A + 1)

    alpha = gamma = k = None
    if incluir_tradeoff:
        U = sum(w[j] * u[j] for j in range(N))
        seed_tradeoff = seed if seed is not None else 42
        alpha, gamma, k = generar_parametros_tecnologicos(
            n=N,
            m=M,
            b=b,
            U=U,
            c=c,
            k0=k0,
            delta=delta,
            seed=seed_tradeoff,
        )

    os.makedirs(os.path.dirname(filename) or ".", exist_ok=True)
    with open(filename, "w", encoding="utf-8") as archivo:
        archivo.write(
            f"# Instancia generada (N={N}, M={M}, "
            f"restrictiva={restrictiva}, tradeoff={incluir_tradeoff})\n"
        )
        archivo.write(f"N {N}\nM {M}\nBETA {beta}\n")
        archivo.write("\n# Recursos disponibles (b_i)\n")
        for i in range(M):
            archivo.write(f"B {i + 1} {b[i]}\n")
        archivo.write("\n# Datos por diseño (c_j, w_j, u_j)\n")
        for j in range(N):
            archivo.write(f"DISENO {j + 1} {c[j]} {w[j]} {u[j]}\n")
        archivo.write("\n# Requerimiento de recursos (a_ij)\n")
        for i in range(M):
            for j in range(N):
                archivo.write(f"A {i + 1} {j + 1} {a[i][j]}\n")
        if incluir_tradeoff:
            archivo.write("\n# Parametros de trade-off tecnologico fijos\n")
            archivo.write(f"GAMMA {gamma}\n")
            for i in range(M):
                for j in range(N):
                    archivo.write(f"ALPHA {i + 1} {j + 1} {alpha[i, j]}\n")
            for j in range(N):
                archivo.write(f"K {j + 1} {k[j]}\n")

    print(
        f"Instancia generada: '{filename}' "
        f"(N={N}, M={M}, beta={beta}, tradeoff={incluir_tradeoff})"
    )


if __name__ == "__main__":
    os.makedirs(DIR_INSTANCIAS, exist_ok=True)
    generar_instancia(
        PATH_INSTANCIA_CHICA,
        DEFAULT_N,
        DEFAULT_M,
        seed=DEFAULT_SEED,
        incluir_tradeoff=True,
    )
    generar_instancia(
        PATH_INSTANCIA_PESADA,
        PESADA_N,
        PESADA_M,
        seed=PESADA_SEED,
        incluir_tradeoff=True,
    )
    generar_instancia(
        PATH_INSTANCIA_SIN_SOL,
        SINSOL_N,
        SINSOL_M,
        seed=SINSOL_SEED,
        restrictiva=True,
        incluir_tradeoff=True,
    )
