"""Ronda 4, grupo «labios»: que los labios se muevan con suavidad.

* Labios pegajosos: cada franja se despega a lo largo de una ventana centrada en k·despegar, de k·despegar de ancho
  y nunca de menos de ``rig_maya.DESPEGUE_MINIMO`` (antes, [0,6·k, k]·despegar: la franja caía casi entera en uno o
  dos pasos de 24 y el labio de arriba saltaba); «Cerrar labios» sigue al centro con su propia ventana, más ancha.
* «Cerrar labios» se suelta al abrir la mandíbula a lo largo de ``formas.SUELTA_MINIMA`` como poco (con un hueco del
  modelo pequeño se soltaba en 4 pasos y el labio de arriba daba un tirón), con la curva de ``formas.curva_suelta``:
  estirada, arranca soltando y acaba sin frenazo (con la suave en toda la ventana, en la F, con la mandíbula a 0,05,
  seguía casi entero y el labio de abajo se metía por encima del de arriba).
* De lado, los labios van juntos: el labio de arriba sigue a la mandíbula con el de abajo (``formas.ARRASTRE_LABIO``,
  en ``mandibula_lado_labios_corr``, que se suelta del todo al abrir la boca); antes el de abajo se deslizaba bajo el
  de arriba y, como la línea de la boca no es recta, se abría una rendija larga con los dientes detrás.
* Lo de dentro de la boca junto a los labios sigue al borde de su labio (``pesos.dentro_sigue_al_borde``): junto a
  las comisuras el forro del labio de abajo bajaba entero con la mandíbula pegado a un borde que casi no baja, y esas
  caras se daban la vuelta al abrir la boca o al mover la mandíbula de lado.

La red de nodos se comprueba sin Maya: ``GrafoFalso`` hace de ``cmds`` (crea, conecta y pone valores) y calcula lo
que darían los nodos (multDL, clamp, plusMinusAverage, reverse y remapValue con su curva: en línea, suave o spline)."""

import contextlib
import math
import unittest
from unittest import mock

from facerig import controles, formas, pesos, rig_maya
from test_mandibula_atras import _Cara

PASOS = 24


def suave(x):
    x = min(max(x, 0.0), 1.0)
    return x * x * (3.0 - 2.0 * x)


class GrafoFalso(object):
    """Lo justo de ``maya.cmds`` para las redes de nodos de ``rig_maya``: nodos con sus atributos, conexiones y
    lo que calcula cada uno."""

    def __init__(self):
        self.tipos = {}
        self.valores = {}
        self.entradas = {}

    # --- cmds ---
    def allNodeTypes(self):
        return ["multDL", "addDL"]

    def createNode(self, tipo, name=None):
        assert name not in self.tipos, "nodo repetido: " + name
        self.tipos[name] = tipo
        return name

    def objExists(self, nombre):
        return nombre.split(".")[0] in self.tipos or nombre in self.valores

    def setAttr(self, atributo, valor):
        self.valores[atributo] = valor

    def connectAttr(self, origen, destino, force=False):
        assert force or destino not in self.entradas, "ya conectado: " + destino
        self.entradas[destino] = origen

    # --- lo que calcula ---
    def valor(self, atributo, por_defecto=0.0):
        if atributo in self.entradas:
            return self.salida(self.entradas[atributo])
        return self.valores.get(atributo, por_defecto)

    def salida(self, atributo):
        nodo, canal = atributo.split(".", 1)
        tipo = self.tipos.get(nodo)
        v = lambda a, d=0.0: self.valor(nodo + "." + a, d)  # noqa: E731
        if tipo is None:  # un atributo de un control
            return self.valores[atributo]
        if tipo in ("multDL", "multDoubleLinear"):
            return v("input1") * v("input2", 1.0)
        if tipo in ("addDL", "addDoubleLinear"):
            return v("input1") + v("input2")
        if tipo == "clamp":
            c = canal[-1]
            return min(max(v("input" + c), v("min" + c)), v("max" + c))
        if tipo == "reverse":
            return 1.0 - v("input" + canal[-1])
        if tipo == "plusMinusAverage":
            n = 1 + max(int(a.split("[")[1].split("]")[0]) for a in list(self.entradas) + list(self.valores)
                        if a.startswith(nodo + ".input1D["))
            xs = [v("input1D[{}]".format(k)) for k in range(n)]
            op = v("operation", 1)
            if op == 2:
                return xs[0] - sum(xs[1:])
            if op == 3:
                return sum(xs) / len(xs)
            return sum(xs)
        if tipo == "remapValue":
            a, b = v("inputMin"), v("inputMax", 1.0)
            t = (v("inputValue") - a) / (b - a) if b != a else (1.0 if v("inputValue") >= b else 0.0)
            return v("outputMin") + (v("outputMax", 1.0) - v("outputMin")) * self.curva(nodo, t)
        raise AssertionError("nodo sin calcular: {} ({})".format(nodo, tipo))

    def curva(self, nodo, t):
        """La curva de un remapValue en ``t``, como la calcula Maya: sus puntos (los dos de un nodo nuevo, (0, 0) y
        (1, 1) en línea, si no se cambian), y en cada tramo la interpolación de su primer punto: 1 en línea, 2 suave,
        3 spline (Catmull-Rom con los extremos repetidos; aquí, con los puntos a la misma distancia)."""
        puntos, j = [], 0
        while j < 2 or "{}.value[{}].value_Position".format(nodo, j) in self.valores:
            pre = "{}.value[{}].".format(nodo, j)
            puntos.append((self.valores.get(pre + "value_Position", float(j)),
                           self.valores.get(pre + "value_FloatValue", float(j)),
                           self.valores.get(pre + "value_Interp", 1)))
            j += 1
        puntos.sort()
        t = min(max(t, puntos[0][0]), puntos[-1][0])
        k = max(i for i in range(len(puntos) - 1) if puntos[i][0] <= t) if len(puntos) > 1 else 0
        (x0, y0, interp), (x1, y1, _) = puntos[k], puntos[min(k + 1, len(puntos) - 1)]
        s = (t - x0) / (x1 - x0) if x1 > x0 else 0.0
        if interp == 1:
            return y0 + (y1 - y0) * s
        if interp == 2:
            return y0 + (y1 - y0) * suave(s)
        assert interp == 3, interp
        paso = x1 - x0
        assert all(abs((q[0] - p[0]) - paso) < 1e-9 for p, q in zip(puntos, puntos[1:])), "puntos desiguales"
        y_antes = puntos[max(k - 1, 0)][1]
        y_despues = puntos[min(k + 2, len(puntos) - 1)][1]
        m0, m1 = (y1 - y_antes) / 2.0, (y_despues - y0) / 2.0
        return ((2 * s ** 3 - 3 * s ** 2 + 1) * y0 + (s ** 3 - 2 * s ** 2 + s) * m0 + (-2 * s ** 3 + 3 * s ** 2) * y1
                + (s ** 3 - s ** 2) * m1)


class Red(unittest.TestCase):
    """La red de los labios pegajosos y de «Cerrar labios», hecha con ``GrafoFalso``."""

    def _red(self, suelta=0.165):
        g = GrafoFalso()
        for atributo, valor in (("C_mandibula_CTRL.translateY", 0.0), ("C_boca_CTRL.pegajosos", 1.0),
                                ("C_boca_CTRL.despegar", 0.5), ("C_boca_CTRL.cerrar_labios", 1.0)):
            g.valores[atributo] = valor
        with mock.patch.object(rig_maya, "cmds", g), mock.patch.object(rig_maya, "_tipos", {}):
            rig_maya._conectar_forma("bs", "cerrar_labios", [("C_boca_CTRL", "cerrar_labios", 1.0)], suelta)
            rig_maya._conectar_pegajosos("bs")
        return g

    def _barrido(self, g, despegar, pegajosos=1.0):
        """Los pesos de las franjas y de «Cerrar labios» al abrir la mandíbula de 0 a 1 en PASOS pasos."""
        g.valores["C_boca_CTRL.despegar"] = despegar
        g.valores["C_boca_CTRL.pegajosos"] = pegajosos
        filas = []
        for t in range(PASOS + 1):
            g.valores["C_mandibula_CTRL.translateY"] = -t / float(PASOS)
            fila = {"cerrar_labios": g.valor("bs.cerrar_labios")}
            for b in range(1, formas.N_PEGAR + 1):
                fila[b] = g.valor("bs." + formas.nombre_pegar(b))
            filas.append(fila)
        return filas

    def test_franjas_como_ventana_despegue(self):
        g = self._red()
        for despegar in (0.1, 0.3, 0.5, 1.0):
            filas = self._barrido(g, despegar)
            for b in range(1, formas.N_PEGAR + 1):
                desde, hasta = rig_maya.ventana_despegue(rig_maya.franja_despegue(b), despegar)
                for t, fila in enumerate(filas):
                    a = t / float(PASOS)
                    esperado = a / formas.APERTURA_PEGAR * (1.0 - suave((a - desde) / (hasta - desde)))
                    self.assertAlmostEqual(fila[b], esperado, places=9)

    def test_ventana_centrada_y_con_ancho_minimo(self):
        # (centrada mientras quepa: acaba como muy tarde abierta del todo, DESPEGUE_FIN; test_labios_revision_r4)
        self.assertEqual(rig_maya.ventana_despegue(1.0, 0.5), (0.25, 0.75))  # [0,5·k, 1,5·k]·despegar
        for k in (1.0, 0.3):
            for despegar in (0.1, 0.2, 0.5, 1.0):
                desde, hasta = rig_maya.ventana_despegue(k, despegar)
                self.assertGreaterEqual(hasta - desde, rig_maya.DESPEGUE_MINIMO - 1e-12)
                if hasta < rig_maya.DESPEGUE_FIN:
                    self.assertAlmostEqual((desde + hasta) / 2.0, k * despegar)
                    self.assertGreaterEqual(hasta - desde, k * despegar - 1e-12)

    def test_ninguna_franja_cae_de_golpe(self):
        """Cada franja se despega en 4 pasos de 24 como poco y en ningún paso pierde más de 0,6 de su pico (antes,
        la 3 pasaba de 0,24 a 0,03 en un paso, el 84 %, y con «despegar» al mínimo, la del centro el 76 %)."""
        g = self._red()
        for despegar in (controles.PEGAJOSOS[1][1], 0.25, 0.5, 1.0):
            filas = self._barrido(g, despegar)
            for b in range(1, formas.N_PEGAR + 1):
                w = [f[b] for f in filas]
                pico = max(w)
                if pico < 0.1:  # (con «despegar» al mínimo, las de fuera casi no pegan: 0,05)
                    continue
                caida = max(w[t] - w[t + 1] for t in range(PASOS))
                self.assertLess(caida, 0.6 * pico, (despegar, b, w))
                desde, hasta = rig_maya.ventana_despegue(rig_maya.franja_despegue(b), despegar)
                self.assertGreaterEqual((hasta - desde) * PASOS, 4.0)

    def test_cerrar_labios_sigue_al_centro_sin_golpe(self):
        """Con los labios pegajosos, «Cerrar labios» sigue puesto mientras el centro sigue pegado, y se suelta con su
        propia ventana: con «despegar» al mínimo, nunca más de 0,25 en un paso (antes caía casi de 1 a 0 en uno)."""
        g = self._red(suelta=0.165)
        sueltos = self._barrido(g, 0.5, pegajosos=0.0)
        for despegar in (controles.PEGAJOSOS[1][1], 0.25, 0.5):
            w = [f["cerrar_labios"] for f in self._barrido(g, despegar)]
            self.assertAlmostEqual(w[0], 1.0)
            self.assertLess(max(w[t] - w[t + 1] for t in range(PASOS)), 0.25, (despegar, w))
            self.assertTrue(all(a >= b["cerrar_labios"] - 1e-12 for a, b in zip(w, sueltos)))  # pega más, no menos
        w = [f["cerrar_labios"] for f in self._barrido(g, 0.5)]
        a = int(0.5 * PASOS)  # con despegar 0,5 el centro sigue a medias en 0,5 de apertura: «Cerrar labios» también
        self.assertGreater(w[a], 0.4)
        self.assertAlmostEqual(w[-1], 0.0)

    def test_cerrar_labios_se_suelta_en_suelta_minima(self):
        """Sin labios pegajosos, «Cerrar labios» se suelta a lo largo de max(apertura_suelta, SUELTA_MINIMA), con la
        curva de ``formas.curva_suelta`` (sin estirar, la suave de siempre)."""
        for suelta in (0.165, 0.2, 0.33, 0.4, 0.6):
            g = self._red(suelta=suelta)
            w = [f["cerrar_labios"] for f in self._barrido(g, 0.5, pegajosos=0.0)]
            ancho = max(suelta, formas.SUELTA_MINIMA)
            self.assertAlmostEqual(w[0], 1.0)
            self.assertTrue(all(w[t] >= w[t + 1] - 1e-12 for t in range(PASOS)), (suelta, w))  # solo se suelta
            for t, x in enumerate(w):
                if t / float(PASOS) >= ancho:
                    self.assertAlmostEqual(x, 0.0, places=9)
                if suelta >= formas.SUELTA_MINIMA:
                    self.assertAlmostEqual(x, 1.0 - suave(t / float(PASOS) / ancho), places=9)
            # el labio de arriba no se suelta de golpe (con 0,165 y la suave en [0, suelta], 0,35 en un paso) ni frena
            # en seco (0,38 de cambio de un paso al siguiente)
            self.assertLess(max(w[t] - w[t + 1] for t in range(PASOS)), 0.2, (suelta, w))
            self.assertLess(max(abs(w[t + 1] - 2.0 * w[t] + w[t - 1]) for t in range(1, PASOS)), 0.07, (suelta, w))

    def test_con_la_boca_apenas_abierta_suelta_como_antes(self):
        """Con la mandíbula a 0,05 (la F) «Cerrar labios» no queda más puesto que con la suave en [0, suelta]: con la
        suave en toda la ventana quedaba 0,96 en vez de 0,78 con un hueco pequeño, y el labio de abajo, que la F sube,
        se metía por encima del de arriba."""
        for suelta in (0.165, 0.2, 0.33, 0.4, 0.6):
            g = self._red(suelta=suelta)
            g.valores["C_boca_CTRL.pegajosos"] = 0.0
            for apertura in (1.0 / PASOS, 0.05):
                g.valores["C_mandibula_CTRL.translateY"] = -apertura
                antes = 1.0 - suave(apertura / suelta)
                self.assertLessEqual(g.valor("bs.cerrar_labios"), antes + 1e-9, (suelta, apertura))
            self.assertLess(g.valor("bs.cerrar_labios"), 0.8 if suelta < 0.2 else 1.0)

    def test_curva_suelta(self):
        """La curva: sin estirar, la suave de dos puntos; estirada el doble o más, (1 - t)²; en medio, una mezcla.
        Siempre de 1 a 0."""
        self.assertEqual(formas.curva_suelta(0.6), (0.6, [(0.0, 1.0, 2), (1.0, 0.0, 2)]))
        self.assertEqual(formas.curva_suelta(formas.SUELTA_MINIMA)[1], [(0.0, 1.0, 2), (1.0, 0.0, 2)])
        for suelta in (0.05, 0.165, 0.2):
            ancho, puntos = formas.curva_suelta(suelta)
            self.assertEqual(ancho, formas.SUELTA_MINIMA)
            self.assertEqual(len(puntos), formas.PUNTOS_SUELTA)
            for t, queda, interp in puntos:
                self.assertAlmostEqual(queda, (1.0 - t) ** 2)
                self.assertEqual(interp, 3)
        _, puntos = formas.curva_suelta(0.33)
        for t, queda, _ in puntos:
            self.assertGreaterEqual(queda, (1.0 - t) ** 2 - 1e-12)
            self.assertLessEqual(queda, 1.0 - suave(t) + 1e-12)
        self.assertEqual((puntos[0][1], puntos[-1][1]), (1.0, 0.0))


class LabiosJuntosDeLado(unittest.TestCase):
    """Con la mandíbula de lado y la boca cerrada, los labios van juntos (la cara de prueba de los correctivos de la
    mandíbula, con la boca curvada hacia arriba y hacia abajo)."""

    @classmethod
    def setUpClass(cls):
        cls.caras = [_Cara(curva=curva) for curva in (0.06, -0.06)]

    @staticmethod
    def _formas(c, **cambios):
        """Los dos correctivos de la mandíbula hacia L sumados y el de los labios solo, con esas constantes."""
        with mock.patch.multiple(formas, **cambios) if cambios else contextlib.nullcontext():
            return (c.forma("mandibula_lado_corr_L", "mandibula_lado_labios_corr_L"),
                    c.forma("mandibula_lado_labios_corr_L"))

    def test_no_se_separan(self):
        # sin los labios juntos, el borde de abajo quedaba hasta ~0,03 D por debajo del de arriba (una rendija); ahora,
        # solo el margen
        for c in self.caras:
            juntos, _ = self._formas(c)
            sueltos, _ = self._formas(c, ARRASTRE_LABIO=0.0)
            con = c.separacion(c.posar(tx=1.0, deltas=juntos))
            sin = c.separacion(c.posar(tx=1.0, deltas=sueltos))
            self.assertGreater(max(sin), 0.02)
            self.assertLess(max(con), 2.0 * formas.MARGEN_LABIOS)
            self.assertLess(c.cruce(c.posar(tx=1.0, deltas=juntos)), 1e-9)  # y no se cruzan

    def test_el_de_arriba_va_de_lado(self):
        # lo del labio de arriba de entre las comisuras va de lado como el de abajo, sin subir ni bajar
        for c in self.caras:
            juntos, labios = self._formas(c)
            posada = c.posar(tx=1.0, deltas=juntos)
            b_sup, b_inf, _ = c.lados.mapa.boca
            for v in b_sup:
                if abs(c.reposo[v][0]) < 0.5 * c.cx:
                    abajo = min(b_inf, key=lambda u: abs(c.reposo[u][0] - c.reposo[v][0]))
                    self.assertAlmostEqual(posada[v][0] - c.reposo[v][0], posada[abajo][0] - c.reposo[abajo][0],
                                           delta=0.01 * c.D)
                    self.assertAlmostEqual(labios[v][1], 0.0, places=12)

    def test_la_nariz_no_se_mueve(self):
        for c in self.caras:
            _, labios = self._formas(c)
            aleta = c.pos["L_aleta"]
            nariz = [i for i, r in enumerate(c.reposo) if abs(r[0]) <= aleta[0] and r[1] >= aleta[1] - 0.05 * c.D]
            self.assertTrue(nariz)
            for i in nariz:
                self.assertNotIn(i, labios)

    def test_no_se_apelotona_en_la_comisura(self):
        # hacia la comisura que arrastra, lo de los labios juntos se apaga despacio (CAIDA_DENTRO, CAIDA_FUERA): si se
        # apagara de golpe al pasarla, las aristas de allí se encogerían a menos del 10 %
        for c in self.caras:
            aristas = {(min(a, b), max(a, b)) for f in c.caras for a, b in zip(f, f[1:] + f[:1])}
            com = c.pos["L_comisura"]
            cerca = [(a, b) for a, b in aristas
                     if math.dist([(c.reposo[a][k] + c.reposo[b][k]) / 2.0 for k in range(3)], com) < 0.35 * c.D]
            self.assertTrue(cerca)

            def encoge(deltas):
                posada = c.posar(tx=1.0, deltas=deltas)
                return min(math.dist(posada[a], posada[b]) / math.dist(c.reposo[a], c.reposo[b]) for a, b in cerca)

            ahora = encoge(self._formas(c)[0])
            de_golpe = encoge(self._formas(c, CAIDA_DENTRO=0.0, CAIDA_FUERA=formas.RADIO_ANCLA)[0])
            sin_juntos = encoge(self._formas(c, ARRASTRE_LABIO=0.0)[0])
            self.assertLess(de_golpe, 0.1)
            self.assertGreater(ahora, 0.3)
            self.assertGreater(ahora, sin_juntos)

    def test_se_suelta_al_abrir(self):
        # al abrir la boca, lo de los labios juntos se suelta del todo (lo de la comisura, a medias)
        self.assertEqual(controles.aflojar_al_abrir("mandibula_lado_labios_corr_L"), 0.0)
        self.assertEqual(controles.aflojar_al_abrir("mandibula_lado_corr_L"), 0.5)

    def test_justo_en_un_vertice(self):
        # un vértice del otro borde que cae justo en uno de este solo le toca a ese, de un lado y de su espejo
        borde = [(0.0, 0.0, "a"), (1.0, 1.0, "b"), (2.0, 0.0, "c")]
        espejo = [(-x, y, v) for x, y, v in reversed(borde)]
        self.assertEqual(formas._y_en_x(borde, 1.0), (1.0, "b", "b"))
        self.assertEqual(formas._y_en_x(espejo, -1.0), (1.0, "b", "b"))
        self.assertEqual(formas._y_en_x(borde, 0.5), (0.5, "a", "b"))


class MapaFalso(object):
    """Lo justo de ``zonas.Mapa`` para ``pesos.dentro_sigue_al_borde``: los dos arcos del borde de la boca y sus
    comisuras, y por dentro el forro de cada labio, de la comisura al centro, a varias distancias del borde."""

    def __init__(self, D=1.0):
        self.puntos, self._lado, self._borde, self._dentro = [], {}, {}, set()
        self.xs = [0.05 * k for k in range(-5, 6)]  # x de -0,25 a 0,25 (k de 0 a 10; el centro, 5)
        self.arriba = [self._punto((x, 0.005, 0.0)) for x in self.xs]
        self.abajo = [self._punto((x, -0.005, 0.0)) for x in self.xs]
        self.esquinas = (self._punto((-0.3, 0.0, 0.0)), self._punto((0.3, 0.0, 0.0)))
        self.boca = (self.arriba, self.abajo, self.esquinas)
        self.forro = {}
        for k, x in enumerate(self.xs):
            for hondo in (0.02, 0.06, 0.1, 0.15, 0.25, 0.4):
                for signo in (1.0, -1.0):
                    i = self._punto((x, -signo * 0.01, -hondo * D))
                    self._dentro.add(i)
                    self._lado[i] = signo * 0.01 * D
                    self._borde[i] = hondo * D
                    self.forro[(k, hondo, signo > 0.0)] = i

    def _punto(self, p):
        self.puntos.append(p)
        return len(self.puntos) - 1

    def dentro(self, i):
        return i in self._dentro

    def borde_boca(self, i):
        return self._borde.get(i, 0.0)

    def lado_boca(self, i):
        return self._lado.get(i, 0.0)


class DentroSigueAlBorde(unittest.TestCase):
    """El forro de dentro de la boca va como el borde de su labio junto a él y con su propio peso más al fondo."""

    def _pesos(self, mapa):
        # el borde de abajo baja entero en el centro y poco junto a las comisuras (se suaviza con la mejilla); el de
        # arriba no baja; por dentro, cada forro con su labio (lo que da ``zonas.Lados.abajo`` sin suavizar)
        w = [0.0] * len(mapa.puntos)
        for v in mapa.abajo:
            w[v] = 1.0 - 0.85 * pesos.suave(0.15, 0.3, abs(mapa.puntos[v][0]))
        for v in mapa.esquinas:
            w[v] = 0.15
        for (_, _, de_abajo), i in mapa.forro.items():
            w[i] = 1.0 if de_abajo else 0.0
        return w

    def test_junto_a_la_comisura_sigue_al_borde(self):
        mapa = MapaFalso()
        w = self._pesos(mapa)
        nuevo = pesos.dentro_sigue_al_borde(w, mapa, 1.0, 0.2)
        k = 10  # x = 0,25, junto a la comisura
        borde = mapa.abajo[k]
        cerca, lejos = mapa.forro[(k, 0.02, True)], mapa.forro[(k, 0.25, True)]
        self.assertLess(abs(nuevo[cerca] - w[borde]), 0.05)  # junto al borde, como él
        self.assertEqual(nuevo[lejos], w[lejos])  # al fondo, como estaba
        serie = [nuevo[mapa.forro[(k, h, True)]] for h in (0.02, 0.06, 0.1, 0.15, 0.25)]
        self.assertEqual(serie, sorted(serie))  # y de uno a otro, poco a poco
        # el salto de una arista entre el borde y el forro, que era de más de 0,5, se queda en nada
        self.assertGreater(w[cerca] - w[borde], 0.5)
        self.assertLess(nuevo[cerca] - nuevo[borde], 0.05)

    def test_el_centro_y_lo_hondo_no_cambian(self):
        mapa = MapaFalso()
        w = self._pesos(mapa)
        nuevo = pesos.dentro_sigue_al_borde(w, mapa, 1.0, 0.2)
        for (k, hondo, de_abajo), i in mapa.forro.items():
            if abs(mapa.xs[k]) < 0.12 or hondo >= 0.2:
                self.assertAlmostEqual(nuevo[i], w[i], places=9)  # el labio entero baja con la mandíbula, el de
            if not de_abajo:  # arriba no (ni el paladar)
                self.assertLessEqual(nuevo[i], 0.15 + 1e-9)
        for v in list(mapa.arriba) + list(mapa.abajo) + list(mapa.esquinas):
            self.assertEqual(nuevo[v], w[v])  # la piel no se toca

    def test_cada_forro_con_su_labio(self):
        # el forro de abajo no toma el peso del borde de arriba aunque lo tenga más cerca (labios casi juntos)
        mapa = MapaFalso()
        w = self._pesos(mapa)
        nuevo = pesos.dentro_sigue_al_borde(w, mapa, 1.0, 0.2)
        self.assertGreater(nuevo[mapa.forro[(5, 0.02, True)]], 0.99)
        self.assertLess(nuevo[mapa.forro[(5, 0.02, False)]], 0.01)

    def test_sin_rampa_o_sin_boca_no_hace_nada(self):
        mapa = MapaFalso()
        w = self._pesos(mapa)
        self.assertEqual(pesos.dentro_sigue_al_borde(w, mapa, 1.0, 0.0), w)
        mapa.boca = None
        self.assertEqual(pesos.dentro_sigue_al_borde(w, mapa, 1.0, 0.2), w)


if __name__ == "__main__":
    unittest.main()
