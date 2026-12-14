"""Medidas de la ronda 4 (versión 4) de herramientas/medir_deformaciones.py sobre mallas diminutas (sin Maya): el
párpado despegado contra la malla del ojo deformado, el ojo abierto por el filo de los párpados, el ojo que tiene que
cerrar y se ve de frente, el lagrimal, los dientes de abajo y la punta de la lengua, la nota con ``nota_v3`` aparte,
las poses nuevas de la mandíbula de lado y lo que compara comparar_medidas entre versiones."""

import math
import os
import sys
import unittest

try:
    import numpy as np
except ImportError:  # herramientas de medida: solo para desarrollar, con numpy (Maya 2027)
    raise unittest.SkipTest("sin numpy")

HERRAMIENTAS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "herramientas")
sys.path.insert(0, HERRAMIENTAS)

import comparar_medidas  # noqa: E402
import medir_deformaciones as md  # noqa: E402
from test_medida_r3 import OM, _Fn, esfera, giro_y, rejilla  # noqa: E402


def squash_no_afin(V, c, k=0.6):
    """Un squash que no es afín (como el de «estirar» en el ojo): encoge en Y la parte de detrás del ojo (más cuanto
    más detrás) y deja la de delante. Su ajuste afín encoge también la de delante: los párpados, que siguen al ojo,
    parecen despegados. Devuelve los puntos deformados."""
    W = np.asarray(V, dtype=float) - c
    W[:, 1] *= 1.0 - k * np.clip(-W[:, 2], 0.0, None)  # detrás (z < 0) encoge; delante no
    return W + c


def plano_con_hueco(x0, x1, y0, y1, paso, z, hueco):
    """Malla plana de quads en z (de x0 a x1, de y0 a y1) sin las caras cuyo centro cae en ``hueco``
    (``(hx0, hx1, hy0, hy1)``). Devuelve (puntos, caras)."""
    nx = int(round((x1 - x0) / paso)) + 1
    ny = int(round((y1 - y0) / paso)) + 1
    P, caras = rejilla(nx, ny, paso, z=z, desde=(x0, y0))
    hx0, hx1, hy0, hy1 = hueco
    quedan = []
    for q in caras:
        cx, cy = P[q, 0].mean(), P[q, 1].mean()
        if not (hx0 < cx < hx1 and hy0 < cy < hy1):
            quedan.append(q)
    return P, quedan


class RayosConTriangulo(unittest.TestCase):
    def test_punto_de_corte_y_como_antes(self):
        V, T = esfera(1.0, 24, 48)
        rng = np.random.default_rng(3)
        d = rng.normal(size=(40, 3))
        d /= np.linalg.norm(d, axis=1)[:, None]
        t, tri, a, b = md.rayos_con_triangulo(np.zeros(3), d, V, T)
        self.assertTrue((tri >= 0).all())
        np.testing.assert_allclose(t, md.rayos_desde(np.zeros(3), d, V, T))
        p = V[T[tri, 0]] * (1 - a - b)[:, None] + V[T[tri, 1]] * a[:, None] + V[T[tri, 2]] * b[:, None]
        np.testing.assert_allclose(p, d * t[:, None], atol=1e-9)
        # sin corte: -1 y NaN
        t, tri, a, b = md.rayos_con_triangulo(np.array([5.0, 0.0, 0.0]), np.array([[1.0, 0.0, 0.0]]), V, T)
        self.assertEqual(int(tri[0]), -1)
        self.assertTrue(np.isnan(t[0]))


class DespegadoContraLaMalla(unittest.TestCase):
    """(a) El párpado despegado contra el ojo deformado: el squash de «estirar» no es afín y el ajuste afín daba
    párpados despegados que no lo están (N3 y O1, ``C_estirar_CTRL.translateY=-1.0``)."""

    def setUp(self):
        self.V0, self.T = esfera(1.0, 48, 96)
        self.c0 = np.zeros(3)
        x = np.linspace(-0.5, 0.5, 20)
        d = np.concatenate([np.stack([x, np.full(20, 0.35), np.zeros(20)], 1),
                            np.stack([x, np.full(20, -0.3), np.zeros(20)], 1)])
        d[:, 2] = np.sqrt(1.0 - (d[:, :2] ** 2).sum(1))
        self.borde = d * 1.01
        self.idx = np.arange(len(self.borde))
        self.base0 = np.linalg.norm(self.borde, axis=1)

    def medir(self, P, V):
        c, M = md.deformacion_ojo(self.V0, V, self.c0)
        afin = md.despegado_parpado(P, self.idx, c, M, self.base0)
        malla = md.despegado_malla(P, self.idx, c, V, self.V0, self.c0, self.T, self.base0)
        return afin, malla

    def test_reposo_giro_y_escala_como_antes(self):
        for G in (np.eye(3), giro_y(20.0).T, np.eye(3) * 1.5):
            afin, malla = self.medir(self.borde @ G, self.V0 @ G)
            np.testing.assert_allclose(malla, afin, atol=1e-6)
            self.assertLess(np.abs(malla).max(), 1e-6)

    def test_squash_que_no_es_afin(self):
        V = squash_no_afin(self.V0, self.c0)
        P = squash_no_afin(self.borde, self.c0)          # los párpados siguen al ojo
        afin, malla = self.medir(P, V)
        self.assertGreater(afin.max(), 0.01)             # el ajuste afín los da por despegados
        self.assertLess(np.abs(malla).max(), 0.002)      # contra la malla, pegados
        self.assertLess(np.fmin(afin, malla).max(), 0.002)

    def test_despegado_de_verdad_sigue_contando(self):
        V = squash_no_afin(self.V0, self.c0)
        P = squash_no_afin(self.borde, self.c0)
        P[:10] = P[:10] * (1.05 / 1.01)                  # diez se separan un 4 % más del ojo deformado
        afin, malla = self.medir(P, V)
        self.assertGreater(np.fmin(afin, malla)[:10].min(), 0.03)

    def test_sin_corte_se_queda_lo_afin(self):
        P = self.borde.copy()
        lejos = self.V0 + np.array([10.0, 0.0, 0.0])      # el ojo deformado, lejos de los rayos
        malla = md.despegado_malla(P, self.idx, self.c0, lejos, self.V0, self.c0, self.T, self.base0)
        self.assertTrue(np.isnan(malla).all())
        afin = np.zeros(len(P))
        self.assertTrue(np.isfinite(np.fmin(afin, malla)).all())


class FiloDeLosParpados(unittest.TestCase):
    """(b) El ojo abierto por lo que se ve de los párpados (su filo), no solo por el borde: en O4 el borde queda a
    5° y el filo de arriba baja por delante del de abajo (el ojo se ve cerrado)."""

    def setUp(self):
        # dos tiras de piel delante de un ojo de radio 1 (centro en el origen): la de arriba, con el borde abajo
        # (fila 0, y = 0.1), y la de abajo, con el borde arriba (y = -0.1)
        ps, cs = rejilla(11, 4, 0.1, z=1.0, desde=(-0.5, 0.1))
        pi, ci = rejilla(11, 4, 0.1, z=1.0, desde=(-0.5, -0.4))
        self.R = np.concatenate([ps, pi])
        n = len(ps)
        caras = cs + [[v + n for v in q] for q in ci]
        self.esc = md.Escena(caras, [True] * len(caras), self.R, 1.0, [0] * len(self.R))
        self.arriba = list(range(0, 11))                 # fila de abajo de la tira de arriba
        self.abajo = [n + 3 * 11 + i for i in range(11)]  # fila de arriba de la tira de abajo
        self.borde = np.array(self.arriba + self.abajo)

    def filo(self):
        sup, inf = md.filo_parpados(self.esc.topo, self.R, self.arriba, self.abajo, 1.0, None, 0.5)
        return {"sup": sup, "inf": inf, "x_sup": self.R[sup, 0], "x_inf": self.R[inf, 0],
                "x_borde": self.R[self.borde, 0], "tramo": 0.05}

    def test_filo(self):
        f = self.filo()
        self.assertTrue(set(self.arriba) <= set(f["sup"].tolist()))
        self.assertTrue(set(self.abajo) <= set(f["inf"].tolist()))
        self.assertFalse(set(f["sup"].tolist()) & set(f["inf"].tolist()))
        # a menos de medio radio por la piel: las filas 0 a 4 (y hasta 0.5), y en la tira de 4 filas, todas
        self.assertEqual(len(f["sup"]), 44)

    def test_abierto_por_el_borde_y_cerrado_por_el_filo(self):
        f = self.filo()
        P = self.R.copy()
        self.assertTrue(md.ojo_abierto(P, self.borde, 11, np.zeros(3), 3.0).all())
        self.assertTrue(md.ojo_abierto(P, self.borde, 11, np.zeros(3), 3.0, f).all())
        # la fila 1 de la tira de arriba baja por delante del borde de abajo: el borde sigue a 11°, el filo no
        P[11:22, 1] = -0.12
        self.assertTrue(md.ojo_abierto(P, self.borde, 11, np.zeros(3), 3.0).all())
        self.assertFalse(md.ojo_abierto(P, self.borde, 11, np.zeros(3), 3.0, f).any())
        ab = md.aberturas(P, self.borde, 11, np.zeros(3), f)
        self.assertLess(ab.max(), 0.0)
        # solo en la mitad de la izquierda (x < 0): la otra mitad sigue abierta (el tramo es de ±0.05 en X)
        P = self.R.copy()
        P[11:16, 1] = -0.12
        abierto = md.ojo_abierto(P, self.borde, 11, np.zeros(3), 3.0, f)
        x = self.R[self.borde, 0]
        self.assertFalse(abierto[x < -0.05].any())
        self.assertTrue(abierto[x > 0.05].all())


class OjoQueNoCierra(unittest.TestCase):
    """(b) El ojo que tiene que cerrar (parpadeo a 1) y deja ver el globo de frente cuenta en la nota aunque el
    párpado no se despegue."""

    def setUp(self):
        self.V, self.T = esfera(1.0, 24, 48)
        self.rej = (-1.0, 1.0, 101, -1.0, 1.0, 101)     # celdas de 0.02

    def test_mascara_y_alto(self):
        P, caras = plano_con_hueco(-1.2, 1.2, -1.2, 1.2, 0.05, 1.2, (-0.3, 0.3, -0.05, 0.05))
        T = md.triangulos(caras)
        vista = md.ojo_a_la_vista(P, T, self.V, self.T, self.rej)
        alto, x, columnas = md.alto_columnas(vista, self.rej)
        self.assertAlmostEqual(alto, 0.1, delta=0.021)   # el hueco: 0.1 de alto
        self.assertAlmostEqual(columnas * 0.02, 0.6, delta=0.05)
        self.assertLessEqual(abs(x), 0.3)
        # sin hueco: nada
        P2, caras2 = plano_con_hueco(-1.2, 1.2, -1.2, 1.2, 0.05, 1.2, (0, 0, 0, 0))
        vista = md.ojo_a_la_vista(P2, md.triangulos(caras2), self.V, self.T, self.rej)
        self.assertEqual(int(vista.sum()), 0)
        self.assertEqual(md.alto_columnas(vista, self.rej), (0.0, None, 0))

    def test_rejilla(self):
        R = np.array([[0.0, 0.0, 0.0], [1.0, 0.5, 0.0], [0.5, -0.5, 0.0]])
        x0, x1, nx, y0, y1, ny = md.rejilla_ojo(R, [0, 1, 2], 1.0, 10.0, 0.001, 0.3)
        self.assertAlmostEqual(x0, -0.3)
        self.assertAlmostEqual(x1, 1.3)
        self.assertEqual(nx, 160)                         # 1.6 / 0.01
        self.assertEqual(ny, 160)
        self.assertEqual(md.rejilla_ojo(R, [0, 1, 2], 1.0, 1000.0)[2], 16)   # al menos 16
        self.assertEqual(md.rejilla_ojo(R, [0, 1, 2], 1.0, 0.1)[2], 400)     # como mucho 400
        self.assertEqual(md.rejilla_movida((0.0, 1.0, 5, 0.0, 2.0, 7), (0.5, -1.0, 9.0)), (0.5, 1.5, 5, -1.0, 1.0, 7))

    def test_ojos_que_cierran(self):
        self.assertEqual(md.ojos_que_cierran({"L_parpado_CTRL.parpadeo": 1.0}), ["L"])
        self.assertEqual(md.ojos_que_cierran({"L_parpado_CTRL.parpadeo": 1.0, "R_parpado_CTRL.parpadeo": 1.0}),
                         ["L", "R"])
        self.assertEqual(md.ojos_que_cierran({"L_parpado_CTRL.parpadeo": 0.5}), [])
        self.assertEqual(md.ojos_que_cierran(None), [])

    def _escena(self, hueco):
        """Una cabeza plana delante del ojo (z = 1.2) con un ``hueco``, y un ojo (L) de radio 1 detrás."""
        P, caras = plano_con_hueco(-1.2, 1.2, -1.2, 1.2, 0.05, 1.2, hueco)
        esc = md.Escena(caras, [True] * len(caras), P, 1.0, [0] * len(P))
        esc.T_cab = md.triangulos(caras)
        esc.ojos["L"] = {"candidatos": np.zeros(0, dtype=np.int64), "T": self.T, "radio": 1.0,
                         "hondura_reposo": np.zeros(0), "frac_reposo": np.zeros(0), "c0": np.zeros(3), "V0": self.V}
        fila = lambda y: [int(i) for i in np.nonzero(np.isclose(P[:, 1], y) & (np.abs(P[:, 0]) < 0.6))[0]]
        arriba, abajo = fila(0.05), fila(-0.05)
        izq = int(np.nonzero(np.isclose(P[:, 1], 0.0) & np.isclose(P[:, 0], -0.6))[0][0])
        der = int(np.nonzero(np.isclose(P[:, 1], 0.0) & np.isclose(P[:, 0], 0.6))[0][0])
        esc.cierre["L"] = {"rejilla": self.rej, "arriba": arriba, "abajo": abajo, "esquinas": [izq, der],
                           "pliegue": np.ones(len(esc.topo.interiores), dtype=bool), "angulo_reposo": 0.0}
        return esc, P

    def test_en_medir_pose_y_nota(self):
        esc, P = self._escena((-0.3, 0.3, -0.05, 0.05))
        ojos = {"L": (np.zeros(3), self.V)}
        m = md.medir_pose(esc, P, ojos, cierran=["L"])
        c = m["cierre_ojo"]["L"]
        self.assertGreater(c["px"], 0)
        self.assertAlmostEqual(c["alto_D"], 0.1, delta=0.021)
        self.assertEqual(m["nota_v3"], m["nota_v2"])     # en la versión 3 no contaba
        termino = min(md.PESO_CIERRE * (c["alto_D"] - md.CIERRE_INVISIBLE), 10.0) + \
            min(md.PESO_OJO_VISTO * c["area_D2"], 5.0)
        self.assertAlmostEqual(m["nota"] - m["nota_v3"], termino, places=3)
        self.assertIn("L", m["lagrimal"])
        # sin cerrar el ojo en la pose (cierran vacío): no se mide
        m = md.medir_pose(esc, P, ojos)
        self.assertNotIn("cierre_ojo", m)
        self.assertEqual(m["nota"], m["nota_v3"])
        # cerrado del todo: cero
        esc, P = self._escena((0, 0, 0, 0))
        m = md.medir_pose(esc, P, ojos, cierran=["L"])
        self.assertEqual(m["cierre_ojo"]["L"]["px"], 0)
        self.assertEqual(m["nota"], m["nota_v3"])
        # el ojo se mueve con la cabeza: la rejilla va con su centro
        d = np.array([0.4, -0.2, 0.0])
        esc, P = self._escena((-0.3, 0.3, -0.05, 0.05))
        m = md.medir_pose(esc, P + d, {"L": (d, self.V + d)}, cierran=["L"])
        self.assertAlmostEqual(m["cierre_ojo"]["L"]["alto_D"], 0.1, delta=0.021)


class Lagrimal(unittest.TestCase):
    """P04: el lagrimal con el ojo cerrado (aparte, no va en la nota)."""

    def setUp(self):
        x = np.linspace(0.1, 0.9, 9)
        # esquinas: el lagrimal en x = 0 (más cerca de X = 0) y la otra en x = 1
        self.R = np.concatenate([np.stack([x, 0.3 * np.sin(np.pi * x), np.zeros(9)], 1),
                                 np.stack([x, -0.2 * np.sin(np.pi * x), np.zeros(9)], 1),
                                 [[0.0, 0.0, 0.0], [1.0, 0.0, 0.0]]])
        self.arriba, self.abajo, self.esquinas = list(range(9)), list(range(9, 18)), [19, 18]

    def cerrado(self, alto_arriba=0.0):
        """Los dos bordes juntos (y = 0) salvo ``alto_arriba`` en el de arriba junto al lagrimal (x <= 0.2)."""
        P = self.R.copy()
        P[:18, 1] = 0.0
        P[[0, 1], 1] = alto_arriba
        return P

    def test_esquina_dentro(self):
        self.assertEqual(md.esquina_dentro(self.R, self.esquinas), (18, 19))
        self.assertEqual(md.esquina_dentro(self.R, [18, 19]), (18, 19))

    def test_angulo(self):
        a = md.angulo_lagrimal(self.R, self.R, self.arriba, self.abajo, self.esquinas, 0.1)
        esperado = math.degrees(math.atan2(0.3 * math.sin(0.1 * math.pi), 0.1) +
                                math.atan2(0.2 * math.sin(0.1 * math.pi), 0.1))
        self.assertAlmostEqual(a, esperado, places=6)
        self.assertAlmostEqual(md.angulo_lagrimal(self.cerrado(), self.R, self.arriba, self.abajo, self.esquinas),
                               0.0, places=6)
        self.assertGreater(md.angulo_lagrimal(self.cerrado(0.05), self.R, self.arriba, self.abajo, self.esquinas),
                           20.0)

    def test_hueco(self):
        u, h = md.hueco_frente(self.cerrado(), self.R, self.arriba, self.abajo, self.esquinas)
        np.testing.assert_allclose(u, np.linspace(0.1, 0.9, 9))
        np.testing.assert_allclose(h, 0.0, atol=1e-12)
        u, h = md.hueco_frente(self.cerrado(0.05), self.R, self.arriba, self.abajo, self.esquinas)
        self.assertAlmostEqual(float(h[u < 0.3].max()), 0.05)
        P = self.cerrado()
        P[:9, 1] = -0.02                                  # el de arriba baja por delante: negativo
        self.assertLess(md.hueco_frente(P, self.R, self.arriba, self.abajo, self.esquinas)[1].max(), 0.0)


class DientesDeAbajo(unittest.TestCase):
    """P02: los dientes de abajo tapados en el centro y a la vista a los lados con la boca abierta (aparte)."""

    def setUp(self):
        self.I, caras = rejilla(61, 6, 0.01, z=0.5, desde=(-0.3, -0.05))   # x de -0.3 a 0.3, y de -0.05 a 0
        self.T_I = md.triangulos(caras)

    def franjas(self, hueco):
        P, caras = plano_con_hueco(-0.5, 0.5, -0.3, 0.3, 0.02, 1.0, hueco)
        return md.franjas_dientes(P, md.triangulos(caras), self.I, self.T_I, 1.0, celdas=60, franja=0.05)

    def test_centro_tapado_y_lados_a_la_vista(self):
        # la boca abierta solo a los lados (el labio de abajo tapa el centro): huecos
        P, caras = plano_con_hueco(-0.5, 0.5, -0.3, 0.3, 0.02, 1.0, (-0.26, 0.26, -0.1, 0.1))
        tapa, caras_tapa = rejilla(13, 11, 0.02, z=1.1, desde=(-0.12, -0.1))  # una tira delante del centro
        n = len(P)
        P = np.concatenate([P, tapa])
        T = md.triangulos(caras + [[v + n for v in q] for q in caras_tapa])
        f = md.franjas_dientes(P, T, self.I, self.T_I, 1.0, celdas=60, franja=0.05)
        r = md.resumen_franjas(f, 0.1, 0.25)
        self.assertEqual(r["centro_px"], 0)
        self.assertGreater(r["lados_frac"], 0.5)
        self.assertTrue(r["huecos"])
        # todo a la vista: no
        r = md.resumen_franjas(self.franjas((-0.26, 0.26, -0.1, 0.1)), 0.1, 0.25)
        self.assertGreater(r["centro_frac"], 0.9)
        self.assertFalse(r["huecos"])
        # todo tapado: no
        r = md.resumen_franjas(self.franjas((0, 0, 0, 0)), 0.1, 0.25)
        self.assertEqual(r["centro_px"] + r["lados_px"], 0)
        self.assertFalse(r["huecos"])

    def test_franja_del_centro_sin_signo(self):
        # los dientes corridos un pelo a la izquierda: la franja del centro es 0.0, no -0.0 (el JSON sería distinto
        # de una pasada a otra por el último bit de las posiciones)
        P, caras = plano_con_hueco(-0.5, 0.5, -0.3, 0.3, 0.02, 1.0, (-0.26, 0.26, -0.1, 0.1))
        I = self.I - np.array([1e-13, 0.0, 0.0])
        f = md.franjas_dientes(P, md.triangulos(caras), I, self.T_I, 1.0, celdas=60, franja=0.05)
        ceros = [x for x in f if x == 0.0]
        self.assertEqual(len(ceros), 1)
        self.assertEqual(math.copysign(1.0, ceros[0]), 1.0)

    def test_los_de_arriba_tapan(self):
        P, caras = plano_con_hueco(-0.5, 0.5, -0.3, 0.3, 0.02, 1.0, (-0.26, 0.26, -0.1, 0.1))
        S = self.I + np.array([0.0, 0.0, 0.1])            # los de arriba, delante de los de abajo
        f = md.franjas_dientes(P, md.triangulos(caras), self.I, self.T_I, 1.0, S, self.T_I, celdas=60)
        self.assertEqual(sum(v for v, n in f.values()), 0)


class PuntaDeLaLengua(unittest.TestCase):
    def test_delante_y_encima(self):
        I = np.array([[x, y, z] for x in (-0.1, 0.0, 0.1) for y in (-0.1, 0.0) for z in (0.0, 0.05)])
        L = np.array([[0.0, -0.05, -0.2], [0.0, 0.03, 0.09]])
        delante, encima = md.punta_lengua(L, I, 1.0)
        self.assertAlmostEqual(delante, 0.04)
        self.assertAlmostEqual(encima, 0.03)
        delante, encima = md.punta_lengua(L - np.array([0.0, 0.0, 0.1]), I, 1.0)
        self.assertLess(delante, 0.0)


class NotaV3YResumen(unittest.TestCase):
    def test_terminos(self):
        m = {"parpado_despegado": {"L": {"max_D": 0.001, "max_v3_D": 0.0125}},
             "rendija_labios": {"cerrada": True, "max_D": 0.0075, "dientes_area_D2": 0.002},
             "cierre_ojo": {"L": {"alto_D": 0.0075, "area_D2": 0.001}, "R": {"alto_D": 0.0, "area_D2": 0.0005}}}
        v4 = md._terminos_nuevos(m)
        v3 = md._terminos_v3(m)
        self.assertAlmostEqual(v4["parpado"], 0.0)
        self.assertAlmostEqual(v3["parpado"], 1.0)
        self.assertAlmostEqual(v4["rendija"], 1.0 + 2.0)
        self.assertAlmostEqual(v3["rendija"], v4["rendija"])
        self.assertAlmostEqual(v4["cierre"], 1.0 + 1.5)
        self.assertNotIn("cierre", v3)
        # un archivo de la versión 3 (sin max_v3_D): su max_D
        self.assertAlmostEqual(md._terminos_v3({"parpado_despegado": {"L": {"max_D": 0.0125}}})["parpado"], 1.0)

    def test_resumir(self):
        medidas = {"a": {"nota": 3.0, "nota_v2": 1.0, "nota_v3": 2.0, "tipo": "canal",
                         "cierre_ojo": {"L": {"alto_D": 0.004, "px": 3}},
                         "lagrimal": {"L": {"angulo": 12.0, "pliegues": 1}},
                         "dientes_inf": {"huecos": True}, "lengua": {"pasa": True, "encima_D": 0.01}},
                   "b": {"nota": 1.0, "nota_v2": 1.0, "nota_v3": 1.0, "tipo": "canal"}}
        claves = dict(md.CLAVES_RESUMEN)
        self.assertEqual(claves["nota_v3"](medidas["a"]), 2.0)
        self.assertEqual(claves["ojo_sin_cerrar_D"](medidas["a"]), 0.004)
        self.assertEqual(claves["lengua_encima_D"](medidas["a"]), 0.01)
        self.assertEqual(claves["ojo_sin_cerrar_D"](medidas["b"]), 0.0)


class PosesNuevas(unittest.TestCase):
    def test_mandibula_de_lado_con_la_boca_cerrada(self):
        combos = dict(md.COMBINACIONES)
        for nombre in ("sonrisa+lado", "fruncir_U+lado", "cerrar+lado"):
            self.assertIn(nombre, combos)
            self.assertEqual(combos[nombre]["C_mandibula_CTRL.translateX"], 1.0)
            self.assertTrue(md.boca_cerrada(combos[nombre]))
        for canal in ("C_mandibula_CTRL.translateX", "C_mandibula_CTRL.translateZ"):
            for v in (-1.0, 1.0):
                self.assertTrue(md.boca_cerrada({canal: v}))
        self.assertEqual(md.VERSION, 4)

    def test_leer_pose_con_lengua(self):
        R = np.array([[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0]])
        esc = md.Escena([[0, 1, 2]], [True], R, 1.0, [0, 0, 0])
        esc.fn = _Fn(R)
        esc.fn_ojos, esc.fn_dientes = {}, []
        esc.fn_lengua = _Fn(R * 2.0)
        salida = md.leer_pose_completa(esc, None, OM, extra=True)
        self.assertEqual(len(salida), 5)
        np.testing.assert_allclose(salida[4]["lengua"], R * 2.0)
        self.assertEqual(len(md.leer_pose_completa(esc, None, OM)), 4)


class CompararVersiones(unittest.TestCase):
    def info(self, version, nota=1.0):
        pose = {"nota": nota, "vueltas": {"n": 0}, "picos": {"n": 0}, "dobleces": {"n": 0},
                "parpado_despegado": {"L": {"max_D": 0.001}}}
        if version >= 3:
            pose["nota_v2"] = nota - 0.5
        if version >= 4:
            pose["nota_v3"] = nota - 0.2
            pose["parpado_despegado"]["L"]["max_v3_D"] = 0.009
            pose["cierre_ojo"] = {"L": {"alto_D": 0.006}}
        return {"nombre": "x", "poses": {"p": pose}, "accesorios": None}

    def test_version_y_campos(self):
        v2, v3, v4 = self.info(2), self.info(3), self.info(4)
        self.assertEqual([comparar_medidas.version_de(i) for i in (v2, v3, v4)], [2, 3, 4])
        self.assertEqual(comparar_medidas.campos_nota(v3, v4), ("nota", "nota_v3"))
        self.assertEqual(comparar_medidas.campos_nota(v4, v3), ("nota_v3", "nota"))
        self.assertEqual(comparar_medidas.campos_nota(v2, v4), ("nota", "nota_v2"))
        self.assertEqual(comparar_medidas.campos_nota(v4, v4), ("nota", "nota"))
        self.assertEqual(comparar_medidas.campos_nota(v4, v4, 3), ("nota_v3", "nota_v3"))
        self.assertEqual(comparar_medidas.campos_nota(v3, v3), ("nota", "nota"))

    def test_resumen(self):
        v4 = self.info(4)
        r = comparar_medidas.resumen(v4, ["p"], "nota_v3", 3)
        self.assertAlmostEqual(r["nota"], 0.8)
        self.assertEqual(r["despegado"], 0.009)
        self.assertIsNone(r["ojo_sin_cerrar"])
        r = comparar_medidas.resumen(v4, ["p"], "nota_v2", 2)
        self.assertEqual(r["despegado"], 0.009)
        self.assertIsNone(r["poses_sin_cerrar"])
        r = comparar_medidas.resumen(v4, ["p"])
        self.assertEqual(r["despegado"], 0.001)
        self.assertEqual(r["ojo_sin_cerrar"], 0.006)
        self.assertEqual(r["poses_sin_cerrar"], 1)


if __name__ == "__main__":
    unittest.main()
