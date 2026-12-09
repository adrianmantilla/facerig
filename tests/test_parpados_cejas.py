"""Párpados y cejas sin Maya (segunda ronda): las hojas que cuelgan de una línea de la piel (el filo del párpado
de las mallas generadas, pegado con caras sobrantes y al revés) y no tapar caminos de borde que no vuelven al
principio."""

import math
import unittest

from facerig import reparar


def _esfera(n_lat=12, n_lon=16, radio=10.0):
    """Esfera de quads (triángulos en los polos), con las caras hacia fuera."""
    pts = [(0.0, radio, 0.0)]
    for i in range(1, n_lat):
        a = math.pi * i / n_lat
        for j in range(n_lon):
            b = 2 * math.pi * j / n_lon
            pts.append((radio * math.sin(a) * math.sin(b), radio * math.cos(a), radio * math.sin(a) * math.cos(b)))
    pts.append((0.0, -radio, 0.0))
    sur = len(pts) - 1

    def v(i, j):
        return 1 + (i - 1) * n_lon + j % n_lon

    caras = [[0, v(1, j), v(1, j + 1)] for j in range(n_lon)]
    for i in range(1, n_lat - 1):
        for j in range(n_lon):
            caras.append([v(i, j), v(i + 1, j), v(i + 1, j + 1), v(i, j + 1)])
    caras += [[v(n_lat - 1, j), sur, v(n_lat - 1, j + 1)] for j in range(n_lon)]
    return pts, caras, v


def _con_hoja(filas=2, tramo=(2, 7), lejos=6.0):
    """Esfera con una hoja de ``filas`` filas de quads grandes colgada de un tramo del paralelo 6 (como el filo del
    párpado de O2: cada arista de la línea con tres caras, la de la hoja en el mismo sentido que una de la esfera).
    Devuelve la malla, cuántas caras tiene la esfera y las caras de la hoja."""
    pts, caras, v = _esfera()
    n_esfera = len(caras)
    m = reparar.Malla(pts, caras)
    fila = [v(6, j) for j in range(tramo[0], tramo[1] + 1)]
    hoja = []
    for k in range(filas):
        nueva = []
        for w in fila:
            p = m.puntos[w]
            largo = math.sqrt(sum(c * c for c in p))
            nueva.append(m.anadir_punto(tuple(c * (1.0 + lejos * (k + 1) / largo) for c in p)))
        for j in range(len(fila) - 1):
            hoja.append(m.anadir_cara([fila[j], nueva[j], nueva[j + 1], fila[j + 1]]))
        fila = nueva
    return m, n_esfera, hoja


class HojasColgadas(unittest.TestCase):
    def test_encuentra_la_hoja_entera(self):
        m, n_esfera, hoja = _con_hoja()
        self.assertEqual(len(reparar.no_manifold(m)), 5)
        self.assertEqual(reparar.hojas_colgadas(m), hoja)
        self.assertEqual(reparar.caras_sobrantes(m), hoja)

    def test_sin_la_hoja_cara_a_cara_quitaria_la_piel(self):
        # las caras de la hoja son más grandes que las de la esfera: cara a cara (por área) se irían las de la
        # esfera junto a la línea, y quedarían agujeros con la hoja pegada
        m, n_esfera, hoja = _con_hoja()
        areas_hoja = [reparar._area(m, m.caras[f]) for f in hoja[:5]]
        linea = {f for e in reparar.no_manifold(m) for f in reparar.aristas(m)[e] if f < n_esfera}
        self.assertGreater(min(areas_hoja), max(reparar._area(m, m.caras[f]) for f in linea))

    def test_arreglar_deja_la_esfera_cerrada(self):
        m, n_esfera, hoja = _con_hoja()
        quitadas, tapados, separados, arrugas, solapas = reparar.arreglar_agujeros(m)
        self.assertEqual((quitadas, tapados, separados), (len(hoja), 0, 0))
        self.assertEqual(len(m.caras), n_esfera)
        self.assertEqual(reparar.no_manifold(m), [])
        self.assertEqual(reparar.ciclos_borde(m), [])

    def test_una_aleta_suelta_tambien(self):
        # una sola cara pegada a una arista (lo de siempre): es una hoja de una cara
        pts, caras, v = _esfera()
        m = reparar.Malla(pts, caras)
        a, b = m.caras[40][0], m.caras[40][1]
        m.anadir_cara([a, b, m.anadir_punto((0.0, 0.0, 0.0))])
        self.assertEqual(reparar.hojas_colgadas(m), [len(caras)])

    def test_hoja_grande_no(self):
        # la mitad de la malla no es una hoja: la decide caras_sobrantes cara a cara
        m, n_esfera, hoja = _con_hoja(filas=2)
        self.assertEqual(reparar.hojas_colgadas(m, maximo=0.0), hoja)  # HOJA_MIN_CARAS manda
        reparar_min = reparar.HOJA_MIN_CARAS
        try:
            reparar.HOJA_MIN_CARAS = 5
            self.assertEqual(reparar.hojas_colgadas(m, maximo=0.0), [])
        finally:
            reparar.HOJA_MIN_CARAS = reparar_min

    def test_si_al_quitarla_queda_mal_orientada_no(self):
        # la hoja en el sentido contrario: sin ella, las dos caras de la esfera siguen bien, pero si una cara de
        # la esfera estuviera al revés, quitar la hoja no arregla esa arista y no es una hoja
        m, n_esfera, hoja = _con_hoja()
        e = reparar.no_manifold(m)[0]
        f = next(f for f in reparar.aristas(m)[e] if f < n_esfera)
        m.caras[f] = m.caras[f][::-1]
        self.assertEqual(reparar.hojas_colgadas(m), [])


class CaminosAbiertos(unittest.TestCase):
    def _rejilla(self, n=10, al_reves=False):
        """Rejilla de n×n quads con un agujero de 2×2 en el centro; con ``al_reves``, la mitad x < centro tiene las
        caras al revés (el borde del agujero cambia de sentido a mitad de camino)."""
        pts = [(float(x), float(y), 0.0) for y in range(n + 1) for x in range(n + 1)]
        caras = []
        for y in range(n):
            for x in range(n):
                if n // 2 - 1 <= x <= n // 2 and n // 2 - 1 <= y <= n // 2:
                    continue
                c = [y * (n + 1) + x, y * (n + 1) + x + 1, (y + 1) * (n + 1) + x + 1, (y + 1) * (n + 1) + x]
                caras.append(c[::-1] if al_reves and x < n // 2 else c)
        return reparar.Malla(pts, caras)

    def test_ciclos_cerrados(self):
        m = self._rejilla()
        ec = reparar.aristas(m, m.piel)
        ciclos = reparar.ciclos_borde(m, m.piel)
        self.assertEqual(sorted(len(c) for c in ciclos), [8, 40])
        self.assertTrue(all(reparar.cerrado(ec, c) for c in ciclos))

    def test_caminos_que_no_vuelven(self):
        m = self._rejilla(al_reves=True)
        ec = reparar.aristas(m, m.piel)
        ciclos = reparar.ciclos_borde(m, m.piel)
        self.assertTrue(ciclos)
        self.assertFalse(any(reparar.cerrado(ec, c) for c in ciclos))


if __name__ == "__main__":
    unittest.main()
