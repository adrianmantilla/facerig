"""Pruebas de las formas de partida sin Maya: dientes, boca que se encoge, normales suavizadas, cerrar los labios
y peso de las formas con varios conductores."""

import math
import unittest

import sintetica
from facerig import formas, plantillas


class Dientes(unittest.TestCase):
    """``Dientes.falta``: cuánto hay que adelantar un punto para que no se meta en los dientes."""

    def setUp(self):
        # dientes planos en z = 0 (D = 1)
        self.dientes = formas.Dientes([(x * 0.01, y * 0.01, 0.0) for x in range(-50, 51) for y in range(-20, 21)],
                                      1.0)
        self.margen = formas.MARGEN_DIENTES

    def test_lo_de_delante_se_queda_a_un_margen(self):
        # a 0,3 por delante, la forma lo mete 0,5: acaba a un margen por delante
        self.assertAlmostEqual(self.dientes.falta((0.0, 0.0, 0.3), (0.0, 0.0, -0.5)), self.margen + 0.2)
        # si no llega a los dientes, nada
        self.assertEqual(self.dientes.falta((0.0, 0.0, 0.3), (0.0, 0.0, -0.1)), 0.0)

    def test_lo_pegado_conserva_su_hueco(self):
        # a 0,01 (menos que el margen): se queda a 0,01, no se aparta más
        self.assertAlmostEqual(self.dientes.falta((0.0, 0.0, 0.01), (0.0, 0.0, -0.1)), 0.1)
        # quieto no se mueve aunque esté más cerca que el margen
        self.assertEqual(self.dientes.falta((0.0, 0.0, 0.01), (0.0, 0.0, 0.0)), 0.0)

    def test_nunca_mas_de_lo_que_la_forma_lo_mueve(self):
        # ya estaba algo metido (menos que el margen): sale hasta lo de delante de los dientes, pero nunca más
        # de lo que la forma lo mueve
        self.assertAlmostEqual(self.dientes.falta((0.0, 0.0, -0.02), (0.0, 0.0, -0.01)), 0.01)
        self.assertAlmostEqual(self.dientes.falta((0.0, 0.0, -0.02), (0.05, 0.0, 0.0)), 0.02)
        self.assertAlmostEqual(self.dientes.falta((0.0, 0.0, -0.02), (0.005, 0.0, 0.0)), 0.005)

    def test_lo_de_detras_y_lo_que_no_tiene_dientes_delante_no_cuenta(self):
        self.assertEqual(self.dientes.falta((0.0, 0.0, -0.1), (0.0, 0.0, -0.1)), 0.0)  # el saco de la boca
        self.assertEqual(self.dientes.falta((2.0, 0.0, 0.3), (0.0, 0.0, -0.5)), 0.0)

    def test_apartar_suaviza_alrededor(self):
        puntos = [(0.0, 0.0, 0.1), (0.05, 0.0, 0.1), (0.3, 0.0, 0.1)]
        salida = {0: [0.0, 0.0, -0.2], 1: [0.0, 0.0, 0.0], 2: [0.0, 0.0, 0.0]}
        self.dientes.apartar(salida, puntos)
        self.assertAlmostEqual(0.1 + salida[0][2], self.margen)
        self.assertGreater(salida[1][2], 0.0)  # el vecino, algo
        self.assertLess(salida[1][2], 0.14)
        self.assertEqual(salida[2][2], 0.0)  # lejos, nada


if __name__ == "__main__":
    unittest.main()
