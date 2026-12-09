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


class Encoger(unittest.TestCase):
    """La componente que estrecha la boca hacia su eje (fruncir_U, fruncir_O, vis_O)."""

    def setUp(self):
        self.pos = sintetica.guias()
        self.med = plantillas.medidas(self.pos)

    def _fila(self, pos, encoger, n=241):
        """Una fila de puntos a la altura de las comisuras, de 3 medias bocas a un lado a 3 al otro."""
        izq = pos["L_comisura"]
        media = abs(izq[0])
        puntos = [(-3.0 * media + 6.0 * media * k / (n - 1), izq[1], izq[2]) for k in range(n)]
        salida = {}
        comp = formas.C("C:boca", (0.45, 0.35, 0.45), encoger=encoger)
        formas._componente(comp, "C", puntos, None, pos, plantillas.medidas(pos), salida)
        dx = [salida.get(i, [0.0, 0.0, 0.0])[0] for i in range(n)]
        return puntos, dx, media

    def test_la_comisura_entra_lo_pedido_y_nada_cruza(self):
        D = self.med["D"]
        puntos, dx, media = self._fila(self.pos, 0.2)
        k = min(0.2 * D / media, formas.ENCOGER_MAX)
        x = [p[0] + d for p, d in zip(puntos, dx)]
        self.assertTrue(all(b > a for a, b in zip(x, x[1:])))  # el orden en X no cambia: no se dobla
        comisura = min(range(len(puntos)), key=lambda i: abs(puntos[i][0] - media))
        self.assertAlmostEqual(dx[comisura], -k * puntos[comisura][0], places=6)
        self.assertTrue(all(abs(d) <= k * media + 1e-9 for d in dx))  # por fuera, nunca más que la comisura
        centro = len(puntos) // 2
        self.assertAlmostEqual(dx[centro], 0.0, places=9)
        for i in range(len(puntos)):  # simétrica
            self.assertAlmostEqual(dx[i], -dx[-1 - i], places=9)

    def test_boca_estrecha_con_tope(self):
        pos = dict(self.pos)
        for lado in ("L", "R"):
            x, y, z = pos[lado + "_comisura"]
            pos[lado + "_comisura"] = (x * 0.2, y, z)
        puntos, dx, media = self._fila(pos, 0.2)
        x = [p[0] + d for p, d in zip(puntos, dx)]
        self.assertTrue(all(b > a for a, b in zip(x, x[1:])))
        # la comisura entra como mucho hasta el 40 % del ancho
        self.assertGreaterEqual(min(dx), -formas.ENCOGER_MAX * media - 1e-9)

    def test_fruncir_lo_usa(self):
        for nombre in ("fruncir_U", "fruncir_O", "vis_O"):
            forma, _ = formas.buscar(nombre)
            self.assertTrue(any(c.encoger > 0.0 for c in forma.componentes), nombre)
            self.assertFalse(any(c.centro == "comisura" and c.delta[0] < 0.0 for c in forma.componentes), nombre)


if __name__ == "__main__":
    unittest.main()
