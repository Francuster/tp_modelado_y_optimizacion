import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from paneles import (
    Maestro,
    PricerPaneles,
    _resolver_gc_detallado,
    _resolver_gc_nativo_detallado,
    catalogo_inicial,
    leer_instancia,
    resolver_GC_entero,
    resolver_GC_pricing,
    resolver_GC_relajado,
    resolver_GC,
    resolver_sin_gc,
)
from generate_instance import generar_instancia


INSTANCIA_CHICA = """\
# Instancia reducida de prueba
N 3
M 2
BETA 0
B 1 5
B 2 6
DISENO 1 10 1 5
DISENO 2 8 2 5
DISENO 3 6 1 5
A 1 1 1
A 2 1 1
A 1 2 2
A 2 2 0
A 1 3 0
A 2 3 2
GAMMA 0.1
ALPHA 1 1 1
ALPHA 2 1 1
ALPHA 1 2 1
ALPHA 2 2 1
ALPHA 1 3 1
ALPHA 2 3 1
K 1 0.1
K 2 0.1
K 3 0.1
"""

INSTANCIA_BRANCH = """\
N 1
M 1
BETA 0
B 1 3
DISENO 1 39 1 5
A 1 1 2
GAMMA 0
ALPHA 1 1 0.975
K 1 0.05
"""


class PanelesTests(unittest.TestCase):
    def setUp(self):
        self.directorio = tempfile.TemporaryDirectory()
        self.ruta = Path(self.directorio.name) / "chica.txt"
        self.ruta.write_text(INSTANCIA_CHICA, encoding="utf-8")

    def tearDown(self):
        self.directorio.cleanup()

    def test_lectura_y_limites_se_calculan_al_cargar(self):
        instancia = leer_instancia(str(self.ruta))
        self.assertEqual(instancia.limite_recursos, (3, 3))
        self.assertEqual(len(instancia.disenos_validos), 3)
        self.assertEqual(instancia.alpha_promedio, (1.0, 1.0))
        self.assertAlmostEqual(instancia.k_promedio, 0.1)
        self.assertEqual(instancia.cota_produccion_generada, 5)

    def test_lector_acepta_archivo_del_generador_original(self):
        ruta_generada = Path(self.directorio.name) / "generada.txt"
        generar_instancia(
            str(ruta_generada),
            N=5,
            M=3,
            seed=42,
            incluir_tradeoff=True,
        )
        instancia = leer_instancia(str(ruta_generada))
        self.assertEqual((instancia.n, instancia.m), (5, 3))
        self.assertEqual(len(instancia.alpha_promedio), 3)
        self.assertGreater(instancia.cota_produccion_generada, 0)

    def test_filtra_consumos_fuera_de_la_cota_y_tradeoff_invalido(self):
        variantes_invalidas = (
            INSTANCIA_CHICA.replace("A 1 1 1", "A 1 1 4", 1),
            INSTANCIA_CHICA.replace("A 1 1 1", "A 1 1 -1", 1),
            INSTANCIA_CHICA.replace("K 1 0.1", "K 1 100", 1),
        )
        for contenido in variantes_invalidas:
            with self.subTest(contenido=contenido):
                self.ruta.write_text(contenido, encoding="utf-8")
                instancia = leer_instancia(str(self.ruta))
                self.assertNotIn(
                    1, {d.indice for d in instancia.disenos_validos}
                )

    def test_catalogo_inicial_solo_contiene_indices_validos(self):
        instancia = leer_instancia(str(self.ruta))
        catalogo = catalogo_inicial(str(self.ruta))
        indices_validos = {d.indice for d in instancia.disenos_validos}
        self.assertTrue(catalogo)
        self.assertTrue(set(catalogo).issubset(indices_validos))
        self.assertEqual(len(catalogo), len(set(catalogo)))

    def test_archivo_inexistente_y_mal_formado(self):
        with self.assertRaises(FileNotFoundError):
            leer_instancia(str(Path(self.directorio.name) / "ausente.txt"))
        self.ruta.write_text("N 2\nM 1\n", encoding="utf-8")
        with self.assertRaises(ValueError):
            leer_instancia(str(self.ruta))

    def test_primal_y_dual_tienen_el_mismo_objetivo_lp(self):
        instancia = leer_instancia(str(self.ruta))
        catalogo = catalogo_inicial(str(self.ruta))
        primal = Maestro(instancia, catalogo, "primal")
        dual = Maestro(instancia, catalogo, "dual")
        resultado_primal = resolver_GC_relajado(primal)
        resultado_dual = resolver_GC_relajado(dual)
        self.assertAlmostEqual(
            resultado_primal["objetivo_lp"],
            resultado_dual["objetivo_lp"],
            places=6,
        )

    def test_primal_evitar_repetir_zlp_por_duales_degenerados(self):
        resultado = _resolver_gc_detallado(
            str(self.ruta),
            10,
            "primal",
        )
        traza = resultado["traza_lp"]

        self.assertEqual(resultado["estado"], "optimal")
        self.assertEqual(resultado["objetivo"], 164)
        self.assertTrue(resultado["pricing_cerrado"])
        self.assertTrue(
            all(actual != anterior for anterior, actual in zip(traza, traza[1:]))
        )

    def test_pricing_encuentra_candidato_y_luego_termina(self):
        instancia = leer_instancia(str(self.ruta))
        maestro = Maestro(instancia, [1], "primal")
        candidato = resolver_GC_pricing(maestro, [0, 0])
        self.assertIsNotNone(candidato)
        self.assertGreater(candidato.indice, instancia.n)
        self.assertTrue(
            all(
                0 <= a_i <= instancia.limite_recursos[i]
                for i, a_i in enumerate(candidato.recursos)
            )
        )
        esfuerzo = sum(
            instancia.alpha_promedio[i] * candidato.recursos[i]
            for i in range(instancia.m)
        ) + instancia.gamma * candidato.potencia
        self.assertGreaterEqual(esfuerzo + 1e-7, instancia.k_promedio * candidato.beneficio)
        maestro.agregar_columna(candidato)
        self.assertIsNone(resolver_GC_pricing(maestro, [10000, 10000]))

    def test_pricing_no_declara_cierre_si_se_agota_el_presupuesto(self):
        instancia = leer_instancia(str(self.ruta))
        maestro = Maestro(
            instancia,
            [1],
            "primal",
            deadline=time.monotonic() - 1,
        )
        self.assertIsNone(resolver_GC_pricing(maestro, [0, 0]))
        self.assertFalse(maestro.pricing_cerrado)

    def test_pricing_descarta_y_reoptimiza_un_patron_no_valido(self):
        instancia = leer_instancia(str(self.ruta))
        maestro = Maestro(instancia, [1], "dual")
        validados = []

        def rechazar_primero(_instancia, diseno):
            validados.append(diseno)
            return len(validados) > 1

        with patch(
            "paneles._diseno_tecnologicamente_valido",
            side_effect=rechazar_primero,
        ):
            candidato = resolver_GC_pricing(maestro, [0, 0])

        self.assertIsNotNone(candidato)
        self.assertEqual(len(validados), 2)
        self.assertNotEqual(
            (validados[0].recursos, validados[0].beneficio, validados[0].potencia),
            (validados[1].recursos, validados[1].beneficio, validados[1].potencia),
        )

    def test_ip_final_devuelve_variables_enteras(self):
        instancia = leer_instancia(str(self.ruta))
        maestro = Maestro(instancia, catalogo_inicial(str(self.ruta)), "primal")
        solucion, objetivo = resolver_GC_entero(
            maestro, [d.indice for d in instancia.disenos_validos], 1
        )
        self.assertIsNotNone(objetivo)
        self.assertTrue(
            all(abs(valor - round(valor)) < 1e-7 for valor in solucion.values())
        )

    def test_pricer_nativo_agrega_columnas_durante_branching(self):
        self.ruta.write_text(INSTANCIA_BRANCH, encoding="utf-8")
        profundidades = []
        pricerredcost_original = PricerPaneles.pricerredcost

        def registrar_profundidad(pricer):
            nodo = pricer.model.getCurrentNode()
            if nodo is not None:
                profundidades.append(nodo.getDepth())
            return pricerredcost_original(pricer)

        with patch.object(
            PricerPaneles, "pricerredcost", registrar_profundidad
        ), patch(
            "paneles._resolver_entero_detallado",
            side_effect=AssertionError(
                "el resolvedor nativo no debe lanzar un MIP separado"
            ),
        ):
            resultado = _resolver_gc_nativo_detallado(
                str(self.ruta), 5, False
            )

        self.assertEqual(resultado["estado"], "optimal")
        self.assertEqual(resultado["objetivo"], 58)
        self.assertEqual(resultado["restricciones"], 1)
        self.assertGreater(resultado["variables"], 1)
        self.assertTrue(resultado["pricing_cerrado"])
        self.assertGreater(max(profundidades, default=0), 0)

    def test_pricer_nativo_coincide_con_optimo_completo(self):
        resultado = _resolver_gc_nativo_detallado(str(self.ruta), 60, False)

        self.assertEqual(resultado["estado"], "optimal")
        self.assertEqual(resultado["objetivo"], 164)
        self.assertTrue(resultado["pricing_cerrado"])

    def test_pricer_nativo_devuelve_incumbente_si_corta_el_pricing(self):
        self.ruta.write_text(INSTANCIA_BRANCH, encoding="utf-8")
        with patch(
            "paneles._resolver_subproblema_pricing",
            return_value=(None, False),
        ):
            resultado = _resolver_gc_nativo_detallado(
                str(self.ruta), 5, False
            )

        self.assertIsNotNone(resultado["objetivo"])
        self.assertGreater(resultado["objetivo"], 0)
        self.assertFalse(resultado["pricing_cerrado"])
        self.assertNotEqual(resultado["estado"], "optimal")

    def test_presupuesto_agotado_no_inicia_una_resolucion_mip(self):
        objetivo, restricciones, variables = resolver_GC(
            str(self.ruta), 0, "primal", False
        )
        self.assertIsNone(objetivo)
        self.assertEqual(restricciones, 2)
        self.assertGreaterEqual(variables, 1)

    def test_sin_gc_reserva_tiempo_de_transformacion_y_exportacion(self):
        modelo = Mock()
        modelo.getNSols.return_value = 1
        modelo.getStatus.return_value = "optimal"
        modelo.getObjVal.return_value = 42
        modelo.getDualbound.return_value = 42
        variables = {indice: None for indice in range(50_000)}

        with patch("paneles._enumerar_patrones", return_value=([], True)), patch(
            "paneles._modelo_entero", return_value=(modelo, variables, True)
        ), patch("paneles.time.monotonic", side_effect=[0, 1, 1.1, 1.2, 1.3]):
            resultado = resolver_sin_gc(
                str(self.ruta),
                10,
                imprimir_archivo=True,
                carpeta_salida=self.directorio.name,
            )

        modelo.setParam.assert_any_call("limits/time", 4.25)
        modelo.optimize.assert_called_once_with()
        modelo.writeProblem.assert_called_once()
        modelo.writeBestSol.assert_called_once()
        self.assertEqual(resultado["estado"], "optimal")


if __name__ == "__main__":
    unittest.main()
