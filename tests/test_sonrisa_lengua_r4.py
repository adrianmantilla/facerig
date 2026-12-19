"""Equipo «sonrisa y lengua», ronda 4 (sin Maya).

* La lengua: los joints con control van en cada cuarto (0, 1/4, 1/2 y 3/4) y uno más en la punta, sin control ni
  peso: el último control dobla el último cuarto (con el cuarto joint en la punta misma, su control la giraba sobre
  sí misma y casi no movía nada). Al abrir la boca, lo de delante de LENGUA_GIRA_EN sigue a la mandíbula del todo:
  la punta se queda detrás del filo de los incisivos de abajo, como en reposo. Hacia abajo y de lado, cada control
  tiene su parte de los topes (``controles.giro_lengua``): lo de atrás ni baja ni va de lado (se metía en el suelo
  de la boca y, por los lados de la lengua, en el saco).
* La sonrisa y estirar: la comisura sale ensanchando su mitad de la boca por igual (``encoger`` negativo en una
  forma lateral), en lugar de con la caída de una elipse, que juntaba el estirón en el centro de los labios. Lo que
  sube la sonrisa cae hacia el centro como antes (con los labios juntos, la línea de la boca sigue redonda) y, con
  la boca abierta, un correctivo de cada lado (``sonrisa_abierta_corr``, solo al abrir) hace que en el labio de
  abajo caiga antes: ya no tapa en el centro los dientes de abajo que se ven a los lados (la risa). Y abierta, la
  comisura ya no va hacia atrás (se metía tras la mejilla: en 3/4, la del fondo quedaba en un pliegue oscuro).
* Los canales con forma hacia un solo lado (ceja TX, comisura TX, mejilla TZ) solo van hacia ese lado: con el rango
  entero, la mitad del recorrido no movía nada.
* Hinchar no mueve la boca (``fuera_boca``): el carrillo se hincha por fuera de la comisura. Antes la zona llegaba a
  la comisura y la sacaba 0,12 D: la boca se ensanchaba (y, con la sonrisa o estirar, se estiraba).
"""

import math
import unittest

from facerig import controles, formas, nombres, pesos, plantillas, poses

import cara_malla
import sintetica
from test_boca_formas import _normales


def _girar(p, centro, grados):
    """Gira ``p`` (y, z) alrededor de ``centro`` en el plano de perfil; positivo baja lo de delante (+Z), como el
    rotateX de la mandíbula."""
    a = math.radians(grados)
    y, z = p[0] - centro[0], p[1] - centro[1]
    return (centro[0] + y * math.cos(a) - z * math.sin(a), centro[1] + y * math.sin(a) + z * math.cos(a))


def _lengua_abierta(t, raiz, punta, pivote, mandibula):
    """Dónde queda el punto ``t`` de la lengua (de la raíz, 0, a la punta, 1) con la mandíbula girada ``mandibula``
    grados alrededor de ``pivote``, como lo monta ``rig_maya``: el grupo de la lengua (en LENGUA_GIRA_EN) deshace
    1 − LENGUA_SIGUE del giro y el joint que está en ese punto lo vuelve a hacer para lo de delante."""
    en = controles.LENGUA_GIRA_EN
    p = tuple(raiz[k] + (punta[k] - raiz[k]) * t for k in range(2))
    centro = tuple(raiz[k] + (punta[k] - raiz[k]) * en for k in range(2))
    vuelta = -(1.0 - controles.LENGUA_SIGUE) * mandibula
    if t > en:  # lo de delante: el joint de en vuelve a girar lo que deshizo el grupo, alrededor del mismo punto
        p = _girar(p, centro, -vuelta)
    p = _girar(p, centro, vuelta)
    return _girar(p, pivote, mandibula)


class CadenaDeLaLengua(unittest.TestCase):
    def test_tramos(self):
        tramos = controles.LENGUA_TRAMOS
        self.assertEqual(len(tramos), 4)  # cuatro controles, como antes (las escenas y el picker los nombran)
        self.assertEqual(tramos[0], 0.0)
        self.assertTrue(all(a < b for a, b in zip(tramos, tramos[1:])))
        self.assertLess(tramos[-1], 1.0)  # el último control dobla un tramo de verdad: la punta no es suya
        self.assertIn(controles.LENGUA_GIRA_EN, tramos)  # hay un joint donde gira la lengua al abrir

    def test_cada_tope_mueve_la_punta(self):
        """Con la lengua más corta de las cabezas (0,57 D), cada tope de cada control mueve la punta más de 0,01 D
        (lo que la herramienta de fluidez cuenta como «sin movimiento»); antes, el control de la punta, con su joint
        en la punta misma, de 0,010 a 0,026 D. Un tope en 0 (el reposo en el extremo) no es un recorrido."""
        for i, t in enumerate(controles.LENGUA_TRAMOS):
            for canal, topes in controles.giro_lengua(i).items():
                if canal == "rotateZ":  # girar sobre sí misma: no la lleva a ningún sitio
                    continue
                for tope in topes:
                    if tope:
                        self.assertGreater((1.0 - t) * 0.57 * math.sin(math.radians(abs(tope))), 0.01, (i, canal, tope))

    def test_la_punta_alcanza(self):
        """Con los cuatro en el tope (alcance ≈ Σ (1 − t)·tope), frente a la cadena de antes (joints en tercios, el
        último en la punta, topes −12, +5 y ±10 en todos): hacia arriba, lo mismo; de lado, la mitad, y hacia abajo,
        algo más de un tercio, porque lo de atrás ni va de lado ni baja (se metía en el saco y en el suelo de la
        boca)."""
        ahora = [(t, controles.giro_lengua(i)) for i, t in enumerate(controles.LENGUA_TRAMOS)]
        antes = sum(1.0 - t for t in (0.0, 1.0 / 3.0, 2.0 / 3.0, 1.0))

        def alcance(canal, k):
            return sum((1.0 - t) * abs(g.get(canal, (0.0, 0.0))[k]) for t, g in ahora)

        self.assertTrue(0.9 <= alcance("rotateX", 0) / (antes * 12.0) <= 1.1)
        self.assertTrue(0.45 <= alcance("rotateY", 1) / (antes * 10.0) <= 0.65)
        self.assertTrue(0.3 <= alcance("rotateX", 1) / (antes * 5.0) <= 0.5)

    def test_lo_de_atras_ni_baja_ni_va_de_lado(self):
        raiz, segundo, tercero, punta = (controles.giro_lengua(i) for i in range(4))
        self.assertNotIn("rotateY", raiz)  # sin el canal: no se bloquea a medias
        for g in (raiz, segundo):
            self.assertEqual(g["rotateX"][1], 0.0)
            self.assertEqual(g["rotateX"][0], controles.GIRO_LENGUA["rotateX"][0])  # hacia arriba, todo
        self.assertLess(segundo["rotateY"][1], tercero["rotateY"][1])
        for g in (tercero, punta):
            self.assertEqual(g, controles.GIRO_LENGUA)
        for g in (raiz, segundo, tercero, punta):
            self.assertEqual(g["rotateZ"], controles.GIRO_LENGUA["rotateZ"])
            if "rotateY" in g:
                self.assertEqual(g["rotateY"][0], -g["rotateY"][1])
        # así los define el rig
        pos = sintetica.guias()
        defs = {d["nombre"]: d for d in controles.definir(pos, plantillas.medidas(pos), ["mandibula", "lengua"])}
        for i in range(4):
            self.assertEqual(defs["C_lengua{:02d}_CTRL".format(i + 1)]["canales"], controles.giro_lengua(i))

    def test_al_abrir_la_punta_sigue_a_la_mandibula(self):
        """Lengua de 0,75 D (la más larga) con la mandíbula abierta del todo: la punta y lo de delante de
        LENGUA_GIRA_EN quedan donde los llevaría la mandíbula (detrás de los incisivos de abajo, como en reposo; antes
        subía 0,07 D sobre ellos) y la raíz baja menos de 0,1 D respecto a la mandíbula."""
        raiz, punta, pivote = (0.0, 0.0), (0.0, 0.75), (0.3, -0.9)  # (y, z): la lengua mira hacia delante
        abre = controles.ANGULO_MANDIBULA
        for t in (controles.LENGUA_GIRA_EN, 0.75, 1.0):
            con_mandibula = _girar(tuple(raiz[k] + (punta[k] - raiz[k]) * t for k in range(2)), pivote, abre)
            self.assertLess(math.dist(_lengua_abierta(t, raiz, punta, pivote, abre), con_mandibula), 1e-9, t)
        con_mandibula = _girar(raiz, pivote, abre)
        baja = math.dist(_lengua_abierta(0.0, raiz, punta, pivote, abre), con_mandibula)
        self.assertGreater(baja, 0.0)  # la de atrás no sube con la mandíbula hacia el paladar
        self.assertLess(baja, 0.1)


class PesosDeLaCadena(unittest.TestCase):
    def _cadena(self, tramos, largo=1.0):
        return [(0.0, 0.0, largo * t) for t in tramos]

    def test_sin_punta_como_antes(self):
        """Sin ``punta``, con los joints repartidos por igual, lo de siempre: en línea entre los dos de al lado."""
        cadena = self._cadena((0.0, 1.0 / 3.0, 2.0 / 3.0, 1.0))
        puntos = [(0.1, 0.05, z / 20.0) for z in range(-3, 24)]
        salida = pesos.pesos_cadena(puntos, cadena)
        for i, p in enumerate(puntos):
            t = min(max(p[2], 0.0), 1.0) * 3.0
            j = min(int(t), 2)
            esperado = [0.0] * 4
            esperado[j], esperado[j + 1] = 1.0 - (t - j), t - j
            for k in range(4):
                self.assertAlmostEqual(salida[k][i], esperado[k], places=9)

    def test_con_punta(self):
        cadena = self._cadena(controles.LENGUA_TRAMOS)
        puntos = [(0.0, 0.0, -0.1), (0.0, 0.0, 0.125), (0.0, 0.0, 0.6), (0.0, 0.0, 0.8), (0.0, 0.0, 1.0),
                  (0.0, 0.0, 1.2)]
        salida = pesos.pesos_cadena(puntos, cadena, punta=(0.0, 0.0, 1.0))
        for i in range(len(puntos)):
            self.assertAlmostEqual(sum(s[i] for s in salida), 1.0)
        por_punto = [[round(s[i], 6) for s in salida] for i in range(len(puntos))]
        self.assertEqual(por_punto[0], [1.0, 0.0, 0.0, 0.0])  # detrás de la raíz: con la raíz
        self.assertEqual(por_punto[1], [0.5, 0.5, 0.0, 0.0])
        self.assertEqual(por_punto[2], [0.0, 0.0, 0.6, 0.4])
        for i in (3, 4, 5):  # del último joint a la punta (y más allá), entero con el último: lo dobla su control
            self.assertEqual(por_punto[i], [0.0, 0.0, 0.0, 1.0])

    def test_un_joint(self):
        self.assertEqual(pesos.pesos_cadena([(0, 0, 0), (1, 1, 1)], [(0, 0, 0)]), [[1.0, 1.0]])


def _boca_de(media):
    """Guías de la cabeza sintética con las comisuras a ``media`` D del eje (la boca de la sintética es más ancha
    que la de las cabezas de prueba: de 0,27 D en N1 a 0,34 D en N2)."""
    pos = dict(sintetica.guias())
    D = plantillas.medidas(pos)["D"]
    for lado, s in (("L", 1.0), ("R", -1.0)):
        x, y, z = pos[lado + "_comisura"]
        pos[lado + "_comisura"] = (s * media * D, y, z)
    return pos, plantillas.medidas(pos)


class BocaQueSeEnsancha(unittest.TestCase):
    """Con ``encoger`` negativo en una forma lateral, la comisura de ese lado sale y su mitad de la boca se estira
    por igual (sonrisa y estirar)."""

    def _fila(self, pos, med, lado, encoger, n=241):
        """dx de una fila de puntos a la altura de las comisuras, de 3 medias bocas a un lado a 3 al otro."""
        media = abs(pos["L_comisura"][0])
        y, z = pos["L_comisura"][1], pos["L_comisura"][2]
        puntos = [(-3.0 * media + 6.0 * media * k / (n - 1), y, z) for k in range(n)]
        salida = {}
        comp = formas.C("C:boca", (0.45, 0.35, 0.45), encoger=encoger)
        formas._componente(comp, lado, puntos, None, pos, med, salida)
        return puntos, [salida.get(i, [0.0, 0.0, 0.0])[0] for i in range(n)], media

    def test_su_mitad_por_igual(self):
        pos, med = _boca_de(0.27)
        D = med["D"]
        puntos, dx, media = self._fila(pos, med, "L", -0.10)
        for p, d in zip(puntos, dx):
            if p[0] <= 0.0:
                self.assertEqual(d, 0.0)  # la otra mitad no se mueve
            elif p[0] <= media:
                self.assertAlmostEqual(d, 0.10 * D * p[0] / media, places=9)  # en proporción: se estira igual
            else:  # por fuera, lo de la comisura, cada vez menos
                self.assertGreaterEqual(d, 0.0)
                self.assertLessEqual(d, 0.10 * D + 1e-9)
        x = [p[0] + d for p, d in zip(puntos, dx)]
        self.assertTrue(all(b > a for a, b in zip(x, x[1:])))  # el orden en X no cambia: no se dobla

    def test_el_otro_lado_en_espejo(self):
        pos, med = _boca_de(0.27)
        _, izq, _ = self._fila(pos, med, "L", -0.14)
        _, der, _ = self._fila(pos, med, "R", -0.14)
        for i in range(len(izq)):
            self.assertAlmostEqual(izq[i], -der[-1 - i], places=9)

    def test_con_las_dos_el_centro_no_se_estira_mas(self):
        """Estirando las dos comisuras, el labio se estira lo mismo en el centro que junto a la comisura. Con la
        elipse de antes en cada comisura (radio 0,45 D), el centro se estiraba casi el doble que la media (aquí, 1,8
        veces; en N1 las aristas del centro de los labios crecían un 75 % al sonreír)."""
        pos, med = _boca_de(0.27)
        D = med["D"]
        puntos, izq, media = self._fila(pos, med, "L", -0.14)
        _, der, _ = self._fila(pos, med, "R", -0.14)
        dx = [a + b for a, b in zip(izq, der)]
        paso = puntos[1][0] - puntos[0][0]
        estiron = [(dx[i + 1] - dx[i]) / paso for i in range(len(dx) - 1) if abs(puntos[i][0]) < media - paso]
        media_estiron = 0.14 * D / media
        for e in estiron:
            self.assertAlmostEqual(e, media_estiron, places=9)
        # lo de antes: dx 0,14 D con la caída de una elipse alrededor de cada comisura
        antes = {}
        for lado in ("L", "R"):
            formas._componente(formas.C("comisura", (0.45, 0.30, 0.40), (0.14, 0.0, 0.0)), lado, puntos, None, pos,
                               med, antes)
        dx_antes = [antes.get(i, [0.0, 0.0, 0.0])[0] for i in range(len(puntos))]
        c = len(puntos) // 2
        self.assertGreater((dx_antes[c + 1] - dx_antes[c - 1]) / (2.0 * paso), 1.7 * media_estiron)

    def test_sonrisa_y_estirar_lo_usan(self):
        for base, sale in (("sonrisa", 0.10), ("estirar", 0.14)):
            forma, _ = formas.buscar(base)
            ensancha = [c for c in forma.componentes if c.encoger < 0.0]
            self.assertEqual([(c.centro, -c.encoger) for c in ensancha], [("C:boca", sale)], base)
            # la X ya no va con la caída de la elipse de la comisura
            self.assertFalse(any(c.centro == "comisura" and c.delta[0] for c in forma.componentes), base)


class SonrisaConLaBocaAbierta(unittest.TestCase):
    """Lo que sube la sonrisa cae hacia el centro de la boca en 0,45 D y, con los labios juntos, los dos suben igual:
    la línea de la boca sigue redonda. Con la boca abierta, ``sonrisa_abierta_corr`` (de cada lado, solo al abrir)
    hace que en el labio de abajo caiga antes (la comisura sube igual y el centro poco) y que la comisura ya no vaya
    hacia atrás."""

    def setUp(self):
        # la boca más estrecha de las cabezas de prueba (N1: comisura a 0,27 D del eje)
        self.pos, self.med = _boca_de(0.27)
        self.D = self.med["D"]
        self.media = abs(self.pos["L_comisura"][0])

    def _fila(self, base, dy, n=109, radios=None):
        """Lo que mueve en Y la forma ``base`` (sus componentes de la comisura, los dos lados) a una fila de puntos
        a ``dy`` D de la línea de la boca, de comisura a comisura. Con ``radios``, la componente que sube, con esos."""
        y, z = self.med["y_boca"] + dy * self.D, self.pos["L_comisura"][2]
        puntos = [(-self.media + 2.0 * self.media * k / (n - 1), y, z) for k in range(n)]
        salida = {}
        forma, _ = formas.buscar(base + "_L")
        for comp in forma.componentes:
            if comp.centro != "comisura":
                continue
            if radios is not None and comp.delta[1] > 0.0:
                comp = comp._replace(radios=radios)
            for lado in ("L", "R"):
                formas._componente(comp, lado, puntos, None, self.pos, self.med, salida)
        return puntos, [salida[i][1] / self.D if i in salida else 0.0 for i in range(n)]

    def _pendiente(self, puntos, sube):
        paso = (puntos[1][0] - puntos[0][0]) / self.D
        return max(abs(b - a) / paso for a, b in zip(sube, sube[1:]))

    def test_cerrada_la_linea_de_la_boca_sigue_redonda(self):
        """Con las dos comisuras, la línea de la boca sube con una pendiente de menos de 0,30 (cayendo en 0,40 D,
        0,49: se quebraba en V y, con la mandíbula de lado, los labios se cruzaban más). La comisura sube
        SONRISA_SUBE y el centro, 0,13 D."""
        puntos, sube = self._fila("sonrisa", 0.0)
        self.assertAlmostEqual(sube[0], formas.SONRISA_SUBE, places=3)
        self.assertAlmostEqual(sube[len(sube) // 2], 0.131, places=3)
        self.assertLess(self._pendiente(puntos, sube), 0.30)
        puntos, antes = self._fila("sonrisa", 0.0, radios=(0.40, 0.35, 0.45))
        self.assertGreater(self._pendiente(puntos, antes), 0.45)

    def test_abierta_el_labio_de_abajo_sube_menos_en_el_centro(self):
        puntos, sube = self._fila("sonrisa", -0.01)
        _, corr = self._fila("sonrisa_abierta_corr", -0.01)
        c = len(puntos) // 2
        self.assertLess(sube[c] + corr[c], 0.45 * sube[c])     # abierta del todo, el centro sube menos de la mitad
        self.assertAlmostEqual(sube[c] + corr[c], 0.052, places=3)
        for k in (0, len(puntos) - 1):                          # la comisura sube igual
            self.assertLess(abs(corr[k]), 1e-9)
        for k in range(len(puntos)):                            # solo baja lo que sube la sonrisa: nunca más
            self.assertLessEqual(corr[k], 1e-12)
            self.assertGreaterEqual(sube[k] + corr[k], -1e-12)
        _, arriba = self._fila("sonrisa_abierta_corr", 0.01)   # el labio de arriba, nada
        self.assertEqual(arriba, [0.0] * len(arriba))

    def test_abierta_la_comisura_no_va_hacia_atras(self):
        """Lo que la sonrisa lleva hacia atrás (SONRISA_ATRAS, en la comisura misma), el correctivo lo deshace con la
        misma elipse: abierta del todo, en los dos labios y en la mejilla, nada."""
        x0, z0 = self.pos["L_comisura"][0], self.pos["L_comisura"][2]
        puntos = [tuple(self.pos["L_comisura"])]
        puntos += [(x0 + dx * self.D, self.med["y_boca"] + dy * self.D, z0 + dz * self.D)
                   for dx in (-0.3, -0.1, 0.0, 0.1, 0.3) for dy in (-0.2, -0.05, 0.05, 0.2) for dz in (-0.1, 0.0)]
        atras, corr = {}, {}
        for base, salida in (("sonrisa", atras), ("sonrisa_abierta_corr", corr)):
            forma, _ = formas.buscar(base + "_L")
            for comp in forma.componentes:
                if comp.centro == "comisura" and comp.delta[2]:
                    formas._componente(comp, "L", puntos, None, self.pos, self.med, salida)
        self.assertAlmostEqual(atras[0][2], -formas.SONRISA_ATRAS * self.D, places=9)
        self.assertEqual(sorted(atras), sorted(corr))
        self.assertGreater(len(atras), 20)
        for i in atras:
            self.assertLess(atras[i][2], 0.0)
            self.assertAlmostEqual(atras[i][2] + corr[i][2], 0.0, places=12)
            self.assertEqual((corr[i][0], corr[i][1]), (0.0, 0.0))

    def test_solo_con_la_boca_abierta(self):
        for forma in ("sonrisa_abierta_corr_L", "sonrisa_abierta_corr_R"):
            self.assertTrue(controles.solo_al_abrir(forma))
            for ty, f in ((0.0, 0.0), (controles.CIERRE_MANDIBULA, 0.0), (-0.45, 0.45), (-1.0, 1.0), (-2.0, 1.0)):
                self.assertAlmostEqual(controles.factor_solo_al_abrir(forma, ty), f)
        for forma in ("sonrisa_L", "boca_abierta_corr", "mandibula_atras_cerrada_corr"):
            self.assertFalse(controles.solo_al_abrir(forma))
            self.assertEqual(controles.factor_solo_al_abrir(forma, -1.0), 1.0)
        # va con la comisura de su lado (con la sonrisa) y solo hay con la mandíbula
        cond = controles.conductores(formas.lista(cerrar_labios=True))
        for lado in ("L", "R"):
            self.assertEqual(cond["sonrisa_abierta_corr_" + lado], cond["sonrisa_" + lado])
        self.assertIn("sonrisa_abierta_corr_L", formas.lista(["mandibula"]))
        self.assertNotIn("sonrisa_abierta_corr_L", formas.lista(["boca"]))
        forma, _ = formas.buscar("sonrisa_abierta_corr_L")
        self.assertFalse(formas._iguala_labios(forma))  # cada labio por su lado: solo el de abajo
        self.assertFalse(formas.sale_de_los_pesos(forma))
        sube = [c for c in forma.componentes if c.delta[1]]
        self.assertEqual(len(sube), 2)
        self.assertTrue(all(c.mascara == "inf" for c in sube))  # lo que sube, solo en el labio de abajo


class CarrilloSinMoverLaBoca(unittest.TestCase):
    """``fuera_boca``: la componente solo mueve lo que queda por fuera de su comisura (nada entre las comisuras ni la
    comisura misma; del todo a ``fuera_boca`` D por fuera, con una curva suave). Hinchar la usa."""

    def test_mascara(self):
        pos, med = _boca_de(0.27)
        D = med["D"]
        media = pos["L_comisura"][0]
        y, z = pos["L_comisura"][1], pos["L_comisura"][2]
        xs = (-0.5, -0.27, -0.1, 0.0, 0.1, 0.27, 0.3, 0.37, 0.42, 0.57, 0.8)
        puntos = [(x * D, y + 0.05 * D, z - 0.1 * D) for x in xs]
        comp = formas.C("comisura", (2.0, 2.0, 2.0), (0.1, 0.05, 0.02))
        con, sin = {}, {}
        formas._componente(comp._replace(fuera_boca=0.3), "L", puntos, None, pos, med, con)
        formas._componente(comp, "L", puntos, None, pos, med, sin)
        self.assertEqual(len(sin), len(puntos))
        for i, p in enumerate(puntos):
            t = min(max((p[0] - media) / (0.3 * D), 0.0), 1.0)
            if t == 0.0:  # entre las comisuras y en la comisura, nada
                self.assertNotIn(i, con)
                continue
            for k in range(3):
                self.assertAlmostEqual(con[i][k], sin[i][k] * t * t * (3.0 - 2.0 * t), places=9)
        self.assertTrue(all(con[i] == sin[i] for i, p in enumerate(puntos) if p[0] >= media + 0.3 * D))
        # el otro lado, en espejo
        der = {}
        formas._componente(comp._replace(fuera_boca=0.3), "R", [(-p[0], p[1], p[2]) for p in puntos], None, pos,
                           med, der)
        self.assertEqual(sorted(der), sorted(con))
        for i in con:
            self.assertAlmostEqual(der[i][0], -con[i][0], places=9)
            self.assertAlmostEqual(der[i][1], con[i][1], places=9)

    def test_hinchar_no_mueve_la_boca(self):
        m = cara_malla.cara(boca="cerrada")
        pos = dict(cara_malla.guias())
        med = plantillas.medidas(pos)
        D = med["D"]
        normales = _normales(m)
        for lado, s in (("L", 1.0), ("R", -1.0)):
            comisura = pos[lado + "_comisura"]
            indices, deltas = formas.generar("hinchar_" + lado, m.puntos, pos, normales, med)
            dentro = [i for i in indices if m.puntos[i][0] * s <= comisura[0] * s]
            self.assertEqual(dentro, [], lado)  # ni la boca ni la comisura
            # se hincha el carrillo: por fuera de la comisura, más de 0,13 D (ver test_boca_r3)
            mayor = max(sum(c * c for c in d) ** 0.5 for d in deltas)
            self.assertGreater(mayor, 0.13 * D, lado)

    def test_sin_mascara_sacaba_la_comisura(self):
        # lo de antes (sin fuera_boca, con lo que mueve ahora): así se ve que la prueba mira algo
        m = cara_malla.cara(boca="cerrada")
        pos = dict(cara_malla.guias())
        med = plantillas.medidas(pos)
        comp = next(f for f in formas.FORMAS if f.base == "hinchar").componentes[0]
        self.assertGreater(comp.fuera_boca, 0.0)
        salida = {}
        formas._componente(comp._replace(fuera_boca=0.0), "L", m.puntos, None, pos, med, salida)
        comisura = pos["L_comisura"]
        cerca = [i for i, p in enumerate(m.puntos)
                 if sum((p[k] - comisura[k]) ** 2 for k in range(3)) ** 0.5 < 0.06 * med["D"]]
        self.assertTrue(cerca)
        self.assertGreater(max(salida.get(i, (0.0, 0.0, 0.0))[0] for i in cerca), 0.05 * med["D"])


class RecorridoSinMitadMuerta(unittest.TestCase):
    """Ceja TX y comisura TX: cada lado solo tiene el medio recorrido que mueve alguna forma. La mejilla TZ ya va
    hacia los dos lados (hinchar y chupar el carrillo)."""

    TODOS = ["mandibula", "ojos", "cejas", "boca", "mejillas", "lengua"]
    CANALES = (("ceja", controles.TX), ("comisura", controles.TX))

    def setUp(self):
        pos = sintetica.guias()
        self.defs = {d["nombre"]: d for d in controles.definir(pos, plantillas.medidas(pos), self.TODOS)}
        self.cond = controles.conductores(formas.lista(self.TODOS, cerrar_labios=True))

    def _mueve(self, control, canal, valor):
        """Las formas que pone a más de 0 ``control.canal`` = ``valor`` (con lo demás en reposo)."""
        return [f for f, entradas in self.cond.items()
                if controles.peso_forma(sum(k * valor for c, ch, k in entradas if (c, ch) == (control, canal))) > 0.0]

    def test_rangos(self):
        esperado = {("L", "ceja"): (-1.0, 0.0), ("R", "ceja"): (0.0, 1.0), ("L", "comisura"): (0.0, 1.0),
                    ("R", "comisura"): (-1.0, 0.0)}
        for (lado, base), rango in esperado.items():
            canal = dict(self.CANALES)[base]
            self.assertEqual(self.defs[nombres.control(lado, base)]["canales"][canal], rango, (lado, base))

    def test_todo_el_recorrido_mueve_algo(self):
        for base, canal in self.CANALES:
            for lado in nombres.LADOS:
                control = nombres.control(lado, base)
                mn, mx = self.defs[control]["canales"][canal]
                self.assertEqual(min(abs(mn), abs(mx)), 0.0, control)  # el reposo en un extremo
                for k in range(1, 11):  # de un poco fuera del reposo al tope
                    valor = (mn if abs(mn) > abs(mx) else mx) * k / 10.0
                    self.assertTrue(self._mueve(control, canal, valor), (control, canal, valor))

    def test_los_otros_canales_como_antes(self):
        """Lo demás de esos controles sigue con su rango entero (las formas van hacia los dos lados)."""
        for lado in nombres.LADOS:
            self.assertEqual(self.defs[nombres.control(lado, "comisura")]["canales"][controles.TY], (-1.0, 1.0))
            self.assertEqual(self.defs[nombres.control(lado, "comisura")]["canales"][controles.TZ], (-1.0, 1.0))
            self.assertEqual(self.defs[nombres.control(lado, "ceja")]["canales"][controles.TY], (-1.0, 1.0))
            self.assertEqual(self.defs[nombres.control(lado, "mejilla")]["canales"][controles.TY], (-1.0, 1.0))
            self.assertEqual(self.defs[nombres.control(lado, "aleta")]["canales"][controles.TX], (-1.0, 1.0))

    def test_mejilla_hacia_los_dos_lados(self):
        """La mejilla TZ: hacia fuera hincha y hacia dentro chupa el carrillo (todo el recorrido mueve algo)."""
        for lado in nombres.LADOS:
            control = nombres.control(lado, "mejilla")
            self.assertEqual(self.defs[control]["canales"][controles.TZ], (-1.0, 1.0))
            for k in range(1, 11):
                self.assertIn(nombres.forma("hinchar", lado), self._mueve(control, controles.TZ, k / 10.0))
                self.assertIn(nombres.forma("mejilla_chupar", lado), self._mueve(control, controles.TZ, -k / 10.0))

    def test_poses_y_espejo_dentro(self):
        """Las poses de la biblioteca caben en los rangos nuevos, y el espejo (el panel con simetría, «espejar
        pose») lleva cualquier valor de un lado a uno que cabe en el otro."""
        for nombre, pose in poses.INCLUIDAS.items():
            for clave, valor in pose.items():
                control, canal = clave.split(".")
                rango = self.defs.get(control, {}).get("canales", {}).get(canal)
                if rango:
                    self.assertTrue(rango[0] - 1e-9 <= valor <= rango[1] + 1e-9, (nombre, clave, valor, rango))
        for base, canal in self.CANALES:
            izq = self.defs[nombres.control("L", base)]["canales"][canal]
            der = self.defs[nombres.control("R", base)]["canales"][canal]
            self.assertEqual(tuple(sorted(poses.en_espejo(canal, v) for v in izq)), der, base)

    def test_flechas_hacia_donde_se_mueve(self):
        self.assertNotIn("-x", self.defs["L_comisura_CTRL"]["flechas"])
        self.assertIn("+x", self.defs["L_comisura_CTRL"]["flechas"])
        self.assertIn("-x", self.defs["R_comisura_CTRL"]["flechas"])
        self.assertNotIn("+x", self.defs["R_comisura_CTRL"]["flechas"])
        self.assertEqual(controles.rango_del_lado((-1.0, 0.5), "R", controles.TX), (-0.5, 1.0))
        self.assertEqual(controles.rango_del_lado((-1.0, 0.5), "R", controles.TZ), (-1.0, 0.5))
        self.assertEqual(controles.rango_del_lado((-1.0, 0.5), "L", controles.TX), (-1.0, 0.5))


if __name__ == "__main__":
    unittest.main()
