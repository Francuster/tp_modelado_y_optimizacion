import os
import tempfile
import unittest

from etapa3 import (
    analizar_requisitos_modelos,
    catalogo_inicial,
    crear_modelo_gc,
    resolver_GC,
    resolver_GC_detallado,
    resolver_GC_pricing,
    resolver_GC_relajado,
    resolver_mejores_catalogos,
)
from leer_instancia import leer_instancia_gc, leer_instancia_gc_completo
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
        self.assertAlmostEqual(modelos[0]["esfuerzo_recursos"], 3)
        self.assertAlmostEqual(modelos[0]["aporte_potencia"], 18)
        self.assertAlmostEqual(modelos[0]["esfuerzo_tecnico"], 21)
        self.assertAlmostEqual(modelos[3]["esfuerzo_tecnico"], 37)
        self.assertAlmostEqual(modelos[3]["requerimiento_tecnico"], 7)
        self.assertIn("consumo negativo de recursos: r1=-1", modelos[3]["motivos"])
        self.assertFalse(any("trade-off" in motivo for motivo in modelos[3]["motivos"]))

    def test_potencia_y_gamma_pueden_cambiar_el_cumplimiento(self):
        archivo = tempfile.NamedTemporaryFile(
            mode="w", suffix=".txt", delete=False, encoding="utf-8"
        )
        self.addCleanup(os.remove, archivo.name)
        archivo.write(INSTANCIA.replace("K 1 1", "K 1 5"))
        archivo.close()

        modelo = analizar_requisitos_modelos(archivo.name)["modelos"][0]
        self.assertEqual(modelo["esfuerzo_recursos"], 3)
        self.assertEqual(modelo["aporte_potencia"], 18)
        self.assertTrue(modelo["cumple"])

        contenido_sin_gamma = INSTANCIA.replace("K 1 1", "K 1 5").replace(
            "GAMMA 9", "GAMMA 0"
        )
        archivo_sin_gamma = tempfile.NamedTemporaryFile(
            mode="w", suffix=".txt", delete=False, encoding="utf-8"
        )
        self.addCleanup(os.remove, archivo_sin_gamma.name)
        archivo_sin_gamma.write(contenido_sin_gamma)
        archivo_sin_gamma.close()
        modelo = analizar_requisitos_modelos(archivo_sin_gamma.name)["modelos"][0]
        self.assertFalse(modelo["cumple"])

        contenido_sin_potencia = INSTANCIA.replace("K 1 1", "K 1 5").replace(
            "MODELO 1 3 2 2", "MODELO 1 3 0 2"
        )
        archivo_sin_potencia = tempfile.NamedTemporaryFile(
            mode="w", suffix=".txt", delete=False, encoding="utf-8"
        )
        self.addCleanup(os.remove, archivo_sin_potencia.name)
        archivo_sin_potencia.write(contenido_sin_potencia)
        archivo_sin_potencia.close()
        modelo = analizar_requisitos_modelos(archivo_sin_potencia.name)["modelos"][0]
        self.assertFalse(modelo["cumple"])
        self.assertIn("trade-off tecnologico insuficiente", modelo["motivos"][0])

    def test_lectura_gc_separa_datos_tecnologicos(self):
        n, m, b, c, u, a, alpha, k = leer_instancia_gc(self.path)
        self.assertEqual((n, m), (4, 2))
        self.assertEqual((alpha[0][1], k[1]), (2, 1))
        self.assertEqual((b[0], c[1], u[1], a[0][1]), (5, 4, 3, 1))
        datos = leer_instancia_gc_completo(self.path)
        self.assertEqual(datos[4], [2, 7, 1, 4])
        self.assertEqual(datos[8], 9)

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
