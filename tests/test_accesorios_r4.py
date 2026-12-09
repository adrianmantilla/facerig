"""Accesorios y partes de los ojos (ronda 4): los trozos del globo partido y los brillos giran con su ojo
(``deteccion._partes_ojo``); lo rígido (unas gafas, un sombrero, un cigarro) va entero con un solo peso, un diente
suelto con su arcada, y lo que flota delante del ojo no parpadea (``accesorios``, ``deteccion.pesos_accesorio``); los
accesorios blandos siguen a las formas de la cabeza (``accesorios.formas_accesorio``); lo que toca la piel aunque se
salga de su caja (un sombrero de ala ancha, un cigarro) también es un accesorio, y se avisa de lo que no la seguirá y
de los trozos diminutos (``deteccion_maya.accesorios``); y los skins de los accesorios llevan su marca
(``rig_maya._accesorios_unidos``). Sin Maya: mallas hechas de puntos y caras, y lo de Maya hecho a mano."""

import math
import unittest
from unittest import mock

from facerig import accesorios, deteccion, rig_maya
from test_piezas import COMPLETA, escena_completa, R_OJO, X_OJO, Y_OJO, Z_OJO


# --- mallas de prueba ------------------------------------------------------------------------------------------

def _caja(puntos):
    return (tuple(min(p[k] for p in puntos) for k in range(3)), tuple(max(p[k] for p in puntos) for k in range(3)))


def _rayo_triangulo(o, d, a, b, c):
    """Distancia del rayo ``o + t·d`` al triángulo ``abc`` (Möller-Trumbore), o None."""
    e1 = [b[k] - a[k] for k in range(3)]
    e2 = [c[k] - a[k] for k in range(3)]
    p = (d[1] * e2[2] - d[2] * e2[1], d[2] * e2[0] - d[0] * e2[2], d[0] * e2[1] - d[1] * e2[0])
    det = sum(e1[k] * p[k] for k in range(3))
    if abs(det) < 1e-12:
        return None
    s = [o[k] - a[k] for k in range(3)]
    u = sum(s[k] * p[k] for k in range(3)) / det
    if u < 0.0 or u > 1.0:
        return None
    q = (s[1] * e1[2] - s[2] * e1[1], s[2] * e1[0] - s[0] * e1[2], s[0] * e1[1] - s[1] * e1[0])
    v = sum(d[k] * q[k] for k in range(3)) / det
    if v < 0.0 or u + v > 1.0:
        return None
    t = sum(e2[k] * q[k] for k in range(3)) / det
    return t if t > 1e-9 else None


class _Malla(object):
    """Una malla de prueba de puntos y caras, con su caja y sus rayos (como ``deteccion_maya.Candidatas``)."""

    def __init__(self, puntos, caras):
        self.puntos, self.caras = list(puntos), [list(c) for c in caras]

    def caja(self):
        return _caja(self.puntos)

    def rayo(self, o, d):
        ts = []
        for cara in self.caras:
            for k in range(1, len(cara) - 1):
                t = _rayo_triangulo(o, d, self.puntos[cara[0]], self.puntos[cara[k]], self.puntos[cara[k + 1]])
                if t is not None:
                    ts.append(t)
        return min(ts) if ts else None

    def forma(self):
        return self.puntos, self.caras


def _esfera(centro, r, anillos=12, meridianos=16):
    """Una esfera de malla (anillos de latitud y los dos polos, con abanicos de triángulos en ellos), con el eje
    por Y: ``(puntos, caras)``. El polo de delante del ojo (+Z) cae en un anillo, como en un globo modelado."""
    puntos = [(centro[0], centro[1] + r, centro[2])]
    for i in range(1, anillos):
        lat = math.pi * i / anillos
        for j in range(meridianos):
            lon = 2.0 * math.pi * j / meridianos
            puntos.append((centro[0] + r * math.sin(lat) * math.sin(lon), centro[1] + r * math.cos(lat),
                           centro[2] + r * math.sin(lat) * math.cos(lon)))
    puntos.append((centro[0], centro[1] - r, centro[2]))
    sur, m = len(puntos) - 1, meridianos
    caras = [[0, 1 + j, 1 + (j + 1) % m] for j in range(m)]
    for i in range(anillos - 2):
        a, b = 1 + i * m, 1 + (i + 1) * m
        caras += [[a + j, b + j, b + (j + 1) % m, a + (j + 1) % m] for j in range(m)]
    caras += [[sur, 1 + (anillos - 2) * m + (j + 1) % m, 1 + (anillos - 2) * m + j] for j in range(m)]
    return puntos, caras


def _partir(puntos, caras, dentro):
    """Parte una malla en dos por las caras (``dentro(centro de la cara)``): cada mitad con sus propios vértices,
    soldada a la otra por el borde (los mismos puntos), como los trozos de un globo que viene partido."""
    def mitad(lista):
        usados = sorted({v for c in lista for v in c})
        nuevo = {v: k for k, v in enumerate(usados)}
        return _Malla([puntos[v] for v in usados], [[nuevo[v] for v in c] for c in lista])

    def centro(c):
        return tuple(sum(puntos[v][k] for v in c) / len(c) for k in range(3))

    si = [c for c in caras if dentro(centro(c))]
    no = [c for c in caras if not dentro(centro(c))]
    return mitad(no), mitad(si)


def _angulo(p, c):
    """Grados entre ``p - c`` y +Z (delante)."""
    d = [p[k] - c[k] for k in range(3)]
    largo = math.sqrt(sum(x * x for x in d)) or 1.0
    return math.degrees(math.acos(max(-1.0, min(1.0, d[2] / largo))))


def _ojo_partido(lado, desde=25.0, hasta=60.0):
    """El ojo de ``test_piezas`` partido como los de O2: el globo, con un agujero en forma de banda alrededor de lo de
    delante, y la banda en otra malla, soldada a él (``(globo, trozo)``). El rayo hacia delante desde el centro del
    ojo no toca la banda: no tapa el centro."""
    c = (lado * X_OJO, Y_OJO, Z_OJO)
    puntos, caras = _esfera(c, R_OJO)
    return _partir(puntos, caras, lambda q: desde <= _angulo(q, c) <= hasta)


def _movida(malla, d=(0.0, 0.0, 0.0), escala=1.0, centro=(0.0, 0.0, 0.0)):
    return _Malla([tuple(centro[k] + escala * (p[k] - centro[k]) + d[k] for k in range(3)) for p in malla.puntos],
                  malla.caras)


def _escena_ojos(**extra):
    """La cabeza de ``test_piezas`` con lo que se le pase (``{nombre: malla}``)."""
    esc = escena_completa()
    esc.mallas.update(extra)
    return esc


def _partes(esc, piezas=COMPLETA):
    return deteccion.buscar_partes(esc.info(), piezas, esc.rayo, esc.forma)


# --- partes de los ojos ------------------------------------------------------------------------------------------

class Esfera(unittest.TestCase):
    def test_la_esfera_de_unos_puntos(self):
        puntos, _ = _esfera((1.0, -2.0, 3.0), 2.5)
        (c, r) = deteccion.esfera(puntos)
        for k, v in enumerate((1.0, -2.0, 3.0)):
            self.assertAlmostEqual(c[k], v, 6)
        self.assertAlmostEqual(r, 2.5, 6)

    def test_un_trozo_da_la_esfera_entera(self):
        # un casquete pequeño (como un globo con agujero, o su trozo) da su esfera, no la de su caja
        c = (0.0, 0.0, 0.0)
        puntos, caras = _esfera(c, 1.0, anillos=24, meridianos=24)
        _, trozo = _partir(puntos, caras, lambda q: _angulo(q, c) <= 40.0)
        (centro, r) = deteccion.esfera(trozo.puntos)
        self.assertAlmostEqual(r, 1.0, 6)
        self.assertLess(max(abs(x) for x in centro), 1e-6)

    def test_sin_esfera(self):
        self.assertIsNone(deteccion.esfera([(0, 0, 0), (1, 0, 0), (0, 1, 0)]))
        self.assertIsNone(deteccion.esfera([(0, 0, 0), (1, 0, 0), (0, 1, 0), (1, 1, 0), (3, 2, 0)]))  # en un plano

    def test_borde_abierto(self):
        puntos, caras = _esfera((0.0, 0.0, 0.0), 1.0)
        self.assertEqual(deteccion.borde_abierto(caras), [])  # cerrada
        self.assertEqual(deteccion.borde_abierto(caras[1:]), sorted(caras[0]))  # sin una cara: su contorno


class TrozosDelGlobo(unittest.TestCase):
    """O2 trae cada globo partido en dos mallas soldadas por el borde (tripo_part_5 y tripo_part_8): el trozo gira con
    su ojo. Si se quedara con la piel, al mirar a un lado se vería el borde gris del agujero."""

    def _escena(self, **cambios):
        globo_l, trozo_l = _ojo_partido(1)
        globo_r, trozo_r = _ojo_partido(-1)
        mallas = {"polySurface2": globo_l, "polySurface3": globo_r, "polySurface7": trozo_l,
                  "polySurface8": trozo_r}
        mallas.update(cambios)
        return _escena_ojos(**mallas)

    def test_cada_trozo_con_su_ojo(self):
        partes = _partes(self._escena())
        self.assertEqual(partes.get("ojo_L"), ["polySurface7"])
        self.assertEqual(partes.get("ojo_R"), ["polySurface8"])

    def test_el_rayo_no_toca_el_trozo(self):
        # por eso hacía falta: el trozo no tapa el centro del ojo
        globo, trozo = _ojo_partido(1)
        self.assertIsNone(trozo.rayo((X_OJO, Y_OJO, Z_OJO), (0.0, 0.0, 1.0)))
        self.assertIsNotNone(globo.rayo((X_OJO, Y_OJO, Z_OJO), (0.0, 0.0, 1.0)))

    def test_al_reconocer_las_piezas(self):
        r = self._escena().reconocer()
        self.assertEqual(r.piezas["ojo_L"], "polySurface2")
        self.assertEqual(r.partes.get("ojo_L"), ["polySurface7"])
        self.assertEqual(r.partes.get("ojo_R"), ["polySurface8"])

    def test_el_ojo_movido_sin_el_trozo(self):
        # como O2 preparado con v3: el ojo se escaló y se movió sin su trozo (bordes a 0,08-0,13 r)
        globo_l, trozo_l = _ojo_partido(1)
        c = (X_OJO, Y_OJO, Z_OJO)
        movido = _movida(globo_l, d=(0.0, 0.0, -0.08 * R_OJO), escala=0.97, centro=c)
        partes = _partes(self._escena(polySurface2=movido, polySurface7=trozo_l))
        self.assertEqual(partes.get("ojo_L"), ["polySurface7"])

    def test_lejos_del_agujero_no(self):
        # el mismo trozo, apartado del globo (a 0,3 r por fuera): no es suyo
        _, trozo_l = _ojo_partido(1)
        lejos = _movida(trozo_l, escala=1.3, centro=(X_OJO, Y_OJO, Z_OJO))
        partes = _partes(self._escena(polySurface7=lejos))
        self.assertNotIn("polySurface7", partes.get("ojo_L", []))

    def test_una_capa_sobre_un_globo_cerrado_no(self):
        # una capa sobre el globo entero (sombra, lágrima) no gira con él: el globo cerrado no tiene trozos
        c = (X_OJO, Y_OJO, Z_OJO)
        puntos, caras = _esfera(c, 1.03 * R_OJO)
        _, capa = _partir(puntos, caras, lambda q: 25.0 <= _angulo(q, c) <= 60.0)
        esc = _escena_ojos(polySurface7=capa)
        self.assertNotIn("polySurface7", _partes(esc).get("ojo_L", []))

    def test_pestanas_y_cejas_no(self):
        # un anillo de pestañas junto al borde del agujero sigue fuera, por su nombre o porque no está en la esfera
        c = (X_OJO, Y_OJO, Z_OJO)
        anillo = [(c[0] + 1.05 * R_OJO * math.cos(a), c[1] + 1.05 * R_OJO * math.sin(a), c[2] + 0.5 * R_OJO + 0.3 *
                   R_OJO * math.sin(a)) for a in (math.pi * k / 12.0 for k in range(13))]
        tira = anillo + [(p[0], p[1] + 0.4 * R_OJO, p[2] + 0.3 * R_OJO) for p in anillo]
        caras = [[k, k + 1, 14 + k, 13 + k] for k in range(12)]
        esc = self._escena(polySurface9=_Malla(tira, caras), L_pestanas=_Malla(tira, caras))
        partes = _partes(esc)
        self.assertNotIn("polySurface9", partes.get("ojo_L", []))
        self.assertNotIn("L_pestanas", partes.get("ojo_L", []))


def _bolita(c, r):
    puntos, caras = _esfera(c, r, anillos=6, meridianos=8)
    return _Malla(puntos, caras)


class Brillos(unittest.TestCase):
    """Un brillo delante del iris gira con el ojo: con la piel, bajaría con el párpado y quedaría flotando sobre el
    ojo cerrado (P11: 3,7 % del alto de la cabeza al parpadear)."""

    def _con(self, d, r=0.1):
        c = (X_OJO, Y_OJO, Z_OJO)
        b = _bolita(tuple(c[k] + d[k] * R_OJO for k in range(3)), r * R_OJO)
        return _partes(_escena_ojos(pSphere_brilloL=b)).get("ojo_L", [])

    def test_delante_del_iris(self):
        self.assertIn("pSphere_brilloL", self._con((0.3, 0.3, 1.0)))  # como el de prueba del revisor
        self.assertIn("pSphere_brilloL", self._con((0.0, 0.0, 1.05)))

    def test_a_un_lado_o_lejos_no(self):
        self.assertEqual(self._con((0.9, -0.1, 0.45)), [])  # en el lagrimal (a 65°)
        self.assertEqual(self._con((0.3, 0.3, 1.6)), [])  # delante de todo (unas gafas)

    def test_grande_no(self):
        self.assertEqual(self._con((0.0, 0.0, 1.05), r=0.4), [])

    def test_con_la_cornea_saliente(self):
        # N1: la córnea sale del globo (hasta 1,05 r del centro de su esfera); el brillo de prueba llega a 1,22 r de
        # ese centro, pero a menos de 0,2 r de la córnea
        c = (X_OJO, Y_OJO, Z_OJO)
        puntos, caras = _esfera(c, R_OJO, anillos=24, meridianos=32)
        puntos = [tuple(c[k] + (1.05 if _angulo(p, c) <= 30.0 else 1.0) * (p[k] - c[k]) for k in range(3))
                  for p in puntos]
        b = _bolita(tuple(c[k] + d * R_OJO for k, d in enumerate((0.3, 0.3, 1.04))), 0.1 * R_OJO)
        esc = _escena_ojos(pSphere_brilloL=b)
        esc.mallas[COMPLETA["ojo_L"]] = _Malla(puntos, caras)
        self.assertEqual(_partes(esc).get("ojo_L", []), ["pSphere_brilloL"])
        lejos = _bolita(tuple(c[k] + d * R_OJO for k, d in enumerate((0.3, 0.3, 1.25))), 0.1 * R_OJO)
        esc = _escena_ojos(pSphere_brilloL=lejos)
        esc.mallas[COMPLETA["ojo_L"]] = _Malla(puntos, caras)
        self.assertEqual(_partes(esc).get("ojo_L", []), [])


# --- rígidos y blandos --------------------------------------------------------------------------------------------

class Rigido(unittest.TestCase):
    def test_por_el_nombre(self):
        for nombre in ("pTorus_gafas", "Eyeglasses", "pCylinder_lenteL", "pCylinder_cigarro", "toothpick",
                       "pSphere_gorra", "Hat", "pCylinder_sombrero", "pTorus_pendienteL", "|grupo|ns:lapiz1"):
            self.assertTrue(accesorios.rigido(nombre, [0.0] * 10, 30.0), nombre)
        for nombre in ("PELO", "Eyebrows_L", "Eyelashes_R", "pPlane_bigote", "barba_geo", "pelo_gafas"):
            self.assertFalse(accesorios.rigido(nombre, [5.0] * 10, 30.0), nombre)  # si dice las dos, blando

    def test_sin_nombre_por_como_se_apoya(self):
        alto = 30.0
        cerca, lejos = 0.01 * alto, 0.2 * alto
        # pegado a la piel (unas cejas, una barba): blando; tocándola en un sitio (unas gafas): rígido
        self.assertFalse(accesorios.rigido("polySurface3", [cerca] * 8 + [lejos] * 2, alto))
        self.assertTrue(accesorios.rigido("polySurface3", [cerca] * 1 + [lejos] * 9, alto))
        # muchos trozos (mechones, pestañas sueltas): blando
        self.assertFalse(accesorios.rigido("polySurface3", [lejos] * 10, alto, n_trozos=40))
        self.assertFalse(accesorios.rigido("polySurface3", [], alto))

    def test_un_solo_peso(self):
        # la raíz (lo que toca la piel) en la cabeza y en un párpado: entero con la cabeza; los párpados no cuentan
        tabla = {"C_cabeza_jnt": [1.0, 0.4, 0.0], "C_mandibula_jnt": [0.0, 0.0, 1.0],
                 "L_parpadoSup_jnt": [0.0, 0.6, 0.0]}
        cercanos = [((0, 0, 0), (1.0, 0.0, 0.0)), ((1, 1, 1), (1.0, 0.0, 0.0)), ((2, 2, 2), (1.0, 0.0, 0.0))]
        p = accesorios.peso_rigido(cercanos, tabla, ["C_cabeza_jnt", "C_mandibula_jnt"], [0.0, 0.0, 5.0], 0.1,
                                   "C_cabeza_jnt")
        self.assertEqual(p, {"C_cabeza_jnt": [1.0, 1.0, 1.0]})
        # un cigarro que toca sobre todo el labio de abajo: entero con la mandíbula
        p = accesorios.peso_rigido(cercanos, tabla, ["C_cabeza_jnt", "C_mandibula_jnt"], [0.3, 0.3, 0.0], 0.1,
                                   "C_cabeza_jnt")
        self.assertEqual(p, {"C_cabeza_jnt": [0.0, 0.0, 0.0], "C_mandibula_jnt": [1.0, 1.0, 1.0]})
        # sin vértices o sin pesos: con la principal
        self.assertEqual(accesorios.peso_rigido([], tabla, ["C_cabeza_jnt"], [], 0.1, "C_cabeza_jnt"),
                         {"C_cabeza_jnt": []})
        self.assertEqual(accesorios.peso_rigido(cercanos, {}, ["C_cabeza_jnt"], [0.0] * 3, 0.1, "C_cabeza_jnt"),
                         {"C_cabeza_jnt": [1.0] * 3})


# las arcadas de prueba: la encía de arriba y la de abajo (lo que queda de cada una al partirla en sus dientes), con
# la mordida en y = 0
ARCADAS = {"dientes_sup": ((-2.0, 0.2, -2.0), (2.0, 1.0, 1.0)), "dientes_inf": ((-2.0, -1.0, -2.0), (2.0, -0.2, 1.0))}


class EnLaBoca(unittest.TestCase):
    def test_cada_diente_con_su_arcada(self):
        # un incisivo de arriba que baja hasta la mordida, delante del todo; una muela de abajo, detrás
        self.assertEqual(accesorios.en_la_boca(((-0.2, -0.05, 0.4), (0.2, 0.7, 1.0)), ARCADAS), "dientes_sup")
        self.assertEqual(accesorios.en_la_boca(((1.2, -0.8, -1.5), (1.6, 0.05, -1.0)), ARCADAS), "dientes_inf")
        # una muela del juicio que se sale un poco por detrás (y por un lado) también
        self.assertEqual(accesorios.en_la_boca(((1.8, 0.3, -2.2), (2.2, 0.9, -1.8)), ARCADAS), "dientes_sup")

    def test_lo_que_sale_de_la_boca_no(self):
        # un cigarro que sale 1 D por delante, un lápiz de lado a lado, una barba debajo
        self.assertIsNone(accesorios.en_la_boca(((-0.1, -0.1, 0.5), (0.1, 0.1, 3.0)), ARCADAS))
        self.assertIsNone(accesorios.en_la_boca(((-3.5, -0.1, 0.0), (3.5, 0.1, 0.2)), ARCADAS))
        self.assertIsNone(accesorios.en_la_boca(((-1.5, -2.5, 0.5), (1.5, -1.2, 1.5)), ARCADAS))
        self.assertIsNone(accesorios.en_la_boca(((-0.1, -0.1, 0.0), (0.1, 0.1, 0.2)), {}))

    def test_lo_de_delante_de_los_dientes_no(self):
        # un bigote delante del labio de arriba: cabe de lado y de alto, pero asoma por delante de los dientes lo que
        # el labio (en O2, 0,106 de lo que miden las arcadas)
        self.assertIsNone(accesorios.en_la_boca(((-1.2, 0.3, 1.2), (1.2, 0.8, 1.32)), ARCADAS))
        # por delante, solo EN_LA_BOCA_DELANTE de holgura (por detrás, EN_LA_BOCA)
        fondo = 3.0  # lo que miden las arcadas de delante a detrás
        dentro = 1.0 + 0.5 * accesorios.EN_LA_BOCA_DELANTE * fondo
        fuera = 1.0 + 2.0 * accesorios.EN_LA_BOCA_DELANTE * fondo
        self.assertEqual(accesorios.en_la_boca(((0.0, 0.3, 0.5), (0.2, 0.8, dentro)), ARCADAS), "dientes_sup")
        self.assertIsNone(accesorios.en_la_boca(((0.0, 0.3, 0.5), (0.2, 0.8, fuera)), ARCADAS))

    def test_arcadas_mal_reconocidas(self):
        # las «arcadas» reconocidas mal (dos dientes de abajo, como en N3 con las arcadas partidas): la de arriba queda
        # por debajo de la línea de la boca; cada diente, por la línea
        mal = {"dientes_sup": ((-2.0, -1.0, -2.0), (-1.5, -0.2, -1.5)),
               "dientes_inf": ((1.5, -1.0, 0.5), (2.0, 0.9, 1.0))}
        abajo, arriba = ((-1.9, -0.9, -1.9), (-1.6, -0.3, -1.6)), ((1.6, 0.3, 0.6), (1.9, 0.8, 0.9))
        self.assertEqual(accesorios.en_la_boca(abajo, mal), "dientes_sup")  # sin la línea, la más cercana
        self.assertEqual(accesorios.en_la_boca(abajo, mal, y_boca=0.0), "dientes_inf")
        self.assertEqual(accesorios.en_la_boca(arriba, mal, y_boca=0.0), "dientes_sup")
        # bien reconocidas, la más cercana: una muela de abajo más alta que la línea de la boca (la mordida sube hacia
        # atrás) sigue con la de abajo
        muela = ((1.2, -0.6, -1.5), (1.6, 0.1, -1.0))
        self.assertEqual(accesorios.en_la_boca(muela, ARCADAS, y_boca=-0.3), "dientes_inf")
        # con una sola arcada, la suya si está a su lado de la línea; si no, por la línea
        sola = {"dientes_inf": ARCADAS["dientes_inf"]}
        self.assertEqual(accesorios.en_la_boca(((0.0, -0.8, 0.0), (0.2, -0.3, 0.2)), sola, y_boca=0.0), "dientes_inf")
        self.assertEqual(accesorios.en_la_boca(((0.0, -0.8, 0.0), (0.2, -0.3, 0.2)), sola, y_boca=-0.9),
                         "dientes_sup")

    def test_las_dos_arcadas_en_una_malla(self):
        caja = ((-2.0, -1.0, -2.0), (2.0, 1.0, 1.0))
        una = {"dientes_sup": caja, "dientes_inf": caja}
        self.assertEqual(accesorios.en_la_boca(((0.0, 0.3, 0.0), (0.2, 0.8, 0.2)), una), "dientes_sup")
        self.assertEqual(accesorios.en_la_boca(((0.0, -0.8, 0.0), (0.2, -0.3, 0.2)), una), "dientes_inf")
        # con la línea de la boca, por ella
        self.assertEqual(accesorios.en_la_boca(((0.0, 0.3, 0.0), (0.2, 0.8, 0.2)), una, y_boca=0.6), "dientes_inf")
        # con una sola arcada, esa (y lo que no cabe en ella, nada)
        sola = {"dientes_sup": ARCADAS["dientes_sup"]}
        self.assertEqual(accesorios.en_la_boca(((0.0, 0.3, 0.0), (0.2, 0.8, 0.2)), sola), "dientes_sup")
        self.assertIsNone(accesorios.en_la_boca(((0.0, -0.8, 0.0), (0.2, -0.3, 0.2)), sola))

    def test_rigido_entre_los_dientes(self):
        alto = 30.0
        pegado = [0.01 * alto] * 10  # pegado a la piel de dentro de la boca: sin más, blando
        self.assertFalse(accesorios.rigido("polySurface21", pegado, alto))
        self.assertTrue(accesorios.rigido("polySurface21", pegado, alto, boca=True))
        self.assertFalse(accesorios.rigido("barba", pegado, alto, boca=True))  # el nombre manda

    def test_peso_unico(self):
        self.assertEqual(accesorios.peso_unico(2, "C_cabeza_jnt", "C_cabeza_jnt"), {"C_cabeza_jnt": [1.0, 1.0]})
        self.assertEqual(accesorios.peso_unico(2, "C_mandibula_jnt", "C_cabeza_jnt"),
                         {"C_cabeza_jnt": [0.0, 0.0], "C_mandibula_jnt": [1.0, 1.0]})


# la piel para los párpados: 0 cráneo, 1 borde del párpado de arriba
PIEL = {"C_cabeza_jnt": [1.0, 0.2], "L_parpadoSup_jnt": [0.0, 0.8]}
VALIDAS = ["C_cabeza_jnt", "C_mandibula_jnt", "L_parpadoSup_jnt", "L_parpadoInf_jnt"]
PARPADOS = ["L_parpadoSup_jnt", "L_parpadoInf_jnt"]


class DelanteDeUnOjo(unittest.TestCase):
    """``accesorios.delante_de_un_ojo``: lo tapa (el rayo hacia delante desde su centro cruza la malla) o lo rodea,
    lejos de él."""

    OJO = [((0.0, 0.0, 0.0), 1.0)]

    def _disco(self, z, radio=1.25, centro=(0.0, 0.0)):
        # como las lentes de prueba (polyCylinder sin vértices en las tapas): dos anillos y dos tapas de n lados
        n = 16
        puntos = [(centro[0] + radio * math.cos(2 * math.pi * k / n), centro[1] + radio * math.sin(2 * math.pi * k / n),
                   z + dz) for dz in (-0.02, 0.02) for k in range(n)]
        caras = [list(range(n)), list(range(2 * n - 1, n - 1, -1))]
        caras += [[k, (k + 1) % n, n + (k + 1) % n, n + k] for k in range(n)]
        return puntos, caras

    def test_unas_lentes(self):
        self.assertTrue(accesorios.delante_de_un_ojo(*self._disco(1.7), ojos=self.OJO))

    def test_lo_pegado_al_ojo_o_muy_lejos_no(self):
        self.assertFalse(accesorios.delante_de_un_ojo(*self._disco(1.1), ojos=self.OJO))  # una capa sobre la córnea
        self.assertFalse(accesorios.delante_de_un_ojo(*self._disco(4.5), ojos=self.OJO))
        self.assertFalse(accesorios.delante_de_un_ojo(*self._disco(-1.7), ojos=self.OJO))  # detrás

    def _anillo(self, z, radio, arco=360.0):
        n = 24
        puntos = [(r * math.cos(math.radians(arco) * k / n), r * math.sin(math.radians(arco) * k / n), z)
                  for r in (radio, radio + 0.1) for k in range(n + (0 if arco >= 360.0 else 1))]
        m = len(puntos) // 2
        caras = [[k, (k + 1) % m, m + (k + 1) % m, m + k] for k in range(m if arco >= 360.0 else m - 1)]
        return puntos, caras

    def test_una_montura(self):
        # un aro delante del ojo, como la montura de prueba (1,3 r a 1,7 r): no tapa la pupila, pero lo rodea
        self.assertTrue(accesorios.delante_de_un_ojo(*self._anillo(1.7, 1.3), ojos=self.OJO))

    def test_unas_pestanas_no(self):
        # pegadas al ojo: un aro (o su arco de arriba) a 1,02 r, poco por delante del centro
        self.assertFalse(accesorios.delante_de_un_ojo(*self._anillo(0.35, 1.02), ojos=self.OJO))
        self.assertFalse(accesorios.delante_de_un_ojo(*self._anillo(0.35, 1.02, arco=180.0), ojos=self.OJO))
        # un arco delante (el de arriba de una montura sin el de abajo, o un flequillo) no rodea el ojo
        self.assertFalse(accesorios.delante_de_un_ojo(*self._anillo(1.7, 1.3, arco=180.0), ojos=self.OJO))

    def test_al_lado_no(self):
        self.assertFalse(accesorios.delante_de_un_ojo(*self._disco(1.7, centro=(3.0, 0.0)), ojos=self.OJO))

    def test_rigido_si_tapa_un_ojo(self):
        cerca = [0.0] * 10
        self.assertTrue(accesorios.rigido("polySurface3", cerca, 30.0, 1, delante_ojo=True))
        self.assertFalse(accesorios.rigido("polySurface3", cerca, 30.0, 1, delante_ojo=False))
        self.assertFalse(accesorios.rigido("pelo_flequillo", cerca, 30.0, 1, delante_ojo=True))  # el nombre manda


class SoloLoPegadoParpadea(unittest.TestCase):
    def _pesos(self, distancias, pegado=0.6):
        cercanos = [((1, 1, 1), (1.0, 0.0, 0.0))] * 2 + [((0, 0, 0), (1.0, 0.0, 0.0))] * 2
        caras = [[0, 1, 3, 2]]
        return deteccion.pesos_accesorio(cercanos, PIEL, VALIDAS, "C_cabeza_jnt", caras=caras, distancias=distancias,
                                         banda=0.3, suelto=4.0, parpados=PARPADOS, pegado=pegado)

    def test_pestanas_pegadas_al_borde(self):
        p = self._pesos([0.0, 0.0, 1.0, 1.0])
        self.assertEqual([round(w, 3) for w in p["L_parpadoSup_jnt"]], [0.8] * 4)

    def test_lo_que_flota_delante_del_ojo_no(self):
        # un aro de unas gafas sin nombre (rígidas sería lo suyo), a 1,2 de la piel: con la cabeza
        p = self._pesos([1.2, 1.2, 2.0, 2.0])
        self.assertEqual(p, {"C_cabeza_jnt": [1.0] * 4})
        # sin ``pegado``, como antes: parpadeaba
        p = self._pesos([1.2, 1.2, 2.0, 2.0], pegado=None)
        self.assertAlmostEqual(p["L_parpadoSup_jnt"][0], 0.8)


# --- formas ------------------------------------------------------------------------------------------------------

class Formas(unittest.TestCase):
    # la piel: 0 y 1 en la ceja (suben con «cejas_arriba»), 2 en la mejilla (no se mueve)
    FORMAS = {"cejas_arriba": ([0, 1], [(0.0, 1.0, 0.0), (0.0, 0.5, 0.0)]), "nada": ([], []),
              "sonrisa_L": ([2], [(0.2, 0.0, 0.0)])}

    def test_pegado_lejos_y_en_medio(self):
        cercanos = [((0, 0, 0), (1.0, 0.0, 0.0)), ((0, 1, 1), (0.5, 0.5, 0.0)), ((0, 0, 0), (1.0, 0.0, 0.0)),
                    ((0, 0, 0), (1.0, 0.0, 0.0))]
        f = accesorios.formas_accesorio(cercanos, [0.0, 0.1, 1.0, 0.55], self.FORMAS, 0.3, 0.8)
        self.assertEqual(sorted(f), ["cejas_arriba"])  # la de la mejilla y la vacía no le llegan
        indices, deltas = f["cejas_arriba"]
        self.assertEqual(indices, [0, 1, 3])  # el 2 está lejos
        self.assertEqual(deltas[0], (0.0, 1.0, 0.0))
        self.assertAlmostEqual(deltas[1][1], 0.75)  # mitad y mitad
        self.assertAlmostEqual(deltas[2][1], 0.5)  # a medio camino: la mitad (suave)

    def test_acercamiento(self):
        self.assertEqual(accesorios.acercamiento(0.2, 0.3, 0.8), 1.0)
        self.assertEqual(accesorios.acercamiento(0.9, 0.3, 0.8), 0.0)
        anterior = 1.0
        for k in range(1, 50):
            v = accesorios.acercamiento(0.3 + 0.5 * k / 50.0, 0.3, 0.8)
            self.assertLessEqual(v, anterior)
            anterior = v

    def test_con_la_matriz(self):
        # el accesorio girado 90° en Z respecto a la cabeza: lo que sube en la cabeza va hacia +X en él (su X es la Y
        # del mundo)
        matriz = [[0.0, -1.0, 0.0], [1.0, 0.0, 0.0], [0.0, 0.0, 1.0]]  # filas de Maya: d·M
        f = accesorios.formas_accesorio([((0, 0, 0), (1.0, 0.0, 0.0))], [0.0], self.FORMAS, 0.3, 0.8, matriz)
        dx, dy, dz = f["cejas_arriba"][1][0]
        self.assertAlmostEqual(dx, 1.0)
        self.assertAlmostEqual(dy, 0.0)

    def test_minimo(self):
        f = accesorios.formas_accesorio([((1, 1, 1), (1.0, 0.0, 0.0))], [0.79], self.FORMAS, 0.3, 0.8, minimo=0.01)
        self.assertEqual(f, {})

    def test_minimo_en_el_espacio_de_la_cabeza(self):
        # un accesorio escalado ×32 (el pelo de N3): lo que la cabeza mueve 0,02 son 0,000625 en él, y cuenta
        matriz = [[1.0 / 32, 0.0, 0.0], [0.0, 1.0 / 32, 0.0], [0.0, 0.0, 1.0 / 32]]
        formas = {"sonrisa_L": ([0], [(0.02, 0.0, 0.0)])}
        f = accesorios.formas_accesorio([((0, 0, 0), (1.0, 0.0, 0.0))], [0.0], formas, 0.3, 0.8, matriz, 0.01)
        self.assertAlmostEqual(f["sonrisa_L"][1][0][0], 0.02 / 32)

    def test_con_los_vecinos(self):
        # un mechón de caras finas junto a un pliegue de la piel: el 0 la toca; el 1 y el 2, juntos y a 0,2 de ella,
        # tienen sus puntos más cercanos a los dos lados del pliegue (la piel 0 baja, la 1 sube); el 4, lejos
        formas = {"pliegue": ([0, 1], [(0.0, -0.1, 0.0), (0.0, 0.1, 0.0)])}
        cercanos = [((0, 0, 0), (1.0, 0.0, 0.0)), ((0, 0, 0), (1.0, 0.0, 0.0)), ((1, 1, 1), (1.0, 0.0, 0.0)),
                    ((1, 1, 1), (1.0, 0.0, 0.0)), ((1, 1, 1), (1.0, 0.0, 0.0))]
        distancias = [0.0, 0.2, 0.2, 0.25, 1.0]
        caras = [[0, 1, 2], [1, 3, 2], [2, 3, 4]]
        solo = dict(zip(*accesorios.formas_accesorio(cercanos, distancias, formas, 0.3, 0.8)["pliegue"]))
        self.assertEqual([solo[v][1] for v in range(4)], [-0.1, -0.1, 0.1, 0.1])  # el 1 y el 2 se separan 0,2
        juntos = dict(zip(*accesorios.formas_accesorio(cercanos, distancias, formas, 0.3, 0.8, caras=caras,
                                                         exacto=0.01)["pliegue"]))
        self.assertEqual(juntos[0], (0.0, -0.1, 0.0))  # la raíz, exacta
        y = [juntos.get(v, (0.0, 0.0, 0.0))[1] for v in range(5)]
        self.assertAlmostEqual(y[1], 0.0)  # cada uno, con la media de los suyos: juntos
        self.assertAlmostEqual(y[2], 0.0)
        self.assertAlmostEqual(y[3], 0.025)
        self.assertNotIn(4, juntos)  # lo que no sigue a la piel sigue sin moverse


# --- lo que toca la piel aunque se salga de su caja ------------------------------------------------------------

CABEZA = ((-10.0, 0.0, -11.0), (10.0, 30.0, 11.0))


class Grandes(unittest.TestCase):
    def test_sombrero_y_cigarro_si(self):
        ala = [(22.0 * math.cos(a), 26.0, 22.0 * math.sin(a)) for a in (math.pi * k / 8 for k in range(16))]
        self.assertTrue(accesorios.puede_seguir(CABEZA, _caja(ala), ala))
        cigarro = [(1.0, 9.0, 10.0 + k) for k in range(8)]
        self.assertTrue(accesorios.puede_seguir(CABEZA, _caja(cigarro), cigarro))

    def test_cuerpo_suelo_y_decorado_no(self):
        cuerpo = [(0.0, -60.0 + k, 0.0) for k in range(64)]  # casi todo por debajo
        self.assertFalse(accesorios.puede_seguir(CABEZA, _caja(cuerpo), cuerpo))
        suelo = [(-200.0, 0.0, -200.0), (200.0, 0.0, 200.0)]
        self.assertFalse(accesorios.puede_seguir(CABEZA, _caja(suelo), suelo))
        self.assertFalse(accesorios.puede_seguir(CABEZA, CABEZA, []))

    def test_diminuto(self):
        cuadrado = [(5.0, 27.0, 2.0), (5.4, 27.0, 2.0), (5.4, 27.5, 2.6), (5.0, 27.5, 2.6)]  # el de O2, a escala
        self.assertTrue(accesorios.diminuto(cuadrado, 30.0))
        self.assertFalse(accesorios.diminuto(cuadrado * 5, 30.0))  # muchos vértices
        self.assertFalse(accesorios.diminuto([(0.0, 0.0, 0.0), (0.0, 3.0, 0.0)], 30.0))  # grande
        self.assertFalse(accesorios.diminuto([], 30.0))


class _Candidatas(object):
    """``deteccion_maya.Candidatas`` hecha a mano: ``{transform: (puntos, caras)}``."""

    def __init__(self, mallas):
        self.mallas = mallas
        self.info = {t: (_caja(p), len(p)) for t, (p, _) in mallas.items()}
        self.transformes = {t: t for t in mallas}
        self.formas = {t: t for t in mallas}

    def forma(self, clave):
        return self.mallas[clave]


class BuscarAccesorios(unittest.TestCase):
    """``deteccion_maya.accesorios``: lo que se sale de la caja de la cabeza y toca su piel."""

    def _buscar(self, mallas, tocan):
        from facerig import deteccion_maya as dm
        cab = [(-10.0, 0.0, -11.0), (10.0, 30.0, 11.0)]
        avisos = []
        with mock.patch.object(dm, "Candidatas", lambda seleccion=None: _Candidatas(mallas)), \
                mock.patch.object(dm.malla_maya, "es_malla", lambda n: True), \
                mock.patch.object(dm.malla_maya, "caja", lambda n: (tuple(cab[0]), tuple(cab[1]))), \
                mock.patch.object(dm.malla_maya, "puntos", lambda f: mallas[f][0]), \
                mock.patch.object(dm, "atada", lambda t, vistos=None: False), \
                mock.patch.object(dm, "_piel", lambda cabeza: "piel"), \
                mock.patch.object(dm, "_toca_la_piel", lambda piel, p, c, tope: tocan(p)):
            encontrados = dm.accesorios("|cabeza", avisos=avisos)
        return encontrados, avisos

    def test_sombrero_cuerpo_y_restos(self):
        ala = [(22.0 * math.cos(a), 26.0, 22.0 * math.sin(a)) for a in (math.pi * k / 8 for k in range(16))]
        cuerpo = [(6.0 * math.cos(a), -60.0 + k, 6.0 * math.sin(a)) for k in range(64)
                  for a in (0.0, 2.0, 4.0)]
        resto = [(5.0, 27.0, 2.0), (5.4, 27.0, 2.0), (5.4, 27.5, 2.6), (5.0, 27.5, 2.6)]
        flota = [(30.0 * math.cos(a), 28.0, 30.0 * math.sin(a)) for a in (math.pi * k / 8 for k in range(16))]
        mallas = {"|sombrero": (ala, []), "|cuerpo": (cuerpo, []), "|resto": (resto, [[0, 1, 2, 3]]),
                  "|aro": (flota, [])}
        encontrados, avisos = self._buscar(mallas, lambda p: p is not flota)
        self.assertEqual(encontrados, ["|resto", "|sombrero"])  # el aro no toca la piel
        self.assertEqual(len(avisos), 2)
        self.assertIn("cuerpo", avisos[0])  # toca la cabeza pero no la seguirá
        self.assertIn("resto", avisos[1])  # diminuto
        self.assertIn("4", avisos[1])

    def test_muchos_diminutos_un_aviso(self):
        # muchos trozos diminutos (pestañas sueltas, pecas): un solo aviso, con los primeros nombres
        mallas = {}
        for k in range(6):
            mallas["|peca{}".format(k)] = ([(k, 20.0, 10.0), (k + 0.3, 20.0, 10.0), (k + 0.3, 20.3, 10.0)], [[0, 1, 2]])
        encontrados, avisos = self._buscar(mallas, lambda p: True)
        self.assertEqual(len(encontrados), 6)
        self.assertEqual(len(avisos), 1)
        self.assertIn("6", avisos[0])
        self.assertIn("peca0, peca1, peca2, ...", avisos[0])
        # con pocos, uno por trozo
        encontrados, avisos = self._buscar({n: mallas[n] for n in sorted(mallas)[:3]}, lambda p: True)
        self.assertEqual(len(avisos), 3)

    def test_sin_avisos_si_no_se_piden(self):
        resto = [(5.0, 27.0, 2.0), (5.4, 27.0, 2.0), (5.4, 27.5, 2.6), (5.0, 27.5, 2.6)]
        from facerig import deteccion_maya as dm
        with mock.patch.object(dm, "Candidatas", lambda seleccion=None: _Candidatas({"|resto": (resto, [])})), \
                mock.patch.object(dm.malla_maya, "es_malla", lambda n: True), \
                mock.patch.object(dm.malla_maya, "caja", lambda n: ((-10.0, 0.0, -11.0), (10.0, 30.0, 11.0))), \
                mock.patch.object(dm.malla_maya, "puntos", lambda f: resto), \
                mock.patch.object(dm, "atada", lambda t, vistos=None: False):
            self.assertEqual(dm.accesorios("|cabeza"), ["|resto"])


# --- el skin de un accesorio, con su marca ----------------------------------------------------------------------

class _CmdsSkins(object):
    """Lo de ``maya.cmds`` que mira ``_accesorios_unidos``: skins con su malla, sus influencias y su marca."""

    def __init__(self, skins, marcados):
        self.skins, self.marcados = skins, set(marcados)

    def ls(self, patron, type=None, long=False):
        if long:
            return ["|" + patron]
        return sorted(self.skins)

    def skinCluster(self, skin, query=False, geometry=False, influence=False):
        return self.skins[skin][0] if geometry else self.skins[skin][1]

    def attributeQuery(self, atributo, node=None, exists=False):
        return atributo == rig_maya.MARCA_ACCESORIO and node in self.marcados


class Marca(unittest.TestCase):
    SKINS = {"frn_pelo_skin": (["peloShape"], ["C_cabeza_jnt", "L_parpadoSup_jnt"]),
             "frn_gafas_skin": (["gafasShape"], ["C_cabeza_jnt"]),
             "frn_dientes_skin": (["dientes_arribaShape"], ["C_cabeza_jnt"])}  # renombrados: no se reconocen

    def _unidos(self, marcados):
        guardados = {"mallas": {"cabeza": "cab", "dientes_sup": "dientes"}, "partes": {}}
        with mock.patch.object(rig_maya, "cmds", _CmdsSkins(self.SKINS, marcados)), \
                mock.patch.object(rig_maya.malla_maya, "transform_de", lambda forma: forma[:-len("Shape")]), \
                mock.patch("facerig.deteccion_maya.resolver", lambda datos: datos), \
                mock.patch("facerig.deteccion_maya.no_accesorios",
                           lambda datos: {"|" + n for n in datos["mallas"].values()}):
            return sorted(rig_maya._accesorios_unidos(guardados))

    def test_con_marca_solo_los_marcados(self):
        self.assertEqual(self._unidos(["frn_pelo_skin", "frn_gafas_skin"]), ["|gafas", "|pelo"])

    def test_rig_de_antes_sin_marcas(self):
        # sin marcas: los dientes renombrados (sin UUID) se reconocen por el nombre de su skin, el de construir
        self.assertEqual(self._unidos([]), ["|gafas", "|pelo"])


class PesosDelRig(unittest.TestCase):
    """``rig_maya._pesos_accesorio``: rígido (un solo peso, sin párpados) o blando (desde la raíz)."""

    def _pesos(self, nombre, distancias, puntos=None, ojos=(), arcadas=None, y_boca=None):
        tabla = {"C_cabeza_jnt": [1.0, 0.3], "C_mandibula_jnt": [0.0, 0.0], "L_parpadoSup_jnt": [0.0, 0.7]}
        cercanos = [((1, 1, 1), (1.0, 0.0, 0.0))] * 4
        with mock.patch.object(rig_maya, "_cercanos", lambda cabeza, puntos: (cercanos, distancias)), \
                mock.patch.object(rig_maya, "_caras", lambda t: [[0, 1, 3, 2]]), \
                mock.patch.object(rig_maya, "_ojos_reposo", lambda medidos=None: list(ojos)), \
                mock.patch.object(rig_maya, "_arcadas_reposo", lambda medidos=None: dict(arcadas or {})), \
                mock.patch.object(rig_maya, "_y_boca", lambda medidos=None: y_boca):
            return rig_maya._pesos_accesorio(nombre, "cab", tabla, list(tabla), puntos or [(0.0, 0.0, 0.0)] * 4,
                                             (0.0, 30.0))

    def test_gafas_enteras_con_la_cabeza(self):
        self.assertEqual(self._pesos("|pTorus_gafas", [0.0, 0.0, 3.0, 3.0]), {"C_cabeza_jnt": [1.0] * 4})

    def test_pestanas_con_su_parpado(self):
        p = self._pesos("|Eyelashes_L", [0.0, 0.0, 0.5, 0.5])
        self.assertEqual([round(w, 3) for w in p["L_parpadoSup_jnt"]], [0.7] * 4)

    def test_lo_que_tapa_un_ojo_entero_con_la_cabeza(self):
        # unas lentes sin nombre, pegadas a la piel por un lado: un cuadrado delante del ojo, a 1,7 radios
        lente = [(-1.0, -1.0, 1.7), (1.0, -1.0, 1.7), (-1.0, 1.0, 1.7), (1.0, 1.0, 1.7)]
        p = self._pesos("|polySurface3", [0.0, 0.0, 0.5, 0.5], lente, [((0.0, 0.0, 0.0), 1.0)])
        self.assertEqual(p, {"C_cabeza_jnt": [1.0] * 4})
        # sin el ojo detrás, blando: copia el párpado
        p = self._pesos("|polySurface3", [0.0, 0.0, 0.5, 0.5], lente, [((5.0, 0.0, 0.0), 1.0)])
        self.assertIn("L_parpadoSup_jnt", p)

    def test_un_diente_suelto_con_su_arcada(self):
        # pegado a la piel de dentro de la boca (sin más, blando): entero con la mandíbula si es de abajo, con la
        # cabeza si es de arriba, aunque la piel que tiene delante pese otra cosa
        muela = [(1.2, -0.8, -1.5), (1.6, -0.8, -1.5), (1.2, 0.05, -1.0), (1.6, 0.05, -1.0)]
        p = self._pesos("|polySurface21", [0.0] * 4, muela, arcadas=ARCADAS)
        self.assertEqual(p, {"C_cabeza_jnt": [0.0] * 4, "C_mandibula_jnt": [1.0] * 4})
        incisivo = [(-0.2, -0.05, 0.4), (0.2, -0.05, 0.4), (-0.2, 0.7, 1.0), (0.2, 0.7, 1.0)]
        self.assertEqual(self._pesos("|polySurface1", [0.0] * 4, incisivo, arcadas=ARCADAS),
                         {"C_cabeza_jnt": [1.0] * 4})
        # con las arcadas cambiadas (cada una del otro lado de la línea de la boca), por la línea: igual
        mal = {"dientes_sup": ARCADAS["dientes_inf"], "dientes_inf": ARCADAS["dientes_sup"]}
        self.assertEqual(self._pesos("|polySurface21", [0.0] * 4, muela, arcadas=mal, y_boca=0.0),
                         {"C_cabeza_jnt": [0.0] * 4, "C_mandibula_jnt": [1.0] * 4})
        # sin dientes en los datos, como antes: blando, copia la piel
        self.assertIn("L_parpadoSup_jnt", self._pesos("|polySurface21", [0.0] * 4, muela))

    def test_lo_blando_que_flota_no_parpadea(self):
        # unas cejas que flotan a 0,03 del alto: con la cabeza, aunque debajo esté el párpado
        self.assertEqual(self._pesos("|Eyebrows_L", [0.9, 0.9, 1.0, 1.0]), {"C_cabeza_jnt": [1.0] * 4})

    def test_ojos_y_dientes_una_vez(self):
        llamadas = []

        class Escena(object):
            @staticmethod
            def leer():
                llamadas.append(1)
                return {"mallas": {}}

        medidos = {}
        with mock.patch.object(rig_maya, "escena", Escena):
            for _ in range(3):
                self.assertEqual(rig_maya._ojos_reposo(medidos), [])
                self.assertEqual(rig_maya._arcadas_reposo(medidos), {})
        self.assertEqual(len(llamadas), 2)
        self.assertEqual(sorted(medidos), [("arcadas",), ("ojos",)])

    def test_linea_de_la_boca(self):
        guias = {"C_labio_sup": [0.0, 2.0, 1.0], "C_labio_inf": [0.0, 1.0, 1.0]}

        class Escena(object):
            datos = {}

            @classmethod
            def leer(cls):
                return cls.datos

        with mock.patch.object(rig_maya, "escena", Escena), \
                mock.patch.object(rig_maya.formas_maya, "guias_del_rig",
                                  lambda datos, claves=None: dict(datos["guias"]) if "guias" in datos else None):
            self.assertIsNone(rig_maya._y_boca())  # sin las guías del rig
            Escena.datos = {"guias": guias}
            medidos = {}
            self.assertEqual(rig_maya._y_boca(medidos), 1.5)  # entre los labios
            Escena.datos = {}
            self.assertEqual(rig_maya._y_boca(medidos), 1.5)  # guardada
            # al construir, la de las guías de ahora
            self.assertEqual(rig_maya._y_boca({rig_maya.Y_BOCA: 0.25}), 0.25)

    def test_lo_medido_se_guarda(self):
        medidos = {}
        cercanos = [((1, 1, 1), (1.0, 0.0, 0.0))] * 4
        llamadas = []

        def cercanos_(cabeza, puntos):
            llamadas.append(cabeza)
            return cercanos, [0.0] * 4

        with mock.patch.object(rig_maya, "_cercanos", cercanos_):
            rig_maya._medir("|pelo", "cab", [(0.0, 0.0, 0.0)] * 4, medidos)
            rig_maya._medir("|pelo", "cab", [(0.0, 0.0, 0.0)] * 4, medidos)
        self.assertEqual(llamadas, ["cab"])
        self.assertIn("|pelo", medidos)


class FormasSinRig(unittest.TestCase):
    def test_sin_blendshape_no_hace_nada(self):
        with mock.patch.object(rig_maya.cmds, "objExists", lambda n: False, create=True):
            self.assertEqual(rig_maya.formas_accesorios("cab"), [])


class FormasPropias(unittest.TestCase):
    """``rig_maya._formas_propias``: lo que se borra al rehacer las formas de un accesorio."""

    def test_solo_los_que_deforman_la_malla(self):
        largos = {"peloShape": "|pelo|peloShape", "ojoShape": "|ojo|ojoShape", "cabShape": "|cab|cabShape"}
        deforman = {"frn_pelo_formas": ["peloShape"], "frn_L_ojo_formas": ["ojoShape"],
                    "facerig_formas": ["cabShape"], "blendShape1": ["peloShape"]}

        class Cmds(object):
            def ls(self, nodos, type=None, long=False):
                nodos = [nodos] if isinstance(nodos, str) else list(nodos)
                if type:
                    return [n for n in nodos if n in deforman]
                return [largos.get(n, n) for n in nodos]

            def listHistory(self, forma, pruneDagObjects=False):
                # lo que mueve sus pesos también está en su historia: el de la cabeza y, por si acaso, el de un ojo
                return ["frn_pelo_skin", "frn_pelo_formas", "facerig_formas", "frn_L_ojo_formas", "blendShape1"]

            def deformer(self, nodo, query=False, geometry=False):
                return deforman[nodo]

            def objExists(self, nodo):
                return nodo in deforman

        with mock.patch.object(rig_maya, "cmds", Cmds()), \
                mock.patch.object(rig_maya.malla_maya, "forma_de", lambda malla: "peloShape"):
            self.assertEqual(rig_maya._formas_propias("|pelo"), ["frn_pelo_formas"])


if __name__ == "__main__":
    unittest.main()
