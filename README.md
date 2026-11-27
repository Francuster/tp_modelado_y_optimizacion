# tp_modelado_y_optimizacion

## Etapa 3: generación manual de columnas

La implementación manual está en `etapa3.py`:

- `resolver_GC(path_instancia, segundos, variante="primal", imprimir_archivo=False)` ejecuta la variante manual primal o dual.
- `catalogo_inicial`, `crear_modelo_gc`, `resolver_GC_relajado`, `resolver_GC_pricing` y `resolver_GC_entero` exponen las fases para pruebas individuales.

## Etapa 4: generación nativa de columnas

La implementación nativa está separada en `etapa4.py`; `resolver_GC_nativo(path_instancia, segundos, imprimir_archivo=False)` integra un `Pricer` de PySCIPOpt y luego resuelve el MIP entero final.

Las instancias para ambas etapas se generan con `generate_instance.py`, usando `generar_instancia(..., incluir_tradeoff=True)`. Cada modelo de panel se serializa con la etiqueta `MODELO`; el lector también acepta `DISENO` en instancias antiguas. `leer_instancia_gc` carga los coeficientes decimales `ALPHA` y `K`. Los modelos candidatos deben tener consumos no negativos y satisfacer `sum(alpha[i][j] * a[i][j]) >= k[j] * c[j]`. Por requisito, ni `w` ni `gamma` participan en las etapas 3 y 4. `generacion_columnas.py` mantiene los nombres de importación anteriores por compatibilidad.

Pruebas separadas: `python -m unittest tests_etapa3 -v` y `python -m unittest tests_etapa4 -v`. Ejecutar toda la suite: `python -m unittest discover -v`.

## Ejecución conjunta

`main.py` prueba las etapas sobre todos los archivos `instancias/*.txt`. Antes de resolver, muestra por modelo el beneficio, la cota, los consumos y el cálculo del requisito tecnológico; para cada modelo no apto, informa los motivos. Para cada run muestra los insumos disponibles, una tabla con los diez mejores subconjuntos del catálogo generado (o todos si hay menos de diez), una columna por modelo con las cantidades óptimas de paneles y el beneficio total, y los insumos usados por el mejor candidato y los remanentes. Los empates favorecen catálogos con más modelos. El ranking se calcula desde los catálogos más grandes hacia los más pequeños, se detiene cuando los subconjuntos menores ya no pueden superar a los candidatos evaluados y respeta el límite temporal configurado; si no alcanza a completar el ranking exacto, lo informa en consola.

- `python main.py --segundos 60`
- `python main.py --etapa 3 --variante ambas --segundos 30`
- `python main.py --etapa 4 --segundos 30`
- `python main.py --instancias instancias --exportar`