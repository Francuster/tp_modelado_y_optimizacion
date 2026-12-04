# Paneles acústicos — generación de columnas (etapas 3, 4 y 5)

## Requisitos y ejecución

Python 3.10+ y SCIP disponible. Instalar:

```bash
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
```

Comandos desde esta carpeta:

```bash
python paneles.py primal instancias/instancia_chica.txt --segundos 30 --exportar
python paneles.py dual instancias/instancia_chica.txt --segundos 30 --exportar
python paneles.py nativo instancias/instancia_chica.txt --segundos 30 --exportar
python paneles.py sin-gc instancias/instancia_chica.txt --segundos 30 --exportar
python paneles.py comparar instancias/instancia_micro.txt instancias/instancia_chica.txt instancias/instancia_pesada.txt instancias/instancia_sin_solucion.txt --segundos 60
python -m unittest -v
```

La salida exportada se guarda en `resultados/`: modelo `.cip` y solución `.json`. La comparación genera `resultados/comparacion.csv`.

## Modelo

Para cada patrón/diseño j, `x_j` es la cantidad a fabricar. El maestro primal es:

\[
\max \sum_j c_jx_j,\quad \sum_j a_{ij}x_j\le b_i\;(i=1,\ldots,m),\quad 0\le x_j\le u_j.
\]

La relajación usa variables continuas; el IP final usa variables enteras. El dual restringido asociado es:

\[
\min \sum_i b_i\pi_i+\sum_j u_jq_j,\quad
\sum_i a_{ij}\pi_i+q_j\ge c_j,\quad \pi_i,q_j\ge0.
\]

La condición tecnológica de todo patrón válido es:

\[
\sum_i\alpha_{ij}a_{ij}+\gamma w_j\ge k_jc_j.
\]

La consigna indica que `beta=0`, por lo que no se incluye el costo cuadrático ni la búsqueda de potencia contratada `tau`.

## Construcción del catálogo y supuestos

* **Opción A:** del catálogo inicial se conservan exclusivamente diseños originales que satisfacen el trade-off usando sus `ALPHA` y `K` serializados. Se eligen hasta 12, priorizando mayor beneficio; el límite es configurable en `catalogo_inicial`. Los demás diseños originales válidos siguen disponibles y el pricing también puede incorporarlos si tienen costo reducido positivo.
* Para un diseño nuevo, el usuario aprobó fijar el factor aleatorio del generador en su esperanza: `xi_ij=1`. Por eso `alpha_i=b_promedio/b_i`.
* Se conserva `gamma` de la instancia. El generador no serializa `k0` ni `delta`; el código usa los valores por defecto del generador: `k0=1` y `delta=1.2`. El promedio `c_bar` se calcula sobre los diseños originales y se mantiene fijo: `k(c)=k0*(c/c_bar)**delta`.
* Los diseños nuevos tienen `c` entero en `[10,100]`, `w` entero en `[1,5]`, `a_i` entero en `[0,30]` y `u=50`. Fijar `u=50` no pierde patrones dominantes: para iguales `(c,w,a)`, una cota de fabricación mayor nunca empeora el maestro.
* El pricing es un MILP finito exacto con variables one-hot para `c`, `w` y cada `a_i`; la función `k(c)*c` se representa mediante una selección one-hot. Se excluyen patrones ya presentes mediante no-good cuts.
* El conjunto sin GC enumera patrones válidos completos, pero crece como `91*5*31^m`. Para evitar una enumeración accidentalmente inabordable, `max_patrones` impone un tope explícito sobre los patrones factibles enumerados y el reloj global interrumpe la enumeración si vence el tiempo. Para instancias grandes no debe interpretarse ese método como resoluble.

## Variantes

* **CG primal:** resuelve el maestro LP, obtiene los duales de recursos y agrega el patrón de mayor costo reducido positivo.
* **CG dual:** resuelve el dual restringido, usa sus variables `pi` como duales equivalentes y agrega la fila/variable dual asociada al patrón con violación positiva.
* **CG nativo:** integra una clase `Pricer` mediante `includePricer` para pedir columnas durante la resolución LP. Luego resuelve el MIP entero con el catálogo acumulado.
* **Sin GC:** resuelve el MIP con el conjunto completo enumerado de patrones.

## Alcance y validación

Se incluye `instancia_micro.txt` (N=4, M=2) como caso reducido donde la enumeración sin GC es abordable; `instancia_chica.txt` y las instancias grandes permiten observar el crecimiento exponencial. Los tests unitarios de parser, filtrado, parámetros nuevos y protección de enumeración se pueden ejecutar sin SCIP. Las resoluciones requieren PySCIPOpt y SCIP correctamente instalados. Este entorno de generación no tenía PySCIPOpt, por lo que no se afirma que los solves hayan sido ejecutados aquí. Antes de entregar resultados académicos, correr los tests y contrastar las cuatro variantes en una máquina con SCIP.

La etapa nativa de SCIP depende de la API de `Pricer` de la versión instalada; verificar su ejecución en esa versión. Las métricas de `comparar` son experimentales, no resultados precomputados.


## Correcciones de compatibilidad (versión actualizada)

* Las filas de recursos se crean como `modifiable=True` para permitir incorporar coeficientes de nuevas columnas. Se agrega una variable auxiliar fijada en cero para evitar que una fila vacía desaparezca al crear el modelo. Si una fila no existe, su dual se interpreta como cero.
* La incorporación de coeficientes usa `model.addCoefLinear`, disponible en las versiones actuales de PySCIPOpt.
* `includePricer` se invoca con `priority` y `delay`; no se pasa `freq`, porque ese parámetro no forma parte de la firma de `includePricer` en la API actual.
* El CSV ignora las métricas internas que no pertenecen a sus encabezados (`catalogo`, `zlp`).
* Si la enumeración sin GC excede `--max-patrones`, el programa devuelve el estado `limite_patrones` y el detalle en `error`, en lugar de abortar la comparación.

Si se ejecuta `sin-gc` en una instancia grande y aparece `limite_patrones`, no significa que el modelo matemático sea inviable: significa que la enumeración explícita superó el tope configurado. Para la comparación sin GC, comenzar con `instancia_micro.txt`; no aumentar el tope indiscriminadamente en instancias con muchos recursos, porque el espacio crece exponencialmente con `M`.
