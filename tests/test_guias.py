"""Pruebas de la detección de las guías sin Maya: orejas vistas de lado, lengua por cortes, abertura del ojo y
párpados."""

import math
import unittest

import sintetica
from facerig import plantillas

D = 5.0  # la de la cabeza sintética: ojo en y = 13,5 y boca en 8,5


class OrejaDeLado(unittest.TestCase):
    def setUp(self):
        self.x_min = 0.25 * 2 * sintetica.RX
        ojo, r = sintetica.rasgos()["ojos"]["L"]
        self.z_max = ojo[2] - r

    def buscar(self, **kw):
        return plantillas.buscar_oreja(sintetica.rejilla_lateral(**kw), D, self.x_min, self.z_max)

    def test_aleta(self):
        o = self.buscar()
        paso = 0.2
        # la punta, en lo alto de la aleta (y no en el cráneo de encima, que es más ancho)
        self.assertAlmostEqual(o["punta"][1], sintetica.ALETA_Y[1], delta=paso)
        self.assertGreater(o["punta"][0], sintetica.x_craneo(*o["punta"][1:]) + sintetica.HUECO)
        # lo de abajo llega al lóbulo pegado (a menos de OREJA_PEGADA de la aleta)
        self.assertAlmostEqual(o["baja"][1], sintetica.LOBULO_Y[0], delta=paso)
        # de delante a detrás, la aleta
        self.assertAlmostEqual(o["delante"], sintetica.ALETA_Z[1], delta=paso)
        self.assertAlmostEqual(o["detras"], sintetica.ALETA_Z[0], delta=paso)
        # la raíz, a media altura, en el medio y en el cráneo de detrás de la aleta
        x, y, z = o["raiz"]
        self.assertTrue(o["baja"][1] < y < o["punta"][1])
        self.assertAlmostEqual(z, sum(sintetica.ALETA_Z) / 2.0, delta=paso)
        # en la base de la oreja: OREJA_BASE por fuera del cráneo de detrás de la aleta
        self.assertAlmostEqual(x - sintetica.x_craneo(y, z), plantillas.OREJA_BASE * D, delta=0.02 * D)

    def test_pegada_por_el_contorno(self):
        o = self.buscar(pegada=True)  # sin hueco detrás: sale del contorno de la cabeza de cada altura
        self.assertIsNotNone(o)
        self.assertAlmostEqual(o["punta"][1], sintetica.ALETA_Y[1], delta=0.2)
        x, y, z = o["raiz"]
        self.assertTrue(o["baja"][1] < y < o["punta"][1])
        self.assertAlmostEqual(x - sintetica.x_craneo(y, z), plantillas.OREJA_BASE * D, delta=0.02 * D)

    def test_sin_oreja(self):
        self.assertIsNone(self.buscar(oreja=False))

    def test_la_cara_no_cuenta(self):
        # una «aleta» delante (párpados, labios, nariz cortan dos veces) queda fuera con z_max
        rejilla = sintetica.rejilla_lateral(oreja=False)
        for i, y in enumerate(rejilla["y"]):
            for j, z in enumerate(rejilla["z"]):
                x = sintetica.x_craneo(y, z)
                if x and 11.0 <= y <= 13.0 and z > self.z_max - 0.1:
                    rejilla["x"][i][j] = [x + 0.6, x + 0.4, x, -x]
        self.assertIsNone(plantillas.buscar_oreja(rejilla, D, 0.0, self.z_max - 0.1))



def _lengua():
    """Lengua de prueba: cortes elípticos que bajan y se afinan hacia la punta (z = 10)."""
    pts = []
    for k in range(41):
        z = 10.0 * k / 40
        yc, alto = 5.0 - 0.15 * z, 1.0 - 0.06 * z
        for a in range(16):
            t = 2 * math.pi * a / 16
            pts.append((1.0 * math.cos(t), yc + alto * math.sin(t), z))
    return pts


class Lengua(unittest.TestCase):
    def test_por_cortes(self):
        raiz, punta = plantillas.lengua_por_cortes(_lengua())
        self.assertAlmostEqual(raiz[2], 1.2)
        self.assertAlmostEqual(punta[2], 9.4)
        self.assertAlmostEqual(raiz[1], 5.0 - 0.15 * 1.2, delta=0.1)
        self.assertAlmostEqual(punta[1], 5.0 - 0.15 * 9.4, delta=0.1)   # en el medio del corte
        self.assertEqual(raiz[0], 0.0)

    def test_estimar_usa_los_cortes(self):
        r = sintetica.rasgos()
        pts = _lengua()
        r["lengua"] = (tuple(min(p[k] for p in pts) for k in range(3)), tuple(max(p[k] for p in pts) for k in range(3)))
        caja, exactas = plantillas.estimar(r)
        r["lengua_puntos"] = pts
        cortes, _ = plantillas.estimar(r)
        y_caja = (r["lengua"][0][1] + r["lengua"][1][1]) / 2.0
        self.assertAlmostEqual(caja["C_lengua_punta"][1], y_caja)          # sin los puntos, el centro de la caja
        self.assertLess(cortes["C_lengua_punta"][1], y_caja - 0.5)           # con ellos, dentro de la punta
        self.assertIn("C_lengua_punta", exactas)

    def test_sin_puntos(self):
        self.assertIsNone(plantillas.lengua_por_cortes([]))


def _rejilla_ojo(ancho=1.1, alto=0.6, n=61, r=1.0):
    """Ojo de radio ``r`` en el origen visto de frente; se ve en una almendra de semiejes ``ancho`` y ``alto``.
    Fuera de ella, la piel en z = 1."""
    xs = [-1.5 * r + 3.0 * r * j / (n - 1) for j in range(n)]
    ys = [-1.5 * r + 3.0 * r * i / (n - 1) for i in range(n)]
    vis = [[(x / ancho) ** 2 + (y / alto) ** 2 < 1.0 for x in xs] for y in ys]
    zp = [[None if v else 1.0 for v in fila] for fila in vis]
    return {"x": xs, "y": ys, "visible": vis, "z_piel": zp}


class Abertura(unittest.TestCase):
    def test_ancho_y_bordes(self):
        a = plantillas.abertura_ojo(_rejilla_ojo())
        celda = 0.05  # 3 radios en 60 celdas: lo que se ve, de centro a centro de celda
        self.assertAlmostEqual(a["ancho"], 2.2, delta=2 * celda + 1e-9)
        arriba, abajo, z_arriba, z_abajo = a["columnas"][30]   # la columna del centro
        self.assertAlmostEqual(arriba, 0.6, delta=celda + 1e-9)
        self.assertAlmostEqual(abajo, -0.6, delta=celda + 1e-9)
        self.assertEqual((z_arriba, z_abajo), (1.0, 1.0))
        cerrado = _rejilla_ojo()
        cerrado["visible"] = [[False] * len(fila) for fila in cerrado["visible"]]  # párpados cerrados: no se ve
        self.assertIsNone(plantillas.abertura_ojo(cerrado))

    def test_parpados(self):
        a = plantillas.abertura_ojo(_rejilla_ojo())
        bien = {"sup": (0.05, 0.62, 0.9), "inf": (0.0, -0.58, 0.9)}
        self.assertTrue(plantillas.parpados_cuadran(bien, a, 1.0))
        # un bucle que no es el borde que se ve (la cuenca, más arriba): no cuadra
        self.assertFalse(plantillas.parpados_cuadran({"sup": (0.0, 0.9, 0.5), "inf": bien["inf"]}, a, 1.0))
        p = plantillas.parpados_de_abertura(a, (0.0, 0.0, 0.0))
        self.assertAlmostEqual(p["sup"][1], 0.6, delta=0.05 + 1e-9)
        self.assertAlmostEqual(p["inf"][1], -0.6, delta=0.05 + 1e-9)
        self.assertEqual(p["sup"][2], 1.0)   # en la piel del borde del párpado
        self.assertIsNone(plantillas.parpados_de_abertura(None, (0.0, 0.0, 0.0)))


if __name__ == "__main__":
    unittest.main()
