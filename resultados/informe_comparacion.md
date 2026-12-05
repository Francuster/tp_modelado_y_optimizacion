# Comparación de generación de columnas

Límite por método e instancia: **10 s**. El tiempo reportado cubre el algoritmo y la resolución, pero excluye la serialización de archivos; el CSV registra esa exportación por separado. El mejor tiempo se destaca sólo entre métodos con incumbente. Los archivos `.cip` y `.sol` se guardan en `resultados/`.

## instancia_chica

Restricciones de recursos: **3**. Cota dual de sin GC: **324.605**.

| Métrica | sin gc | cg primal | cg dual | cg nativo |
|---|---:|---:|---:|---:|
| Mejor objetivo | 323.00 | **324.00** | **324.00** | 319.00 |
| # cols IP final | 50007 | **12** | **12** | 196 |
| Tiempo (s) | 2.891 | **0.250** | 0.266 | 7.390 |

| Variante | Iteraciones | Estado IP | Estado LP | Pricing cerrado |
|---|---:|---|---|---|
| sin_gc | 0 | timelimit | not_applicable | True |
| cg_primal | 12 | optimal | optimal | True |
| cg_dual | 12 | optimal | optimal | True |
| cg_nativo | 196 | optimal | optimal | False |

## instancia_pesada

Restricciones de recursos: **25**. Cota dual de sin GC: **—**.

| Métrica | sin gc | cg primal | cg dual | cg nativo |
|---|---:|---:|---:|---:|
| Mejor objetivo | — | 2200.00 | **2200.00** | 1822.00 |
| # cols IP final | 228312 | **58** | 59 | 150 |
| Tiempo (s) | 6.578 | 9.437 | 9.921 | **7.609** |

| Variante | Iteraciones | Estado IP | Estado LP | Pricing cerrado |
|---|---:|---|---|---|
| sin_gc | 0 | timelimit | not_applicable | False |
| cg_primal | 58 | timelimit | optimal | False |
| cg_dual | 59 | timelimit | optimal | False |
| cg_nativo | 150 | optimal | optimal | False |

**Evolución ZLP por iteración**

- Primal: `0;712.5;1480;1575;1587.5;1706.8182;1723.1405;1777.5;1805.2083;1831.8878;1853.3333;1913.3333;1922.0715;1984.9788;2016.2833;2075.2711;2140.3863;2169.8574;2181.7362;2198.481;2227.2189;2267.7766;2284.7128;2294.1333;2324.2975;2343.369;2349.4483;2353.2903;2353.7887;2359.4495;2360.8334;2362.3815;2363.0838;2395.7657;2414.4106;2417.7812;2419.1843;2423.4632;2427.033;2428.3452;2429.5577;2429.7601;2430.195;2431.4086;2431.6773;2432.098;2432.3439;2432.4019;2432.5703;2432.8409;2432.8512;2432.979;2433.0311;2433.0599;2433.1861;2433.325;2433.3714;2433.3728;2433.3746`
- Dual: `0;712.5;1480;1575;1587.5;1706.8182;1723.1405;1777.5;1805.2083;1831.8878;1853.3333;1913.3333;1922.0715;1984.9788;2016.2833;2075.2711;2140.3863;2169.8574;2181.7362;2198.481;2227.2189;2267.7766;2284.7128;2294.1333;2324.2975;2343.369;2349.4483;2353.2903;2353.7887;2359.4495;2360.8334;2362.3815;2363.0838;2395.7657;2414.4106;2417.7812;2419.1843;2423.4632;2427.033;2428.3452;2429.5577;2429.7601;2430.195;2431.4086;2431.6773;2432.098;2432.3439;2432.4019;2432.5703;2432.8409;2432.8512;2432.979;2433.0311;2433.0599;2433.1861;2433.325;2433.3714;2433.3728;2433.3744`

## instancia_sin_solucion

Restricciones de recursos: **40**. Cota dual de sin GC: **—**.

| Métrica | sin gc | cg primal | cg dual | cg nativo |
|---|---:|---:|---:|---:|
| Mejor objetivo | — | **1600.00** | **1600.00** | 1314.00 |
| # cols IP final | 150446 | 100 | **96** | 151 |
| Tiempo (s) | 6.594 | 9.265 | 8.921 | **7.297** |

| Variante | Iteraciones | Estado IP | Estado LP | Pricing cerrado |
|---|---:|---|---|---|
| sin_gc | 0 | timelimit | not_applicable | False |
| cg_primal | 100 | timelimit | optimal | False |
| cg_dual | 96 | timelimit | optimal | False |
| cg_nativo | 151 | optimal | optimal | False |

**Evolución ZLP por iteración**

- Primal: `0;450;900;950;966.66667;966.66667;966.66667;966.66667;966.66667;983.33333;1016.6667;1035.1282;1187.5;1200;1270.8333;1278.5714;1283.3333;1300.5102;1341.3352;1356.7308;1369.2308;1388.8978;1407.8704;1410.4167;1414.704;1423.1818;1434.0936;1448.172;1462.664;1488.6974;1513.6465;1521.3425;1527.4555;1535.6088;1541.9058;1543.9625;1552.8709;1581.0412;1595.012;1603.9135;1607.7868;1628.9371;1647.761;1656.2774;1665.1578;1679.3707;1695.994;1710.3626;1727.4246;1736.7717;1745.8012;1756.8429;1761.0443;1766.2641;1771.5355;1783.4344;1791.7103;1805.8604;1812.3598;1822.6997;1834.8639;1840.9796;1844.7512;1847.1676;1849.3949;1853.6467;1854.7011;1857.5365;1861.1871;1862.8154;1864.1858;1871.9283;1874.0937;1886.1021;1896.4596;1905.6745;1909.3488;1911.9127;1914.6959;1916.3543;1917.5122;1919.4296;1919.8022;1935.9595;1936.22;1937.257;1939.8441;1942.0589;1942.53;1942.8296;1944.0033;1944.5191;1944.9012;1945.1835;1945.3011;1945.3448;1945.5949;1946.1936;1946.3197;1946.3451;1946.5165`
- Dual: `0;450;900;950;966.66667;966.66667;983.33333;1024;1060.101;1120.8333;1302.7778;1335.5769;1363.3333;1370.1087;1375.6944;1378.3635;1385.6183;1401.9841;1415.5303;1436.3163;1446.0989;1459.0358;1471.2685;1486.4015;1534.668;1554.0829;1569.7067;1574.7552;1577.4034;1579.3417;1581.2991;1581.6338;1590.6951;1600.9799;1633.1464;1656.1268;1671.9974;1692.4083;1705.4928;1719.632;1729.3931;1737.7175;1757.1334;1768.394;1778.3226;1788.8763;1804.0655;1815.3334;1821.3081;1829.1052;1838.7171;1845.7799;1849.6649;1854.4002;1859.3064;1863.0665;1864.4539;1868.9007;1871.5881;1876.8816;1879.6961;1887.9177;1902.9501;1915.3491;1920.6227;1923.6534;1926.0116;1928.6524;1930.0282;1931.8406;1934.0997;1934.4369;1936.193;1939.2694;1940.3328;1942.0345;1942.805;1943.3796;1943.8392;1944.3894;1944.5516;1944.8304;1945.5349;1945.7204;1945.9185;1946.3438;1946.4475;1946.6492;1946.7387;1946.8113;1946.9885;1946.9953;1947.1789;1947.2239;1947.2871;1947.3527`

## CG primal vs CG dual

En el enfoque primal se desactiva el presolve mientras se extraen duales; en el enfoque dual se conserva la configuración por defecto. La resolución entera final usa presolve en ambos.

- **instancia_chica:** ambas variantes usaron 12 iteraciones; ZLP primal y dual: `0;256;313;321.02083;323.44444;324.14679;324.3125;324.45223;324.49223;324.53778;324.57831;324.59245;324.60498`.
- **instancia_pesada:** 58 iteraciones primal y 59 dual.
  - ZLP primal: `0;712.5;1480;1575;1587.5;1706.8182;1723.1405;1777.5;1805.2083;1831.8878;1853.3333;1913.3333;1922.0715;1984.9788;2016.2833;2075.2711;2140.3863;2169.8574;2181.7362;2198.481;2227.2189;2267.7766;2284.7128;2294.1333;2324.2975;2343.369;2349.4483;2353.2903;2353.7887;2359.4495;2360.8334;2362.3815;2363.0838;2395.7657;2414.4106;2417.7812;2419.1843;2423.4632;2427.033;2428.3452;2429.5577;2429.7601;2430.195;2431.4086;2431.6773;2432.098;2432.3439;2432.4019;2432.5703;2432.8409;2432.8512;2432.979;2433.0311;2433.0599;2433.1861;2433.325;2433.3714;2433.3728;2433.3746`
  - ZLP dual: `0;712.5;1480;1575;1587.5;1706.8182;1723.1405;1777.5;1805.2083;1831.8878;1853.3333;1913.3333;1922.0715;1984.9788;2016.2833;2075.2711;2140.3863;2169.8574;2181.7362;2198.481;2227.2189;2267.7766;2284.7128;2294.1333;2324.2975;2343.369;2349.4483;2353.2903;2353.7887;2359.4495;2360.8334;2362.3815;2363.0838;2395.7657;2414.4106;2417.7812;2419.1843;2423.4632;2427.033;2428.3452;2429.5577;2429.7601;2430.195;2431.4086;2431.6773;2432.098;2432.3439;2432.4019;2432.5703;2432.8409;2432.8512;2432.979;2433.0311;2433.0599;2433.1861;2433.325;2433.3714;2433.3728;2433.3744`
- **instancia_sin_solucion:** 100 iteraciones primal y 96 dual.
  - ZLP primal: `0;450;900;950;966.66667;966.66667;966.66667;966.66667;966.66667;983.33333;1016.6667;1035.1282;1187.5;1200;1270.8333;1278.5714;1283.3333;1300.5102;1341.3352;1356.7308;1369.2308;1388.8978;1407.8704;1410.4167;1414.704;1423.1818;1434.0936;1448.172;1462.664;1488.6974;1513.6465;1521.3425;1527.4555;1535.6088;1541.9058;1543.9625;1552.8709;1581.0412;1595.012;1603.9135;1607.7868;1628.9371;1647.761;1656.2774;1665.1578;1679.3707;1695.994;1710.3626;1727.4246;1736.7717;1745.8012;1756.8429;1761.0443;1766.2641;1771.5355;1783.4344;1791.7103;1805.8604;1812.3598;1822.6997;1834.8639;1840.9796;1844.7512;1847.1676;1849.3949;1853.6467;1854.7011;1857.5365;1861.1871;1862.8154;1864.1858;1871.9283;1874.0937;1886.1021;1896.4596;1905.6745;1909.3488;1911.9127;1914.6959;1916.3543;1917.5122;1919.4296;1919.8022;1935.9595;1936.22;1937.257;1939.8441;1942.0589;1942.53;1942.8296;1944.0033;1944.5191;1944.9012;1945.1835;1945.3011;1945.3448;1945.5949;1946.1936;1946.3197;1946.3451;1946.5165`
  - ZLP dual: `0;450;900;950;966.66667;966.66667;983.33333;1024;1060.101;1120.8333;1302.7778;1335.5769;1363.3333;1370.1087;1375.6944;1378.3635;1385.6183;1401.9841;1415.5303;1436.3163;1446.0989;1459.0358;1471.2685;1486.4015;1534.668;1554.0829;1569.7067;1574.7552;1577.4034;1579.3417;1581.2991;1581.6338;1590.6951;1600.9799;1633.1464;1656.1268;1671.9974;1692.4083;1705.4928;1719.632;1729.3931;1737.7175;1757.1334;1768.394;1778.3226;1788.8763;1804.0655;1815.3334;1821.3081;1829.1052;1838.7171;1845.7799;1849.6649;1854.4002;1859.3064;1863.0665;1864.4539;1868.9007;1871.5881;1876.8816;1879.6961;1887.9177;1902.9501;1915.3491;1920.6227;1923.6534;1926.0116;1928.6524;1930.0282;1931.8406;1934.0997;1934.4369;1936.193;1939.2694;1940.3328;1942.0345;1942.805;1943.3796;1943.8392;1944.3894;1944.5516;1944.8304;1945.5349;1945.7204;1945.9185;1946.3438;1946.4475;1946.6492;1946.7387;1946.8113;1946.9885;1946.9953;1947.1789;1947.2239;1947.2871;1947.3527`

## Observaciones de esta corrida

- **instancia_chica:** sin GC terminó con `timelimit`; incumbente 323.00. Cota dual: 324.605.
- **instancia_pesada:** sin GC terminó con `timelimit`; no obtuvo un incumbente. Cota dual: —.
- **instancia_sin_solucion:** sin GC terminó con `timelimit`; no obtuvo un incumbente. Cota dual: —.

## Discusión

El modelo sin GC entrega la referencia exacta cuando termina, pero mantiene todas las columnas válidas. Las variantes manuales reducen el IP final y permiten inspeccionar cada dual y la evolución de ZLP; su costo es administrar explícitamente la iteración y el tiempo remanente. Primal y dual deben alcanzar el mismo ZLP; una diferencia de trazas puede deberse a degeneración y a distintos caminos del solver.

El pricer nativo delega el ciclo de pricing en SCIP y puede agregar un número distinto de columnas por el orden de llamadas. Su integración es más compacta conceptualmente, pero menos transparente para registrar iteraciones y precios. En estas instancias se priorizó usar el catálogo acumulado para obtener una solución entera final dentro del presupuesto.

Los tiempos observados en las instancias pequeñas son del orden de milisegundos y no permiten afirmar una ventaja de rendimiento estable; conviene repetir con un límite mayor y varias semillas. La instancia exigente aumenta el universo de columnas, pero el resultado de `sin_gc` indica si el modelo completo fue resoluble para el equipo y límite utilizados.

## Criterio y lectura

El pricing genera patrones enteros con `0 <= a_i <= ceil(sqrt(b_i))`, `10 <= c <= 100` y `1 <= w <= 5`, sujetos al trade-off con promedios tecnológicos de la instancia inicial. El costo de infraestructura no se incluye (`beta = 0`). La cota dual corresponde al MIP directo sin GC sólo cuando `sin_gc` completó la enumeración; de lo contrario se informa como no disponible para el universo completo.

La generación manual agrega el mayor costo reducido positivo; la variante nativa utiliza `includePricer`. En todos los casos, el IP final se resuelve con el catálogo acumulado y el tiempo remanente.

El estado `optimal` del IP de una variante CG certifica el óptimo del catálogo generado, no necesariamente el entero del universo completo. `pricing_cerrado=True` certifica cierre de la relajación lineal completa para el dominio finito de patrones definido, pero no elimina esa diferencia entre el óptimo LP y el óptimo entero. En sin GC, sólo `optimal` certifica el entero completo; con `timelimit`, se reportan incumbente y cota dual por separado.
