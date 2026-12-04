import unittest, os
from pathlib import Path
from paneles import leer_instancia, catalogo_inicial, generar_todos_los_patrones

ROOT=Path(__file__).parent

class TestPaneles(unittest.TestCase):
    def test_lectura(self):
        ins=leer_instancia(str(ROOT/'instancias'/'instancia_chica.txt'))
        self.assertEqual(ins.n,5); self.assertEqual(ins.m,3)
        self.assertEqual(len(ins.disenos),5)
        self.assertGreater(ins.gamma,0)

    def test_catalogo_solo_validos(self):
        path=str(ROOT/'instancias'/'instancia_chica.txt')
        ins=leer_instancia(path); cat=catalogo_inicial(path)
        self.assertTrue(cat)
        self.assertTrue(all(d.cumple_tradeoff(ins.gamma) for d in cat))

    def test_alpha_nuevo_y_k(self):
        ins=leer_instancia(str(ROOT/'instancias'/'instancia_chica.txt'))
        self.assertAlmostEqual(ins.alpha_nuevo[0],sum(ins.b)/len(ins.b)/ins.b[0])
        d=ins.diseno_nuevo(50,2,[10]*ins.m)
        self.assertAlmostEqual(d.k, (50/ins.c_bar)**1.2)
        self.assertTrue(all(isinstance(v,int) and v>=0 for v in d.a))

    def test_archivo_inexistente(self):
        with self.assertRaises(FileNotFoundError): leer_instancia('no_existe.txt')

    def test_patrones_tope(self):
        ins=leer_instancia(str(ROOT/'instancias'/'instancia_chica.txt'))
        with self.assertRaises(RuntimeError): list(generar_todos_los_patrones(ins,1000))

if __name__=='__main__': unittest.main()
