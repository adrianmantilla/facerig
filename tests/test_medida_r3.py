"""Medidas de la ronda 3 de herramientas/medir_deformaciones.py sobre mallas diminutas (sin Maya): el ojo deformado
(su centro y lo que se mete la piel con el squash) y el párpado despegado; y las opciones de prueba_cabezas y
comparar_medidas."""

import importlib.util
import math
import os
import sys
import unittest

import numpy as np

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
