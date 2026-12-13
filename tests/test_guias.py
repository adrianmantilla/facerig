"""Pruebas de la detección de las guías sin Maya: orejas vistas de lado, lengua por cortes, abertura del ojo y
párpados y plantilla sugerida."""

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

    def test_sin_mallas_de_ojos(self):
        # sin ojos, la oreja se busca detrás del ojo que estimar pone por la caja de la cabeza
        ojo, r = plantillas.ojo_de_caja(sintetica.caja())
        pos, _ = plantillas.estimar({"caja": sintetica.caja()})
        self.assertEqual(pos["L_ojo"], ojo)
        o = plantillas.buscar_oreja(sintetica.rejilla_lateral(), D, self.x_min, ojo[2] - r)
        self.assertIsNotNone(o)
        self.assertAlmostEqual(o["punta"][1], sintetica.ALETA_Y[1], delta=0.2)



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


class Sugerencia(unittest.TestCase):
    # radio del ojo / D y abertura / D de las 8 cabezas de prueba (con su D real), medidos como en el panel (con
    # «Arreglar todo» antes); O1 y O5 son las mallas de N3 y N2
    CABEZAS = {"N1": (0.163, 0.302, "realista", False), "O2": (0.188, 0.320, "realista", True),
               "N2": (0.200, 0.360, "cartoon", False), "O5": (0.200, 0.360, "cartoon", False),
               "O3": (0.232, 0.360, "cartoon", False), "N3": (0.243, 0.389, "cartoon", False),
               "O4": (0.277, 0.429, "cartoon", False)}

    def test_las_ocho(self):
        for nombre, (r, a, plantilla, dudosa) in self.CABEZAS.items():
            s = plantillas.sugerir_plantilla(r * 10.0, a * 10.0, 10.0)
            self.assertEqual((s["plantilla"], s["dudosa"]), (plantilla, dudosa), nombre)
            self.assertAlmostEqual(s["r_D"], r)
            self.assertAlmostEqual(s["abertura_D"], a)

    def test_dudosa_solo_si_puede_cambiar(self):
        # la abertura queda junto al límite, pero el ojo es tan pequeño que es realista de todas formas
        self.assertFalse(plantillas.sugerir_plantilla(1.0, 3.3, 10.0)["dudosa"])
        self.assertTrue(plantillas.sugerir_plantilla(2.0, 3.3, 10.0)["dudosa"])

    def test_sin_datos(self):
        self.assertIsNone(plantillas.sugerir_plantilla(None, 3.0, 10.0))
        self.assertIsNone(plantillas.sugerir_plantilla(2.0, 3.0, 0.0))


try:
    from PySide6 import QtWidgets  # noqa: F401
    HAY_QT = True
except ImportError:  # python sin Qt: las pruebas del panel se saltan
    HAY_QT = False


@unittest.skipUnless(HAY_QT, "sin PySide6")
class PanelPlantilla(unittest.TestCase):
    """El panel con el controlador falso: la plantilla sugerida se enseña y, si es dudosa, se pregunta."""

    def setUp(self):
        import os
        import shutil
        import tempfile
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6 import QtWidgets
        self.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        from falsos import ControladorFalso
        from facerig.ajustes import Ajustes
        from facerig.panel import PanelFaceRig
        self.carpeta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.carpeta, True)
        ajustes = Ajustes(self.carpeta)
        ajustes["modo"] = "sencillo"
        self.c = ControladorFalso(ajustes, os.path.join(self.carpeta, "poses.json"))
        self.colocadas = []
        colocar = self.c.colocar_guias

        def colocar_y_sugerir(plantilla=None):
            self.colocadas.append(plantilla)
            if plantilla:
                self.c._datos.update(plantilla=plantilla, plantilla_elegida=True)
            self.c._datos["sugerencia"] = {"plantilla": "cartoon", "r_D": 0.188, "abertura_D": 0.329, "dudosa": True}
            return colocar(plantilla)
        self.c.colocar_guias = colocar_y_sugerir
        self.p = PanelFaceRig(self.c)
        self.preguntas = []
        self.p._pregunta = lambda *a, **k: self.preguntas.append(a) or True

    def tearDown(self):
        self.p.cerrar()
        self.p.close()
        self.p.deleteLater()

    def textos(self):
        from PySide6 import QtWidgets
        return [e.text() for e in self.p.findChildren(QtWidgets.QLabel)]

    def test_dudosa_pregunta_y_vuelve_a_colocar(self):
        self.p.boton_preparar.click()
        self.assertEqual(self.colocadas, [None, "cartoon"])   # sin elegir, la decide la cabeza; dudosa: se pregunta
        self.assertEqual(self.preguntas[0][:2], ("plantilla_dudosa_titulo", "plantilla_dudosa"))
        self.assertEqual(self.c.datos()["plantilla"], "cartoon")
        self.assertTrue(any("0.188" in x and "0.329" in x for x in self.textos()))

    def test_elegida_no_pregunta(self):
        self.p.selector_plantilla.botones["realista"].click()
        self.assertTrue(self.c.datos()["plantilla_elegida"])
        self.p.boton_preparar.click()
        self.assertEqual(self.colocadas, ["realista"])
        self.assertEqual(self.preguntas, [])


if __name__ == "__main__":
    unittest.main()
