"""Medidas de deformación de herramientas/medir_deformaciones.py sobre mallas diminutas (sin Maya)."""

import math
import os
import sys
import unittest

try:
    import numpy as np
except ImportError:  # herramientas de medida: solo para desarrollar, con numpy (Maya 2027)
    raise unittest.SkipTest("sin numpy")

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "herramientas"))

import cara_malla  # noqa: E402
import medir_deformaciones as md  # noqa: E402
from facerig import plantillas, zonas  # noqa: E402


def rejilla(nx=6, ny=6, paso=1.0):
    """Malla plana de quads en Z = 0: (puntos, caras)."""
    puntos = [(i * paso, j * paso, 0.0) for j in range(ny) for i in range(nx)]
    caras = []
    for j in range(ny - 1):
        for i in range(nx - 1):
            a = j * nx + i
            caras.append([a, a + 1, a + nx + 1, a + nx])
    return np.array(puntos), caras


def esfera(radio=1.0, n_lat=24, n_lon=48):
    """Esfera de quads (con triángulos en los polos) alrededor del origen."""
    puntos = [(0.0, 0.0, radio)]
    for i in range(1, n_lat):
        a = math.pi * i / n_lat
        for j in range(n_lon):
            b = 2 * math.pi * j / n_lon
            puntos.append((radio * math.sin(a) * math.cos(b), radio * math.sin(a) * math.sin(b), radio * math.cos(a)))
    puntos.append((0.0, 0.0, -radio))
    sur = len(puntos) - 1
    caras = []
    for j in range(n_lon):
        caras.append([0, 1 + j, 1 + (j + 1) % n_lon])
    for i in range(n_lat - 2):
        for j in range(n_lon):
            a, b = 1 + i * n_lon + j, 1 + i * n_lon + (j + 1) % n_lon
            caras.append([a, a + n_lon, b + n_lon, b])
    base = 1 + (n_lat - 2) * n_lon
    for j in range(n_lon):
        caras.append([base + j, sur, base + (j + 1) % n_lon])
    return np.array(puntos), caras


class Topologia(unittest.TestCase):
    def test_aristas_bordes_y_vecinos(self):
        P, caras = rejilla(3, 2)  # dos quads en fila
        topo = md.Topologia(caras, [True, True], len(P))
        self.assertEqual(len(topo.aristas), 7)
        self.assertEqual(len(topo.interiores), 1)  # la del medio
        self.assertTrue(topo.borde.all())
        self.assertEqual(topo.grado.tolist(), [2, 3, 2, 2, 3, 2])

    def test_caras_de_dentro_no_cuentan(self):
        P, caras = rejilla(3, 2)
        topo = md.Topologia(caras, [True, False], len(P))
        self.assertEqual(len(topo.aristas), 4)
        self.assertFalse(topo.en_piel[2] or topo.en_piel[5])


class Estiramiento(unittest.TestCase):
    def test_tira_estirada(self):
        P, caras = rejilla(5, 2)
        topo = md.Topologia(caras, [True] * len(caras), len(P))
        Q = P * np.array([2.0, 1.0, 1.0])
        r = md.estiramiento(P, Q, topo.aristas)
        horizontales = P[topo.aristas[:, 0], 1] == P[topo.aristas[:, 1], 1]
        np.testing.assert_allclose(r[horizontales], 2.0)
        np.testing.assert_allclose(r[~horizontales], 1.0)
        esc = md.Escena(caras, [True] * len(caras), P, 1.0, [0] * len(P))
        m = md.medir_pose(esc, Q)
        self.assertEqual(m["estiramiento"]["n_largas"], int(horizontales.sum()))
        self.assertAlmostEqual(m["estiramiento"]["max"], 2.0)
        self.assertAlmostEqual(m["area_pct"], 100.0)
        self.assertEqual(m["vueltas"]["n"], 0)
        # un estiramiento uniforme es afín: no hace picos
        self.assertLess(m["picos"]["max"], 1e-6)


class Vueltas(unittest.TestCase):
    def test_triangulo_dado_la_vuelta(self):
        P = np.array([(0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0)])
        topo = md.Topologia([[0, 1, 2]], [True], 3)
        Q = P.copy()
        Q[2] = (0.0, -1.0, 0.0)
        N0, N1 = md.normales_caras(P, topo), md.normales_caras(Q, topo)
        self.assertAlmostEqual(md.areas_caras(N0)[0], 0.5)
        self.assertAlmostEqual(md.giros(N0, N1, topo.indices)[0], 180.0)
        self.assertAlmostEqual(md.giros(N0, N0, topo.indices)[0], 0.0)
        esc = md.Escena([[0, 1, 2]], [True], P, 1.0, [0, 0, 0])
        m = md.medir_pose(esc, Q)
        self.assertEqual(m["vueltas"]["n"], 1)
        self.assertEqual(m["vueltas"]["n_100"], 1)
        self.assertAlmostEqual(m["vueltas"]["area_pct"], 100.0)
        self.assertGreater(m["nota"], 900.0)

    def test_pliegue(self):
        # dos triángulos en un plano; el segundo se dobla sobre el primero (150°)
        P = np.array([(0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (0.5, 1.0, 0.0), (0.5, -1.0, 0.0)])
        caras = [[0, 1, 2], [1, 0, 3]]
        topo = md.Topologia(caras, [True, True], 4)
        Q = P.copy()
        a = math.radians(150.0)
        Q[3] = (0.5, -math.cos(a), math.sin(a))
        malas, angulo = md.dobleces(md.normales_caras(P, topo), md.normales_caras(Q, topo), topo)
        self.assertEqual(len(malas), 1)
        self.assertAlmostEqual(angulo[0], 150.0, places=4)
        # doblado solo 60°: no es un pliegue
        Q[3] = (0.5, -math.cos(math.radians(60.0)), math.sin(math.radians(60.0)))
        malas, _ = md.dobleces(md.normales_caras(P, topo), md.normales_caras(Q, topo), topo)
        self.assertEqual(len(malas), 0)


class Picos(unittest.TestCase):
    def setUp(self):
        self.P, self.caras = rejilla(7, 7)
        self.topo = md.Topologia(self.caras, [True] * len(self.caras), len(self.P))

    def test_giro_y_escala_no_son_picos(self):
        a = math.radians(25.0)
        rot = np.array([[1, 0, 0], [0, math.cos(a), -math.sin(a)], [0, math.sin(a), math.cos(a)]])
        Q = (self.P - 3.0) @ rot.T * 1.3 + np.array([0.2, -0.4, 1.0])
        pk = md.picos(self.P, Q, self.topo)
        self.assertLess(pk.max(), 1e-9)  # también en el borde, donde la media de los vecinos no sirve

    def test_bulto(self):
        Q = self.P.copy()
        centro = 3 * 7 + 3
        Q[centro, 2] = 0.5  # medio largo de arista hacia arriba
        pk = md.picos(self.P, Q, self.topo)
        self.assertAlmostEqual(pk[centro], 0.5, places=6)
        self.assertEqual(int(np.argmax(pk)), centro)
        lejos = [v for v in range(len(self.P)) if np.abs(self.P[v] - self.P[centro]).max() > 1.5]
        self.assertLess(pk[lejos].max(), 1e-9)
        esc = md.Escena(self.caras, [True] * len(self.caras), self.P, 1.0, [0] * len(self.P))
        m = md.medir_pose(esc, Q)
        self.assertEqual(m["picos"]["n"], 1)
        self.assertEqual(m["picos"]["peores"][0]["v"], centro)

    def test_pliegue_de_rejilla(self):
        # la mitad de la rejilla sube en rampa (pendiente 0,5): en la línea del pliegue hay picos de ~0,25
        Q = self.P.copy()
        Q[:, 2] = np.maximum(self.P[:, 0] - 3.0, 0.0) * 0.5
        pk = md.picos(self.P, Q, self.topo)
        en_linea = np.abs(self.P[:, 0] - 3.0) < 1e-9
        self.assertGreater(pk[en_linea & (self.P[:, 1] > 0.5) & (self.P[:, 1] < 5.5)].min(), 0.1)
        self.assertLess(pk[np.abs(self.P[:, 0] - 3.0) > 1.5].max(), 1e-9)


class Penetraciones(unittest.TestCase):
    def test_ojo(self):
        V, caras = esfera(1.0)
        T = md.triangulos(caras)
        P = np.array([(0.0, 0.0, 1.05), (0.0, 0.0, 0.9), (0.6, 0.0, 0.6), (3.0, 0.0, 0.0)])
        h = md.hondura_ojo(P, np.arange(4), (0.0, 0.0, 0.0), V, T, radio_max=1.0)
        self.assertEqual(h[0], 0.0)  # más lejos que lo más lejano del ojo: ni se mira
        self.assertAlmostEqual(h[1], 0.1, places=2)
        self.assertGreater(h[2], 0.1)  # a 0,85 del centro
        self.assertEqual(h[3], 0.0)
        # la córnea abombada cuenta: delante, el ojo llega a 1,1
        V2 = V.copy()
        delante = V2[:, 2] > 0.8
        V2[delante] *= 1.1
        h2 = md.hondura_ojo(np.array([(0.0, 0.0, 1.05)]), np.arange(1), (0.0, 0.0, 0.0), V2, T, radio_max=1.2)
        self.assertAlmostEqual(h2[0], 0.05, places=2)
        # fuera (por delante de la córnea) da negativo
        h3 = md.hondura_ojo(np.array([(0.0, 0.0, 1.15)]), np.arange(1), (0.0, 0.0, 0.0), V2, T, radio_max=1.2)
        self.assertAlmostEqual(h3[0], -0.05, places=2)

    def test_dientes(self):
        # «dientes»: un plano en Z = 0 de -1 a 1 (en quads partidos en triángulos)
        V, caras = rejilla(11, 11, paso=0.2)
        V = V - np.array([1.0, 1.0, 0.0])
        T = md.triangulos(caras)
        P = np.array([(0.0, 0.0, 0.2), (0.5, 0.5, -0.05), (3.0, 0.0, -1.0), (0.93, -0.37, -0.3)])
        h = md.hondura_dientes(P, np.arange(4), V, T)
        self.assertEqual(h[0], 0.0)  # delante
        self.assertAlmostEqual(h[1], 0.05)
        self.assertEqual(h[2], 0.0)  # ahí no hay dientes
        self.assertAlmostEqual(h[3], 0.3)
        # el orden por zonas y los grupos no cambian nada
        orden = md.orden_espacial(P, 0.5)
        np.testing.assert_allclose(md.hondura_dientes(P, orden, V, T, bloque=1), h[orden])

    def test_detras_de_los_dientes(self):
        xs = np.linspace(-1.0, 1.0, 21)
        dientes = np.array([(x, y, 0.0) for x in xs for y in xs])
        P = np.array([(0.0, 0.0, 0.3), (0.0, 0.0, -0.02), (0.0, 0.0, -0.5), (1.05, 0.0, -0.5), (3.0, 0.0, -0.5)])
        detras = md.detras_de_los_dientes(P, np.arange(5), dientes, radio=0.1, margen=0.05)
        self.assertEqual(detras.tolist(), [False, False, True, True, False])

    def test_labios(self):
        xs = np.linspace(-1.0, 1.0, 11)
        P = np.array([(x, 0.1, 0.0) for x in xs] + [(x, -0.1, 0.0) for x in xs])
        sup, inf = np.arange(11), np.arange(11, 22)
        self.assertLess(md.cruce_labios(P, sup, inf).max(), -0.19)
        P[11:, 1] = 0.15
        np.testing.assert_allclose(md.cruce_labios(P, sup, inf), 0.05)


class Pesos(unittest.TestCase):
    def test_gradiente_e_isla(self):
        P, caras = rejilla(5, 5)
        topo = md.Topologia(caras, [True] * len(caras), len(P))
        W = np.zeros((len(P), 2))
        W[:, 0] = 1.0
        W[12, 0], W[12, 1] = 0.0, 1.0  # un vértice suelto con la otra influencia
        islas = md.islas_pesos(W, topo)
        self.assertTrue(islas[12, 1] and islas[12, 0])
        self.assertEqual(int(islas.sum()), 2)
        G = md.gradientes_pesos(W, P, topo.aristas, D=2.0)
        self.assertAlmostEqual(G.max(), 2.0)
        esc = md.Escena(caras, [True] * len(caras), P, 2.0, [0] * len(P))
        info = md.medir_pesos(esc, ["a", "b"], W)
        self.assertEqual(info["por_influencia"]["b"]["islas"], 1)
        self.assertEqual(info["suma_distinta_de_1"], 0)
        W[3, 1] = 0.5
        self.assertEqual(md.medir_pesos(esc, ["a", "b"], W)["suma_distinta_de_1"], 1)


class Regiones(unittest.TestCase):
    def test_cara_sintetica(self):
        m = cara_malla.cara()
        pos = cara_malla.guias()
        D = plantillas.medidas(pos)["D"]
        mapa = zonas.Mapa(m, cara_malla.ojos())
        piel = [m.piel(f) for f in range(len(m.caras))]
        P = np.array(m.puntos)
        topo = md.Topologia(m.caras, piel, len(P))
        arriba, abajo, esquinas = mapa.boca
        bordes = {"boca": list(arriba) + list(abajo) + list(esquinas)}
        for lado, (a, b, e) in mapa.ojos.items():
            bordes["ojo_" + lado] = list(a) + list(b) + list(e)
        reg = md.regiones(P, topo, pos, D, bordes, {"L": 1.2, "R": 1.2})
        nombres = [md.REGIONES[k] for k in reg]
        self.assertTrue(all(nombres[v] == "boca" for v in bordes["boca"]))
        self.assertTrue(all(nombres[v] == "ojo_L" for v in bordes["ojo_L"]))
        self.assertTrue(all(nombres[v] == "ojo_R" for v in bordes["ojo_R"]))
        for k in ("ceja_L", "ceja_R", "mejilla_L", "mejilla_R", "nariz", "menton_cuello", "frente"):
            self.assertIn(k, nombres)
        # la izquierda del personaje es +X
        for k in ("ojo_L", "ceja_L", "mejilla_L"):
            self.assertTrue(all(P[v, 0] > 0 for v in range(len(P)) if nombres[v] == k), k)


class Interior(unittest.TestCase):
    def setUp(self):
        self.P, self.caras = rejilla(7, 7)
        self.piel = [True] * len(self.caras)
        self.topo = md.Topologia(self.caras, self.piel, len(self.P))
        self.barrera = [j * 7 + 4 for j in range(7)]  # la columna x = 4 hace de borde de los labios

    def test_lo_de_detras_del_borde(self):
        dentro = md.interior_de(self.topo, self.barrera, 0)
        np.testing.assert_array_equal(dentro, self.P[:, 0] > 4.5)
        # un borde que no cierra no separa nada
        self.assertFalse(md.interior_de(self.topo, self.barrera[:-1], 0).any())
        # ni uno que dejaría dentro más de la mitad
        self.assertFalse(md.interior_de(self.topo, [j * 7 + 1 for j in range(7)], 0).any())
        # una pieza suelta no es interior
        P2, caras2 = rejilla(3, 3)
        caras = self.caras + [[a + len(self.P) for a in c] for c in caras2]
        topo = md.Topologia(caras, [True] * len(caras), len(self.P) + len(P2))
        dentro = md.interior_de(topo, self.barrera, 0)
        self.assertEqual(int(dentro.sum()), 14)
        self.assertFalse(dentro[len(self.P):].any())

    def test_no_cuenta_en_la_nota(self):
        dentro = md.interior_de(self.topo, self.barrera, 0)
        esc = md.Escena(self.caras, self.piel, self.P, 1.0, np.where(dentro, md.INTERIOR, 0))
        Q = self.P.copy()
        Q[3 * 7 + 5, 2] = 0.8  # un bulto dentro
        m = md.medir_pose(esc, Q)
        self.assertEqual(m["picos"]["n"], 0)
        self.assertEqual(m["nota"], 0.0)
        self.assertGreaterEqual(m["regiones"]["interior"]["picos"], 1)
        Q[3 * 7 + 2, 2] = 0.8  # y otro fuera
        m = md.medir_pose(esc, Q)
        self.assertEqual(m["picos"]["n"], 1)
        self.assertGreater(m["nota"], 0.0)


class Escena(unittest.TestCase):
    def test_reposo_a_cero_y_resumen(self):
        P, caras = rejilla(6, 6)
        esc = md.Escena(caras, [True] * len(caras), P, 1.0, [0] * len(P))
        cero = md.medir_pose(esc, P)
        self.assertEqual(cero["nota"], 0.0)
        self.assertEqual(cero["vueltas"]["n"] + cero["dobleces"]["n"] + cero["picos"]["n"], 0)
        self.assertEqual(cero["estiramiento"]["max"], 1.0)
        Q = P.copy()
        Q[14, 2] = 0.8
        malo = md.medir_pose(esc, Q)
        medidas = {"reposo": cero, "bulto": malo}
        vectores = {k: m.pop("_vectores") for k, m in medidas.items()}
        res = md.resumir(medidas)
        self.assertEqual(res["peores"]["picos"][0][0], "bulto")
        self.assertGreater(res["nota_max"], 0.0)
        cal = md.calientes(esc, vectores)
        self.assertEqual(cal["picos"][0]["v"], 14)
        self.assertEqual(cal["picos"][0]["pose"], "bulto")


if __name__ == "__main__":
    unittest.main()
