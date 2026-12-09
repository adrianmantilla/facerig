"""Correctivos de la mandíbula atrás y de lado (sin Maya): el labio de abajo no se mete en los dientes de arriba ni
pasa por encima del de arriba (tampoco por el camino) sin abrir la boca, y las comisuras siguen a la mandíbula de lado
como toca."""

import math
import unittest

import cara_malla
import sintetica
from facerig import controles, espejo, formas, pesos, plantillas, zonas

HOLGURA = 0.06  # dientes de arriba de prueba: así por detrás de la piel de la línea de la boca (en D)


class _Cara(object):
    """La cara de prueba con boca (``cara_malla``), sus pesos y, si se pide, unos dientes: los de arriba a
    HOLGURA por detrás de la piel de la línea de la boca, de la línea hacia arriba; los de abajo, algo más atrás y
    por debajo."""

    def __init__(self, curva=0.0, con_dientes=True):
        m = cara_malla.cara(curva=curva)
        self.puntos = m.puntos
        self.caras = m.caras
        self.pos = cara_malla.guias(curva)
        self.med = dict(plantillas.medidas(self.pos))
        self.med["hueco"] = 0.3
        self.D = self.med["D"]
        mapa = zonas.Mapa(m, cara_malla.ojos())
        self.lados = zonas.Lados(self.puntos, self.pos, self.med, mapa)
        tabla = pesos.calcular(self.puntos, self.pos, lados=self.lados)
        self.zonas = formas.Zonas(self.lados, tabla)
        n = len(self.puntos)
        self.w = formas._sigue_mandibula(self.puntos, range(n), self.pos, self.med, self.zonas.mandibula, self.lados)
        # en reposo, los labios juntos («Cerrar labios» está puesta)
        ind, ds = formas.generar("cerrar_labios", self.puntos, self.pos, None, self.med, None, self.zonas)
        junta = dict(zip(ind, ds))
        self.reposo = [tuple(p[k] + junta.get(i, (0.0, 0.0, 0.0))[k] for k in range(3))
                       for i, p in enumerate(self.puntos)]
        self.cx = self.lados.cx
        self.y_boca = self.med["y_boca"]
        self.dientes = None
        if con_dientes:
            D, yb = self.D, self.y_boca
            sup, inf = [], []
            paso = 0.01 * D
            k = int(0.8 * self.cx / paso)
            for i in range(-k, k):  # simétricos, sin caer en el borde de una celda de la rejilla de Dientes
                x = (i + 0.5) * paso
                z = self.frente(x)
                for j in range(int(0.2 * D / paso)):
                    sup.append((x, yb - 0.02 * D + j * paso, z))
                    inf.append((x, yb - 0.04 * D - j * paso, z - 0.02 * D))
            # las celdas de Dientes van de 0,03 D en 0,03 D desde x = 0, y la rejilla de la cara de prueba, de 0,05 D:
            # algunos vértices caerían justo en el borde de una celda (y un lado miraría unas celdas y el otro,
            # otras); con celdas un poco más grandes, ninguno
            self.dientes = formas.Dientes(sup + inf, 1.01 * D)

    def frente(self, x):
        """Z de lo de delante de los dientes de arriba de prueba en ``x``."""
        return sintetica.sobre(x, self.y_boca)[2] - HOLGURA * self.D

    def forma(self, *nombres):
        """Los deltas de esas formas, sumados."""
        suma = {}
        for nombre in nombres:
            ind, ds = formas.generar(nombre, self.puntos, self.pos, None, self.med, self.dientes, self.zonas)
            for i, d in zip(ind, ds):
                s = suma.get(i, (0.0, 0.0, 0.0))
                suma[i] = tuple(s[k] + d[k] for k in range(3))
        return suma

    def posar(self, tx=0.0, tz=0.0, deltas=None, ty=0.0):
        """La cara en reposo con la mandíbula movida (como el skin: cada vértice, lo que la sigue) y, antes del
        skin, ``deltas``. Con ``ty``, la mandíbula también gira para abrir o cerrar (antes que de lado)."""
        piv = self.pos["L_mandibula"]
        ang = math.radians(controles.ANGULO_LATERAL * tx)
        co, se = math.cos(ang), math.sin(ang)
        ang_x = math.radians(-controles.ANGULO_MANDIBULA * ty)
        co_x, se_x = math.cos(ang_x), math.sin(ang_x)
        avance = (controles.ADELANTE_MANDIBULA * tz - controles.AVANCE_APERTURA * ty) * self.D
        salida = []
        for i, r in enumerate(self.reposo):
            d = (deltas or {}).get(i, (0.0, 0.0, 0.0))
            x, y, z = r[0] + d[0], r[1] + d[1], r[2] + d[2]
            # la mandíbula gira por su pivote para abrir o cerrar (X) y de lado (Y), y va hacia delante o atrás
            yr = (y - piv[1]) * co_x - (z - piv[2]) * se_x + piv[1]
            zr = (y - piv[1]) * se_x + (z - piv[2]) * co_x + piv[2]
            j = (x * co + (zr - piv[2]) * se, yr, -x * se + (zr - piv[2]) * co + piv[2] + avance)
            w = self.w[i]
            salida.append((x + w * (j[0] - x), y + w * (j[1] - y), z + w * (j[2] - z)))
        return salida

    def metido(self, posada):
        """Lo más que un vértice del labio de abajo acaba por detrás de lo de delante de los dientes de arriba (en
        D; 0 si ninguno)."""
        peor = 0.0
        for i, q in enumerate(posada):
            if self.w[i] < 0.3:
                continue
            if abs(q[0]) > 0.75 * self.cx or not self.y_boca - 0.01 * self.D <= q[1] <= self.y_boca + 0.15 * self.D:
                continue
            peor = max(peor, (self.frente(q[0]) - q[2]) / self.D)
        return peor

    def separacion(self, posada):
        """Lo que el borde del labio de abajo queda por debajo del de arriba (en D; negativo, por encima) en cada
        vértice del de arriba entre las comisuras."""
        b_sup, b_inf, _ = self.lados.mapa.boca
        inf = sorted((posada[v][0], posada[v][1], v) for v in b_inf)
        salida = []
        for u in b_sup:
            if abs(self.reposo[u][0]) >= 0.8 * self.cx:
                continue
            e = formas._y_en_x(inf, posada[u][0])
            if e is not None:
                salida.append((posada[u][1] - e[0]) / self.D)
        return salida

    def cruce(self, posada):
        """Lo más que el borde del labio de abajo queda por encima del de arriba (en D) entre las comisuras."""
        return max([0.0] + [-s for s in self.separacion(posada)])

    def hueco(self, posada):
        """Lo que el borde del labio de abajo queda por debajo del de arriba, de media entre las comisuras (en D)."""
        s = self.separacion(posada)
        return sum(max(v, 0.0) for v in s) / len(s)


class Atras(unittest.TestCase):
    """mandibula_atras_corr: con la mandíbula atrás del todo, el labio de abajo se queda delante de los dientes de
    arriba (que no se mueven)."""

    @classmethod
    def setUpClass(cls):
        cls.cara = _Cara()
        cls.forma = cls.cara.forma("mandibula_atras_corr")

    def test_sin_correctivo_se_mete(self):
        # la prueba tiene sentido: la mandíbula atrás mete el labio de abajo en los dientes
        self.assertGreater(self.cara.metido(self.cara.posar(tz=-1.0)), 0.03)

    def test_con_correctivo_no_se_mete(self):
        self.assertTrue(self.forma)
        self.assertLess(self.cara.metido(self.cara.posar(tz=-1.0, deltas=self.forma)), 0.005)
        # a medias (la forma, a medias), tampoco
        mitad = {i: tuple(0.5 * c for c in d) for i, d in self.forma.items()}
        self.assertLess(self.cara.metido(self.cara.posar(tz=-0.5, deltas=mitad)), 0.005)

    def test_solo_adelanta_lo_que_sigue_a_la_mandibula(self):
        D = self.cara.D
        tope = controles.ADELANTE_MANDIBULA * D
        for i, d in self.forma.items():
            self.assertEqual((d[0], d[1]), (0.0, 0.0))
            self.assertGreater(d[2], 0.0)
            # nunca más de lo que la mandíbula lo lleva atrás: no sale por delante de donde estaba (y lo que no la
            # sigue, el labio de arriba, no se mueve)
            self.assertLessEqual(d[2], self.cara.w[i] * tope + 1e-9)
        self.assertGreater(max(d[2] for d in self.forma.values()), 0.5 * HOLGURA * D)

    def test_sin_saltos(self):
        # lo que se adelanta pasa a los vecinos poco a poco: entre dos vértices de una arista, como mucho la mitad
        # de lo más que se mueve
        mas = max(d[2] for d in self.forma.values())
        peor = 0.0
        for cara in self.cara.caras:
            for a, b in zip(cara, cara[1:] + cara[:1]):
                peor = max(peor, abs(self.forma.get(a, (0, 0, 0))[2] - self.forma.get(b, (0, 0, 0))[2]))
        self.assertLess(peor, 0.5 * mas)
        # y llega a más vértices de los que se meterían
        self.assertGreater(len(self.forma), 20)

    def test_sin_dientes(self):
        # sin malla de dientes, se suponen los de arriba detrás del labio: lo de cerca de la línea va menos atrás
        sin = _Cara(con_dientes=False)
        forma = sin.forma("mandibula_atras_corr")
        self.assertTrue(forma)
        tope = controles.ADELANTE_MANDIBULA * sin.D
        for i, d in forma.items():
            self.assertEqual((d[0], d[1]), (0.0, 0.0))
            self.assertLessEqual(d[2], sin.w[i] * tope + 1e-9)
        self.assertGreater(max(d[2] for d in forma.values()), 0.1 * tope)


class AtrasCerrada(unittest.TestCase):
    """mandibula_atras_cerrada_corr: con la mandíbula atrás y cerrada más allá del reposo, el giro de cerrar no
    inclina hacia arriba lo que «atrás» adelanta el labio de abajo (va antes del skin): no se sube al de arriba."""

    @classmethod
    def setUpClass(cls):
        cls.cara = _Cara()
        cls.atras = cls.cara.forma("mandibula_atras_corr")
        cls.cerrada = cls.cara.forma("mandibula_atras_cerrada_corr")
        cls.las_dos = cls.cara.forma("mandibula_atras_corr", "mandibula_atras_cerrada_corr")

    def movido(self, deltas, ty):
        """Lo que mueven ``deltas`` cada vértice con la mandíbula atrás del todo y en translateY = ``ty``."""
        sin = self.cara.posar(tz=-1.0, ty=ty)
        con = self.cara.posar(tz=-1.0, ty=ty, deltas=deltas)
        return {i: tuple(con[i][k] - sin[i][k] for k in range(3)) for i in deltas}

    def test_sin_ella_el_giro_de_cerrar_sube_el_labio(self):
        # la prueba tiene sentido: cerrada del todo, lo que adelanta «atrás» también sube (hasta 0,01 D)
        sube = max(d[1] for d in self.movido(self.atras, controles.CIERRE_MANDIBULA).values())
        self.assertGreater(sube / self.cara.D, 0.005)

    def test_cerrada_deja_lo_mismo_que_atras_sin_cerrar(self):
        self.assertTrue(self.cerrada)
        sin_cerrar = self.movido(self.atras, 0.0)
        cerrada = self.movido(self.las_dos, controles.CIERRE_MANDIBULA)
        for i in set(sin_cerrar) | set(cerrada):
            for k in range(3):
                self.assertAlmostEqual(cerrada.get(i, (0.0,) * 3)[k], sin_cerrar.get(i, (0.0,) * 3)[k], places=6)

    def test_a_medio_cerrar_casi_igual(self):
        # con su peso en línea (controles.factor_al_cerrar), a medio cerrar queda casi lo mismo: lo que se aparta de
        # «atrás» sin cerrar no llega a la vigésima parte de lo que se apartaría sin ella
        ty = controles.CIERRE_MANDIBULA / 2.0
        f = controles.factor_al_cerrar("mandibula_atras_cerrada_corr", ty)
        mitad = dict(self.atras)
        for i, d in self.cerrada.items():
            a = mitad.get(i, (0.0, 0.0, 0.0))
            mitad[i] = tuple(a[k] + f * d[k] for k in range(3))
        sin_cerrar = self.movido(self.atras, 0.0)

        def aparta(deltas):
            return max(max(abs(d[k] - sin_cerrar.get(i, (0.0, 0.0, 0.0))[k]) for k in range(3))
                       for i, d in self.movido(deltas, ty).items())

        self.assertGreater(aparta(self.atras) / self.cara.D, 0.002)
        self.assertLess(aparta(mitad), 0.05 * aparta(self.atras))

    def test_solo_al_cerrar(self):
        nombre = "mandibula_atras_cerrada_corr"
        self.assertIn(nombre, controles.SOLO_AL_CERRAR)
        for ty, f in ((-1.0, 0.0), (0.0, 0.0), (controles.CIERRE_MANDIBULA / 2.0, 0.5),
                      (controles.CIERRE_MANDIBULA, 1.0), (1.0, 1.0)):
            self.assertAlmostEqual(controles.factor_al_cerrar(nombre, ty), f)
        for forma in ("mandibula_atras_corr", "boca_cerrada_corr", "mandibula_lado_corr_L"):
            self.assertEqual(controles.factor_al_cerrar(forma, controles.CIERRE_MANDIBULA / 2.0), 1.0)
        self.assertIsNone(controles.aflojar_al_abrir(nombre))  # abierta ya está apagada
        cond = controles.conductores({nombre})
        self.assertEqual(cond[nombre], [("C_mandibula_CTRL", controles.TZ, -1.0)])
        self.assertIn(nombre, formas.lista(["mandibula"]))
        self.assertNotIn(nombre, formas.lista(["boca"]))


class Lado(unittest.TestCase):
    """mandibula_lado_corr y mandibula_lado_labios_corr: con la mandíbula a un lado del todo, el labio de abajo no
    se mete en los dientes de arriba ni su borde pasa por encima del de arriba; la comisura de ese lado la sigue y la
    otra se queda."""

    @classmethod
    def setUpClass(cls):
        cls.cara = _Cara(curva=0.06)
        cls.L = cls.cara.forma("mandibula_lado_corr_L", "mandibula_lado_labios_corr_L")
        cls.R = cls.cara.forma("mandibula_lado_corr_R", "mandibula_lado_labios_corr_R")
        # la boca curvada hacia abajo: el borde de abajo pasa por encima del de arriba por la otra comisura
        cls.triste = _Cara(curva=-0.06)
        cls.triste_L = cls.triste.forma("mandibula_lado_corr_L", "mandibula_lado_labios_corr_L")

    def test_en_dos_partes(self):
        # lo que sigue la comisura y adelanta el labio no baja nada; lo de los labios: el borde de abajo solo baja (para
        # no cruzarse) y el labio de arriba va de lado con el de abajo (los labios juntos), y eso se suelta del todo
        # al abrir la boca; juntas, el correctivo entero
        c = self.cara
        mueve, labios = c.forma("mandibula_lado_corr_L"), c.forma("mandibula_lado_labios_corr_L")
        self.assertTrue(mueve and labios)
        for d in mueve.values():
            self.assertEqual(d[1], 0.0)
        for d in labios.values():
            self.assertLessEqual(d[1], 0.0)
        b_sup, b_inf, _ = c.lados.mapa.boca
        entre = [v for v in b_sup if abs(c.reposo[v][0]) < 0.8 * c.cx]
        self.assertTrue(entre)
        for v in entre:  # el borde de arriba va hacia donde va la mandíbula, sin subir ni bajar
            d = labios.get(v, (0.0, 0.0, 0.0))
            self.assertGreater(d[0], 0.01 * c.D)
            self.assertAlmostEqual(d[1], 0.0, places=9)
        self.assertTrue(any(labios.get(v, (0.0, 0.0, 0.0))[1] < 0.0 for v in b_inf))
        entero = {}
        formas._mandibula_movida([list(p) for p in c.puntos], c.pos, c.med, entero, c.zonas, c.dientes, tx=1.0)
        for i in set(entero) | set(self.L):
            for k in range(3):
                self.assertAlmostEqual(entero.get(i, (0.0, 0.0, 0.0))[k], self.L.get(i, (0.0, 0.0, 0.0))[k], places=6)

    def test_sin_mapa_de_la_boca(self):
        # sin mapa de la boca no se sabe dónde está cada borde: se suponen en la línea de la boca, así que de lado no
        # se cruzan y el de abajo solo baja el margen (por debajo de la línea); lo de junto a la línea va de lado
        # con el labio de abajo
        pts, pos = sintetica.puntos(), sintetica.guias()
        med = dict(plantillas.medidas(pos))
        ind, ds = formas.generar("mandibula_lado_labios_corr_L", pts, pos, None, med)
        self.assertTrue(ind)
        bajan = de_lado = 0
        for i, d in zip(ind, ds):
            if d[1]:
                bajan += 1
                self.assertLess(d[1], 0.0)
                self.assertGreaterEqual(d[1], -formas.MARGEN_LABIOS * med["D"] - 1e-9)
                self.assertLess(pts[i][1], med["y_boca"] + 0.05 * med["D"])
            if 0.0 < pts[i][1] - med["y_boca"] < 0.1 * med["D"] and abs(pts[i][0]) < 0.5 * med["ancho_boca"] \
                    and d[0] > 0.01 * med["D"]:
                de_lado += 1
        self.assertGreater(bajan, 0)
        self.assertGreater(de_lado, 0)

    def test_no_cruza_los_labios(self):
        c = self.cara
        self.assertLess(c.cruce(c.reposo), 1e-6)
        # la boca curvada: de lado, el borde de abajo de la comisura que se aleja pasa por encima del de arriba
        self.assertGreater(c.cruce(c.posar(tx=1.0)), 0.01)
        for tx, forma in ((1.0, self.L), (-1.0, self.R)):
            self.assertLess(c.cruce(c.posar(tx=tx, deltas=forma)), 0.003)
        # curvada hacia abajo, por la que se acerca (y a esa la arrastra la mandíbula)
        t = self.triste
        self.assertLess(t.cruce(t.reposo), 1e-6)
        self.assertGreater(t.cruce(t.posar(tx=1.0)), 0.01)
        self.assertLess(t.cruce(t.posar(tx=1.0, deltas=self.triste_L)), 0.003)

    def test_no_cruza_por_el_camino(self):
        # con la mandíbula a medias, el correctivo pesa lo mismo: tampoco se cruzan (mirando solo al final, sí)
        for c, forma, tx in ((self.cara, self.L, 1.0), (self.cara, self.R, -1.0), (self.triste, self.triste_L, 1.0)):
            for t in (0.25, 0.5, 0.75):
                parte = {i: tuple(t * k for k in d) for i, d in forma.items()}
                self.assertLess(c.cruce(c.posar(tx=t * tx, deltas=parte)), 0.003, (tx, t))

    def test_no_abre_la_boca(self):
        # lo que baja el borde de abajo apenas llega a lo que ya queda por debajo del de arriba: de media, los labios
        # se separan poco más que sin el correctivo (repartido a lo largo de todo el borde, más del doble)
        for c, forma, tx in ((self.cara, self.L, 1.0), (self.cara, self.R, -1.0), (self.triste, self.triste_L, 1.0)):
            self.assertLess(c.hueco(c.posar(tx=tx, deltas=forma)) - c.hueco(c.posar(tx=tx)), 0.012)

    def test_lo_que_baja_es_del_labio_de_abajo(self):
        # en reposo el borde de arriba toca al de abajo: lo que baja el de abajo no le llega, aunque a los dos los
        # arrastre la comisura (con los labios juntos apenas se cruzan: el de abajo baja como poco el margen)
        t, forma = self.triste, self.triste_L
        b_sup, b_inf, _ = t.lados.mapa.boca
        mas = max(-forma.get(v, (0.0, 0.0, 0.0))[1] for v in b_inf)
        self.assertGreaterEqual(mas, formas.MARGEN_LABIOS * t.D - 1e-9)
        arrastrados = 0
        for v in b_sup:
            if abs(t.reposo[v][0]) < 0.85 * t.cx:
                d = forma.get(v, (0.0, 0.0, 0.0))
                self.assertLess(-d[1], 0.05 * mas)
                arrastrados += d[0] > 0.01 * t.D
        self.assertGreater(arrastrados, 2)

    def test_no_se_mete_en_los_dientes(self):
        c = self.cara
        for tx, forma in ((1.0, self.L), (-1.0, self.R)):
            self.assertLess(c.metido(c.posar(tx=tx, deltas=forma)), 0.005)

    def test_comisuras(self):
        c = self.cara
        sin, con = c.posar(tx=1.0), c.posar(tx=1.0, deltas=self.L)
        hacia, otra = c.pos["L_comisura"], c.pos["R_comisura"]

        def junto(g):
            return min(range(len(c.reposo)), key=lambda i: sum((c.reposo[i][k] - g[k]) ** 2 for k in range(3)))

        i, j = junto(hacia), junto(otra)
        lleva = c.posar(tx=1.0)  # lo que la mandíbula mueve cada punto, con lo que la sigue
        entera = [(q[0] - r[0]) / max(c.w[k], 1e-9) for k, (q, r) in enumerate(zip(lleva, c.reposo))]
        # la comisura hacia la que va la mandíbula la sigue de lado al menos casi lo que pide ARRASTRE_COMISURA (lo
        # de encima de la línea de la boca, la parte ARRASTRE_ARRIBA)
        minimo = formas.ARRASTRE_COMISURA * formas.ARRASTRE_ARRIBA
        self.assertGreater(con[i][0] - c.reposo[i][0], 0.9 * minimo * entera[i])
        self.assertGreater(con[i][0] - c.reposo[i][0], sin[i][0] - c.reposo[i][0])
        # la otra se queda: con lo que ancla, se mueve menos que sin el correctivo; con los labios juntos, que tiran
        # de ella, menos que el medio de la boca
        ancla = c.posar(tx=1.0, deltas=c.forma("mandibula_lado_corr_L"))
        self.assertLess(abs(ancla[j][0] - c.reposo[j][0]), abs(sin[j][0] - c.reposo[j][0]))
        b_sup, _, _ = c.lados.mapa.boca
        medio = min(b_sup, key=lambda v: abs(c.reposo[v][0]))
        self.assertLess(con[j][0] - c.reposo[j][0], 0.6 * (con[medio][0] - c.reposo[medio][0]))

    def test_espejo(self):
        parejas, exactos = espejo.mapa(self.cara.puntos)
        self.assertEqual(exactos, 1.0)
        self.assertEqual({parejas[i] for i in self.L}, set(self.R))
        for i, d in self.L.items():
            e = self.R[parejas[i]]
            self.assertAlmostEqual(d[0], -e[0], places=6)
            self.assertAlmostEqual(d[1], e[1], places=6)
            self.assertAlmostEqual(d[2], e[2], places=6)


class Estrecha(unittest.TestCase):
    """Con la boca estrecha, lo que arrastra la comisura hacia la que va la mandíbula y lo que ancla la otra llegan
    hasta su radio entero: la forma no se corta de golpe en el borde de la zona de alrededor de la boca (en la
    mejilla quedaba un escalón)."""

    @classmethod
    def setUpClass(cls):
        cls.pts = sintetica.puntos(96, 128)
        pos = dict(sintetica.guias())
        for lado, s in (("L", 1.0), ("R", -1.0)):  # media boca de 0,24 D (la de la cabeza de prueba, 0,48 D)
            pos[lado + "_comisura"] = sintetica.sobre(1.2 * s, 8.5)
        cls.pos = pos
        cls.med = dict(plantillas.medidas(pos))
        cls.D = cls.med["D"]
        ind, ds = formas.generar("mandibula_lado_corr_L", cls.pts, pos, None, cls.med)
        cls.forma = dict(zip(ind, ds))
        cls.w = formas._sigue_mandibula(cls.pts, range(len(cls.pts)), pos, cls.med)

    def _dentro(self, centro, radio, hasta=0.9):
        r2 = (radio * self.D) ** 2
        for i, p in enumerate(self.pts):
            if sum((p[k] - centro[k]) ** 2 for k in range(3)) < hasta * r2:
                yield i, p

    def test_la_comisura_de_ese_lado_arrastra_hasta_su_radio(self):
        c = self.pos["L_comisura"]
        lejos = [i for i, p in self._dentro(c, formas.RADIO_ARRASTRE)
                 if self.w[i] < 1e-3 and abs(p[0]) > 1.8 * c[0]]
        self.assertGreater(len(lejos), 5)  # la prueba tiene sentido: hay mejilla más allá de la caja de antes
        for i in lejos:
            self.assertTrue(i in self.forma, "vértice {} sin arrastrar".format(i))
            self.assertGreater(self.forma[i][0], 0.0)  # hacia donde va la mandíbula

    def test_la_otra_ancla_hasta_su_radio(self):
        c = self.pos["R_comisura"]
        lejos = [i for i, p in self._dentro(c, formas.RADIO_ANCLA)
                 if self.w[i] > 0.05 and abs(p[0]) > 1.8 * abs(c[0])]
        self.assertTrue(lejos)
        for i in lejos:
            self.assertTrue(i in self.forma, "vértice {} sin anclar".format(i))
            self.assertLess(self.forma[i][0], 0.0)  # deshace parte de lo que la mandíbula la lleva


class Conductores(unittest.TestCase):

    def test_canales_de_la_mandibula(self):
        cond = controles.conductores(formas.lista(cerrar_labios=True))
        self.assertEqual(cond["mandibula_atras_corr"], [("C_mandibula_CTRL", controles.TZ, -1.0)])
        for base in ("mandibula_lado_corr", "mandibula_lado_labios_corr"):
            self.assertEqual(cond[base + "_L"], [("C_mandibula_CTRL", controles.TX, 1.0)])
            self.assertEqual(cond[base + "_R"], [("C_mandibula_CTRL", controles.TX, -1.0)])

    def test_en_reposo_y_hacia_delante_no_hacen_nada(self):
        # un conductor: el peso es el canal por su factor recortado a 0..1
        for valor, atras, izq, der in ((0.0, 0.0, 0.0, 0.0), (1.0, 0.0, 1.0, 0.0), (-1.0, 1.0, 0.0, 1.0),
                                       (-0.4, 0.4, 0.0, 0.4)):
            self.assertEqual(controles.peso_forma(-1.0 * valor), atras)
            self.assertEqual(controles.peso_forma(1.0 * valor), izq)
            self.assertEqual(controles.peso_forma(-1.0 * valor), der)

    def test_van_con_la_mandibula(self):
        self.assertIn("mandibula_atras_corr", formas.lista(["mandibula"]))
        self.assertIn("mandibula_lado_corr_L", formas.lista(["mandibula"]))
        self.assertIn("mandibula_lado_labios_corr_R", formas.lista(["mandibula"]))
        self.assertNotIn("mandibula_atras_corr", formas.lista(["boca"]))

    def test_se_aflojan_al_abrir(self):
        # atrás: con la boca abierta el labio de abajo ya no toca los dientes de arriba (se apaga del todo); de
        # lado, la comisura sigue a la mandíbula también abierta (se queda la mitad), y los labios ya no se tocan
        # (lo que baja el de abajo se apaga del todo)
        for forma, abierta in (("mandibula_atras_corr", 0.0), ("mandibula_lado_corr_L", 0.5),
                               ("mandibula_lado_corr_R", 0.5), ("mandibula_lado_labios_corr_L", 0.0),
                               ("mandibula_lado_labios_corr_R", 0.0)):
            self.assertEqual(controles.aflojar_al_abrir(forma), abierta)
            self.assertEqual(controles.factor_al_abrir(forma, 0.0), 1.0)
            self.assertEqual(controles.factor_al_abrir(forma, controles.CIERRE_MANDIBULA), 1.0)
            self.assertAlmostEqual(controles.factor_al_abrir(forma, -1.0), abierta)
            self.assertAlmostEqual(controles.factor_al_abrir(forma, -0.5), (1.0 + abierta) / 2.0)
            self.assertAlmostEqual(controles.factor_al_abrir(forma, -3.0), abierta)
        # las demás formas, no
        for forma in ("cerrar_labios", "boca_abierta_corr", "boca_cerrada_corr", "sonrisa_L"):
            self.assertIsNone(controles.aflojar_al_abrir(forma))
            self.assertEqual(controles.factor_al_abrir(forma, -1.0), 1.0)
        # y todas las de la tabla son formas del rig
        todas = formas.lista(["mandibula"], cerrar_labios=True)
        for base in controles.AFLOJAR_AL_ABRIR:
            self.assertTrue(any(f == base or f.startswith(base + "_") for f in todas), base)


if __name__ == "__main__":
    unittest.main()
