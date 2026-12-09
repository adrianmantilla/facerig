"""Reconocer las piezas (``deteccion``) en escenas sintéticas: cabeza, ojos, dientes, lengua y sus partes.

Cada malla de prueba es una forma sencilla (elipsoide, caja, casquete o varias juntas) que sabe dónde la toca un
rayo y cuáles son sus puntos y caras, como lo que da ``deteccion_maya`` de una malla de verdad. Los nombres son
de relleno (como los de un modelo sin nombrar) salvo donde se prueba un nombre.
"""

import math
import random
import unittest

from facerig import deteccion


# --- formas de prueba ----------------------------------------------------------------------------------------

def _raices(o, d, c, r):
    """Las dos distancias a las que el rayo ``o + t·d`` cruza el elipsoide (centro ``c``, radios ``r``)."""
    oo = [(o[k] - c[k]) / r[k] for k in range(3)]
    dd = [d[k] / r[k] for k in range(3)]
    a = sum(x * x for x in dd)
    b = 2.0 * sum(oo[k] * dd[k] for k in range(3))
    cc = sum(x * x for x in oo) - 1.0
    disc = b * b - 4 * a * cc
    if disc < 0:
        return []
    s = math.sqrt(disc)
    return sorted(((-b - s) / (2 * a), (-b + s) / (2 * a)))


class Elipsoide(object):
    def __init__(self, centro, radios, corte=None, anillos=6, meridianos=10):
        """Con ``corte``, solo la parte con y ≥ corte (un casquete, como un gorro de pelo)."""
        self.c, self.r, self.corte = centro, radios, corte
        self.anillos, self.meridianos = anillos, meridianos

    def caja(self):
        c, r = self.c, self.r
        y0 = c[1] - r[1] if self.corte is None else max(self.corte, c[1] - r[1])
        return (c[0] - r[0], y0, c[2] - r[2]), (c[0] + r[0], c[1] + r[1], c[2] + r[2])

    def rayo(self, o, d):
        for t in _raices(o, d, self.c, self.r):
            if t > 1e-9 and (self.corte is None or o[1] + t * d[1] >= self.corte):
                return t
        return None

    def forma(self):
        pts = []
        lat0 = -0.95 if self.corte is None else math.asin(max(-1.0, (self.corte - self.c[1]) / self.r[1]))
        for i in range(self.anillos):
            lat = lat0 + (0.95 - lat0) * i / (self.anillos - 1)
            for j in range(self.meridianos):
                lon = 2 * math.pi * j / self.meridianos
                pts.append((self.c[0] + self.r[0] * math.cos(lat) * math.cos(lon),
                            self.c[1] + self.r[1] * math.sin(lat),
                            self.c[2] + self.r[2] * math.cos(lat) * math.sin(lon)))
        m = self.meridianos
        caras = [[i * m + j, i * m + (j + 1) % m, (i + 1) * m + (j + 1) % m, (i + 1) * m + j]
                 for i in range(self.anillos - 1) for j in range(m)]
        return pts, caras


class Caja(object):
    def __init__(self, a, b):
        self.a, self.b = tuple(map(float, a)), tuple(map(float, b))

    def caja(self):
        return self.a, self.b

    def rayo(self, o, d):
        cerca, lejos = -1e18, 1e18
        for k in range(3):
            if abs(d[k]) < 1e-12:
                if not self.a[k] <= o[k] <= self.b[k]:
                    return None
                continue
            t1, t2 = sorted(((self.a[k] - o[k]) / d[k], (self.b[k] - o[k]) / d[k]))
            cerca, lejos = max(cerca, t1), min(lejos, t2)
        if cerca > lejos:
            return None
        if cerca > 1e-9:
            return cerca
        return lejos if lejos > 1e-9 else None

    def forma(self):
        (x0, y0, z0), (x1, y1, z1) = self.a, self.b
        pts = [(x, y, z) for x in (x0, x1) for y in (y0, y1) for z in (z0, z1)]
        caras = [[0, 1, 3, 2], [4, 6, 7, 5], [0, 4, 5, 1], [2, 3, 7, 6], [0, 2, 6, 4], [1, 5, 7, 3]]
        return pts, caras


class Varias(object):
    """Varias formas en una malla: un trozo cada una o, con ``soldadas``, todas en un trozo."""

    def __init__(self, partes, soldadas=False, trozos_falsos=None):
        self.partes, self.soldadas, self.trozos_falsos = list(partes), soldadas, trozos_falsos

    def caja(self):
        cajas = [p.caja() for p in self.partes]
        return (tuple(min(c[0][k] for c in cajas) for k in range(3)),
                tuple(max(c[1][k] for c in cajas) for k in range(3)))

    def rayo(self, o, d):
        ts = [t for t in (p.rayo(o, d) for p in self.partes) if t is not None]
        return min(ts) if ts else None

    def forma(self):
        pts, caras, primeros = [], [], []
        for p in self.partes:
            pp, cc = p.forma()
            base = len(pts)
            primeros.append(base)
            pts += pp
            caras += [[base + i for i in c] for c in cc]
        if self.soldadas:
            caras += [[primeros[i], primeros[i + 1], primeros[i + 1] + 1] for i in range(len(primeros) - 1)]
        if self.trozos_falsos:  # muchos trozos sueltos (el pelo en mechones)
            for i in range(self.trozos_falsos):
                base = len(pts)
                x, y, z = self.partes[0].caja()[1]
                pts += [(x * 0.1 * i / self.trozos_falsos, y - 0.01, z * 0.5)] * 3
                caras.append([base, base + 1, base + 2])
        return pts, caras


class Escena(object):
    def __init__(self, **mallas):
        self.mallas = dict(mallas)

    def info(self):
        salida = {}
        for n, m in self.mallas.items():
            pts, _ = m.forma()
            salida[n] = (m.caja(), len(pts))
        return salida

    def rayo(self, n, o, d):
        return self.mallas[n].rayo(o, d)

    def forma(self, n):
        return self.mallas[n].forma()

    def reconocer(self, con_malla=True, orden=None):
        info = self.info()
        if orden is not None:  # el mismo contenido en otro orden
            claves = list(info)
            random.Random(orden).shuffle(claves)
            info = {k: info[k] for k in claves}
        if con_malla:
            return deteccion.reconocer(info, self.rayo, self.forma)
        return deteccion.reconocer(info)


# --- piezas de una cabeza de prueba (unos 30 de alto, como las cabezas de FaceRig) --------------------------

Y_OJO, X_OJO, Z_OJO, R_OJO = 20.0, 3.2, 6.0, 1.45
MORDIDA = 13.0


def cabeza():
    return Elipsoide((0.0, 16.0, 0.0), (9.0, 15.0, 10.5))


def ojo(lado, r=R_OJO):
    return Elipsoide((lado * X_OJO, Y_OJO, Z_OJO), (r, r, r))


def arcada(arriba, dientes=6, encia=True, dz=0.0):
    """Una arcada: dientes sueltos en curva (el filo de los de arriba en MORDIDA, el de los de abajo un poco por
    debajo y por detrás) y, si se pide, la encía en un trozo aparte."""
    partes = []
    for i in range(dientes):
        x = -1.75 + 3.5 * i / (dientes - 1)
        z = 7.6 - 0.45 * x * x + dz
        if arriba:
            y0, y1 = MORDIDA, MORDIDA + 1.0
        else:
            y0, y1 = MORDIDA - 1.05, MORDIDA - 0.05
            z -= 0.2
        partes.append(Caja((x - 0.28, y0, z - 0.6), (x + 0.28, y1, z)))
    if encia:
        if arriba:
            partes.append(Caja((-2.2, MORDIDA + 0.7, 5.6 + dz), (2.2, MORDIDA + 1.5, 7.4 + dz)))
        else:
            partes.append(Caja((-2.0, MORDIDA - 1.6, 5.4 + dz), (2.0, MORDIDA - 0.8, 7.2 + dz)))
    return Varias(partes)


def lengua():
    return Caja((-1.2, MORDIDA - 1.2, 3.2), (1.2, MORDIDA - 0.55, 6.9))


def escena_completa():
    return Escena(polySurface1=cabeza(), polySurface2=ojo(1), polySurface3=ojo(-1),
                  polySurface4=arcada(True), polySurface5=arcada(False), polySurface6=lengua())


COMPLETA = {"cabeza": "polySurface1", "ojo_L": "polySurface2", "ojo_R": "polySurface3",
            "dientes_sup": "polySurface4", "dientes_inf": "polySurface5", "lengua": "polySurface6"}


class Basico(unittest.TestCase):
    def test_sin_nombres(self):
        r = escena_completa().reconocer()
        self.assertEqual(r.piezas, COMPLETA)
        self.assertEqual(r.partes, {})

    def test_siempre_lo_mismo(self):
        """Ni el orden de las mallas ni el de un set cambian el resultado."""
        esc = escena_completa()
        esc.mallas["pSphere98"] = Elipsoide((0.0, MORDIDA, 6.0), (0.12, 0.12, 0.12))
        esc.mallas["polySurface99"] = Caja((2.0, 26.0, 1.0), (2.6, 26.01, 1.6))
        resultados = {tuple(sorted(esc.reconocer(orden=s).piezas.items())) for s in range(12)}
        self.assertEqual(len(resultados), 1)
        self.assertEqual(dict(resultados.pop()), COMPLETA)

    def test_solo_cajas(self):
        """Sin rayos ni malla (como en ``render_cara``) también sale con las cajas."""
        self.assertEqual(escena_completa().reconocer(con_malla=False).piezas, COMPLETA)

    def test_vertices_que_no_son_numeros(self):
        """Un transform con dos formas daba un texto en vez del número de vértices: no se rompe."""
        info = {n: (caja, "2 formas") for n, (caja, _) in escena_completa().info().items()}
        self.assertEqual(deteccion.clasificar(info)["cabeza"], "polySurface1")

    def test_nombres_enganosos(self):
        """El lado sale de dónde está el ojo y los dientes de arriba, de la mordida, no del nombre."""
        esc = escena_completa()
        m = esc.mallas
        esc.mallas = {"Mesh": m["polySurface1"], "OJO_DCH1": m["polySurface2"], "eye_L": m["polySurface3"],
                      "dientes_inf": m["polySurface4"], "dientes_sup": m["polySurface5"], "pSphere3": m["polySurface6"]}
        self.assertEqual(esc.reconocer().piezas, {"cabeza": "Mesh", "ojo_L": "OJO_DCH1", "ojo_R": "eye_L",
                                                  "dientes_sup": "dientes_inf", "dientes_inf": "dientes_sup",
                                                  "lengua": "pSphere3"})

    def test_sin_boca(self):
        esc = escena_completa()
        for n in ("polySurface4", "polySurface5", "polySurface6"):
            del esc.mallas[n]
        self.assertEqual(esc.reconocer().piezas, {"cabeza": "polySurface1", "ojo_L": "polySurface2",
                                                  "ojo_R": "polySurface3"})


class Cabeza(unittest.TestCase):
    def test_pelo_mayor_que_la_cabeza(self):
        """El pelo es mayor y rodea los ojos por arriba, por los lados y por detrás, pero no por debajo."""
        esc = escena_completa()
        esc.mallas["polySurface0"] = Elipsoide((0.0, 16.5, -0.5), (10.0, 16.0, 11.5), corte=16.0)
        self.assertEqual(esc.reconocer().piezas, COMPLETA)

    def test_pelo_con_nombre_de_cabeza(self):
        esc = escena_completa()
        esc.mallas["Head_hair"] = Elipsoide((0.0, 16.0, 0.0), (10.0, 16.0, 11.5))  # cerrado: envuelve igual
        esc.mallas["Mesh"] = esc.mallas.pop("polySurface1")
        self.assertEqual(esc.reconocer().piezas["cabeza"], "Mesh")

    def test_pelo_en_mechones_sin_ojos(self):
        """Sin ojos aparte, la cabeza es la caja mayor de uno o dos trozos: el pelo tiene decenas."""
        pelo = Varias([Elipsoide((0.0, 16.5, -0.5), (10.0, 16.0, 11.5), corte=16.0)], trozos_falsos=76)
        esc = Escena(polySurface1=pelo, polySurface2=cabeza())
        self.assertEqual(esc.reconocer().piezas, {"cabeza": "polySurface2"})

    def test_cuerpo(self):
        """Un cuerpo debajo, mayor y con más vértices que la cabeza, no envuelve los ojos."""
        esc = escena_completa()
        esc.mallas["pCylinder1"] = Elipsoide((0.0, -12.0, 0.0), (14.0, 15.0, 12.0), anillos=30, meridianos=60)
        self.assertEqual(esc.reconocer().piezas, COMPLETA)

    def test_copia_de_la_cabeza_movida(self):
        """Una copia de la cabeza en otro sitio, sin ojos dentro, no es la cabeza."""
        esc = escena_completa()
        esc.mallas["polySurface7"] = Elipsoide((40.0, 16.0, 0.0), (9.5, 15.5, 11.0))
        self.assertEqual(esc.reconocer().piezas, COMPLETA)


class Ojos(unittest.TestCase):
    def test_distractores(self):
        """Lagrimales (bolitas redondas junto al ojo), pestañas en arco, cejas y restos no son ojos."""
        esc = escena_completa()
        for lado, n in ((1, "L"), (-1, "R")):
            esc.mallas["pSphere_lag" + n] = Elipsoide((lado * (X_OJO - 0.95 * R_OJO), Y_OJO - 0.15, Z_OJO + 0.65),
                                                      (0.26, 0.26, 0.26))
            arco = [Caja((lado * X_OJO + 1.5 * math.cos(a) - 0.1, Y_OJO + 1.5 * math.sin(a) - 0.05, Z_OJO + 0.5),
                         (lado * X_OJO + 1.5 * math.cos(a) + 0.1, Y_OJO + 1.5 * math.sin(a) + 0.05, Z_OJO + 0.6))
                    for a in [math.pi * (0.15 + 0.7 * i / 7) for i in range(8)]]
            esc.mallas["pTorus" + n] = Varias(arco, soldadas=True)
            esc.mallas["pPlane" + n] = Caja((lado * X_OJO - 1.6, Y_OJO + 2.0, Z_OJO + 1.0),
                                            (lado * X_OJO + 1.6, Y_OJO + 2.5, Z_OJO + 1.0))
        r = esc.reconocer()
        self.assertEqual(r.piezas, COMPLETA)
        self.assertEqual(r.partes, {})

    def test_copia_x4(self):
        esc = escena_completa()
        esc.mallas["SM_OJO_DCH1"] = ojo(1, 4 * R_OJO)
        self.assertEqual(esc.reconocer().piezas, COMPLETA)

    def test_ojos_partidos(self):
        """Esclerótica, córnea (casquete delante) e iris (disco): el ojo es la esclerótica y lo demás, sus partes."""
        esc = escena_completa()
        for lado, n in ((1, "polySurface2"), (-1, "polySurface3")):
            c = (lado * X_OJO, Y_OJO, Z_OJO)
            esc.mallas[n + "_cornea"] = _casquete_delante(c, 1.03 * R_OJO)
            esc.mallas[n + "_iris"] = Caja((c[0] - 0.6, c[1] - 0.6, c[2] + 0.88 * R_OJO),
                                           (c[0] + 0.6, c[1] + 0.6, c[2] + 0.92 * R_OJO))
            esc.mallas[n + "_lagrimal"] = Elipsoide((c[0] - lado * 0.95 * R_OJO, c[1] - 0.15, c[2] + 0.65),
                                                    (0.26, 0.26, 0.26))
        r = esc.reconocer()
        self.assertEqual(r.piezas, COMPLETA)
        self.assertEqual(esc.reconocer(con_malla=False).partes, r.partes)
        self.assertEqual(r.partes, {"ojo_L": ["polySurface2_cornea", "polySurface2_iris"],
                                    "ojo_R": ["polySurface3_cornea", "polySurface3_iris"]})

    def test_partes_solo_cajas(self):
        """Sin rayos, una parte es lo que tapa el centro del ojo (o tiene el centro muy cerca)."""
        esc = escena_completa()
        c = (X_OJO, Y_OJO, Z_OJO)
        esc.mallas["iris"] = Caja((c[0] - 0.6, c[1] - 0.6, c[2] + 0.88 * R_OJO),
                                  (c[0] + 0.6, c[1] + 0.6, c[2] + 0.92 * R_OJO))
        esc.mallas["pestana"] = Caja((c[0] - 1.5, c[1] + 0.4, c[2] + 0.5), (c[0] + 1.5, c[1] + 1.5, c[2] + 0.6))
        self.assertEqual(esc.reconocer(con_malla=False).partes, {"ojo_L": ["iris"]})


def _casquete_delante(c, r):
    """La córnea: la parte de delante de una esfera (z ≥ 0,6·r respecto al centro)."""
    class Cornea(Elipsoide):
        def caja(self):
            s = r * math.sqrt(1 - 0.36)
            return (c[0] - s, c[1] - s, c[2] + 0.6 * r), (c[0] + s, c[1] + s, c[2] + r)

        def rayo(self, o, d):
            for t in _raices(o, d, c, (r, r, r)):
                if t > 1e-9 and o[2] + t * d[2] >= c[2] + 0.6 * r:
                    return t
            return None
    return Cornea(c, (r, r, r))


class Boca(unittest.TestCase):
    def test_encias_aparte(self):
        """Encías sueltas encima de los dientes de arriba y debajo de los de abajo: partes de sus dientes."""
        for nombres in (("polySurface_encia1", "polySurface_encia2"), ("gums_upper", "gums_lower"),
                        ("polySurface7", "polySurface8")):
            esc = escena_completa()
            esc.mallas["polySurface4"] = arcada(True, encia=False)
            esc.mallas["polySurface5"] = arcada(False, encia=False)
            esc.mallas[nombres[0]] = Caja((-2.3, MORDIDA + 0.6, 5.4), (2.3, MORDIDA + 1.6, 7.6))
            esc.mallas[nombres[1]] = Caja((-2.1, MORDIDA - 1.7, 5.2), (2.1, MORDIDA - 0.75, 7.4))
            r = esc.reconocer()
            self.assertEqual(r.piezas, COMPLETA, nombres)
            self.assertEqual(r.partes, {"dientes_sup": [nombres[0]], "dientes_inf": [nombres[1]]}, nombres)

    def test_encias_de_dos_trozos(self):
        """Dientes de un trozo y encías aparte de dos (una mitad por lado): las dos encías también «se muerden»,
        pero con más hueco y más lejos de la boca que los dientes."""
        esc = escena_completa()
        esc.mallas["polySurface4"] = Varias(arcada(True, encia=False).partes, soldadas=True)
        esc.mallas["polySurface5"] = Varias(arcada(False, encia=False).partes, soldadas=True)
        esc.mallas["polySurface7"] = Varias([Caja((-2.3, MORDIDA + 0.6, 5.4), (-0.05, MORDIDA + 1.6, 7.6)),
                                             Caja((0.05, MORDIDA + 0.6, 5.4), (2.3, MORDIDA + 1.6, 7.6))])
        esc.mallas["polySurface8"] = Varias([Caja((-2.1, MORDIDA - 1.7, 5.2), (-0.05, MORDIDA - 0.75, 7.4)),
                                             Caja((0.05, MORDIDA - 1.7, 5.2), (2.1, MORDIDA - 0.75, 7.4))])
        r = esc.reconocer()
        self.assertEqual(r.piezas, COMPLETA)
        self.assertEqual(r.partes, {"dientes_sup": ["polySurface7"], "dientes_inf": ["polySurface8"]})

    def test_dientes_juntos(self):
        """Las dos arcadas en una malla: dientes de arriba y de abajo son ella, y se reparten sus vértices."""
        for nombre in ("teeth_and_gums", "pCube1"):
            esc = escena_completa()
            sup, inf = esc.mallas.pop("polySurface4"), esc.mallas.pop("polySurface5")
            esc.mallas[nombre] = Varias(sup.partes + inf.partes)
            r = esc.reconocer()
            esperado = dict(COMPLETA, dientes_sup=nombre, dientes_inf=nombre)
            self.assertEqual(r.piezas, esperado, nombre)
            pts, caras = esc.mallas[nombre].forma()
            arriba = deteccion.reparto_arcadas(pts, caras, 0.0)
            self.assertEqual(arriba, {i for i, p in enumerate(pts) if p[1] >= MORDIDA - 0.01})

    def test_dientes_juntos_dos_trozos(self):
        """Cada arcada de un solo trozo (como las de tripo): se parten igual."""
        esc = escena_completa()
        sup = Varias(arcada(True).partes, soldadas=True)
        inf = Varias(arcada(False).partes, soldadas=True)
        del esc.mallas["polySurface4"], esc.mallas["polySurface5"]
        esc.mallas["polySurface9"] = Varias(sup.partes + inf.partes)
        pts, caras = sup.forma()
        n = len(pts)
        pts_i, caras_i = inf.forma()
        caras = caras + [[i + n for i in c] for c in caras_i]
        self.assertEqual(len(deteccion.trozos(caras)), 2)
        partes = deteccion.arcadas(pts + pts_i, caras)
        self.assertEqual(sorted(partes[0]), list(range(n)))
        self.assertAlmostEqual(partes[2], MORDIDA - 0.025, places=6)

    def test_una_arcada_con_su_encia_no_se_parte(self):
        pts, caras = arcada(True).forma()
        self.assertIsNone(deteccion.arcadas(pts, caras))
        esc = escena_completa()
        del esc.mallas["polySurface5"]
        r = esc.reconocer()
        self.assertEqual(r.piezas["dientes_sup"], "polySurface4")
        self.assertNotIn("dientes_inf", r.piezas)

    def test_solo_los_de_abajo(self):
        """Una arcada sola, sin nombre: arriba o abajo según dónde tenga la encía."""
        esc = escena_completa()
        del esc.mallas["polySurface4"]
        r = esc.reconocer()
        self.assertEqual(r.piezas["dientes_inf"], "polySurface5")
        self.assertNotIn("dientes_sup", r.piezas)
        self.assertEqual(r.piezas["lengua"], "polySurface6")

    def test_bolita_en_la_boca_no_es_nada(self):
        esc = escena_completa()
        esc.mallas["pSphere98"] = Elipsoide((0.0, MORDIDA, 6.0), (0.15, 0.15, 0.15))
        r = esc.reconocer()
        self.assertEqual(r.piezas, COMPLETA)
        self.assertEqual(r.partes, {})

    def test_lengua_por_encima_de_la_mordida_no(self):
        esc = escena_completa()
        esc.mallas["polySurface6"] = Caja((-1.2, MORDIDA + 2.0, 3.2), (1.2, MORDIDA + 2.6, 6.9))
        self.assertNotIn("lengua", esc.reconocer().piezas)

    def test_lengua_con_nombre_y_otra_forma(self):
        esc = escena_completa()
        esc.mallas["tongue_geo"] = esc.mallas.pop("polySurface6")
        self.assertEqual(esc.reconocer().piezas["lengua"], "tongue_geo")


class Tripo(unittest.TestCase):
    """Como CABEZA_HUMANA_HOMBRE: piezas de un trozo sin nombre, la arcada de arriba con el paladar colgando por
    detrás (su caja baja mucho más que el filo de los dientes), pestañas casi redondas junto a un ojo y un resto
    de cuatro vértices."""

    def escena(self):
        esc = escena_completa()
        sup = Varias([Caja((-2.6, MORDIDA, 5.2), (2.6, MORDIDA + 3.4, 8.0)),
                      Caja((-1.8, MORDIDA - 2.5, 0.6), (1.8, MORDIDA + 1.6, 5.2))], soldadas=True)
        inf = Varias([Caja((-2.4, MORDIDA - 2.1, 3.2), (2.4, MORDIDA + 0.2, 7.8))])
        # un anillo de pestañas alrededor del ojo derecho, hondo: tan redondo como un ojo, algo menor
        pestanas = Varias([Caja((-X_OJO + 1.2 * math.cos(a) - 0.15, Y_OJO + 1.2 * math.sin(a) - 0.15, Z_OJO - 0.5),
                                (-X_OJO + 1.2 * math.cos(a) + 0.15, Y_OJO + 1.2 * math.sin(a) + 0.15, Z_OJO + 1.45))
                           for a in [2 * math.pi * i / 16 for i in range(16)]], soldadas=True)
        resto = Caja((1.0, 24.0, 2.0), (1.1, 24.1, 2.1))
        esc.mallas = {"tripo_part_7": esc.mallas["polySurface1"], "tripo_part_2": esc.mallas["polySurface2"],
                      "tripo_part_3": esc.mallas["polySurface3"], "tripo_part_1": sup, "tripo_part_4": inf,
                      "tripo_part_5": pestanas, "tripo_part_9": resto}
        return esc

    def test_piezas(self):
        r = self.escena().reconocer()
        self.assertEqual(r.piezas, {"cabeza": "tripo_part_7", "ojo_L": "tripo_part_2", "ojo_R": "tripo_part_3",
                                    "dientes_sup": "tripo_part_1", "dientes_inf": "tripo_part_4"})
        self.assertEqual(r.partes, {})

    def test_las_pestanas_redondas_no_son_el_ojo(self):
        """Más redondas que un ojo y algo menores: la pareja de ojos es la de más volumen, siempre la misma."""
        esc = self.escena()
        pestanas = esc.mallas["tripo_part_5"]
        self.assertGreater(deteccion._redondez(pestanas.caja()), 0.7)
        vistos = {esc.reconocer(orden=s).piezas["ojo_R"] for s in range(10)}
        self.assertEqual(vistos, {"tripo_part_3"})

    def test_juntos(self):
        esc = self.escena()
        sup, inf = esc.mallas.pop("tripo_part_1"), esc.mallas.pop("tripo_part_4")
        # el paladar y la arcada de arriba son un trozo; la de abajo, otro
        esc.mallas["pCube1"] = _dos_trozos(sup, inf)
        r = esc.reconocer()
        self.assertEqual((r.piezas.get("dientes_sup"), r.piezas.get("dientes_inf")), ("pCube1", "pCube1"))


def _dos_trozos(a, b):
    class Junta(Varias):
        def forma(self):
            pa, ca = a.forma()
            pb, cb = b.forma()
            n = len(pa)
            return pa + pb, ca + [[i + n for i in c] for c in cb]
    return Junta(a.partes + b.partes)


class Partes(unittest.TestCase):
    def test_buscar_partes_de_piezas_a_mano(self):
        esc = escena_completa()
        c = (X_OJO, Y_OJO, Z_OJO)
        esc.mallas["iris"] = Caja((c[0] - 0.6, c[1] - 0.6, c[2] + 0.88 * R_OJO),
                                  (c[0] + 0.6, c[1] + 0.6, c[2] + 0.92 * R_OJO))
        esc.mallas["encia"] = Caja((-2.3, MORDIDA + 0.6, 5.4), (2.3, MORDIDA + 1.6, 7.6))
        piezas = dict(COMPLETA)
        partes = deteccion.buscar_partes(esc.info(), piezas, esc.rayo, esc.forma)
        self.assertEqual(partes, {"ojo_L": ["iris"], "dientes_sup": ["encia"]})


class Combinar(unittest.TestCase):
    """Lo que queda de cada pieza al volver a reconocer (``deteccion.combinar``)."""

    ANTES = {"cabeza": "cara", "ojo_L": "ojoL", "ojo_R": "ojoR", "dientes_sup": "arriba", "dientes_inf": "abajo",
             "lengua": "lengua"}

    def _final(self, reconocidas, a_mano=(), vistas=None, previas=None):
        final, conservadas, avisos = deteccion.combinar(reconocidas, previas or self.ANTES, a_mano, vistas)
        return {k: v for k, v in final.items() if v}, sorted(conservadas), avisos

    def test_toda_la_escena_manda_lo_reconocido(self):
        final, conservadas, avisos = self._final({"cabeza": "cara", "ojo_L": "ojoL", "ojo_R": "ojoR"})
        self.assertEqual(final, {"cabeza": "cara", "ojo_L": "ojoL", "ojo_R": "ojoR"})
        self.assertEqual((conservadas, avisos), ([], []))

    def test_seleccion_con_un_ojo_no_lo_quita(self):
        final, conservadas, _ = self._final({"cabeza": "cara"}, vistas={"ojoL"})
        self.assertEqual(final, self.ANTES)
        self.assertEqual(conservadas, ["dientes_inf", "dientes_sup", "lengua", "ojo_L", "ojo_R"])

    def test_seleccion_con_dientes_nuevos_los_pone(self):
        nuevos = {"cabeza": "cara", "dientes_sup": "arriba2", "dientes_inf": "abajo2"}
        final, _, _ = self._final(nuevos, vistas={"arriba2", "abajo2"})
        self.assertEqual(final, dict(self.ANTES, dientes_sup="arriba2", dientes_inf="abajo2"))

    def test_seleccion_malla_reconocida_como_otra_pieza(self):
        final, _, _ = self._final({"cabeza": "cara", "lengua": "abajo"}, vistas={"abajo"})
        self.assertNotIn("dientes_inf", final)
        self.assertEqual(final["lengua"], "abajo")

    def test_seleccion_dientes_juntos(self):
        antes = dict(self.ANTES, dientes_sup="juntos", dientes_inf="juntos")
        final, _, _ = self._final({"cabeza": "cara", "dientes_sup": "juntos"}, vistas={"juntos"}, previas=antes)
        self.assertEqual((final["dientes_sup"], final["dientes_inf"]), ("juntos", "juntos"))

    def test_a_mano_se_queda_y_avisa(self):
        final, conservadas, avisos = self._final({"cabeza": "cara", "lengua": "otra"}, a_mano=["lengua"])
        self.assertEqual(final["lengua"], "lengua")
        self.assertEqual(conservadas, ["lengua"])
        self.assertEqual(avisos, [("lengua", "lengua", "otra")])

    def test_a_mano_quita_el_sitio_a_lo_reconocido(self):
        antes = dict(self.ANTES, lengua="abajo")
        reconocidas = {"cabeza": "cara", "dientes_sup": "arriba", "dientes_inf": "abajo", "lengua": "lengua"}
        for vistas in (None, {"arriba", "abajo"}):
            final, _, _ = self._final(reconocidas, a_mano=["lengua"], vistas=vistas, previas=antes)
            self.assertEqual(final["lengua"], "abajo")
            self.assertNotIn("dientes_inf", final)


class Geometria(unittest.TestCase):
    def test_trozos(self):
        caras = [[0, 1, 2], [2, 3, 4], [5, 6, 7], [9, 8]]
        self.assertEqual(deteccion.trozos(caras), [[0, 1, 2, 3, 4], [5, 6, 7], [8, 9]])

    def test_perfil_frontal(self):
        """El perfil mira lo más adelantado del centro: el paladar de detrás no cuenta."""
        pts, _ = Varias([Caja((-2.6, 10.0, 5.2), (2.6, 13.4, 8.0)), Caja((-1.8, 6.0, 0.6), (1.8, 11.6, 5.2))]).forma()
        self.assertEqual(deteccion.perfil_frontal(pts), (10.0, 13.4))

    def test_reparto_sin_arcadas(self):
        """Si no se ven dos arcadas, por la altura del corte (trozo a trozo; uno grande, vértice a vértice)."""
        pts, caras = Varias([Caja((-1, 0, 0), (1, 1, 1)), Caja((-1, 2, 0), (1, 3, 1))]).forma()
        self.assertEqual(deteccion.reparto_arcadas(pts, caras, 1.5), set(range(8, 16)))
        pts, caras = Caja((-1, 0, 0), (1, 3, 1)).forma()
        self.assertEqual(deteccion.reparto_arcadas(pts, caras, 1.5), {i for i, p in enumerate(pts) if p[1] > 1.5})

    def test_palabras(self):
        self.assertEqual(deteccion.palabras("|grp|ns:L_ojoGeo1"), ["l", "ojo", "geo"])
        self.assertTrue(deteccion._es_palabra(deteccion.palabras("eyeBrows_L"), deteccion._NO_OJO))
        self.assertFalse(deteccion._es_palabra(deteccion.palabras("eye_brown"), deteccion._NO_OJO))
        self.assertTrue(deteccion._es_palabra(deteccion.palabras("Pestañas_sup"), deteccion._NO_OJO))


if __name__ == "__main__":
    unittest.main()
