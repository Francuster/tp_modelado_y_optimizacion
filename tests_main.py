import io
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

import main


class TestMain(unittest.TestCase):
    def test_lista_instancias_ordenadas(self):
        with tempfile.TemporaryDirectory() as carpeta:
            open(os.path.join(carpeta, "b.txt"), "w").close()
            open(os.path.join(carpeta, "a.txt"), "w").close()
            open(os.path.join(carpeta, "ignorado.lp"), "w").close()
            result = main.listar_instancias(carpeta)
        self.assertEqual(
            [os.path.basename(path) for path in result],
            ["a.txt", "b.txt"],
        )

    def test_ejecucion_muestra_resultado(self):
        salida = io.StringIO()
        with patch(
            "main.resolver_mejores_catalogos",
            return_value={
                "catalogos": [{
                    "modelos": [3, 5],
                    "cantidades": {3: 2, 5: 0},
                    "beneficio_total": 24,
                    "estado": "optimal",
                }],
                "ranking_completo": True,
                "resoluciones_optimas": True,
            },
        ):
            with redirect_stdout(salida):
                ok = main.ejecutar_run(
                    "Etapa 3 primal",
                    lambda path, segundos, **kwargs: {
                        "objetivo": 123,
                        "restricciones": 2,
                        "variables": 4,
                        "modelos_producidos": [
                            {
                                "indice": 3,
                                "cantidad": 2,
                                "beneficio_unitario": 12,
                                "beneficio_total": 24,
                                "recursos_unitarios": [4, 1],
                            }
                        ],
                        "modelos_catalogo": [
                            {
                                "indice": 3,
                                "cantidad": 2,
                                "beneficio_unitario": 12,
                                "beneficio_total": 24,
                                "recursos_unitarios": [4, 1],
                            },
                            {
                                "indice": 5,
                                "cantidad": 0,
                                "beneficio_unitario": 8,
                                "beneficio_total": 0,
                                "recursos_unitarios": [1, 2],
                            },
                        ],
                        "catalogo_modelos": [3, 5],
                        "catalogos_posibles": 3,
                        "recursos_disponibles": [10, 8],
                        "recursos_utilizados": [8, 2],
                        "recursos_no_utilizados": [2, 6],
                    },
                    "instancia.txt",
                    5,
                )
        texto = salida.getvalue()
        self.assertTrue(ok)
        self.assertIn("objetivo=123", texto)
        self.assertIn("restricciones=2", texto)
        self.assertIn("variables_mip=4", texto)
        self.assertIn(
            "Modelos en el catalogo generado=2; catalogos candidatos posibles=3",
            texto,
        )
        self.assertIn("Catalogos ordenados por beneficio", texto)
        self.assertIn(
            "Mejores candidatos de catalogo (cantidad de paneles por modelo):",
            texto,
        )
        self.assertIn("Modelo 3 (paneles)", texto)
        self.assertIn("Modelo 5 (paneles)", texto)
        self.assertIn("Beneficio total", texto)
        self.assertRegex(
            texto,
            r"\|\s*1\s*\|\s*2\s*\|\s*0\s*\|\s*24\s*\|",
        )
        self.assertNotIn("Insumos: unitario x cantidad = subtotal", texto)
        self.assertNotIn("r1: 4 x 2 = 8", texto)
        self.assertIn("Insumos utilizados por el mejor catalogo:", texto)
        self.assertIn("r1=8, r2=2", texto)
        self.assertIn("Insumos no utilizados:", texto)
        self.assertIn("r1=2, r2=6", texto)

    def test_tabla_catalogo_sin_modelos_elegibles(self):
        salida = io.StringIO()
        with redirect_stdout(salida):
            main.imprimir_tabla_catalogo([], [])
        self.assertIn(
            "No se genero ningun catalogo de modelos elegibles.",
            salida.getvalue(),
        )

    def test_ejecucion_reporta_error(self):
        salida = io.StringIO()

        def falla(path, segundos, **kwargs):
            raise ValueError("instancia invalida")

        with redirect_stdout(salida):
            ok = main.ejecutar_run(
                "Etapa 4 nativa",
                falla,
                "instancia.txt",
                5,
            )
        self.assertFalse(ok)
        self.assertIn("error", salida.getvalue())
        self.assertIn("instancia invalida", salida.getvalue())

    def test_evaluacion_modelos_muestra_cumplimiento_y_motivos(self):
        salida = io.StringIO()
        modelo = {
            "indice": 2,
            "beneficio": 12,
            "cota": 8,
            "recursos": (2, -1),
            "potencia": 2,
            "gamma": 0.05,
            "esfuerzo_recursos": 3.4,
            "aporte_potencia": 0.1,
            "esfuerzo_tecnico": 3.5,
            "requerimiento_tecnico": 9,
            "cumple": False,
            "motivos": [
                "consumo negativo de recursos: r2=-1",
                "trade-off tecnologico insuficiente (3.5000 < 9.0000)",
            ],
        }
        with redirect_stdout(salida):
            main.imprimir_evaluacion_modelos([modelo])
        texto = salida.getvalue()
        self.assertIn("Modelo 2: NO CUMPLE", texto)
        self.assertIn(
            "Trade-off: sum(alpha*a) + gamma*w = 3.4000 + 0.1000 "
            "(gamma=0.05 x w=2) = 3.5000 < k*c=9.0000",
            texto,
        )
        self.assertIn("consumo negativo de recursos: r2=-1", texto)

    def test_sin_instancias_devuelve_error(self):
        salida = io.StringIO()
        with patch("sys.argv", ["main.py", "--instancias", ".carpeta_inexistente"]):
            with redirect_stdout(salida):
                codigo = main.main()
        self.assertEqual(codigo, 1)
        self.assertIn("No se encontraron instancias", salida.getvalue())


if __name__ == "__main__":
    unittest.main()
