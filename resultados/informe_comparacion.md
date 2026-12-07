# Comparación de generación de columnas

Límite por método e instancia: **60 s**. El tiempo reportado cubre el algoritmo y la resolución, pero excluye la serialización de archivos; el CSV registra esa exportación por separado. El mejor tiempo se destaca sólo entre métodos con incumbente. Los archivos `.cip` y `.sol` se guardan en `resultados/`.

## instancia_intermedia_a

Restricciones de recursos: **3**. Cota dual de sin GC: **1014.000**.

| Métrica | sin gc | cg primal | cg dual | cg nativo |
|---|---:|---:|---:|---:|
| Mejor objetivo | **1014.00** | **1014.00** | **1014.00** | **1014.00** |
| # cols IP final | 238207 | **40** | **40** | 42 |
| Tiempo (s) | 14.954 | **0.938** | 1.015 | 2.641 |

| Variante | Iteraciones | Estado solver | Estado LP/MIP | Pricing cerrado |
|---|---:|---|---|---|
| sin_gc | 0 | optimal | not_applicable | True |
| cg_primal | 37 | optimal | optimal | True |
| cg_dual | 37 | optimal | optimal | True |
| cg_nativo | 38 | optimal | integrated_mip | True |

## instancia_intermedia_b

Restricciones de recursos: **3**. Cota dual de sin GC: **527.000**.

| Métrica | sin gc | cg primal | cg dual | cg nativo |
|---|---:|---:|---:|---:|
| Mejor objetivo | **527.00** | **527.00** | **527.00** | **527.00** |
| # cols IP final | 90878 | **18** | **18** | 68 |
| Tiempo (s) | 7.094 | **0.188** | **0.188** | 44.157 |

| Variante | Iteraciones | Estado solver | Estado LP/MIP | Pricing cerrado |
|---|---:|---|---|---|
| sin_gc | 0 | optimal | not_applicable | True |
| cg_primal | 15 | optimal | optimal | True |
| cg_dual | 15 | optimal | optimal | True |
| cg_nativo | 64 | timelimit | integrated_mip | False |

## instancia_reducida_exacta

Restricciones de recursos: **2**. Cota dual de sin GC: **164.000**.

| Métrica | sin gc | cg primal | cg dual | cg nativo |
|---|---:|---:|---:|---:|
| Mejor objetivo | **164.00** | **164.00** | **164.00** | **164.00** |
| # cols IP final | 1950 | 309 | **8** | 11 |
| Tiempo (s) | 0.094 | 18.875 | **0.047** | 0.063 |

| Variante | Iteraciones | Estado solver | Estado LP/MIP | Pricing cerrado |
|---|---:|---|---|---|
| sin_gc | 0 | optimal | not_applicable | True |
| cg_primal | 306 | optimal | optimal | True |
| cg_dual | 5 | optimal | optimal | True |
| cg_nativo | 7 | optimal | integrated_mip | True |

**Evolución ZLP por iteración**

- Primal: `53;111.33333;120;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;150;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;164`
- Dual: `53;111.33333;120;145;161.66667;164`

## CG primal vs CG dual

En el enfoque primal se desactiva el presolve mientras se extraen duales; en el enfoque dual se conserva la configuración por defecto. La resolución entera final usa presolve en ambos.

- **instancia_intermedia_a:** ambas variantes usaron 37 iteraciones; ZLP primal y dual: `150;410;645;683.11538;692.8022;714.19281;716.5522;729.7;751.19646;767.37862;775.83333;789.78571;800.44048;817.2515;829.60488;844.4359;855.41575;868.39652;880.04167;888.38095;900.70238;911.5;921.91667;932.33333;942.52273;951.33333;960.08333;968;975.91667;983.83333;985.25;991.5;997.75;1003.5833;1009.25;1010.75;1012.75;1014.5`.
- **instancia_intermedia_b:** ambas variantes usaron 15 iteraciones; ZLP primal y dual: `130;325;427.34783;450.76364;456.53182;473.13047;477.00926;485.53333;502.4;514.26263;516.31111;520.81111;524.31111;525.86667;526.51852;527.22222`.
- **instancia_reducida_exacta:** 306 iteraciones primal y 5 dual.
  - ZLP primal: `53;111.33333;120;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;145;150;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;162.5;164`
  - ZLP dual: `53;111.33333;120;145;161.66667;164`

## Discusión

El modelo sin GC entrega la referencia exacta cuando termina, pero mantiene todas las columnas válidas. Las variantes manuales reducen el IP final y permiten inspeccionar cada dual y la evolución de ZLP; su costo es administrar explícitamente la iteración y el tiempo remanente. Primal y dual deben alcanzar el mismo ZLP; una diferencia de trazas puede deberse a degeneración y a distintos caminos del solver.

El pricer nativo integra generación de columnas en el MIP de SCIP: el solver puede solicitar columnas mientras resuelve relajaciones en los nodos de branching. Si esta fase no cierra dentro del presupuesto asignado, se resuelve un IP sobre las columnas reunidas para mejorar el incumbente, sin certificar el universo completo.

Los tiempos observados en las instancias pequeñas son del orden de milisegundos y no permiten afirmar una ventaja de rendimiento estable; conviene repetir con un límite mayor y varias semillas. La instancia exigente aumenta el universo de columnas, pero el resultado de `sin_gc` indica si el modelo completo fue resoluble para el equipo y límite utilizados.

## Criterio y lectura

El pricing genera patrones enteros con `0 <= a_i <= ceil(sqrt(b_i))`, `10 <= c <= 100` y `1 <= w <= 5`, sujetos al trade-off con promedios tecnológicos de la instancia inicial. El costo de infraestructura no se incluye (`beta = 0`). La cota dual corresponde al MIP directo sin GC sólo cuando `sin_gc` completó la enumeración; de lo contrario se informa como no disponible para el universo completo.

La generación manual agrega el mayor costo reducido positivo y resuelve después un IP sobre el catálogo reunido. La variante nativa usa `includePricer` sobre un maestro MIP para generar columnas durante el branch-and-bound y, si queda tiempo, resuelve un IP sobre el catálogo acumulado como consolidación.

En CG manual, el estado `optimal` del IP certifica el óptimo del catálogo generado, no necesariamente el entero del universo completo; `pricing_cerrado=True` certifica el cierre de su relajación lineal. En CG nativo, `pricing_cerrado=True` sólo se marca cuando SCIP termina optimalmente el branch-and-price; el IP de consolidación no amplía esa certificación. En sin GC, sólo `optimal` certifica el entero completo; con `timelimit`, se reportan incumbente y cota dual por separado.
