# Comparación de generación de columnas

Límite por método e instancia: **60 s**. El tiempo reportado cubre el algoritmo y la resolución, pero excluye la serialización de archivos; el CSV registra esa exportación por separado. El mejor tiempo se destaca sólo entre métodos con incumbente. Los archivos `.cip` y `.sol` se guardan en `resultados/`.

## instancia_a

Restricciones de recursos: **3**. Cota dual de sin GC: **414.000**.

| Métrica | sin gc | cg primal | cg dual | cg nativo |
|---|---:|---:|---:|---:|
| Mejor objetivo | **414.00** | **414.00** | **414.00** | **414.00** |
| # cols IP final | 53110 | **9** | **9** | 56 |
| Tiempo (s) | 43.860 | 0.063 | **0.047** | 15.250 |

| Variante | Iteraciones | Estado solver | Estado LP/MIP | Pricing cerrado |
|---|---:|---|---|---|
| sin_gc | 0 | optimal | not_applicable | True |
| cg_primal | 6 | optimal | optimal | True |
| cg_dual | 6 | optimal | optimal | True |
| cg_nativo | 52 | optimal | integrated_mip | True |

## instancia_b

Restricciones de recursos: **4**. Cota dual de sin GC: **164.000**.

| Métrica | sin gc | cg primal | cg dual | cg nativo |
|---|---:|---:|---:|---:|
| Mejor objetivo | **164.00** | **164.00** | **164.00** | **164.00** |
| # cols IP final | 53375 | **14** | **14** | 39 |
| Tiempo (s) | 47.312 | 0.141 | **0.093** | 3.094 |

| Variante | Iteraciones | Estado solver | Estado LP/MIP | Pricing cerrado |
|---|---:|---|---|---|
| sin_gc | 0 | optimal | not_applicable | True |
| cg_primal | 10 | optimal | optimal | True |
| cg_dual | 10 | optimal | optimal | True |
| cg_nativo | 34 | optimal | integrated_mip | True |

## instancia_c

Restricciones de recursos: **3**. Cota dual de sin GC: **324.605**.

| Métrica | sin gc | cg primal | cg dual | cg nativo |
|---|---:|---:|---:|---:|
| Mejor objetivo | 323.00 | **324.00** | **324.00** | **324.00** |
| # cols IP final | 50007 | **12** | **12** | 63 |
| Tiempo (s) | 53.859 | 0.344 | **0.297** | 44.344 |

| Variante | Iteraciones | Estado solver | Estado LP/MIP | Pricing cerrado |
|---|---:|---|---|---|
| sin_gc | 0 | timelimit | not_applicable | True |
| cg_primal | 9 | optimal | optimal | True |
| cg_dual | 9 | optimal | optimal | True |
| cg_nativo | 59 | timelimit | integrated_mip | False |

## CG primal vs CG dual

En el enfoque primal se desactiva el presolve del maestro primal y se seleccionan los precios resolviendo el dual restringido equivalente, verificando dualidad fuerte; en el enfoque dual se conserva la configuración por defecto. La resolución entera final usa presolve en ambos. Esta selección evita precios degenerados que pueden atraer columnas sin mejorar el ZLP.

- **instancia_a:** ambas variantes usaron 6 iteraciones; ZLP primal y dual: `353.25;390.9375;392.5;404;407.38889;415.33333;416.66667`.
- **instancia_b:** ambas variantes usaron 10 iteraciones; ZLP primal y dual: `64;141.53333;146.16071;152.77778;159.19685;161.02273;162.46774;163.30909;164.07921;164.58333;165`.
- **instancia_c:** ambas variantes usaron 9 iteraciones; ZLP primal y dual: `256;320.5;321.18182;323.95652;324.2;324.34529;324.54839;324.57831;324.59245;324.60498`.

## Observaciones de esta corrida

- **instancia_c:** sin GC terminó con `timelimit`; incumbente 323.00. Cota dual: 324.605.

## Discusión

El modelo sin GC entrega la referencia exacta cuando termina, pero mantiene todas las columnas válidas. Las variantes manuales reducen el IP final y permiten inspeccionar cada dual y la evolución de ZLP; su costo es administrar explícitamente la iteración y el tiempo remanente. Primal y dual deben alcanzar el mismo ZLP; una diferencia de trazas puede deberse a degeneración y a distintos caminos del solver. Una meseta de ZLP puede ser válida, pero el pricing primal usa precios del dual equivalente para evitar columnas que sólo son atractivas bajo una solución dual degenerada.

El pricer nativo integra generación de columnas en el MIP de SCIP: el solver puede solicitar columnas mientras resuelve relajaciones en los nodos de branching. Si esta fase no cierra dentro del presupuesto asignado, se resuelve un IP sobre las columnas reunidas para mejorar el incumbente, sin certificar el universo completo.

Los tiempos observados en las instancias pequeñas son del orden de milisegundos y no permiten afirmar una ventaja de rendimiento estable; conviene repetir con un límite mayor y varias semillas. La instancia exigente aumenta el universo de columnas, pero el resultado de `sin_gc` indica si el modelo completo fue resoluble para el equipo y límite utilizados.

## Criterio y lectura

El pricing genera patrones enteros con `0 <= a_i <= ceil(sqrt(b_i))`, `10 <= c <= 100` y `1 <= w <= 5`, sujetos al trade-off con promedios tecnológicos de la instancia inicial. El costo de infraestructura no se incluye (`beta = 0`). La cota dual corresponde al MIP directo sin GC sólo cuando `sin_gc` completó la enumeración; de lo contrario se informa como no disponible para el universo completo.

La generación manual agrega el mayor costo reducido positivo y resuelve después un IP sobre el catálogo reunido. La variante nativa usa `includePricer` sobre un maestro MIP para generar columnas durante el branch-and-bound y, si queda tiempo, resuelve un IP sobre el catálogo acumulado como consolidación.

En CG manual, el estado `optimal` del IP certifica el óptimo del catálogo generado, no necesariamente el entero del universo completo; `pricing_cerrado=True` certifica el cierre de su relajación lineal. En CG nativo, `pricing_cerrado=True` sólo se marca cuando SCIP termina optimalmente el branch-and-price; el IP de consolidación no amplía esa certificación. En sin GC, sólo `optimal` certifica el entero completo; con `timelimit`, se reportan incumbente y cota dual por separado.
