"""Párpados y ojos sin Maya: el factor del lagrimal y el alcance por la piel."""

import math
import unittest

import cara_malla
from facerig import pesos, plantillas, zonas


def _cara():
    m = cara_malla.cara()
    pos = cara_malla.guias()
    med = plantillas.medidas(pos)
    mapa = zonas.Mapa(m, cara_malla.ojos())
    return m, pos, med, mapa


def _cerca(m, x, y):
    return min(range(len(m.puntos)), key=lambda i: math.dist(m.puntos[i][:2], (x, y)))


class Lagrimal(unittest.TestCase):
    def test_perfil_sube_del_lagrimal_al_medio(self):
        m, pos, _, mapa = _cara()
        x_dentro, x_fuera, us, fs = pesos.perfil_lagrimal(m.puntos, mapa, "L", pos["L_ojo"])
        self.assertLess(abs(x_dentro), abs(x_fuera))
        self.assertEqual((us[0], fs[0]), (0.0, 0.0))
        self.assertEqual(us, sorted(us))
        self.assertTrue(all(b >= a - 1e-12 for a, b in zip(fs, fs[1:])))  # nunca baja hacia fuera
        self.assertTrue(all(f == 1.0 for u, f in zip(us, fs) if u >= 0.5))

    def test_factor_por_vertice(self):
        m, pos, _, mapa = _cara()
        f = pesos.factor_lagrimal(m.puntos, mapa, "L", pos["L_ojo"])
        self.assertEqual(len(f), len(m.puntos))
        self.assertTrue(all(0.0 <= v <= 1.0 for v in f))
        # de la esquina de dentro hacia la nariz no gira nada; del medio hacia fuera, todo
        self.assertEqual(f[_cerca(m, 1.0, 13.5)], 0.0)
        self.assertEqual(f[_cerca(m, 1.5, 14.0)], 0.0)
        self.assertEqual(f[_cerca(m, 2.8, 13.5)], 1.0)
        self.assertEqual(f[_cerca(m, 4.5, 13.0)], 1.0)
        # en medio, a medias y subiendo hacia fuera
        a, b = f[_cerca(m, 2.0, 13.5)], f[_cerca(m, 2.25, 13.5)]
        self.assertTrue(0.0 < a < b < 1.0)
        # el ojo de la derecha es el espejo
        g = pesos.factor_lagrimal(m.puntos, mapa, "R", pos["R_ojo"])
        self.assertAlmostEqual(g[_cerca(m, -2.0, 13.5)], a, places=6)

    def test_sin_borde_no_cambia_nada(self):
        m = cara_malla.cara(ojos_tapados=True)
        pos = cara_malla.guias()
        med = plantillas.medidas(pos)
        mapa = zonas.Mapa(m, cara_malla.ojos())
        self.assertIsNone(pesos.factor_lagrimal(m.puntos, mapa, "L", pos["L_ojo"]))
        con = pesos.calcular(m.puntos, pos, lados=zonas.Lados(m.puntos, pos, med, mapa))
        sin = pesos.calcular(m.puntos, pos, lados=zonas.Lados(m.puntos, pos, med))
        for k in (pesos.parpado("L", "sup"), pesos.parpado("L", "inf")):
            self.assertEqual(con[k], sin[k])


class AlcancePorLaPiel(unittest.TestCase):
    def test_pesos_de_los_parpados(self):
        m, pos, med, mapa = _cara()
        tabla = pesos.calcular(m.puntos, pos, lados=zonas.Lados(m.puntos, pos, med, mapa))
        r = pesos.radio_parpado(pos, "L")
        sup, inf = tabla[pesos.parpado("L", "sup")], tabla[pesos.parpado("L", "inf")]
        for i in range(len(m.puntos)):
            d = mapa.borde_ojo("L", i)
            if d is not None and pesos.ALCANCE_PARPADO[1] * r <= d < zonas.INF:
                self.assertEqual(sup[i] + inf[i], 0.0)  # la piel lejos del borde no va con el párpado
            if 0.0 < m.puntos[i][0] < 1.7 and abs(m.puntos[i][1] - 13.5) < 1.5:
                self.assertEqual(sup[i] + inf[i], 0.0)  # entre el lagrimal y la nariz, tampoco
            self.assertAlmostEqual(sum(t[i] for t in tabla.values()), 1.0, places=6)
        arriba, _, _ = mapa.ojos["L"]
        self.assertGreater(min(sup[v] for v in arriba if abs(m.puntos[v][0] - 2.8) < 0.5), 0.95)

    def test_el_alcance_solo_quita_lejos_del_borde(self):
        _, pos, med, _ = _cara()
        r = pesos.radio_parpado(pos, "L")
        e = pos["L_ojo"]
        p = (e[0], e[1] + 0.6 * r, e[2] + 0.9 * r)  # párpado de arriba, cerca del centro del ojo
        sin, _ = pesos.pesos_parpado(p, pos, med, "L", 1.0)
        self.assertGreater(sin, 0.5)
        # junto al borde (hasta ALCANCE_PARPADO[0]) pesa lo mismo; desde ALCANCE_PARPADO[1], nada
        junto, _ = pesos.pesos_parpado(p, pos, med, "L", 1.0, 0.1 * r)
        medio, _ = pesos.pesos_parpado(p, pos, med, "L", 1.0, 0.9 * r)
        lejos, _ = pesos.pesos_parpado(p, pos, med, "L", 1.0, pesos.ALCANCE_PARPADO[1] * r)
        self.assertAlmostEqual(junto, sin, places=9)
        self.assertLess(medio, sin)
        self.assertGreater(medio, 0.0)
        self.assertEqual(lejos, 0.0)


if __name__ == "__main__":
    unittest.main()
