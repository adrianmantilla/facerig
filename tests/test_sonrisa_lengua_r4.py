"""Equipo «sonrisa y lengua», ronda 4 (sin Maya).

* La lengua: los joints con control van en cada cuarto (0, 1/4, 1/2 y 3/4) y uno más en la punta, sin control ni
  peso: el último control dobla el último cuarto (con el cuarto joint en la punta misma, su control la giraba sobre
  sí misma y casi no movía nada). Al abrir la boca, lo de delante de LENGUA_GIRA_EN sigue a la mandíbula del todo:
  la punta se queda detrás del filo de los incisivos de abajo, como en reposo.
"""

import math
import unittest

from facerig import controles, pesos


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

    def test_el_ultimo_control_mueve_la_punta(self):
        """Con la lengua más corta de las cabezas (0,57 D), cada tope del control de la punta la mueve más de
        0,01 D (lo que la herramienta de fluidez cuenta como «sin movimiento»); antes, con su joint en la punta,
        de 0,010 a 0,026 D."""
        tramo = (1.0 - controles.LENGUA_TRAMOS[-1]) * 0.57
        for canal in ("rotateX", "rotateY"):
            for tope in controles.GIRO_LENGUA[canal]:
                self.assertGreater(tramo * math.sin(math.radians(abs(tope))), 0.01, (canal, tope))

    def test_la_punta_alcanza_lo_de_antes(self):
        """Con los cuatro en el tope, la punta sube y va de lado como con la cadena de antes (joints en tercios, el
        último en la punta, topes −12 y ±10), sin pasarse: alcance ≈ Σ (1 − t)·tope."""
        def alcance(tramos, grados):
            return sum((1.0 - t) * grados for t in tramos)

        antes = (0.0, 1.0 / 3.0, 2.0 / 3.0, 1.0)
        ahora = controles.LENGUA_TRAMOS
        arriba = alcance(ahora, -controles.GIRO_LENGUA["rotateX"][0]) / alcance(antes, 12.0)
        lado = alcance(ahora, controles.GIRO_LENGUA["rotateY"][1]) / alcance(antes, 10.0)
        self.assertTrue(0.9 <= arriba <= 1.1, arriba)
        self.assertTrue(0.8 <= lado <= 1.0, lado)  # de lado, algo menos: entraba en la carne junto a la comisura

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


if __name__ == "__main__":
    unittest.main()
