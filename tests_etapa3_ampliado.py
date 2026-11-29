import os
import tempfile
import unittest
from unittest.mock import patch

from etapa3 import (
    analizar_requisitos_modelos,
    resolver_GC_entero,
    _CONTEXTOS,
    catalogo_inicial,
    crear_modelo_gc,
    resolver_GC,
    resolver_GC_detallado,
    resolver_GC_pricing,
    resolver_GC_relajado,
    resolver_mejores_catalogos,
)
from leer_instancia import leer_instancia_gc
from generate_instance import generar_instancia


INSTANCIA = """\
N 4
M 2
BETA 1.0
GAMMA 9
B 1 5
B 2 5
MODELO 1 3 2 2
MODELO 2 4 7 3
MODELO 3 6 1 2
MODELO 4 7 4 2
A 1 1 2
A 1 2 1
A 1 3 3
A 1 4 -1
A 2 1 1
A 2 2 3
A 2 3 2
A 2 4 2
ALPHA 1 1 1
ALPHA 2 1 1
K 1 1
ALPHA 1 2 2
ALPHA 2 2 1
K 2 1
ALPHA 1 3 1
ALPHA 2 3 2
K 3 1
ALPHA 1 4 1
ALPHA 2 4 1
K 4 1
"""


class TestGeneracionColumnas(unittest.TestCase):
    def setUp(self):
        archivo = tempfile.NamedTemporaryFile(
            mode="w", suffix=".txt", delete=False, encoding="utf-8"
        )
        archivo.write(INSTANCIA)
        archivo.close()
        self.path = archivo.name
        self.addCleanup(os.remove, self.path)

    def test_catalogo_filtra_tradeoff_y_consumos_negativos(self):
        catalogo = catalogo_inicial(self.path)
        self.assertEqual(len(catalogo), 1)
        self.assertEqual(catalogo[0]["indice"], 3)
        self.assertTrue(all(x >= 0 for x in catalogo[0]["recursos"]))

    def test_analisis_explica_cumplimiento_tecnologico_por_modelo(self):
        resultado = analizar_requisitos_modelos(self.path)
        modelos = resultado["modelos"]
        self.assertEqual(len(modelos), 4)
        self.assertTrue(all(modelo["cumple"] for modelo in modelos[:3]))
        self.assertFalse(modelos[3]["cumple"])
        self.assertAlmostEqual(modelos[3]["esfuerzo_tecnico"], 1)
        self.assertAlmostEqual(modelos[3]["requerimiento_tecnico"], 7)
        self.assertIn("consumo negativo de recursos: r1=-1", modelos[3]["motivos"])
        self.assertTrue(
            any(
                "trade-off tecnologico insuficiente" in motivo
                for motivo in modelos[3]["motivos"]
            )
        )

    def test_lectura_gc_separa_datos_tecnologicos(self):
        n, m, b, c, u, a, alpha, k = leer_instancia_gc(self.path)
        self.assertEqual((n, m), (4, 2))
        self.assertEqual((alpha[0][1], k[1]), (2, 1))
        self.assertEqual((b[0], c[1], u[1], a[0][1]), (5, 4, 3, 1))

    def test_lee_floats_de_generate_instance(self):
        archivo = tempfile.NamedTemporaryFile(
            suffix=".txt", delete=False, dir=os.path.dirname(self.path)
        )
        archivo.close()
        self.addCleanup(os.remove, archivo.name)
        generar_instancia(
            archivo.name,
            N=5,
            M=3,
            seed=42,
            incluir_tradeoff=True,
        )
        _, _, _, _, _, _, alpha, k = leer_instancia_gc(archivo.name)
        self.assertIsInstance(alpha[0][0], float)
        self.assertIsInstance(k[0], float)
        with open(archivo.name, "r", encoding="utf-8") as instancia:
            self.assertIn("MODELO 1 ", instancia.read())

    def test_lector_acepta_etiqueta_antigua_por_compatibilidad(self):
        archivo = tempfile.NamedTemporaryFile(
            mode="w", suffix=".txt", delete=False, encoding="utf-8"
        )
        archivo.write(INSTANCIA.replace("MODELO ", "DISENO "))
        archivo.close()
        self.addCleanup(os.remove, archivo.name)
        self.assertEqual(leer_instancia_gc(archivo.name)[0:2], (4, 2))

    def test_pricing_devuelve_candidato_y_none_al_agotar(self):
        modelo = crear_modelo_gc(self.path, "primal", catalogo=[3])
        candidato = resolver_GC_pricing(modelo, [0, 0])
        self.assertEqual(candidato["indice"], 2)
        self.assertGreater(candidato["costo_reducido"], 0)

        modelo_completo = crear_modelo_gc(
            self.path, "primal", catalogo=[1, 2, 3]
        )
        self.assertIsNone(resolver_GC_pricing(modelo_completo, [100, 100]))

    def test_relajaciones_primal_y_dual_son_equivalentes(self):
        catalogo = [1, 2, 3]
        valores = []
        for variante in ("primal", "dual"):
            modelo = crear_modelo_gc(self.path, variante, catalogo=[])
            resultado = resolver_GC_relajado(modelo, catalogo)
            self.assertEqual(resultado["estado"], "optimal")
            valores.append(resultado["objetivo"])
        self.assertAlmostEqual(valores[0], valores[1], places=6)

    def test_resolucion_entera_primal_y_dual(self):
        primal = resolver_GC(self.path, 10, "primal")
        dual = resolver_GC(self.path, 10, "dual")
        self.assertEqual(primal[0], dual[0])
        self.assertEqual(primal[1:], dual[1:])

    def test_resultado_detallado_reporta_catalogo_e_insumos(self):
        resultado = resolver_GC_detallado(self.path, 10)
        self.assertEqual(
            resultado["catalogos_posibles"],
            (1 << len(resultado["catalogo_modelos"])) - 1,
        )
        self.assertEqual(
            [modelo["indice"] for modelo in resultado["modelos_catalogo"]],
            resultado["catalogo_modelos"],
        )
        self.assertEqual(
            resultado["modelos_producidos"],
            [
                modelo
                for modelo in resultado["modelos_catalogo"]
                if modelo["cantidad"] > 0
            ],
        )
        self.assertEqual(resultado["recursos_disponibles"], [5, 5])
        self.assertEqual(
            resultado["recursos_utilizados"],
            [
                sum(
                    modelo["recursos_unitarios"][i] * modelo["cantidad"]
                    for modelo in resultado["modelos_producidos"]
                )
                for i in range(2)
            ],
        )
        self.assertEqual(
            resultado["recursos_no_utilizados"],
            [
                resultado["recursos_disponibles"][i]
                - resultado["recursos_utilizados"][i]
                for i in range(2)
            ],
        )

    def test_mejores_catalogos_ordenados_por_beneficio(self):
        candidatos = resolver_mejores_catalogos(
            self.path,
            [1, 2, 3],
            segundos=5,
            limite=10,
        )
        catalogos = candidatos["catalogos"]
        self.assertEqual(len(catalogos), 7)
        beneficios = [candidato["beneficio_total"] for candidato in catalogos]
        self.assertEqual(beneficios, sorted(beneficios, reverse=True))
        self.assertTrue(
            all(candidato["estado"] == "optimal" for candidato in catalogos)
        )
        self.assertEqual(catalogos[0]["modelos"], [1, 2, 3])
        self.assertTrue(candidatos["ranking_completo"])
        self.assertTrue(candidatos["resoluciones_optimas"])

    # ------------------------------------------------------------------
    # Cobertura adicional: inicializacion y validez del catalogo
    # ------------------------------------------------------------------

    def test_catalogo_inicial_selecciona_el_mayor_beneficio_valido(self):
        catalogo = catalogo_inicial(self.path)
        self.assertEqual(len(catalogo), 1)
        self.assertEqual(catalogo[0]["indice"], 3)
        self.assertEqual(catalogo[0]["beneficio"], 6)

    def test_catalogo_inicial_desempata_por_orden_de_instancia(self):
        # Modelos 2 y 3 quedan con beneficio 4 y ambos cumplen el trade-off.
        contenido = INSTANCIA.replace("MODELO 3 6 1 2", "MODELO 3 4 1 2")
        path = self._crear_instancia_temporal(contenido)
        catalogo = catalogo_inicial(path)
        self.assertEqual(catalogo[0]["beneficio"], 4)
        self.assertEqual(catalogo[0]["indice"], 2)

    def test_catalogo_inicial_vacio_si_no_hay_modelos_validos(self):
        contenido = INSTANCIA.replace("K 1 1", "K 1 100")
        contenido = contenido.replace("K 2 1", "K 2 100")
        contenido = contenido.replace("K 3 1", "K 3 100")
        contenido = contenido.replace("K 4 1", "K 4 100")
        path = self._crear_instancia_temporal(contenido)
        self.assertEqual(catalogo_inicial(path), [])

    def test_tradeoff_se_acepta_cuando_hay_igualdad(self):
        # Para el modelo 1: esfuerzo = 1*2 + 1*1 = 3;
        # requerimiento = K(1)*beneficio(3) = 1*3 = 3.
        modelo = analizar_requisitos_modelos(self.path)["modelos"][0]
        self.assertAlmostEqual(modelo["esfuerzo_tecnico"], 3)
        self.assertAlmostEqual(modelo["requerimiento_tecnico"], 3)
        self.assertTrue(modelo["cumple"])

    def test_modelos_del_catalogo_tienen_consumos_enteros_no_negativos(self):
        modelos = analizar_requisitos_modelos(self.path)["modelos"]
        validos = [modelo for modelo in modelos if modelo["cumple"]]
        self.assertTrue(validos)
        for modelo in validos:
            for consumo in modelo["recursos"]:
                self.assertIsInstance(consumo, int)
                self.assertGreaterEqual(consumo, 0)

    # ------------------------------------------------------------------
    # Cobertura adicional: estructura de los maestros primal y dual
    # ------------------------------------------------------------------

    def test_estructura_maestro_primal(self):
        modelo = crear_modelo_gc(self.path, "primal", catalogo=[1, 2])
        variables = {variable.name: variable for variable in modelo.getVars()}

        self.assertEqual(modelo.getNVars(), 4)  # 2 holguras + 2 columnas
        self.assertEqual(modelo.getNConss(), 2)  # una restriccion por recurso
        self.assertEqual(
            set(variables), {"holgura_1", "holgura_2", "x_1", "x_2"}
        )
        # Verificacion de cotas sobre las variables
        self.assertAlmostEqual(variables["x_1"].getLbGlobal(), 0)
        self.assertAlmostEqual(variables["x_1"].getUbGlobal(), 2)
        self.assertAlmostEqual(variables["x_2"].getLbGlobal(), 0)
        self.assertAlmostEqual(variables["x_2"].getUbGlobal(), 3)

        # Verificacion de los coeficiones de las variables en la funcion objetivo
        self.assertAlmostEqual(variables["x_1"].getObj(), 3)
        self.assertAlmostEqual(variables["x_2"].getObj(), 4)
        contexto = _CONTEXTOS[modelo]
        fila_r1 = self._coeficientes_lineales(
            modelo, contexto["restricciones"][0]
        )
        fila_r2 = self._coeficientes_lineales(
            modelo, contexto["restricciones"][1]
        )
        self.assertEqual(fila_r1, {"holgura_1": 1.0, "x_1": 2.0, "x_2": 1.0})
        self.assertEqual(fila_r2, {"holgura_2": 1.0, "x_1": 1.0, "x_2": 3.0})

    def test_estructura_maestro_dual(self):
        modelo = crear_modelo_gc(self.path, "dual", catalogo=[1, 2])
        variables = {variable.name: variable for variable in modelo.getVars()}

        self.assertEqual(modelo.getNVars(), 4)  # 2 duales + 2 variables z
        self.assertEqual(modelo.getNConss(), 2)  # una por modelo del catalogo
        self.assertEqual(set(variables), {"y_1", "y_2", "z_1", "z_2"})
        self.assertAlmostEqual(variables["y_1"].getLbGlobal(), 0)
        self.assertAlmostEqual(variables["y_2"].getLbGlobal(), 0)
        self.assertAlmostEqual(variables["z_1"].getLbGlobal(), 0)
        self.assertAlmostEqual(variables["z_2"].getLbGlobal(), 0)
        self.assertAlmostEqual(variables["y_1"].getObj(), 5)
        self.assertAlmostEqual(variables["y_2"].getObj(), 5)
        self.assertAlmostEqual(variables["z_1"].getObj(), 2)
        self.assertAlmostEqual(variables["z_2"].getObj(), 3)
        contexto = _CONTEXTOS[modelo]
        fila_1 = self._coeficientes_lineales(
            modelo, contexto["restricciones"][1]
        )
        fila_2 = self._coeficientes_lineales(
            modelo, contexto["restricciones"][2]
        )
        self.assertEqual(fila_1, {"y_1": 2.0, "y_2": 1.0, "z_1": 1.0})
        self.assertEqual(fila_2, {"y_1": 1.0, "y_2": 3.0, "z_2": 1.0})

    def test_incorporacion_columna_primal_actualiza_maestro(self):
        modelo = crear_modelo_gc(self.path, "primal", catalogo=[1])
        resultado = resolver_GC_relajado(modelo, [1, 2])
        self.assertEqual(resultado["estado"], "optimal")
        nombres = {variable.name for variable in modelo.getVars()}
        self.assertIn("x_2", nombres)
        self.assertEqual(modelo.getNVars(), 4)
        self.assertEqual(modelo.getNConss(), 2)
        contexto = _CONTEXTOS[modelo]
        self.assertAlmostEqual(
            self._coeficientes_lineales(modelo, contexto["restricciones"][0])["x_2"],
            1.0,
        )
        self.assertAlmostEqual(
            self._coeficientes_lineales(modelo, contexto["restricciones"][1])["x_2"],
            3.0,
        )

    def test_incorporacion_columna_dual_actualiza_maestro(self):
        modelo = crear_modelo_gc(self.path, "dual", catalogo=[1])
        resultado = resolver_GC_relajado(modelo, [1, 2])
        self.assertEqual(resultado["estado"], "optimal")
        nombres = {variable.name for variable in modelo.getVars()}
        self.assertIn("z_2", nombres)
        self.assertEqual(modelo.getNVars(), 4)
        self.assertEqual(modelo.getNConss(), 2)
        contexto = _CONTEXTOS[modelo]
        fila = self._coeficientes_lineales(
            modelo, contexto["restricciones"][2]
        )
        self.assertEqual(fila, {"y_1": 1.0, "y_2": 3.0, "z_2": 1.0})

    # ------------------------------------------------------------------
    # Cobertura adicional: costo reducido y seleccion de columnas
    # ------------------------------------------------------------------

    def test_pricing_calcula_costo_reducido_exacto(self):
        modelo = crear_modelo_gc(self.path, "primal", catalogo=[1, 2])
        # Modelo 3: beneficio 6 - (1*3 + 1*2) = 1.
        candidato = resolver_GC_pricing(modelo, [1, 1])
        self.assertEqual(candidato["indice"], 3)
        self.assertAlmostEqual(candidato["costo_reducido"], 1)

    def test_pricing_selecciona_el_mayor_costo_reducido(self):
        modelo = crear_modelo_gc(self.path, "primal", catalogo=[3])
        # Modelo 1: 3 - (0.5*2 + 0.5*1) = 1.5.
        # Modelo 2: 4 - (0.5*1 + 0.5*3) = 2.0.
        candidato = resolver_GC_pricing(modelo, [0.5, 0.5])
        self.assertEqual(candidato["indice"], 2)
        self.assertAlmostEqual(candidato["costo_reducido"], 2)

    def test_pricing_no_selecciona_costo_reducido_cero_o_menor(self):
        modelo = crear_modelo_gc(self.path, "primal", catalogo=[1, 2, 3])
        self.assertIsNone(resolver_GC_pricing(modelo, [0, 0]))

    def test_pricing_rechaza_valores_duales_invalidos(self):
        modelo = crear_modelo_gc(self.path, "primal", catalogo=[1])
        with self.assertRaises(ValueError):
            resolver_GC_pricing(modelo, None)
        with self.assertRaises(ValueError):
            resolver_GC_pricing(modelo, [1])

    # ------------------------------------------------------------------
    # Cobertura adicional: resolucion entera final
    # ------------------------------------------------------------------

    def test_resolver_gc_entero_devuelve_cantidades_enteras_no_negativas(self):
        modelo = crear_modelo_gc(self.path, "primal", catalogo=[1])
        resultado = resolver_GC_entero(modelo, [1, 2, 3], 10)
        self.assertEqual(resultado["estado"], "optimal")
        for cantidad in resultado["solucion"].values():
            self.assertIsInstance(cantidad, int)
            self.assertGreaterEqual(cantidad, 0)

    def test_resolver_gc_entero_respeta_cotas_y_recursos(self):
        modelo = crear_modelo_gc(self.path, "primal", catalogo=[1])
        resultado = resolver_GC_entero(modelo, [1, 2, 3], 10)
        cotas = {1: 2, 2: 3, 3: 2}
        self.assertEqual(resultado["estado"], "optimal")
        for indice, cantidad in resultado["solucion"].items():
            self.assertLessEqual(cantidad, cotas[indice])
        for usado, disponible in zip(
            resultado["recursos_utilizados"], resultado["recursos_disponibles"]
        ):
            self.assertLessEqual(usado, disponible)
            self.assertGreaterEqual(usado, 0)

    def test_resolver_gc_entero_utiliza_catalogo_acumulado(self):
        modelo = crear_modelo_gc(self.path, "primal", catalogo=[1])
        resultado = resolver_GC_entero(modelo, [1, 2, 3], 10)
        self.assertEqual(resultado["catalogo_modelos"], [1, 2, 3])
        self.assertEqual(set(resultado["solucion"]), {1, 2, 3})

    # ------------------------------------------------------------------
    # Cobertura adicional: presupuesto global y estados de la relajacion
    # ------------------------------------------------------------------

    def test_gc_entrega_al_mip_el_tiempo_restante(self):
        # Se simula el reloj para comprobar que al MIP se le pasa el
        # presupuesto global restante, no el presupuesto original.
        with patch("etapa3.time.monotonic", side_effect=[100.0, 100.25, 100.5]):
            with patch(
                "etapa3.resolver_GC_relajado",
                return_value={"estado": "optimal", "valores_duales": [0, 0]},
            ):
                with patch("etapa3.resolver_GC_pricing", return_value=None):
                    with patch("etapa3._resolver_mip", return_value={"objetivo": 0}) as mip:
                        resultado = resolver_GC_detallado(self.path, 10)
        self.assertEqual(resultado, {"objetivo": 0})
        args, kwargs = mip.call_args
        self.assertAlmostEqual(args[2], 9.5)

    def test_gc_no_intenta_pricing_si_relajacion_termina_en_timelimit(self):
        with patch(
            "etapa3.resolver_GC_relajado",
            return_value={"estado": "timelimit", "valores_duales": None},
        ):
            with patch("etapa3.resolver_GC_pricing") as pricing:
                with patch("etapa3._resolver_mip", return_value={"objetivo": 0}):
                    resultado = resolver_GC_detallado(self.path, 10)
        self.assertEqual(resultado, {"objetivo": 0})
        pricing.assert_not_called()

    def test_gc_no_intenta_pricing_si_relajacion_es_infeasible(self):
        with patch(
            "etapa3.resolver_GC_relajado",
            return_value={"estado": "infeasible", "valores_duales": None},
        ):
            with patch("etapa3.resolver_GC_pricing") as pricing:
                with patch("etapa3._resolver_mip", return_value={"objetivo": 0}):
                    resultado = resolver_GC_detallado(self.path, 10)
        self.assertEqual(resultado, {"objetivo": 0})
        pricing.assert_not_called()

    @staticmethod
    def _coeficientes_lineales(modelo, restriccion):
        """Devuelve los coeficientes de una fila indexados por nombre de variable."""
        valores = modelo.getValsLinear(restriccion)
        return {
            getattr(variable, "name", variable): float(coeficiente)
            for variable, coeficiente in valores.items()
        }

    def _crear_instancia_temporal(self, contenido):
        archivo = tempfile.NamedTemporaryFile(
            mode="w", suffix=".txt", delete=False, encoding="utf-8"
        )
        archivo.write(contenido)
        archivo.close()
        self.addCleanup(os.remove, archivo.name)
        return archivo.name

    def test_w_no_afecta_las_etapas_gc(self):
        original = resolver_GC(self.path, 10)
        contenido = INSTANCIA.replace("MODELO 2 4 7 3", "MODELO 2 4 900 3")
        archivo = tempfile.NamedTemporaryFile(
            mode="w", suffix=".txt", delete=False, encoding="utf-8"
        )
        archivo.write(contenido)
        archivo.close()
        self.addCleanup(os.remove, archivo.name)
        self.assertEqual(original, resolver_GC(archivo.name, 10))

    def test_limite_cero_devuelve_el_plan_factible_vacio(self):
        resultado = resolver_GC(self.path, 0)
        self.assertEqual(resultado[0], 0)


if __name__ == "__main__":
    unittest.main()
