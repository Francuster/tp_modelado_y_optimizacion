# Trabajo práctico: generación de columnas para paneles

Implementación de las etapas 3, 4 y 5 con Python y PySCIPOpt. El lector acepta
el formato de texto de `generate_instance.py` y requiere los registros de
`GAMMA`, `ALPHA` y `K`.

## Requisito tecnológico adicional

Al cargar la instancia se calcula una sola vez
`limite_recursos[i] = ceil(sqrt(b_i))`. El pricing genera patrones nuevos, no
restringidos a los `DISENO` serializados, con `a_i` entero entre cero y esa
cota, `c` entre 10 y 100, y `w` entre 1 y 5 (rangos globales del generador
original). El trade-off usa `alpha_promedio[i] = mean_j(alpha_ij)` y
`k_promedio = mean_j(k_j)`, calculados una sola vez con la instancia inicial;
`gamma` se conserva. La cota de producción de cada panel nuevo es el promedio
redondeado de los `u_j` iniciales. Los valores originales de `ALPHA`, `GAMMA`
y `K` no se modifican. Los paneles iniciales que no cumplan la cota de consumo,
no negatividad y trade-off no se usan tal cual: sólo sirven de base para
completar el catálogo inicial cuando éste queda con menos de `m` diseños.

## Modelos

Con `J` como el catálogo activo y `I` como los recursos:

**Maestro primal (relajación LP):**

```text
maximizar    sum(j en J) c_j x_j
sujeto a     sum(j en J) a_ij x_j <= b_i           para todo i en I
             0 <= x_j <= u_j                       para todo j en J
```

La versión entera cambia `x_j` a entero. El pricing es un MIP PySCIPOpt
independiente:

```text
maximizar    c - sum(i en I) pi_i a_i
sujeto a     sum(i en I) alpha_promedio_i a_i + gamma w >= k_promedio c
             0 <= a_i <= ceil(sqrt(b_i))            enteros
             10 <= c <= 100, 1 <= w <= 5           enteros
```

`pi_i` son los duales no negativos de recursos. El subproblema excluye patrones
ya agregados con restricciones disyuntivas y devuelve un panel sólo si su costo
reducido es positivo. Usa una tolerancia numérica estricta; si el patrón
redondeado no satisface el trade-off o tiene costo reducido no positivo, lo
excluye y vuelve a resolver el pricing en vez de incorporarlo.

Como `w` no interviene en el maestro y `gamma >= 0`, la implementación fija
`w = 5`: si un panel es viable con cualquier potencia permitida, también lo es
con la máxima, y las potencias alternativas producirían columnas equivalentes.

**Maestro dual restringido:**

```text
minimizar    sum(i en I) b_i y_i + sum(j en J) u_j z_j
sujeto a     sum(i en I) a_ij y_i + z_j >= c_j     para todo j en J
             y_i, z_j >= 0
```

El pricing usa los valores `y_i` y busca un patrón nuevo con
`c - sum(i en I) y_i a_i > 0`. Ambos LP representan el mismo maestro
restringido. `beta` no aparece porque la consigna fija `beta = 0` para esta
etapa.

## Algoritmos (pseudocódigo)

**Catálogo inicial**

```text
validar diseños iniciales con la cota sqrt y el trade-off
seleccionar el diseño inicial de menor consumo para cada recurso
agregar el diseño inicial de mayor beneficio normalizado por consumo
mientras haya menos de m diseños:
    agregar diseños iniciales válidos aún no seleccionados
    reparar diseños inválidos y agregar los que aporten un patrón nuevo
    derivar variantes con una unidad más de un recurso
devolver los diseños seleccionados
```

Para reparar un diseño, sus consumos se llevan a `[0, ceil(sqrt(b_i))]` y se
agregan recursos hasta cumplir el trade-off. Si su beneficio es inalcanzable aun
con todos los recursos en su cota, se reduce conservando los consumos, con
`c >= 10`. El diseño reparado usa `alpha_promedio`, `k_promedio`, `w = 5` y la
cota de producción de los paneles nuevos, de modo que pertenece al mismo
universo que el pricing y `sin_gc`. El catálogo sólo queda con menos de `m`
diseños si la instancia no admite más patrones válidos.

**CG primal**

```text
crear maestro LP con catálogo inicial y presolve desactivado
mientras quede tiempo:
    resolver LP; si no es óptimo, detenerse
    resolver el maestro dual equivalente con el catálogo actual
    verificar igualdad de objetivos primal-dual y leer y_i
    resolver pricing; si no hay costo reducido positivo, detenerse
    agregar esa columna al maestro
resolver MIP entero con catálogo acumulado y tiempo remanente
```

En CG primal, SCIP puede devolver un vector dual óptimo degenerado que atraiga
columnas sin mejorar el ZLP. Por eso se seleccionan los precios resolviendo el
dual restringido equivalente y se verifica dualidad fuerte antes del pricing.

**CG dual**

```text
crear dual restringido con catálogo inicial
mientras quede tiempo:
    resolver dual LP; si no es óptimo, detenerse
    leer variables duales y_i de recursos
    buscar una restricción de diseño violada mediante pricing
    si no hay columna atractiva, detenerse
    agregar z_j y la restricción del diseño al dual
resolver el MIP primal con catálogo acumulado y tiempo remanente
```

La variante nativa registra `PricerPaneles` con `includePricer` en un maestro
MIP. Tanto las columnas iniciales como las generadas son enteras. SCIP resuelve
las relajaciones LP en los nodos de su árbol branch-and-bound e invoca el
pricing con los duales del nodo; una columna nueva se incorpora al mismo MIP,
no a un modelo previo a una segunda resolución entera. El branching estándar
actúa sobre las variables de producción de los paneles ya generados; el pricing
excluye esos patrones para no recrear una variable ramificada con otro nombre.
Si el catálogo inicial está vacío, se agrega un panel semilla factible y se
registra su producción como incumbente inicial. Hasta el 75 % del tiempo global
se asigna al MIP integrado, incluido el pricing en sus nodos. Si SCIP no prueba
optimalidad en esa fase, el tiempo restante se usa para resolver un IP sobre las
columnas reunidas y mejorar el incumbente. Este IP final no certifica el óptimo
del universo completo; el estado sigue indicando pricing incompleto. `sin_gc`
enumera el dominio completo de patrones; si no termina la enumeración dentro
del límite, su cota dual no se presenta como válida para el espacio completo.

## Ejecución y archivos

```powershell
python -m pip install pyscipopt numpy
python -m unittest discover -s tests -v
python comparar.py
```

`generate_instance.py` conserva el generador original. Sin argumentos,
`comparar.py` compara `instancias/instancia_a.txt`,
`instancias/instancia_b.txt` e
`instancias/instancia_c.txt`, con un límite predeterminado de 60
segundos por método e instancia. Estas instancias reemplazan los archivos de
ejemplo generados anteriormente. También acepta rutas explícitas y permite
cambiar el límite:

```powershell
python comparar.py instancias\instancia_a.txt instancias\instancia_b.txt instancias\instancia_c.txt --segundos 60
```

La comparación ejecuta `sin_gc`, `cg_primal`, `cg_dual` y `cg_nativo` con el
mismo límite por instancia y `imprimir_archivo=True`. Produce
`resultados/comparacion.csv`, `resultados/informe_comparacion.md` y, para cada
modelo entero, el archivo `.cip` y la solución `.sol` cuando SCIP encontró una.
`tiempo_s` mide la carga, generación de columnas, construcción y resolución
dentro del presupuesto del método; la escritura de artefactos se mide y registra
aparte en `tiempo_exportacion_s`, para que exportar un modelo grande no consuma
el tiempo reservado al solver.
La tabla Markdown destaca en negrita el mejor objetivo, el menor número de
columnas y el menor tiempo por instancia. El CSV conserva los datos numéricos
para generar una planilla si se requiere.

## Pruebas incluidas

Las pruebas validan lectura y errores, cálculo de la cota de consumo,
catálogo inicial, equivalencia de objetivos LP primal/dual, terminación del
pricing y que la variante nativa agregue una columna en un nodo hijo del árbol,
además de conservar un incumbente si el pricing se interrumpe.

Los resultados versionados en `resultados/` corresponden a una corrida de
`python comparar.py` con el código y las instancias actuales. Los tiempos varían
según el equipo: en una máquina más lenta o con otras cargas, `sin_gc` puede
llegar al límite y terminar con `timelimit`.


````bash
python comparar.py instancias\instancia_a.txt instancias\instancia_b.txt instancias\instancia_c.txt --segundos 60
````