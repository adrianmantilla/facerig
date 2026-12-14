"""Medidas de la ronda 3 de herramientas/medir_deformaciones.py sobre mallas diminutas (sin Maya): el ojo deformado
(su centro y lo que se mete la piel con el squash), el párpado despegado, la rendija entre los labios con la boca
cerrada (y los dientes que se ven), los accesorios que se separan de la piel o la cruzan y la nota con lo nuevo; y las
opciones de prueba_cabezas y comparar_medidas."""

import importlib.util
import math
import os
import sys
import types
import unittest

try:
    import numpy as np
except ImportError:  # herramientas de medida: solo para desarrollar, con numpy (Maya 2027)
    raise unittest.SkipTest("sin numpy")

HERRAMIENTAS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "herramientas")
sys.path.insert(0, HERRAMIENTAS)

import comparar_medidas  # noqa: E402
import medir_deformaciones as md  # noqa: E402


def esfera(radio=1.0, n_lat=24, n_lon=48, centro=(0.0, 0.0, 0.0)):
    """Esfera de triángulos alrededor de ``centro``: (puntos, triángulos)."""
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
    return np.array(puntos) + np.asarray(centro), md.triangulos(caras)


def rejilla(nx, ny, paso=1.0, z=0.0, desde=(0.0, 0.0)):
    """Malla plana de quads: (puntos, caras)."""
    puntos = [(desde[0] + i * paso, desde[1] + j * paso, z) for j in range(ny) for i in range(nx)]
    caras = []
    for j in range(ny - 1):
        for i in range(nx - 1):
            a = j * nx + i
            caras.append([a, a + 1, a + nx + 1, a + nx])
    return np.array(puntos, dtype=float), caras


def giro_y(grados):
    a = math.radians(grados)
    return np.array([[math.cos(a), 0.0, math.sin(a)], [0.0, 1.0, 0.0], [-math.sin(a), 0.0, math.cos(a)]])


def direcciones(n, z_min=0.3):
    """``n`` direcciones unitarias hacia delante (z > ``z_min``), repartidas."""
    rng = np.random.default_rng(7)
    d = rng.normal(size=(4 * n, 3))
    d /= np.linalg.norm(d, axis=1)[:, None]
    return d[d[:, 2] > z_min][:n]


class _Fn:
    """Lo que lee leer_pose de un MFnMesh: sus puntos en el mundo."""

    def __init__(self, puntos):
        self.puntos = np.asarray(puntos, dtype=float)

    def getPoints(self, espacio):
        assert espacio == OM.MSpace.kWorld
        return [tuple(p) + (1.0,) for p in self.puntos]


OM = types.SimpleNamespace(MSpace=types.SimpleNamespace(kWorld="mundo"))


class CentroAfin(unittest.TestCase):
    def setUp(self):
        self.V0, _ = esfera(0.5, 8, 16, centro=(1.0, 2.0, 3.0))
        self.c0 = np.array([1.0, 2.0, 3.0])

    def test_giro_alrededor_del_centro_da_el_centro(self):
        V1 = (self.V0 - self.c0) @ giro_y(25.0).T + self.c0
        np.testing.assert_allclose(md.centro_afin(self.V0, V1, self.c0), self.c0, atol=1e-9)

    def test_mover_escalar_y_estirar(self):
        M = np.array([[1.3, 0.1, 0.0], [0.0, 0.6, 0.2], [0.05, 0.0, 0.9]])
        t = np.array([0.4, -1.0, 2.0])
        V1 = self.V0 @ M + t
        np.testing.assert_allclose(md.centro_afin(self.V0, V1, self.c0), self.c0 @ M + t, atol=1e-9)

    def test_quieto_y_pocos_puntos(self):
        np.testing.assert_allclose(md.centro_afin(self.V0, self.V0, self.c0), self.c0, atol=1e-12)
        V0 = self.V0[:3]
        np.testing.assert_allclose(md.centro_afin(V0, V0 + 1.0, self.c0), self.c0 + 1.0)
        plano = self.V0.copy()
        plano[:, 2] = 0.0  # todos en un plano: solo se mueve con su centro
        np.testing.assert_allclose(md.centro_afin(plano, plano + 2.0, self.c0), self.c0 + 2.0)


class PupilaEnElOjo(unittest.TestCase):
    """Las formas de la pupila (cartoon) mueven lo de delante del ojo sin mover los párpados: el ajuste del ojo se queda
    con la parte de atrás y el párpado no sale despegado. El squash de «estirar», que no es afín en todo el ojo, sigue
    con el ajuste de todo el ojo."""

    def setUp(self):
        self.V0, _ = esfera(1.0, 24, 48)
        self.c0 = np.zeros(3)
        delante = self.V0[:, 2] > math.cos(math.radians(40.0))   # el iris, a menos de 40° de la mirada
        self.pupila = self.V0.copy()
        self.pupila[delante, :2] *= 0.8
        self.pupila[delante, 2] -= 0.05
        x = np.linspace(-0.5, 0.5, 9)
        borde = np.concatenate([np.stack([x, np.full(9, 0.35), np.zeros(9)], 1),
                                np.stack([x, np.full(9, -0.3), np.zeros(9)], 1)])
        borde[:, 2] = np.sqrt(1.0 - (borde[:, :2] ** 2).sum(1))
        self.borde = borde * 1.01
        self.idx = np.arange(len(self.borde))
        self.base0 = np.linalg.norm(self.borde, axis=1)

    def test_la_pupila_no_despega_el_parpado(self):
        # el ojo quieto, grande (con sus párpados) o mirando a un lado (los párpados quietos)
        for M, P in ((np.eye(3), self.borde), (1.8 * np.eye(3), 1.8 * self.borde), (giro_y(20.0).T, self.borde)):
            c, A = md.deformacion_ojo(self.V0, self.pupila @ M, self.c0)
            np.testing.assert_allclose(A, M.T, atol=1e-9)
            np.testing.assert_allclose(c, self.c0, atol=1e-9)
            np.testing.assert_allclose(md.despegado_parpado(P, self.idx, c, A, self.base0), 0.0, atol=1e-9)
        # con el ajuste de todo el ojo (lo de antes), el párpado salía despegado sin moverse
        c, A, _ = md._afin(self.V0, self.pupila, self.c0)
        self.assertGreater(md.despegado_parpado(self.borde, self.idx, c, A, self.base0).max(), 0.01)

    def test_el_squash_sigue_con_todo_el_ojo(self):
        V1 = self.V0 * np.array([1.2, 0.6, 1.2])
        V1[:, 0] += 0.2 * self.V0[:, 0] * self.V0[:, 1] ** 2     # algo más que afín, en todo el ojo (atrás también)
        c, A, resto = md._afin(self.V0, V1, self.c0)
        self.assertGreater(resto.max(), md.AFIN_OJO)
        c2, A2 = md.deformacion_ojo(self.V0, V1, self.c0)
        np.testing.assert_allclose(A2, A, atol=1e-12)
        np.testing.assert_allclose(c2, c, atol=1e-12)


class OjoDeformado(unittest.TestCase):
    """La piel junto al ojo, que en reposo se mete un 2 % del radio, y el squash de «estirar» (afín): con el centro
    del joint (quieto) salía una penetración falsa; con el del ojo deformado y lo de reposo en proporción, no."""

    def setUp(self):
        self.V0, self.T = esfera(1.0, 48, 96)  # fina: las caras planas quedan a menos de 0,1 % de la esfera
        self.c0 = np.zeros(3)
        d = direcciones(60)
        self.R = np.concatenate([d * 0.98, d * 1.2])   # 60 dentro (2 %) y 60 fuera
        self.cand = np.arange(len(self.R))
        self.radio_max = 1.001
        self.frac0 = md.fraccion_ojo(self.R, self.cand, self.c0, self.V0, self.T, self.radio_max)
        h0 = md.hondura_ojo(self.R, self.cand, self.c0, self.V0, self.T, self.radio_max)
        self.h0 = h0

    def _pose(self, M, t):
        return self.R @ M + t, self.V0 @ M + t

    def test_fraccion_en_reposo(self):
        np.testing.assert_allclose(self.frac0[:60], 0.02, atol=2e-3)
        self.assertTrue((self.frac0[60:] == 0.0).all())  # más lejos que radio_max: ni se mira

    def test_squash_sin_penetracion_falsa(self):
        M = np.diag([1.25, 0.55, 1.25])
        t = np.array([0.0, -0.8, 0.3])                   # el squash también lo mueve: el joint se queda atrás
        P, V = self._pose(M, t)
        centro = md.centro_afin(self.V0, V, self.c0)
        radio_max = float(np.linalg.norm(V - centro, axis=1).max()) * 1.001
        nueva = md.hondura_ojo_nueva(P, self.cand, centro, V, self.T, radio_max, self.frac0)
        self.assertLess(nueva.max(), 1e-3)
        # lo de antes: el joint quieto y lo de reposo en largo
        vieja = md.hondura_ojo(P, self.cand, self.c0, V, self.T, radio_max * 2) - np.maximum(self.h0, 0.0)
        self.assertGreater(vieja.max(), 0.2)

    def test_giro_es_lo_de_siempre(self):
        M = giro_y(20.0).T
        P, V = self._pose(M, np.zeros(3))
        centro = md.centro_afin(self.V0, V, self.c0)
        nueva = md.hondura_ojo_nueva(P, self.cand, centro, V, self.T, self.radio_max, self.frac0)
        vieja = md.hondura_ojo(P, self.cand, centro, V, self.T, self.radio_max) - np.maximum(self.h0, 0.0)
        np.testing.assert_allclose(nueva, np.where(np.abs(vieja) > 0, vieja, 0.0), atol=2e-3)
        self.assertLess(np.abs(nueva).max(), 2e-3)

    def test_piel_que_se_mete_de_verdad(self):
        P = self.R.copy()
        P[3] *= 0.93 / 0.98                              # entra un 5 % más del radio
        nueva = md.hondura_ojo_nueva(P, self.cand, self.c0, self.V0, self.T, self.radio_max, self.frac0)
        self.assertAlmostEqual(nueva[3], 0.05, delta=4e-3)
        self.assertEqual(int(np.argmax(nueva)), 3)

    def test_en_medir_pose(self):
        """Con el squash en toda la cabeza (piel y ojo), la nota no lleva penetración del ojo."""
        piel, caras = rejilla(4, 4, 0.5, z=3.0, desde=(-0.75, -0.75))
        R = np.concatenate([piel, self.R])
        esc = md.Escena(caras, [True] * len(caras), R, 1.0, [0] * len(R))
        cand = np.arange(len(piel), len(R))
        esc.ojos["L"] = {"candidatos": cand, "T": self.T, "radio": 1.0,
                         "hondura_reposo": md.hondura_ojo(R, cand, self.c0, self.V0, self.T, self.radio_max),
                         "frac_reposo": md.fraccion_ojo(R, cand, self.c0, self.V0, self.T, self.radio_max)}
        M = np.diag([1.25, 0.55, 1.25])
        P, V = R @ M, self.V0 @ M
        m = md.medir_pose(esc, P, {"L": (md.centro_afin(self.V0, V, self.c0), V)})
        self.assertLess(m["penetracion"]["ojo_L"]["max_D"], 1e-3)
        self.assertEqual(m["penetracion"]["ojo_L"]["n"], 0)


class LeerPose(unittest.TestCase):
    """leer_pose devuelve lo de antes de la ronda 3 (la cabeza, los ojos con su centro y los dientes), para los
    scripts que ya lo usan; leer_pose_completa, también la parte lineal de la deformación del ojo y los accesorios."""

    def test_como_antes_y_completa(self):
        V0, _ = esfera(0.5, 8, 16, centro=(0.3, 1.0, 0.2))
        c0 = np.array([0.3, 1.0, 0.2])
        S = np.diag([1.0, 1.3, 1.0])  # el squash de «estirar»: el joint se queda quieto
        V = (V0 - c0) @ S + c0 + [0.0, 0.2, 0.0]
        cabeza, dientes, pelo = np.ones((5, 3)), np.zeros((4, 3)), np.full((3, 3), 2.0)
        esc = types.SimpleNamespace(fn=_Fn(cabeza), fn_ojos={"L": (_Fn(V), "L_ojo_JNT", c0)}, ojos={"L": {"V0": V0}},
                                    fn_dientes=[_Fn(dientes)], fn_accesorios={"pelo": _Fn(pelo)})
        P, ojos, D = md.leer_pose(esc, None, OM)
        centro, puntos = ojos["L"]  # dos cosas, como antes
        np.testing.assert_allclose(P, cabeza)
        np.testing.assert_allclose(centro, c0 + [0.0, 0.2, 0.0], atol=1e-9)
        np.testing.assert_allclose(puntos, V)
        np.testing.assert_allclose(D, dientes)
        P, ojos, D, acc = md.leer_pose_completa(esc, None, OM)
        self.assertEqual(len(ojos["L"]), 3)
        np.testing.assert_allclose(ojos["L"][0], c0 + [0.0, 0.2, 0.0], atol=1e-9)
        np.testing.assert_allclose(ojos["L"][2], S, atol=1e-9)
        np.testing.assert_allclose(acc["pelo"], pelo)


class ParpadoDespegado(unittest.TestCase):
    def setUp(self):
        self.V0, self.T = esfera(1.0, 48, 96)
        self.c0 = np.zeros(3)
        x = np.linspace(-0.5, 0.5, 20)
        arriba = np.stack([x, np.full(20, 0.35), np.zeros(20)], 1)
        abajo = np.stack([x, np.full(20, -0.3), np.zeros(20)], 1)
        d = np.concatenate([arriba, abajo])
        d[:, 2] = np.sqrt(1.0 - (d[:, :2] ** 2).sum(1))
        self.borde = d * 1.01                            # el borde (20 arriba, 20 abajo), a un 1 % del ojo
        self.idx = np.arange(len(self.borde))
        self.base0 = np.linalg.norm(self.borde, axis=1)

    def despegado(self, P, V):
        c, M = md.deformacion_ojo(self.V0, V, self.c0)
        return md.despegado_parpado(P, self.idx, c, M, self.base0)

    def test_reposo_y_giro_dan_cero(self):
        self.assertLess(np.abs(self.despegado(self.borde, self.V0)).max(), 1e-12)
        G = giro_y(-15.0).T  # todo gira junto (la cabeza)
        self.assertLess(np.abs(self.despegado(self.borde @ G, self.V0 @ G)).max(), 1e-9)

    def test_squash_y_tamano_con_el_parpado_dan_cero(self):
        for M in (np.diag([1.2, 0.6, 1.2]), np.eye(3) * 1.8):
            self.assertLess(np.abs(self.despegado(self.borde @ M, self.V0 @ M)).max(), 1e-9)

    def test_el_ojo_gira_debajo_no_cuenta(self):
        V0 = self.V0.copy()                              # un ojo con córnea (un bulto delante)
        delante = V0[:, 2] > 0.8
        V0[delante] *= 1.15
        self.V0 = V0
        G = giro_y(30.0).T                               # mira a un lado; los párpados no se mueven
        np.testing.assert_allclose(self.despegado(self.borde, V0 @ G), 0.0, atol=1e-9)
        rho, lejos = md.corte_ojo(self.borde, self.idx, self.c0, V0 @ G, self.T)
        rho0, lejos0 = md.corte_ojo(self.borde, self.idx, self.c0, V0, self.T)
        self.assertGreater(np.nanmax(lejos0 - lejos), 0.05)  # con la malla del ojo sí cambiaría

    def test_se_despega(self):
        P = self.borde.copy()
        P[:10] *= 1.05 / 1.01        # diez vértices se separan un 4 % del radio más que en reposo
        d = self.despegado(P, self.V0)
        np.testing.assert_allclose(d[:10], 0.04, atol=1e-9)
        self.assertLess(np.abs(d[10:]).max(), 1e-12)
        P[10] *= 0.99 / 1.01         # uno se pega (y se mete): negativo, no es despegarse
        self.assertLess(self.despegado(P, self.V0)[10], 0.0)
        P = self.borde.copy()        # el ojo se encoge a la mitad y los párpados se quedan: se despegan
        d = self.despegado(P, self.V0 * 0.5)
        np.testing.assert_allclose(d, 0.5 * self.base0, atol=1e-9)

    def test_ojo_cerrado_no_cuenta(self):
        abierto = md.ojo_abierto(self.borde, self.idx, 20, self.c0, 3.0)
        self.assertTrue(abierto.all())
        P = self.borde.copy()
        P[:20] = P[20:] + np.array([0.0, 0.01, 0.0])     # los dos bordes juntos (cerrado): menos de 1°
        self.assertFalse(md.ojo_abierto(P, self.idx, 20, self.c0, 3.0).any())
        P[:20] = P[20:] - np.array([0.0, 0.05, 0.0])     # cruzados (el de arriba por debajo)
        self.assertFalse(md.ojo_abierto(P, self.idx, 20, self.c0, 3.0).any())
        P = self.borde.copy()                            # cerrado solo en la mitad de la izquierda
        P[:10] = P[20:30] + np.array([0.0, 0.01, 0.0])
        abierto = md.ojo_abierto(P, self.idx, 20, self.c0, 3.0)
        self.assertFalse(abierto[:10].any())
        self.assertTrue(abierto[10:20].all())
        self.assertFalse(abierto[20:30].any())
        self.assertTrue(abierto[30:].all())

    def test_lejos_de_las_esquinas(self):
        P = np.array([[x, 0.0, 0.0] for x in np.linspace(0.0, 1.0, 11)])
        m = md.lejos_de_las_esquinas(P, np.arange(11), [0, 10], 0.15)
        self.assertEqual(m.tolist(), [False, False, True, True, True, True, True, True, True, False, False])
        m = md.lejos_de_las_esquinas(P, np.arange(11), [10, 0], 0.15)  # las esquinas al revés: lo mismo
        self.assertEqual(m.tolist(), [False, False, True, True, True, True, True, True, True, False, False])
        self.assertTrue(md.lejos_de_las_esquinas(P, np.arange(11), [], 0.15).all())

    def test_en_medir_pose_y_nota(self):
        piel, caras = rejilla(4, 4, 0.5, z=3.0, desde=(-0.75, -0.75))
        R = np.concatenate([piel, self.borde])
        esc = md.Escena(caras, [True] * len(caras), R, 1.0, [0] * len(R))
        borde = np.arange(len(piel), len(R))
        esc.ojos["L"] = {"candidatos": np.zeros(0, dtype=np.int64), "T": self.T, "radio": 1.0,
                         "hondura_reposo": np.zeros(0), "frac_reposo": np.zeros(0), "c0": self.c0, "V0": self.V0}
        esc.parpados["L"] = {"borde": borde, "n_arriba": 20, "base_reposo": self.base0}
        ojos = {"L": (self.c0, self.V0)}
        cero = md.medir_pose(esc, R, ojos)
        self.assertEqual(cero["parpado_despegado"]["L"]["max_D"], 0.0)
        self.assertEqual(cero["nota"], 0.0)
        P = R.copy()
        P[borde[:5]] *= 1.04 / 1.01
        m = md.medir_pose(esc, P, ojos)
        d = m["parpado_despegado"]["L"]
        self.assertAlmostEqual(d["max_D"], 0.03, delta=4e-3)
        self.assertEqual(d["n"], 5)
        self.assertEqual(d["peores"][0]["parpado"], "arriba")
        self.assertGreater(d["media_D"], 0.0)
        self.assertAlmostEqual(m["nota"] - m["nota_v2"],
                               min(md.PESO_DESPEGADO * (d["max_D"] - md.DESPEGADO_INVISIBLE), 10.0), places=3)
        self.assertEqual(d["cerrado"], 0)
        G = giro_y(25.0).T           # el ojo mira a un lado (con M o sin ella): nada
        for ojos in ({"L": (self.c0, self.V0 @ G)}, {"L": (self.c0, self.V0 @ G, G.T)}):
            self.assertEqual(md.medir_pose(esc, R, ojos)["parpado_despegado"]["L"]["max_D"], 0.0)


def arco_ojo(centro, grados, xs, radio=1.0):
    """Puntos a ``grados`` por encima (negativo: por debajo) del centro del ojo, visto de lado, en cada ``x``
    (relativa al centro)."""
    a = math.radians(grados)
    return np.array([[centro[0] + x, centro[1] + radio * math.sin(a), centro[2] + radio * math.cos(a)] for x in xs])


class BordesParpados(unittest.TestCase):
    """El borde de los párpados que se mide: el del mapa si pasa por las guías; si no (el mapa dio un pliegue o la cara
    de dentro del párpado, como el ojo derecho de CHICO_REALISTA), el del otro ojo en espejo."""

    def setUp(self):
        xs = np.linspace(-0.6, 0.6, 5)
        self.piezas, P = {}, []
        for lado, cx in (("L", 2.0), ("R", -2.0)):
            c = (cx, 0.0, 0.0)
            for nombre, grados, x in (("filo", 22.0, xs), ("pliegue", 40.0, xs), ("abajo", -34.0, xs),
                                      ("esquinas", 0.0, np.array([-0.9, 0.9]))):
                desde = sum(len(p) for p in P)
                P.append(arco_ojo(c, grados, x * (1 if lado == "L" else -1)))
                self.piezas[lado, nombre] = list(range(desde, desde + len(P[-1])))
        self.P = np.concatenate(P)
        self.guias = {}
        for lado in ("L", "R"):
            self.guias[lado + "_parpado_sup"] = self.P[self.piezas[lado, "filo"][2]]
            self.guias[lado + "_parpado_inf"] = self.P[self.piezas[lado, "abajo"][2]]
        self.radios = {"L": 1.0, "R": 1.0}

    def mapa(self, de_arriba_R="pliegue"):
        return {lado: (self.piezas[lado, "filo" if lado == "L" else de_arriba_R], self.piezas[lado, "abajo"],
                       self.piezas[lado, "esquinas"]) for lado in ("L", "R")}

    def test_lejos_de_la_guia_y_espejo(self):
        filo, pliegue = self.piezas["R", "filo"], self.piezas["R", "pliegue"]
        self.assertAlmostEqual(md.lejos_de_la_guia(self.P, filo, self.guias["R_parpado_sup"]), 0.0)
        lejos = md.lejos_de_la_guia(self.P, pliegue, self.guias["R_parpado_sup"])
        self.assertAlmostEqual(lejos, 2.0 * math.sin(math.radians(9.0)), places=9)  # 18° más arriba, en el radio 1
        self.assertEqual(md.lejos_de_la_guia(self.P, pliegue, None), 0.0)     # sin guía no se comprueba
        self.assertEqual(md.en_espejo(self.P, self.piezas["L", "filo"], 1e-6).tolist(), filo)
        P = self.P.copy()
        P[filo[1]] += [0.0, 0.05, 0.0]                                          # la malla no es simétrica ahí
        self.assertIsNone(md.en_espejo(P, self.piezas["L", "filo"], 1e-3))

    def test_el_borde_lejos_de_la_guia_se_cambia_por_el_otro_en_espejo(self):
        b = md.bordes_parpados(self.P, self.mapa(), self.guias, self.radios, 1e-6)
        self.assertEqual(b["L"], (self.piezas["L", "filo"], self.piezas["L", "abajo"], self.piezas["L", "esquinas"],
                                  "mapa"))
        self.assertEqual(b["R"], (self.piezas["R", "filo"], self.piezas["R", "abajo"], self.piezas["R", "esquinas"],
                                  "espejo"))
        # con el filo en el mapa, el del mapa; sin guías no se puede comprobar: el del mapa
        self.assertEqual(md.bordes_parpados(self.P, self.mapa("filo"), self.guias, self.radios, 1e-6)["R"][3], "mapa")
        sin = md.bordes_parpados(self.P, self.mapa(), {}, self.radios, 1e-6)
        self.assertEqual((sin["R"][0], sin["R"][3]), (self.piezas["R", "pliegue"], "mapa"))
        # sin un otro ojo que valga, o con la malla que no es simétrica: ese ojo no se mide
        P = self.P.copy()
        P[self.piezas["R", "filo"]] += [0.0, 0.0, 0.02]
        for b in (md.bordes_parpados(self.P, {"R": self.mapa()["R"]}, self.guias, self.radios, 1e-6),
                  md.bordes_parpados(P, self.mapa(), self.guias, self.radios, 1e-3)):
            self.assertEqual(b["R"][:2] + b["R"][3:], ([], [], "lejos de la guía"))
        # una guía algo movida (el usuario la puso a mano) no cambia el borde
        guias = dict(self.guias, L_parpado_sup=self.guias["L_parpado_sup"] + np.array([0.0, 0.1, 0.05]))
        self.assertEqual(md.bordes_parpados(self.P, self.mapa(), guias, self.radios, 1e-6)["L"][3], "mapa")

    def test_cierra_con_el_borde_en_espejo(self):
        # el ojo derecho parpadea: los dos párpados giran hasta juntarse a -8°. Con el pliegue del mapa no llega nunca
        # (se queda 18° por encima, «abierto»); con el filo en espejo, cerrado
        P = self.P.copy()
        for lado, cx in (("L", 2.0), ("R", -2.0)):
            for nombre, grados in (("filo", -8.0), ("pliegue", 10.0), ("abajo", -8.5)):
                xs = self.P[self.piezas[lado, nombre], 0] - cx
                P[self.piezas[lado, nombre]] = arco_ojo((cx, 0.0, 0.0), grados, xs)
        centro = np.array([-2.0, 0.0, 0.0])
        b = md.bordes_parpados(self.P, self.mapa(), self.guias, self.radios, 1e-6)["R"]
        mapa_R = self.mapa()["R"]
        self.assertTrue(md.ojo_abierto(P, mapa_R[0] + mapa_R[1], len(mapa_R[0]), centro).all())
        self.assertFalse(md.ojo_abierto(P, b[0] + b[1], len(b[0]), centro).any())


class BocaCerrada(unittest.TestCase):
    def test_cerradas_y_abiertas(self):
        cerrada = md.boca_cerrada
        self.assertTrue(cerrada({}))
        self.assertTrue(cerrada({"C_mandibula_CTRL.translateY": -0.05}))
        self.assertTrue(cerrada({"C_mandibula_CTRL.translateY": 0.2, "C_boca_CTRL.labios_apretar": 1.0,
                                 "C_boca_CTRL.vis_M": 1.0}))
        self.assertTrue(cerrada({"C_boca_entera_CTRL.translateY": -1.0}))
        self.assertTrue(cerrada({"L_comisura_CTRL.translateY": 1.0, "R_comisura_CTRL.translateY": 1.0}))
        self.assertTrue(cerrada({"C_boca_CTRL.fruncir_O": 1.0, "C_boca_CTRL.cerrar_labios": 1.0}))
        self.assertTrue(cerrada({"C_labio_sup_CTRL.translateY": -1.0, "C_labio_inf_CTRL.translateY": 1.0}))
        self.assertFalse(cerrada({"C_mandibula_CTRL.translateY": -0.06}))
        self.assertFalse(cerrada({"C_labio_sup_CTRL.translateY": 0.5}))
        self.assertFalse(cerrada({"R_labio_inf_CTRL.translateY": -0.5}))
        self.assertFalse(cerrada({"C_labio_inf_CTRL.translateZ": 0.3}))
        self.assertFalse(cerrada({"C_boca_CTRL.vis_A": 1.0}))
        self.assertFalse(cerrada({"C_boca_CTRL.pegajosos": 1.0}))
        self.assertFalse(cerrada({"C_boca_CTRL.cerrar_labios": 0.0}))
        self.assertFalse(cerrada({"L_retoque_labio_sup_CTRL.translateY": 0.2}))


class Rendija(unittest.TestCase):
    def setUp(self):
        x = np.linspace(-1.0, 1.0, 11)
        sup = np.stack([x, np.full(11, 0.01), np.zeros(11)], 1)
        inf = np.stack([x, np.full(11, -0.01), np.zeros(11)], 1)
        self.R = np.concatenate([sup, inf])
        self.s, self.i = np.arange(11), np.arange(11, 22)
        self.abierta0 = md.apertura_labios(self.R, self.s, self.i)
        self.tramo = np.linalg.norm(np.diff(self.R[self.s], axis=0), axis=1)

    def test_rendija_y_largo(self):
        np.testing.assert_allclose(self.abierta0, 0.02, atol=1e-12)
        self.assertLess(np.abs(md.rendija(self.R, self.s, self.i, self.abierta0)).max(), 1e-12)
        P = self.R.copy()
        P[3:6, 1] += 0.03                       # tres del labio de arriba suben 0,03
        g = md.rendija(P, self.s, self.i, self.abierta0)
        np.testing.assert_allclose(g[3:6], 0.03, atol=2e-4)
        self.assertLess(np.abs(np.delete(g, [3, 4, 5])).max(), 1e-4)  # los vecinos: la línea se inclina un poco
        self.assertAlmostEqual(md.largo_abierto(g, self.tramo, 0.005), 0.8)  # 4 tramos (media por encima) de 0,2
        P = self.R @ giro_y(30.0).T + 1.0       # todo junto: nada
        self.assertLess(np.abs(md.rendija(P, self.s, self.i, self.abierta0)).max(), 1e-12)
        a = math.radians(20.0)                  # la boca girada (en el plano de la cara), junta: nada
        giro_z = np.array([[math.cos(a), -math.sin(a), 0.0], [math.sin(a), math.cos(a), 0.0], [0.0, 0.0, 1.0]])
        self.assertLess(np.abs(md.rendija(self.R @ giro_z.T, self.s, self.i, self.abierta0)).max(), 1e-12)

    def test_deslizar_no_abre_y_cruzar_aprieta(self):
        P = self.R.copy()
        P[self.i, 0] += 0.15                    # el labio de abajo (la mandíbula) de lado
        P[self.i, 2] += 0.1                     # y adelante
        g = md.rendija(P, self.s, self.i, self.abierta0)
        self.assertLess(np.abs(g).max(), 1e-12)
        separan = (np.linalg.norm(P[self.s] - P[self.i], axis=1)
                   - np.linalg.norm(self.R[self.s] - self.R[self.i], axis=1))
        self.assertGreater(separan.min(), 0.1)  # la distancia entre las parejas sí cambia (no es una rendija)
        P = self.R.copy()
        P[self.i, 1] += 0.05                    # el de abajo sube por encima del de arriba
        self.assertAlmostEqual(md.rendija(P, self.s, self.i, self.abierta0).min(), -0.05, places=9)
        cruzados = self.R.copy()                # en reposo cruzados 0,01: abrirse hasta tocarse no cuenta
        cruzados[self.i, 1] = 0.02
        a0 = md.apertura_labios(cruzados, self.s, self.i)
        P = cruzados.copy()
        P[self.i, 1] = 0.01
        self.assertLess(np.abs(md.rendija(P, self.s, self.i, a0)).max(), 1e-12)

    def _cara(self):
        """«Labios»: un plano en z = 1 con un hueco en |x| < 0.3, |y| < 0.02 (una fila de caras quitada); «dientes»:
        un plano en z = 0.5 detrás; «boca por dentro»: un plano en z = 0 más atrás."""
        piel, caras = rejilla(31, 21, 0.1, z=1.0, desde=(-1.5, -1.0))
        hueco = [k for k, c in enumerate(caras) if abs(piel[c].mean(0)[0]) < 0.3 and abs(piel[c].mean(0)[1]) < 0.06]
        caras_labios = [c for k, c in enumerate(caras) if k not in hueco]
        dientes, cd = rejilla(11, 5, 0.1, z=0.5, desde=(-0.5, -0.2))
        fondo, cf = rejilla(31, 21, 0.1, z=0.0, desde=(-1.5, -1.0))
        cab = np.concatenate([piel, fondo])
        T_cab = np.concatenate([md.triangulos(caras_labios), md.triangulos(cf) + len(piel)])
        return cab, T_cab, dientes, md.triangulos(cd), md.triangulos(caras)

    def test_dientes_por_el_hueco(self):
        cab, T_cab, dientes, T_d, T_cerrado = self._cara()
        rej = (-1.0, 1.0, 81, -0.3, 0.3, 31)
        vistos = md.dientes_delante(cab, T_cab, dientes, T_d, rej)
        self.assertTrue(vistos.any())
        gx, gy = np.meshgrid(np.linspace(-1.0, 1.0, 81), np.linspace(-0.3, 0.3, 31))
        q = np.stack([gx.ravel(), gy.ravel()], 1)
        self.assertTrue((np.abs(q[vistos, 0]) <= 0.3 + 1e-9).all() and (np.abs(q[vistos, 1]) <= 0.1 + 1e-9).all())
        np.testing.assert_array_equal(vistos, md.dientes_delante(cab, T_cab, dientes, T_d, q))  # rejilla = puntos
        cerrado = md.dientes_delante(cab, np.concatenate([T_cerrado, T_cab]), dientes, T_d, rej)
        self.assertFalse(cerrado.any())

    def test_en_medir_pose(self):
        """Una «cara» de dos filas (labio de arriba y de abajo) con su rendija y la rejilla de los dientes."""
        x = np.linspace(-0.5, 0.5, 11)
        filas = [np.stack([x, np.full(11, y), np.full(11, 1.0)], 1) for y in (0.1, 0.0, -0.0, -0.1)]
        piel = np.concatenate(filas)
        caras = [[j * 11 + i, j * 11 + i + 1, (j + 1) * 11 + i + 1, (j + 1) * 11 + i]
                 for j in (0, 2) for i in range(10)]
        dientes, cd = rejilla(9, 3, 0.1, z=0.5, desde=(-0.4, -0.1))
        esc = md.Escena(caras, [True] * len(caras), piel, 1.0, [0] * len(piel))
        sup, inf = np.arange(11, 22), np.arange(22, 33)
        T_cab = md.triangulos(caras)
        rej = (-0.6, 0.6, 61, -0.2, 0.2, 21)
        esc.rendija = {"sup": sup, "inf": inf, "x": piel[sup, 0], "d0": np.linalg.norm(piel[sup] - piel[inf], axis=1),
                       "abierta_reposo": md.apertura_labios(piel, sup, inf),
                       "tramo": np.linalg.norm(np.diff(piel[sup], axis=0), axis=1), "q": rej, "nx": 61,
                       "area_celda": 0.02 * 0.02, "ancho_celda": 0.02, "T_cab": T_cab, "T_dientes": md.triangulos(cd)}
        esc.rendija["vistos_reposo"] = md.dientes_delante(piel, T_cab, dientes, esc.rendija["T_dientes"], rej)
        self.assertFalse(esc.rendija["vistos_reposo"].any())
        cero = md.medir_pose(esc, piel, dientes=dientes, cerrada=True)
        self.assertEqual(cero["rendija_labios"]["max_D"], 0.0)
        self.assertFalse(cero["rendija_labios"]["dientes_visibles"])
        self.assertEqual(cero["nota"], 0.0)
        P = piel.copy()
        P[:22, 1] += 0.04                        # el labio de arriba sube 0,04 entero
        m = md.medir_pose(esc, P, dientes=dientes, cerrada=True)
        r = m["rendija_labios"]
        self.assertAlmostEqual(r["max_D"], 0.04, places=6)
        self.assertAlmostEqual(r["separacion_max_D"], 0.04, places=6)
        self.assertAlmostEqual(r["largo_D"], 1.0, places=6)
        self.assertEqual(r["n"], 11)
        self.assertTrue(r["dientes_visibles"])
        self.assertGreater(r["dientes_area_D2"], 0.0)
        self.assertAlmostEqual(r["dientes_ancho_D"], 0.02 * len(np.unique(np.arange(61)[
            (np.linspace(-0.6, 0.6, 61) >= -0.4 - 1e-9) & (np.linspace(-0.6, 0.6, 61) <= 0.4 + 1e-9)])), places=6)
        self.assertAlmostEqual(m["nota"] - m["nota_v2"],
                               min(md.PESO_RENDIJA * (0.04 - md.RENDIJA_INVISIBLE), 10.0) +
                               min(md.PESO_DIENTES_VISTOS * r["dientes_area_D2"], 5.0), places=3)
        abierta = md.medir_pose(esc, P, dientes=dientes, cerrada=False)
        self.assertEqual(abierta["rendija_labios"], {"cerrada": False})
        self.assertEqual(abierta["nota"], abierta["nota_v2"])
        sin = md.medir_pose(esc, P, dientes=dientes)  # sin saber si está cerrada, no se mide
        self.assertNotIn("rendija_labios", sin)


class Accesorios(unittest.TestCase):
    def test_punto_mas_cercano(self):
        rng = np.random.default_rng(2)
        a, b, c = rng.normal(size=(3, 300, 3))
        p = rng.normal(size=(300, 3)) * 2.0
        q = md.punto_mas_cercano(p, a, b, c)
        u = np.linspace(0.0, 1.0, 81)
        U, W = np.meshgrid(u, u)
        dentro = U + W <= 1.0
        U, W = U[dentro], W[dentro]
        for k in range(0, 300, 13):
            S = a[k] + np.outer(U, b[k] - a[k]) + np.outer(W, c[k] - a[k])
            d = np.sqrt(((S - p[k]) ** 2).sum(1)).min()
            self.assertLessEqual(np.linalg.norm(q[k] - p[k]), d + 1e-12)
            self.assertGreater(np.linalg.norm(q[k] - p[k]), d - 0.02)
        # los casos: dentro, en un vértice y en una arista
        A, B, C = np.array([[0.0, 0, 0]]), np.array([[1.0, 0, 0]]), np.array([[0.0, 1, 0]])
        np.testing.assert_allclose(md.punto_mas_cercano(np.array([[0.2, 0.2, 1.0]]), A, B, C), [[0.2, 0.2, 0.0]])
        np.testing.assert_allclose(md.punto_mas_cercano(np.array([[-1.0, -1.0, 0.5]]), A, B, C), [[0.0, 0.0, 0.0]])
        np.testing.assert_allclose(md.punto_mas_cercano(np.array([[1.0, 1.0, 0.0]]), A, B, C), [[0.5, 0.5, 0.0]])

    def setUp(self):
        self.piel, self.caras = rejilla(11, 11, 0.1, z=0.0, desde=(-0.5, -0.5))
        self.T = md.triangulos(self.caras)
        # «pestañas»: tiras que salen de la piel (raíz a 0,001, punta a 0,1)
        A = []
        for x in np.linspace(-0.3, 0.3, 7):
            A += [(x, 0.0, 0.001), (x + 0.01, 0.0, 0.001), (x, 0.0, 0.1), (x + 0.01, 0.0, 0.1)]
        self.A0 = np.array(A)
        self.caras_acc = [[4 * k, 4 * k + 1, 4 * k + 3, 4 * k + 2] for k in range(7)]

    def _escena(self):
        esc = md.Escena(self.caras, [True] * len(self.caras), self.piel, 1.0, [0] * len(self.piel))
        esc.T_piel = self.T
        a = md.preparar_accesorio("pestanas", self.A0, self.caras_acc, esc, k=8)
        esc.accesorios = [a]
        return esc, a

    def test_distancia_con_signo(self):
        cerca = md.triangulos_cercanos(np.array([[0.05, 0.05, 0.2], [0.0, 0.0, -0.1]]), self.piel, self.T, 6)
        d = md.distancia_piel(np.array([[0.05, 0.05, 0.2], [0.0, 0.0, -0.1]]), self.piel, self.T, cerca)
        np.testing.assert_allclose(d, [0.2, -0.1], atol=1e-12)

    def test_anclas(self):
        rng = np.random.default_rng(5)
        p = np.column_stack([rng.uniform(-0.4, 0.4, 50), rng.uniform(-0.4, 0.4, 50), rng.uniform(-0.2, 0.2, 50)])
        cerca = md.triangulos_cercanos(p, self.piel, self.T, 8)
        tri, bar, s = md.anclas_piel(p, self.piel, self.T, cerca)
        q = md.punto_anclado(self.piel, self.T, tri, bar)
        np.testing.assert_allclose(q[:, :2], p[:, :2], atol=1e-12)      # la piel es el plano z = 0
        np.testing.assert_allclose(s, p[:, 2], atol=1e-12)
        np.testing.assert_allclose(bar.sum(1), 1.0, atol=1e-12)
        self.assertTrue((bar > -1e-12).all())
        M = giro_y(40.0).T                                               # el ancla va con la piel
        np.testing.assert_allclose(md.punto_anclado(self.piel @ M, self.T, tri, bar), q @ M, atol=1e-12)
        r0 = md.relativa_ancla(p, self.piel, self.T, tri, bar)
        np.testing.assert_allclose(r0[:, 2], s, atol=1e-12)              # la tercera, la distancia con signo
        np.testing.assert_allclose(md.relativa_ancla(p @ M, self.piel @ M, self.T, tri, bar), r0, atol=1e-12)
        P = self.piel + np.array([0.3, 0.0, 0.0])                       # la piel resbala: el ancla se va con ella
        r1 = md.relativa_ancla(p, P, self.T, tri, bar)
        np.testing.assert_allclose(np.linalg.norm(r1 - r0, axis=1), 0.3, atol=1e-12)
        np.testing.assert_allclose(r1[:, 2], r0[:, 2], atol=1e-12)

    def test_desliza_y_lejos(self):
        esc, a = self._escena()
        self.assertEqual(int(a["cerca"].sum()), 14)                      # las puntas, a 0,1 D, no
        self.assertEqual(int(a["raiz"].sum()), 14)
        P = self.piel + np.array([0.05, 0.0, 0.0])                       # la piel resbala de lado bajo las raíces
        d = md.medir_pose(esc, P, accesorios={"pestanas": self.A0})["accesorios"]["pestanas"]
        self.assertAlmostEqual(d["deriva_D"], 0.05, places=6)            # resbala 0,05 (por la normal, nada)
        self.assertLess(d["separa_D"] + d["acerca_D"], 1e-9)
        self.assertEqual(d["cruzan"], 0)

    def test_raiz_sin_nada_pegado(self):
        esc, _ = self._escena()
        A = self.A0 + np.array([0.0, 0.0, 0.05])                         # flota a 0,05 (unas gafas): lo más pegado
        a = md.preparar_accesorio("gafas", A, self.caras_acc, esc, k=8)
        self.assertEqual(int(a["raiz"].sum()), 14)
        self.assertEqual(int(a["cerca"].sum()), 14)

    def test_muestras(self):
        A = np.concatenate([self.A0, np.stack([np.zeros(900), np.zeros(900), np.linspace(0.2, 1.0, 900)], 1)])
        m = md.muestras_accesorio(A, self.piel, np.ones(len(self.piel), dtype=bool), 1.0, raices=14, resto=10)
        raices = np.nonzero(self.A0[:, 2] < 0.01)[0]
        self.assertTrue(set(raices) <= set(m.tolist()))
        self.assertEqual(len(m), 24)

    def test_reposo_giro_y_suelto(self):
        esc, a = self._escena()
        np.testing.assert_allclose(a["s0"], self.A0[a["muestras"], 2], atol=1e-12)
        cero = md.medir_pose(esc, self.piel, accesorios={"pestanas": self.A0})["accesorios"]["pestanas"]
        self.assertEqual((cero["deriva_D"], cero["cruzan"], cero["vueltas"]), (0.0, 0, 0))
        # la cabeza gira con el accesorio (rígido): nada
        M = giro_y(30.0).T
        m = md.medir_pose(esc, self.piel @ M, accesorios={"pestanas": self.A0 @ M})
        g = m["accesorios"]["pestanas"]
        self.assertLess(g["deriva_D"], 1e-9)
        self.assertEqual((g["cruzan"], g["vueltas"]), (0, 0))
        self.assertEqual(m["nota"], m["nota_v2"])  # los accesorios no van en la nota
        # la piel baja 0,05 y el accesorio no la sigue (suelto): se separa
        P = self.piel - np.array([0.0, 0.0, 0.05])
        s = md.medir_pose(esc, P, accesorios={"pestanas": self.A0})["accesorios"]["pestanas"]
        self.assertAlmostEqual(s["separa_D"], 0.05, places=9)
        self.assertAlmostEqual(s["deriva_D"], 0.05, places=9)
        self.assertEqual(s["cruzan"], 0)
        # la piel sube 0,05: las raíces la cruzan
        c = md.medir_pose(esc, self.piel + np.array([0.0, 0.0, 0.05]),
                          accesorios={"pestanas": self.A0})["accesorios"]["pestanas"]
        self.assertAlmostEqual(c["acerca_D"], 0.05, places=9)
        self.assertEqual(c["cruzan"], 14)  # las 14 raíces quedan 0,049 por debajo
        # una pestaña se da la vuelta (su punta baja por debajo de la raíz y cruza al otro lado)
        A = self.A0.copy()
        A[0] = (self.A0[1][0], 0.0, 0.001)
        A[1] = (self.A0[0][0], 0.0, 0.001)
        v = md.medir_pose(esc, self.piel, accesorios={"pestanas": A})["accesorios"]["pestanas"]
        self.assertEqual(v["vueltas"], 1)


class NotaYResumen(unittest.TestCase):
    def test_terminos(self):
        m = {"parpado_despegado": {"L": {"max_D": 0.02}, "R": {"max_D": 0.5}},
             "rendija_labios": {"cerrada": True, "max_D": 0.03, "dientes_visibles": True, "dientes_area_D2": 0.002}}
        t = md._terminos_nuevos(m)
        self.assertAlmostEqual(t["parpado"], 10.0)
        self.assertAlmostEqual(t["rendija"], min(md.PESO_RENDIJA * (0.03 - md.RENDIJA_INVISIBLE), 10.0) +
                               min(md.PESO_DIENTES_VISTOS * 0.002, 5.0))
        m = {"parpado_despegado": {"L": {"max_D": 0.002}}, "rendija_labios": {"cerrada": True, "max_D": 0.002}}
        self.assertEqual(md._terminos_nuevos(m), {"parpado": 0.0, "rendija": 0.0})  # lo que no se ve no cuenta
        self.assertEqual(md._terminos_nuevos({"rendija_labios": {"cerrada": False}}), {})

    def test_resumir_con_lo_nuevo(self):
        medidas = {
            "a": {"nota": 3.0, "nota_v2": 1.0, "vueltas": {"n": 0}, "dobleces": {"n": 0}, "picos": {"n": 0, "max": 0},
                  "estiramiento": {"n_largas": 0, "n_cortas": 0, "max": 1.0}, "penetracion": {}, "area_pct": 0.0,
                  "parpado_despegado": {"L": {"max_D": 0.02}},
                  "rendija_labios": {"cerrada": True, "max_D": 0.01, "dientes_visibles": True, "dientes_area_D2": 1e-4},
                  "accesorios": {"pelo": {"deriva_D": 0.003, "vueltas": 2}}},
            "b": {"nota": 1.0, "vueltas": {"n": 0}, "dobleces": {"n": 0}, "picos": {"n": 0, "max": 0},
                  "estiramiento": {"n_largas": 0, "n_cortas": 0, "max": 1.0}, "penetracion": {}, "area_pct": 0.0}}
        res = md.resumir(medidas)
        self.assertEqual(res["nota"], 2.0)
        self.assertEqual(res["nota_v2"], 1.0)  # «b» no tiene nota_v2: cuenta su nota
        self.assertEqual(res["boca_cerrada"], {"poses": 1, "con_rendija": 1, "con_dientes_vistos": 1})
        self.assertEqual(res["parpado_despegado"]["poses"], 1)
        self.assertEqual(res["peores"]["acc_vueltas"], [["a", 2]])
        self.assertEqual(res["peores"]["rendija_labios_D"], [["a", 0.01]])


class Comparar(unittest.TestCase):
    def _info(self, nombre, notas, v2=None, extra=None):
        poses = {}
        for k, n in notas.items():
            m = {"nota": n, "vueltas": {"n": 0}, "picos": {"n": 0}, "dobleces": {"n": 0}, "penetracion": {}}
            if v2 is not None:
                m["nota_v2"] = v2[k]
                m.update(extra or {})
            poses[k] = m
        return {"nombre": nombre, "D": 1.0, "poses": poses, "accesorios": {} if v2 is not None else None}

    def test_con_archivos_de_antes_compara_nota_v2(self):
        viejo = self._info("X_facerig", {"a": 1.0, "b": 2.0})
        nuevo = self._info("X_facerig", {"a": 5.0, "b": 2.5, "c": 9.0}, v2={"a": 1.0, "b": 2.0, "c": 3.0})
        campo_a, campo_b = comparar_medidas.campos_nota(viejo, nuevo)
        self.assertEqual((campo_a, campo_b), ("nota", "nota_v2"))
        poses = ["a", "b"]
        ra = comparar_medidas.resumen(viejo, poses, campo_a)
        rb = comparar_medidas.resumen(nuevo, poses, campo_b)
        self.assertEqual(ra["nota"], rb["nota"])
        self.assertEqual(comparar_medidas.campos_nota(nuevo, nuevo), ("nota", "nota"))

    def test_filas_nuevas(self):
        extra = {"parpado_despegado": {"L": {"max_D": 0.02, "n": 3}},
                 "rendija_labios": {"cerrada": True, "max_D": 0.03, "dientes_visibles": True, "dientes_area_D2": 0.001},
                 "accesorios": {"pelo": {"deriva_D": 0.004, "vueltas": 1, "cruzan": 2}}}
        nuevo = self._info("X", {"a": 5.0}, v2={"a": 1.0}, extra=extra)
        r = comparar_medidas.resumen(nuevo, ["a"], "nota")
        self.assertEqual(r["despegado"], 0.02)
        self.assertEqual(r["rendija"], 0.03)
        self.assertEqual(r["poses_dientes"], 1)
        self.assertEqual(r["acc_deriva"], 0.004)
        self.assertEqual(r["acc_vueltas"], 1)
        viejo = self._info("X", {"a": 1.0})
        r = comparar_medidas.resumen(viejo, ["a"], "nota")
        self.assertIsNone(r["despegado"])  # en un archivo de antes no está: no se compara
        sin = self._info("X", {"a": 5.0}, v2={"a": 1.0}, extra=extra)
        sin["accesorios"] = None           # un FaceRig que no une accesorios: no se midieron
        r = comparar_medidas.resumen(sin, ["a"], "nota")
        self.assertIsNone(r["acc_deriva"])
        self.assertIsNone(r["acc_vueltas"])
        self.assertEqual(r["despegado"], 0.02)


class PruebaCabezas(unittest.TestCase):
    def _modulo(self):
        spec = importlib.util.spec_from_file_location("prueba_cabezas_r3", os.path.join(HERRAMIENTAS,
                                                                                         "prueba_cabezas.py"))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod

    def test_argumentos(self):
        pc = self._modulo()
        salida, rutas, modo = pc.argumentos(["out", "a.mb", "--plantilla", "sugerida", "b.fbx"])
        self.assertEqual(modo, "sugerida")
        self.assertEqual([os.path.basename(r) for r in rutas], ["a.mb", "b.fbx"])
        self.assertEqual(pc.argumentos(["out", "a.mb"])[2], "forzada")
        self.assertIsNone(pc.argumentos(["out", "a.mb", "--plantilla", "otra"]))
        self.assertIsNone(pc.argumentos(["out", "--plantilla", "cartoon"]))
        self.assertEqual(set(pc.MODOS), {"forzada", "sugerida", "sugerida_limpia", "realista", "cartoon"})


if __name__ == "__main__":
    unittest.main()
