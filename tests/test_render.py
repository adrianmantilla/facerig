"""El pintor por software de ``herramientas/render_cara.py`` (sin Maya; Qt sin pantalla para el texto y el PNG)."""

import math
import os
import shutil
import struct
import sys
import tempfile
import unittest
import zlib

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    import numpy as np
except ImportError:  # el pintor necesita numpy (mayapy lo trae)
    raise unittest.SkipTest("sin numpy")

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "herramientas"))

import render_cara  # noqa: E402


def esfera(radio=1.0, centro=(0.0, 0.0, 0.0), n_lat=16, n_lon=24):
    """Esfera de quads (y triángulos en los polos) con las normales hacia fuera."""
    puntos = [(0.0, radio, 0.0)]
    for i in range(1, n_lat):
        a = math.pi * i / n_lat
        for j in range(n_lon):
            b = 2.0 * math.pi * j / n_lon
            puntos.append((radio * math.sin(a) * math.sin(b), radio * math.cos(a), radio * math.sin(a) * math.cos(b)))
    puntos.append((0.0, -radio, 0.0))
    caras = []
    anillo = lambda i, j: 1 + (i - 1) * n_lon + j % n_lon  # noqa: E731
    for j in range(n_lon):
        caras.append([0, anillo(1, j), anillo(1, j + 1)])
        caras.append([len(puntos) - 1, anillo(n_lat - 1, j + 1), anillo(n_lat - 1, j)])
    for i in range(1, n_lat - 1):
        for j in range(n_lon):
            caras.append([anillo(i, j), anillo(i + 1, j), anillo(i + 1, j + 1), anillo(i, j + 1)])
    return np.asarray(puntos) + np.asarray(centro), caras


def cubo(lado=1.0, centro=(0.0, 0.0, 0.0)):
    h = lado / 2.0
    puntos = [(x, y, z) for x in (-h, h) for y in (-h, h) for z in (-h, h)]
    caras = [[0, 1, 3, 2], [4, 6, 7, 5], [0, 4, 5, 1], [2, 3, 7, 6], [0, 2, 6, 4], [1, 5, 7, 3]]
    return np.asarray(puntos) + np.asarray(centro), caras


def cuadrado(z, lado=1.0, al_reves=False):
    h = lado / 2.0
    caras = [[0, 1, 2, 3]] if not al_reves else [[0, 3, 2, 1]]
    return np.array([(-h, -h, z), (h, -h, z), (h, h, z), (-h, h, z)]), caras


def es_fondo(pixel):
    return np.abs(pixel.astype(float) / 255.0 - np.asarray(render_cara.FONDO)).max() < 0.02


class Dibujar(unittest.TestCase):
    def test_esfera_y_cubo(self):
        pts, caras = esfera()
        img = render_cara.dibujar([{"puntos": pts, "caras": caras}], "frente", tam=160)
        self.assertEqual(img.shape, (160, 160, 3))
        self.assertEqual(img.dtype, np.uint8)
        self.assertFalse(es_fondo(img[80, 80]))      # la esfera, en el centro
        self.assertTrue(es_fondo(img[3, 3]))         # el fondo, en la esquina
        pts, caras = cubo()
        for vista in render_cara.VISTAS:
            img = render_cara.dibujar([{"puntos": pts, "caras": caras, "color": (0.2, 0.6, 0.9)}], vista, tam=96)
            self.assertEqual(img.shape, (96, 96, 3))
            self.assertFalse(es_fondo(img[48, 48]), vista)
        img = render_cara.dibujar([{"puntos": pts, "caras": np.array(caras)}], (30.0, 20.0), tam=64)  # (az, el)
        self.assertEqual(img.shape, (64, 64, 3))

    def test_lo_mas_cerca_tapa(self):
        """Dos cuadrados iguales, uno delante del otro: gana el de delante, se pinten en el orden que se pinten."""
        rojo = dict(zip(("puntos", "caras"), cuadrado(0.0)), color=(1.0, 0.0, 0.0))
        azul = dict(zip(("puntos", "caras"), cuadrado(1.0)), color=(0.0, 0.0, 1.0))
        for piezas in ([rojo, azul], [azul, rojo]):
            img = render_cara.dibujar(piezas, "frente", tam=64).astype(int)   # cámara en +Z: z = 1 está delante
            self.assertGreater(img[32, 32, 2], img[32, 32, 0] + 60)
            img = render_cara.dibujar(piezas, (180.0, 0.0), tam=64).astype(int)  # desde detrás: el rojo
            self.assertGreater(img[32, 32, 0], img[32, 32, 2] + 60)

    def test_las_dos_caras_iluminadas(self):
        """Una cara con la normal al revés no sale negra (se ilumina igual por los dos lados)."""
        bien = render_cara.dibujar([dict(zip(("puntos", "caras"), cuadrado(0.0)))], "frente", tam=48)
        reves = render_cara.dibujar([dict(zip(("puntos", "caras"), cuadrado(0.0, al_reves=True)))], "frente", tam=48)
        self.assertLess(np.abs(bien[24, 24].astype(int) - reves[24, 24].astype(int)).max(), 3)
        self.assertGreater(int(reves[24, 24].max()), 150)

    def test_colores_por_cara_y_valores(self):
        pts, caras = esfera()
        colores = [(0.0, 1.0, 0.0) if pts[c, 1].mean() > 0 else None for c in map(np.asarray, caras)]
        img = render_cara.dibujar([{"puntos": pts, "caras": caras, "caras_color": colores, "color": (1, 0, 0)}],
                                  "frente", tam=100).astype(int)
        self.assertGreater(img[30, 50, 1], img[30, 50, 0])   # arriba, verde
        self.assertGreater(img[70, 50, 0], img[70, 50, 1])   # abajo, el de la pieza (rojo)
        # valores de -1 a 1 (divergente): arriba rojo, abajo azul y el cero casi blanco (la barra de colores va
        # abajo a la izquierda y el título arriba a la izquierda: se mira por el centro)
        img = render_cara.dibujar([{"puntos": pts, "caras": caras, "valores": pts[:, 1]}], "frente", tam=300,
                                  leyenda="valores").astype(int)
        self.assertGreater(img[60, 150, 0], img[60, 150, 2] + 40)
        self.assertGreater(img[240, 150, 2], img[240, 150, 0] + 40)
        medio = img[150, 150]
        self.assertLess(medio.max() - medio.min(), 40)
        # pesos de 0 a 1 con lo que no llega a 0.005 en gris
        w = np.clip(pts[:, 1], 0.0, 1.0)
        img = render_cara.dibujar([{"puntos": pts, "caras": caras, "valores": w}], "frente", tam=300, rango=(0, 1),
                                  umbral_gris=0.005).astype(int)
        abajo = img[240, 150]
        self.assertLess(abajo.max() - abajo.min(), 12)          # gris
        self.assertGreater(img[25, 150, 0], img[25, 150, 2] + 40)  # cerca de 1: rojo

    def test_zonas_por_pixel(self):
        # iris y pupila como en un ojo: el coseno con +Z por punto y umbrales; el borde va por píxel, no por cara
        pts, caras = esfera(n_lat=24, n_lon=36)
        cos = pts[:, 2] / np.linalg.norm(pts, axis=1)
        tabla = [(math.cos(math.radians(40.0)), (0.0, 0.0, 1.0)), (math.cos(math.radians(15.0)), (0.0, 0.0, 0.0))]
        img = render_cara.dibujar([{"puntos": pts, "caras": caras, "color": (1, 1, 1), "zonas": (cos, tabla)}],
                                  "frente", tam=300, encuadre=((0.0, 0.0, 0.0), 2.5)).astype(int)
        radio = 300 / 2.5                                                         # la esfera, en píxeles
        self.assertLess(img[150, 150].max(), 40)                                  # pupila
        iris = img[150, int(150 + radio * math.sin(math.radians(28.0)))]
        self.assertGreater(iris[2], iris[0] + 60)                                 # iris (azul)
        blanco = img[150, int(150 - radio * math.sin(math.radians(60.0)))]       # del lado de la luz
        self.assertGreater(min(blanco), 120)                                      # blanco
        # el borde de la pupila es redondo: a 10° en horizontal y en diagonal, dentro; a 20°, fuera
        for ang in (0.0, 45.0):
            dx, dy = math.cos(math.radians(ang)), math.sin(math.radians(ang))
            r10, r20 = radio * math.sin(math.radians(10.0)), radio * math.sin(math.radians(20.0))
            self.assertLess(img[int(150 + dy * r10), int(150 + dx * r10)].max(), 40)
            self.assertGreater(img[int(150 + dy * r20), int(150 + dx * r20)].max(), 60)
        with self.assertRaises(ValueError):
            render_cara.dibujar([{"puntos": pts, "caras": caras, "zonas": (cos[:-1], tabla)}], "frente", tam=50)

    def test_alambre_y_guias(self):
        pts, caras = cubo()
        liso = render_cara.dibujar([{"puntos": pts, "caras": caras}], (30.0, 20.0), tam=120).astype(int)
        con = render_cara.dibujar([{"puntos": pts, "caras": caras}], (30.0, 20.0), tam=120, alambre=True).astype(int)
        oscuros = (con.sum(axis=2) < liso.sum(axis=2) - 90).sum()
        self.assertGreater(oscuros, 100)                       # las aristas se ven
        guias = {"L_ojo": (0.2, 0.2, 0.5), "C_nariz": (0.0, 0.0, 0.5), "R_ojo": (-0.2, 0.2, -0.5)}
        img = render_cara.dibujar([{"puntos": pts, "caras": caras}], "frente", tam=200, puntos=guias,
                                  leyenda="guías")
        self.assertGreater(np.abs(img.astype(int) - render_cara.dibujar(
            [{"puntos": pts, "caras": caras}], "frente", tam=200).astype(int)).sum(), 1000)

    def test_encuadre_por_guias(self):
        pts, caras = esfera(radio=10.0)
        guias = {"L_ojo": (3.0, 3.0, 8.0), "C_labio_sup": (0.0, -3.0, 9.0), "C_labio_inf": (0.0, -4.0, 9.0),
                 "L_comisura": (2.0, -3.5, 8.5), "C_menton": (0.0, -7.0, 7.0)}
        todo = render_cara.encuadre_de([{"puntos": pts, "caras": caras}], "frente")
        boca = render_cara.encuadre_de([{"puntos": pts, "caras": caras}], "frente", "boca", guias)
        self.assertLess(boca[1], todo[1] / 1.5)
        self.assertLess(boca[0][1], 0.0)
        with self.assertRaises(ValueError):
            render_cara.camara("de_lado")

    def test_caras_dadas_la_vuelta(self):
        pts, caras = cubo()
        movido = pts.copy()
        movido[[1, 3, 5, 7], 2] -= 2.0  # la cara de delante (z = +h) pasa por detrás de la de atrás:
        vueltas = render_cara.caras_dadas_la_vuelta(pts, movido, caras)  # se dan la vuelta los cuatro lados
        self.assertEqual(vueltas.tolist(), [True, True, True, True, False, False])
        self.assertFalse(render_cara.caras_dadas_la_vuelta(pts, pts * 2.0, caras).any())


class Guardar(unittest.TestCase):
    def setUp(self):
        self.carpeta = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.carpeta, ignore_errors=True)

    def _leer_png(self, ruta):
        with open(ruta, "rb") as f:
            datos = f.read()
        self.assertEqual(datos[:8], b"\x89PNG\r\n\x1a\n")
        ancho, alto = struct.unpack(">II", datos[16:24])
        return datos, ancho, alto

    def test_png_con_qt(self):
        from PySide6 import QtGui
        img = render_cara.dibujar([dict(zip(("puntos", "caras"), cubo()))], "tres_cuartos_L", tam=90,
                                  leyenda="cubo · prueba")
        ruta = render_cara.guardar_png(img, os.path.join(self.carpeta, "sub", "cubo.png"))
        _, ancho, alto = self._leer_png(ruta)
        self.assertEqual((ancho, alto), (90, 90))
        leida = QtGui.QImage(ruta)
        self.assertEqual((leida.width(), leida.height()), (90, 90))
        c = leida.pixelColor(45, 45)
        self.assertEqual((c.red(), c.green(), c.blue()), tuple(int(v) for v in img[45, 45]))

    def test_png_sin_qt(self):
        img = (np.arange(5 * 7 * 3) % 256).astype(np.uint8).reshape(5, 7, 3)
        ruta = os.path.join(self.carpeta, "zlib.png")
        render_cara._png_zlib(img, ruta)
        datos, ancho, alto = self._leer_png(ruta)
        self.assertEqual((ancho, alto), (7, 5))
        n = struct.unpack(">I", datos[33:37])[0]
        self.assertEqual(datos[37:41], b"IDAT")
        filas = np.frombuffer(zlib.decompress(datos[41:41 + n]), np.uint8).reshape(5, 7 * 3 + 1)
        self.assertTrue((filas[:, 0] == 0).all())
        self.assertTrue((filas[:, 1:].reshape(5, 7, 3) == img).all())

    def test_hoja_y_letras_de_pixeles(self):
        a = np.zeros((40, 60, 3), np.uint8)
        b = np.full((50, 30, 3), 200, np.uint8)
        h = render_cara.hoja([("a", a), ("b", b), ("c", a)], 2, os.path.join(self.carpeta, "hoja.png"), titulo="t")
        self.assertEqual(h.dtype, np.uint8)
        self.assertGreater(h.shape[1], 2 * 60)
        self.assertGreater(h.shape[0], 2 * 50)
        self.assertTrue(os.path.exists(os.path.join(self.carpeta, "hoja.png")))
        lienzo = render_cara._LienzoNumpy(np.zeros((30, 120, 3), np.uint8))
        lienzo.texto(2, 2, "L_ceja_med áé", 16)
        lienzo.disco(100, 15, 5, (1.0, 0.0, 0.0))
        dibujado = lienzo.imagen()
        self.assertGreater((dibujado[:, :90].max(axis=2) > 200).sum(), 40)
        self.assertGreater(dibujado[15, 100, 0], 200)


if __name__ == "__main__":
    unittest.main()
