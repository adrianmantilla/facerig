"""Pruebas de las formas de partida sin Maya: dientes, boca que se encoge, normales suavizadas, cerrar los labios
y peso de las formas con varios conductores."""

import math
import unittest

import sintetica
from facerig import controles, formas, pesos, plantillas, poses, zonas


class Dientes(unittest.TestCase):
    """``Dientes.falta``: cuánto hay que adelantar un punto para que no se meta en los dientes."""

    def setUp(self):
        # dientes planos en z = 0 (D = 1)
        self.dientes = formas.Dientes([(x * 0.01, y * 0.01, 0.0) for x in range(-50, 51) for y in range(-20, 21)],
                                      1.0)
        self.margen = formas.MARGEN_DIENTES

    def test_lo_de_delante_se_queda_a_un_margen(self):
        # a 0,3 por delante, la forma lo mete 0,5: acaba a un margen por delante
        self.assertAlmostEqual(self.dientes.falta((0.0, 0.0, 0.3), (0.0, 0.0, -0.5)), self.margen + 0.2)
        # si no llega a los dientes, nada
        self.assertEqual(self.dientes.falta((0.0, 0.0, 0.3), (0.0, 0.0, -0.1)), 0.0)

    def test_lo_pegado_conserva_su_hueco(self):
        # a 0,01 (menos que el margen): se queda a 0,01, no se aparta más
        self.assertAlmostEqual(self.dientes.falta((0.0, 0.0, 0.01), (0.0, 0.0, -0.1)), 0.1)
        # quieto no se mueve aunque esté más cerca que el margen
        self.assertEqual(self.dientes.falta((0.0, 0.0, 0.01), (0.0, 0.0, 0.0)), 0.0)

    def test_lo_algo_metido_no_se_mete_mas_ni_se_saca(self):
        # ya estaba algo metido (menos que el margen): se queda igual de metido
        self.assertAlmostEqual(self.dientes.falta((0.0, 0.0, -0.02), (0.0, 0.0, -0.01)), 0.01)
        self.assertEqual(self.dientes.falta((0.0, 0.0, -0.02), (0.05, 0.0, 0.0)), 0.0)

    def test_lo_que_solo_parece_metido_no_acaba_dentro(self):
        # un escalón en los dientes: de x = 0,22 en adelante están 0,05 más adelante. El punto en x = 0,19 está
        # delante de los dientes que tiene detrás (z = 0) y solo por detrás de los de la celda de al lado: al
        # moverse hasta x = 0,25 acaba justo delante de los que tiene detrás entonces, no 0,035 dentro
        dientes = formas.Dientes([(x * 0.01, y * 0.01, 0.05 if x >= 22 else 0.0) for x in range(-50, 51)
                                  for y in range(-20, 21)], 1.0)
        p = (0.19, 0.0, 0.015)
        self.assertAlmostEqual(dientes.falta(p, (0.06, 0.0, 0.0)), 0.035)
        self.assertAlmostEqual(dientes.falta(p, (0.06, 0.0, 0.0), suelo=False), 0.0)  # sin suelo: 0,035 dentro
        self.assertEqual(dientes.falta(p, (0.0, 0.01, 0.0)), 0.0)  # si los de detrás siguen igual, nada
        # lo que sí estaba metido en sus dientes se queda igual de metido
        self.assertEqual(dientes.falta((0.25, 0.0, 0.04), (0.03, 0.0, 0.0)), 0.0)
        self.assertAlmostEqual(dientes.falta((0.25, 0.0, 0.04), (0.03, 0.0, -0.02)), 0.02)
        # apartar lo lleva igual
        salida = {0: [0.06, 0.0, 0.0]}
        dientes.apartar(salida, [p], suelo=False)
        self.assertEqual(salida[0], [0.06, 0.0, 0.0])
        dientes.apartar(salida, [p])
        self.assertAlmostEqual(salida[0][2], 0.035)

    def test_nunca_mas_de_lo_que_la_forma_lo_mueve(self):
        # los dientes de al lado están más adelantados: se adelanta hasta un margen, pero no más de lo que se mueve
        dientes = formas.Dientes([(x * 0.01, 0.0, 0.3 if x > 20 else 0.0) for x in range(-50, 51)], 1.0)
        self.assertAlmostEqual(dientes.falta((0.0, 0.0, 0.05), (0.3, 0.0, 0.0)), 0.3 + self.margen - 0.05)
        self.assertAlmostEqual(dientes.falta((0.0, 0.0, 0.05), (0.25, 0.0, 0.0)), 0.25)

    def test_lo_de_detras_y_lo_que_no_tiene_dientes_delante_no_cuenta(self):
        self.assertEqual(self.dientes.falta((0.0, 0.0, -0.1), (0.0, 0.0, -0.1)), 0.0)  # el saco de la boca
        self.assertEqual(self.dientes.falta((2.0, 0.0, 0.3), (0.0, 0.0, -0.5)), 0.0)

    def test_apartar_suaviza_alrededor(self):
        puntos = [(0.0, 0.0, 0.1), (0.05, 0.0, 0.1), (0.3, 0.0, 0.1)]
        salida = {0: [0.0, 0.0, -0.2], 1: [0.0, 0.0, 0.0], 2: [0.0, 0.0, 0.0]}
        self.dientes.apartar(salida, puntos)
        self.assertAlmostEqual(0.1 + salida[0][2], self.margen)
        self.assertGreater(salida[1][2], 0.0)  # el vecino, algo
        self.assertLess(salida[1][2], 0.14)
        self.assertEqual(salida[2][2], 0.0)  # lejos, nada


class Encoger(unittest.TestCase):
    """La componente que estrecha la boca hacia su eje (fruncir_U, fruncir_O, vis_O)."""

    def setUp(self):
        self.pos = sintetica.guias()
        self.med = plantillas.medidas(self.pos)

    def _fila(self, pos, encoger, n=241):
        """Una fila de puntos a la altura de las comisuras, de 3 medias bocas a un lado a 3 al otro."""
        izq = pos["L_comisura"]
        media = abs(izq[0])
        puntos = [(-3.0 * media + 6.0 * media * k / (n - 1), izq[1], izq[2]) for k in range(n)]
        salida = {}
        comp = formas.C("C:boca", (0.45, 0.35, 0.45), encoger=encoger)
        formas._componente(comp, "C", puntos, None, pos, plantillas.medidas(pos), salida)
        dx = [salida.get(i, [0.0, 0.0, 0.0])[0] for i in range(n)]
        return puntos, dx, media

    def test_la_comisura_entra_lo_pedido_y_nada_cruza(self):
        D = self.med["D"]
        puntos, dx, media = self._fila(self.pos, 0.2)
        k = min(0.2 * D / media, formas.ENCOGER_MAX)
        x = [p[0] + d for p, d in zip(puntos, dx)]
        self.assertTrue(all(b > a for a, b in zip(x, x[1:])))  # el orden en X no cambia: no se dobla
        comisura = min(range(len(puntos)), key=lambda i: abs(puntos[i][0] - media))
        self.assertAlmostEqual(dx[comisura], -k * puntos[comisura][0], places=6)
        self.assertTrue(all(abs(d) <= k * media + 1e-9 for d in dx))  # por fuera, nunca más que la comisura
        centro = len(puntos) // 2
        self.assertAlmostEqual(dx[centro], 0.0, places=9)
        for i in range(len(puntos)):  # simétrica
            self.assertAlmostEqual(dx[i], -dx[-1 - i], places=9)

    def test_boca_estrecha_con_tope(self):
        pos = dict(self.pos)
        for lado in ("L", "R"):
            x, y, z = pos[lado + "_comisura"]
            pos[lado + "_comisura"] = (x * 0.2, y, z)
        puntos, dx, media = self._fila(pos, 0.2)
        x = [p[0] + d for p, d in zip(puntos, dx)]
        self.assertTrue(all(b > a for a, b in zip(x, x[1:])))
        # la comisura entra como mucho hasta el 40 % del ancho
        self.assertGreaterEqual(min(dx), -formas.ENCOGER_MAX * media - 1e-9)

    def test_fruncir_lo_usa(self):
        for nombre in ("fruncir_U", "fruncir_O", "vis_O"):
            forma, _ = formas.buscar(nombre)
            self.assertTrue(any(c.encoger > 0.0 for c in forma.componentes), nombre)
            self.assertFalse(any(c.centro == "comisura" and c.delta[0] < 0.0 for c in forma.componentes), nombre)


class NormalesSuaves(unittest.TestCase):
    """El empuje por la normal (hinchar) va con la media de las normales de alrededor."""

    def _valle(self):
        # un valle en V a lo largo de X (z = |y|): las normales de las dos paredes se cruzan
        puntos, normales = [], []
        r = 1.0 / math.sqrt(2.0)
        for i in range(-10, 11):
            for j in range(-12, 13):
                y = j * 0.025
                puntos.append((i * 0.025, y, abs(y)))
                normales.append((0.0, 0.0, 1.0) if j == 0 else (0.0, -r if j > 0 else r, r))
        return puntos, normales

    def test_en_un_pliegue_la_media_mira_hacia_fuera(self):
        puntos, normales = self._valle()
        indices = [i for i, p in enumerate(puntos) if abs(p[1]) <= 0.03 and abs(p[0]) <= 0.1]
        suaves = formas._normales_suaves(puntos, normales, indices, 0.1, (0.0, 0.0, 1.0))
        for i in indices:
            n = suaves[i]
            self.assertGreater(n[2], 0.6)
            self.assertLess(abs(n[1]), 0.35)  # sin promediar, 0,71 hacia la otra pared

    def test_lo_de_dentro_cuenta_menos(self):
        puntos = [(0.0, 0.0, 0.0), (0.02, 0.0, 0.0), (0.0, 0.02, -0.01)]
        normales = [(0.0, 0.0, 1.0), (0.0, 0.0, 1.0), (0.0, 0.0, -1.0)]
        suaves = formas._normales_suaves(puntos, normales, [0], 0.1, (0.0, 0.0, 1.0))
        self.assertGreater(suaves[0][2], 0.9)
        # sin dirección de referencia, las de dentro restan
        sin = formas._normales_suaves(puntos, normales, [0], 0.1)
        self.assertLess(sin[0][2], suaves[0][2])

    def test_hinchar_sin_normales_no_falla(self):
        pos = sintetica.guias()
        indices, deltas = formas.generar("hinchar_L", sintetica.puntos(), pos, None, plantillas.medidas(pos))
        self.assertEqual(len(indices), len(deltas))


class Apretar(unittest.TestCase):
    """vis_M y labios_apretar: con los labios ya juntos, el borde no se mueve; se aprieta lo de alrededor."""

    def setUp(self):
        self.pts = sintetica.puntos()
        self.nor = sintetica.normales(self.pts)
        self.pos = sintetica.guias()
        self.med = plantillas.medidas(self.pos)

    def _dy(self, comp):
        salida = {}
        lado = "C"
        formas._componente(comp, lado, self.pts, self.nor, self.pos, self.med, salida)
        return {i: d[1] for i, d in salida.items()}

    def test_el_borde_se_queda_y_lo_de_fuera_se_mueve_igual(self):
        D, y_boca = self.med["D"], self.med["y_boca"]
        for nombre in ("vis_M", "labios_apretar"):
            forma, _ = formas.buscar(nombre)
            for comp in forma.componentes:
                if comp.centro.startswith("C:") and comp.mascara:
                    self.assertTrue(comp.apretar, nombre)
                    con, sin = self._dy(comp), self._dy(comp._replace(apretar=False))
                    self.assertEqual(sorted(con), sorted(sin))
                    for i, dy in con.items():
                        cerca = abs(self.pts[i][1] - y_boca)
                        if cerca >= formas.BANDA_APRETAR * D:
                            self.assertAlmostEqual(dy, sin[i])
                        else:
                            self.assertLessEqual(abs(dy), abs(sin[i]) + 1e-12)
                        if cerca < 0.01 * D:
                            self.assertLess(abs(dy), 0.05 * abs(sin[i]) + 1e-12)

    def test_lejos_del_borde(self):
        self.assertEqual(formas._lejos_del_borde(0, (0.0, 1.0, 0.0), None, 1.0, 0.1), 0.0)
        self.assertEqual(formas._lejos_del_borde(0, (0.0, 1.2, 0.0), None, 1.0, 0.1), 1.0)
        self.assertAlmostEqual(formas._lejos_del_borde(0, (0.0, 0.95, 0.0), None, 1.0, 0.1), 0.5)


class BocaCerrada(unittest.TestCase):
    """boca_cerrada_corr: con la mandíbula cerrada del todo, la línea de la boca se queda donde estaba."""

    def setUp(self):
        self.pts = sintetica.puntos()
        self.pos = sintetica.guias()
        self.med = plantillas.medidas(self.pos)
        self.lados = zonas.Lados(self.pts, self.pos, self.med)

    def _skin(self, p, d, w):
        """Lo que hace el skin de la mandíbula con translateY = CIERRE_MANDIBULA (como _conectar_mandibula)."""
        t = controles.CIERRE_MANDIBULA
        ang = math.radians(-controles.ANGULO_MANDIBULA * t)
        piv = self.pos["L_mandibula"]
        y, z = p[1] + d[1], p[2] + d[2]
        ry, rz = y - piv[1], z - piv[2]
        gy = piv[1] + ry * math.cos(ang) - rz * math.sin(ang)
        gz = piv[2] + ry * math.sin(ang) + rz * math.cos(ang) - controles.AVANCE_APERTURA * self.med["D"] * t
        return (1.0 - w) * y + w * gy, (1.0 - w) * z + w * gz

    def test_deshace_lo_que_sube_la_mandibula(self):
        tabla = pesos.calcular(self.pts, self.pos, lados=self.lados)
        mand = tabla[pesos.MANDIBULA]
        indices, deltas = formas.generar("boca_cerrada_corr", self.pts, self.pos, None, self.med,
                                         zonas=formas.Zonas(self.lados, mand))
        self.assertTrue(indices)
        D, y_boca = self.med["D"], self.med["y_boca"]
        partes = []
        for i, d in zip(indices, deltas):
            p = self.pts[i]
            self.assertEqual(d[0], 0.0)
            antes = self._skin(p, (0.0, 0.0, 0.0), mand[i])
            ahora = self._skin(p, d, mand[i])
            mov = (antes[0] - p[1], antes[1] - p[2])
            resto = (ahora[0] - p[1], ahora[1] - p[2])
            # lo que queda es una parte (entre 0 y 1) de lo que la mandíbula lo movía, en la misma dirección
            largo = math.hypot(*mov)
            if largo < 1e-6 * D:
                continue
            parte = (resto[0] * mov[0] + resto[1] * mov[1]) / largo ** 2
            self.assertGreaterEqual(parte, -1e-6)
            self.assertLessEqual(parte, 1.0 + 1e-6)
            self.assertLess(abs(resto[0] * mov[1] - resto[1] * mov[0]) / largo, 1e-6 * D)
            if abs(p[0]) < 0.4 * self.med["ancho_boca"]:
                partes.append((abs(p[1] - y_boca), parte))
        # junto a la línea de la boca casi no se mueve; más lejos, más
        partes.sort()
        self.assertLess(partes[0][1], 0.3)
        self.assertGreater(partes[-1][1], partes[0][1])

    def test_lo_que_sigue_a_la_mandibula_con_retoque(self):
        D = self.med["D"]
        indices = [i for i, p in enumerate(self.pts) if abs(p[1] - self.med["y_boca"]) < 0.3 * D]
        sin = formas._sigue_mandibula(self.pts, indices, self.pos, self.med, None, self.lados)
        tabla = pesos.calcular(self.pts, self.pos, lados=self.lados)
        mand = tabla[pesos.MANDIBULA]
        # sin retoque: el peso de la mandíbula, y sin pesos, el mismo
        con_pesos = formas._sigue_mandibula(self.pts, indices, self.pos, self.med,
                                            formas.Zonas(self.lados, tabla).mandibula, self.lados)
        for i in indices:
            self.assertAlmostEqual(con_pesos[i], mand[i])
            self.assertAlmostEqual(sin[i], mand[i])
        # con retoque: lo que sigue de verdad a la mandíbula (su peso más el de los joints que van con ella), no
        # solo su peso, que el retoque ha recortado
        retoque = controles.puntos_retoque(self.pos, ("boca", "mandibula"))
        tabla_r = pesos.calcular(self.pts, self.pos, retoque=retoque, lados=self.lados)
        sigue = formas._sigue_mandibula(self.pts, indices, self.pos, self.med,
                                        formas.Zonas(self.lados, tabla_r).mandibula, self.lados)
        efectiva = pesos.mandibula_efectiva(tabla_r)
        distintos = 0
        for i in indices:
            self.assertAlmostEqual(sigue[i], efectiva[i])
            distintos += abs(efectiva[i] - tabla_r[pesos.MANDIBULA][i]) > 0.05
        self.assertGreater(distintos, 0)

    def test_control_de_la_mandibula(self):
        cond = controles.conductores(formas.lista(cerrar_labios=True))
        self.assertEqual(cond["boca_cerrada_corr"], [("C_mandibula_CTRL", controles.TY,
                                                      1.0 / controles.CIERRE_MANDIBULA)])


class Saturacion(unittest.TestCase):
    """controles.peso_forma: con varios conductores la forma pasa de 1 sin esquina."""

    def test_un_conductor_recorta(self):
        for s, w in ((-0.5, 0.0), (0.0, 0.0), (0.4, 0.4), (1.0, 1.0), (1.7, 1.0)):
            self.assertEqual(controles.peso_forma(s, 1), w)

    def test_varios_conductores(self):
        k = controles.SATURACION
        self.assertEqual(controles.peso_forma(1.0, 2), 1.0)  # un control solo a 1 da 1
        self.assertEqual(controles.peso_forma(0.5, 3), 0.5)
        self.assertEqual(controles.peso_forma(-1.0, 2), 0.0)
        self.assertAlmostEqual(controles.peso_forma(1.0 + 2.0 * k, 2), 1.0 + k)
        self.assertAlmostEqual(controles.peso_forma(5.0, 2), 1.0 + k)
        h = 1e-6
        for s in (1.0, 1.0 + 2.0 * k):  # derivada continua donde cambia de tramo
            izq = (controles.peso_forma(s, 2) - controles.peso_forma(s - h, 2)) / h
            der = (controles.peso_forma(s + h, 2) - controles.peso_forma(s, 2)) / h
            self.assertAlmostEqual(izq, der, places=4)
        anterior = 0.0
        for i in range(400):
            w = controles.peso_forma(i / 100.0, 2)
            self.assertGreaterEqual(w, anterior)
            anterior = w

    def test_poses_de_la_biblioteca_sin_esquinas(self):
        """Al llevar cada pose de la biblioteca de 0 a 1, el peso de las formas con varios conductores no cambia de
        ritmo de golpe (con el recorte a 1, sí: la ceja se paraba en seco a mitad del deslizador)."""
        todos = ["mandibula", "ojos", "cejas", "boca", "mejillas", "lengua", "orejas", "retoque", "cartoon"]
        cond = controles.conductores(formas.lista(todos, cerrar_labios=True))
        varios = {f: l for f, l in cond.items() if len(l) > 1}
        canales = sorted({c + "." + canal for l in varios.values() for c, canal, _ in l})
        n = 1000
        pasan = 0
        for nombre, pose in poses.INCLUIDAS.items():
            valores = [poses.aplicar(pose, i / float(n), canales, {}) for i in range(n + 1)]
            for forma, lista in varios.items():
                sumas = [sum(f * v.get(c + "." + canal, 0.0) for c, canal, f in lista) for v in valores]
                pasan += sumas[-1] > 1.0
                w = [controles.peso_forma(x, len(lista)) for x in sumas]
                ritmo = [(w[i + 1] - w[i]) * n for i in range(n)]
                saltos = max(abs(ritmo[i + 1] - ritmo[i]) for i in range(n - 1))
                self.assertLess(saltos, 0.05, (nombre, forma))
        self.assertGreater(pasan, 0)  # hay poses que pasan de 1 (risa, miedo, terror...)


class CerrarLabios(unittest.TestCase):
    """cerrar_labios: los bordes llegan a la mitad del hueco y lo de entre los dos labios pasa sin escalón."""

    class _Mapa(object):
        def __init__(self, lados):
            self.lados = lados

        def borde_boca(self, i):
            return 0.0

        def hueco(self, x):
            return 0.1

        def lado_boca(self, i):
            return self.lados[i]

    class _Zonas(object):
        def __init__(self, mapa, n):
            self.lados = type("Lados", (), {"mapa": mapa})()
            self.abajo = [0.5] * n

        def con_boca(self):
            return True

    def _dy(self, lados):
        puntos = [(0.0, 0.0, 0.0)] * len(lados)
        salida = {}
        zonas_ = self._Zonas(self._Mapa(lados), len(lados))
        formas._cerrar_labios(puntos, {"hueco": 0.1, "D": 1.0}, salida, zonas_)
        return [salida[i][1] for i in range(len(lados))]

    def test_bordes_a_la_mitad_y_sin_escalon_entre_medias(self):
        dy = self._dy([-0.05, -0.2, 0.05, 0.2, 0.0, 0.005, 0.025])
        self.assertAlmostEqual(dy[0], -0.05)  # borde de arriba (a medio hueco de la línea): baja medio hueco
        self.assertAlmostEqual(dy[1], -0.05)
        self.assertAlmostEqual(dy[2], 0.05)
        self.assertAlmostEqual(dy[3], 0.05)
        self.assertAlmostEqual(dy[4], 0.0)  # en medio, quieto
        self.assertLess(dy[5], 0.01)  # muy cerca de la línea, casi quieto (antes, del todo: escalón)
        self.assertGreater(dy[6], dy[5])
        self.assertLess(dy[6], 0.05)


if __name__ == "__main__":
    unittest.main()
