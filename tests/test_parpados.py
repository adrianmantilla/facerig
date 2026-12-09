"""Párpados y ojos sin Maya: el factor del lagrimal, el alcance por la piel, el filo que se ve en la
autocomprobación, lo que cierran el ojo las formas (para el tope del cierre) y la piel que crece con el ojo
(tamano_ojo)."""

import math
import unittest

import cara_malla
from facerig import autocomprobar, pesos, plantillas, zonas


def _cara():
    m = cara_malla.cara()
    pos = cara_malla.guias()
    med = plantillas.medidas(pos)
    mapa = zonas.Mapa(m, cara_malla.ojos())
    return m, pos, med, mapa


def _cerca(m, x, y):
    return min(range(len(m.puntos)), key=lambda i: math.dist(m.puntos[i][:2], (x, y)))


def _girar(p, centro, grados):
    """Gira ``p`` alrededor del eje X que pasa por ``centro`` (positivo: hacia abajo por delante)."""
    a = math.radians(grados)
    y, z = p[1] - centro[1], p[2] - centro[2]
    return (p[0], y * math.cos(a) - z * math.sin(a) + centro[1], y * math.sin(a) + z * math.cos(a) + centro[2])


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


class FiloDelParpado(unittest.TestCase):
    def test_borde_escondido_detras_del_filo(self):
        """Si la piel de junto al borde de arriba queda más abajo que el propio borde (el borde va por dentro,
        detrás del filo), lo que cuenta es el filo: con el radio se ve que el párpado se pasa."""
        m, pos, _, mapa = _cara()
        centro = pos["L_ojo"]
        r = pesos.radio_parpado(pos, "L")
        arriba, _, _ = mapa.ojos["L"]
        filo = autocomprobar.filo_parpado(mapa, "L", r)
        self.assertTrue(set(arriba) <= set(filo[0]))
        borde = autocomprobar.medir_parpado(m.puntos, mapa, "L", centro)
        abierto = autocomprobar.medir_parpado(m.puntos, mapa, "L", centro, r)
        self.assertGreater(abierto, 5.0)
        self.assertLessEqual(abierto, borde + 1e-9)  # el filo nunca está más abierto que el borde
        # el párpado de arriba entero gira lo que mide abierto: los filos se tocan
        cerrado = list(m.puntos)
        for i in filo[0]:
            cerrado[i] = _girar(m.puntos[i], centro, abierto)
        self.assertAlmostEqual(autocomprobar.medir_parpado(cerrado, mapa, "L", centro, r), 0.0, delta=1e-6)
        # la piel de junto al borde (no el borde) baja 50° más: el borde no se entera, el filo sí
        bordes = set(arriba)
        for i in filo[0]:
            if i not in bordes:
                cerrado[i] = _girar(m.puntos[i], centro, abierto + 50.0)
        self.assertAlmostEqual(autocomprobar.medir_parpado(cerrado, mapa, "L", centro), borde - abierto, delta=1e-6)
        self.assertLess(autocomprobar.medir_parpado(cerrado, mapa, "L", centro, r), -10.0)


class CierreDeLasFormas(unittest.TestCase):
    def test_grados_que_cierra_una_forma(self):
        m, pos, _, mapa = _cara()
        centro = pos["L_ojo"]
        r = pesos.radio_parpado(pos, "L")
        arriba, abajo, _ = mapa.ojos["L"]
        filo = autocomprobar.filo_parpado(mapa, "L", r)

        def forma(vertices, grados):
            indices = sorted(set(vertices))
            girados = [_girar(m.puntos[i], centro, grados) for i in indices]
            return indices, [tuple(b - a for a, b in zip(m.puntos[i], q)) for i, q in zip(indices, girados)]

        def cierre(indices, deltas, lado="L"):
            return autocomprobar.cierre_forma(m.puntos, indices, deltas, mapa, lado, pos[lado + "_ojo"],
                                              pesos.radio_parpado(pos, lado))

        self.assertAlmostEqual(cierre(*forma(filo[1] + abajo, -10.0)), 10.0, places=6)  # sube el de abajo
        self.assertAlmostEqual(cierre(*forma(filo[0] + arriba, 5.0)), 5.0, places=6)  # baja el de arriba
        self.assertAlmostEqual(cierre(*forma(filo[0] + arriba, -5.0)), -5.0, places=6)  # lo abre
        self.assertAlmostEqual(cierre([], []), 0.0, places=9)
        # una forma del ojo L no cierra el R
        self.assertAlmostEqual(cierre(*forma(filo[1] + abajo, -10.0), lado="R"), 0.0, places=9)
        tapada = cara_malla.cara(ojos_tapados=True)  # sin borde del párpado
        sin_borde = zonas.Mapa(tapada, cara_malla.ojos())
        self.assertIsNone(autocomprobar.cierre_forma(tapada.puntos, [], [], sin_borde, "L", centro, r))


class TamanoOjo(unittest.TestCase):
    def test_la_piel_crece_sin_doblarse(self):
        _, pos, _, _ = _cara()
        e = pos["L_ojo"]
        r = pesos.radio_parpado(pos, "L")
        self.assertEqual(pesos.peso_tamano_ojo((e[0], e[1] + 0.9 * r, e[2]), pos, "L"), 1.0)
        self.assertEqual(pesos.peso_tamano_ojo((e[0], e[1], e[2] + pesos.TAMANO_OJO_ALCANCE[1] * r), pos, "L"), 0.0)
        for s in (0.5, 1.8, 1.99):
            for direccion in ((0, 1, 0), (0.6, 0.0, 0.8), (-0.6, -0.48, 0.64)):
                antes = 0.0
                for k in range(1, 400):
                    d = 0.01 * k * r
                    p = tuple(e[j] + d * direccion[j] for j in range(3))
                    nuevo = d * (1.0 + (s - 1.0) * pesos.peso_tamano_ojo(p, pos, "L"))
                    self.assertGreater(nuevo, antes)  # de dentro afuera, nada adelanta a nada
                    antes = nuevo

    def test_forma_al_doble(self):
        m, pos, _, _ = _cara()
        e = pos["L_ojo"]
        indices, deltas = pesos.tamano_ojo(m.puntos, pos, "L")
        self.assertTrue(indices)
        for i, d in zip(indices, deltas):
            w = pesos.peso_tamano_ojo(m.puntos[i], pos, "L")
            for k in range(3):
                self.assertAlmostEqual(d[k], w * (m.puntos[i][k] - e[k]), places=9)
        self.assertNotIn(_cerca(m, -2.8, 13.5), indices)  # el otro ojo no se mueve


if __name__ == "__main__":
    unittest.main()
