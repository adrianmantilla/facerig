"""La cabeza fuera de su sitio (ronda 4, grupo «escena»), sin Maya.

«Preparar» no estropea una cabeza que no está centrada en X = 0 o no mira hacia +Z: mide su simetría respecto a su
propio plano (``reparar.plano_propio``), la lleva a su sitio sin cambiar su forma («centrar»,
``reparar.transformacion_centrar``) en vez de cortarla y reflejarla en X = 0 («simetria», que solo se propone con la
cabeza centrada y recta), y para con un error claro si está girada o inclinada de más, mira hacia otro lado, va unida
al cuerpo o hay otra cabeza completa que puede ser la buena. El espejo (``espejo.mapa``) da lo mismo que antes y
deprisa aunque la cabeza esté lejos de X = 0.
"""

import math
import random
import unittest

from facerig import comprobaciones, espejo, reparar


# --- cabezas de prueba: puntos sobre una superficie simétrica solo en X ---------------------------------------------

def _superficie(a, b):
    """Un punto de una «cabeza» simétrica solo respecto a X = 0: un huevo (más ancho arriba y más hondo que ancho) con
    la cara más plana, nariz, mentón y cejas delante, la nuca abultada y orejas. ``a`` (0..π) va de arriba abajo,
    ``b`` (0..2π) da la vuelta."""
    y = 11.0 + 11.0 * math.cos(a)
    ancho = 6.5 + 1.5 * (y / 22.0)
    x = ancho * math.sin(a) * math.sin(b)
    z = 10.5 * math.sin(a) * math.cos(b)
    if z > 1e-9:  # la cara
        z = 0.85 * z + 2.5 * math.exp(-(x * x + (y - 10.0) ** 2) / 3.0) + math.exp(-(x * x + (y - 3.0) ** 2) / 6.0) \
            + 0.6 * math.exp(-((abs(x) - 2.6) ** 2 + (y - 15.0) ** 2) / 1.5)
    elif z < -1e-9:  # la nuca
        z *= 1.1
    if abs(x) > 1e-9:  # las orejas
        x += math.copysign(1.2 * math.exp(-((y - 11.0) ** 2 + (z + 1.0) ** 2) / 2.0), x)
    return (x, y, z)


N_LAT, N_LON = 36, 48


def cabeza_simetrica(n_lat=N_LAT, n_lon=N_LON):
    """Con la topología simétrica (cada vértice tiene su pareja exacta en espejo)."""
    salida = []
    for i in range(1, n_lat):
        for j in range(n_lon):
            salida.append(_superficie(math.pi * i / n_lat, 2.0 * math.pi * j / n_lon))
    return [(x + 0.0, y, z) for x, y, z in salida]


def cabeza_generada(n_lat=N_LAT, n_lon=N_LON, semilla=5):
    """La misma forma con los vértices movidos al azar por ella (como una cabeza hecha con IA): casi ninguno tiene
    pareja exacta en espejo, pero la forma sigue siendo simétrica."""
    azar = random.Random(semilla)
    salida = []
    for i in range(1, n_lat):
        for j in range(n_lon):
            salida.append(_superficie(math.pi * (i + azar.uniform(-0.3, 0.3)) / n_lat,
                                      2.0 * math.pi * (j + azar.uniform(-0.3, 0.3)) / n_lon))
    return salida


def caras(n_lat=N_LAT, n_lon=N_LON):
    """Las caras (cuadradas) de las dos cabezas: entre cada dos anillos."""
    salida = []
    for i in range(n_lat - 2):
        for j in range(n_lon):
            a, b = i * n_lon + j, i * n_lon + (j + 1) % n_lon
            salida.append([a, b, b + n_lon, a + n_lon])
    return salida


CARAS = caras()


def girar(puntos, eje, grados, centro=(0.0, 11.0, 0.0)):
    c, s = math.cos(math.radians(grados)), math.sin(math.radians(grados))
    a, b = [k for k in range(3) if k != eje]
    salida = []
    for p in puntos:
        q = [p[k] - centro[k] for k in range(3)]
        q[a], q[b] = c * q[a] - s * q[b], s * q[a] + c * q[b]
        salida.append(tuple(q[k] + centro[k] for k in range(3)))
    return salida


def mover(puntos, d):
    return [(p[0] + d[0], p[1] + d[1], p[2] + d[2]) for p in puntos]


def ojos_de(puntos_ojos):
    return {"L": (puntos_ojos[0], 1.0), "R": (puntos_ojos[1], 1.0)}


OJOS = ((2.6, 13.5, 6.5), (-2.6, 13.5, 6.5))


# --- espejo ----------------------------------------------------------------------------------------------------

def _mapa_a_mano(puntos, tolerancia):
    """``espejo.mapa`` hecho sin rejilla: el vértice más cercano al reflejo de cada uno."""
    parejas, exactos = [], 0
    for p in puntos:
        r = (-p[0], p[1], p[2])
        d, i = min(((q[0] - r[0]) ** 2 + (q[1] - r[1]) ** 2 + (q[2] - r[2]) ** 2, i) for i, q in enumerate(puntos))
        parejas.append(i)
        exactos += math.sqrt(d) <= tolerancia
    return parejas, exactos / float(len(puntos))


class Espejo(unittest.TestCase):

    def test_mapa_como_sin_rejilla(self):
        azar = random.Random(2)
        base = cabeza_generada(14, 20, semilla=3)
        espejada = base + [(-x, y, z) for x, y, z in base[:250]]
        for puntos in (base, espejada, mover(espejada, (0.05, 0.0, 0.0)), mover(base, (40.0, 3.0, 0.0)),
                       [(p[0] + azar.uniform(-0.01, 0.01), p[1], p[2]) for p in espejada]):
            tol = espejo._tolerancia(puntos)
            esperado = _mapa_a_mano(puntos, tol)
            self.assertEqual(espejo.mapa(puntos), esperado)
            self.assertEqual(espejo.simetria(puntos), esperado[1])

    def test_simetria_de_las_cabezas(self):
        sim = cabeza_simetrica()
        self.assertEqual(espejo.simetria(sim), 1.0)
        self.assertEqual(espejo.mapa(sim)[1], 1.0)
        self.assertLess(espejo.simetria(cabeza_generada()), 0.05)
        # movida 0,003 anchos: ya no hay parejas exactas en X = 0
        self.assertLess(espejo.simetria(mover(sim, (0.05, 0.0, 0.0))), 0.2)

    def test_cercano_hasta(self):
        puntos = cabeza_generada(14, 30)
        rejilla = espejo.Rejilla(puntos, espejo._tamano_celda(puntos))
        for p in ((0.3, 11.0, 9.5), (30.0, 0.0, 0.0), (0.0, 50.0, 0.0), (5.0, 5.0, 5.0)):
            i, d = rejilla.cercano(p, max_anillos=40)
            d_mano = min(math.dist(p, q) for q in puntos)
            if i >= 0:
                self.assertAlmostEqual(d, d_mano)
            for hasta in (0.5 * d_mano, 1.5 * d_mano + 1e-9):
                j, e = rejilla.cercano(p, max_anillos=40, hasta=hasta)
                if d_mano <= hasta:
                    self.assertAlmostEqual(e, d_mano)
                else:
                    self.assertEqual((j, e), (-1, float("inf")))

    def test_lejos_de_x0_es_rapido(self):
        # 6000 vértices a 50 anchos de X = 0: los reflejos caen lejos de la malla y no se busca su pareja
        puntos = mover(cabeza_generada(80, 80), (900.0, 0.0, 0.0))
        import time
        t0 = time.time()
        self.assertEqual(espejo.simetria(puntos), 0.0)
        self.assertLess(time.time() - t0, 2.0)


# --- el plano de la propia cabeza ----------------------------------------------------------------------------------

def _angulo(n, m):
    return math.degrees(math.acos(min(1.0, abs(sum(a * b for a, b in zip(n, m))))))


class PlanoPropio(unittest.TestCase):

    def setUp(self):
        reparar._ULTIMO.clear()

    def test_centrada(self):
        for puntos, ojos, con_caras in ((cabeza_simetrica(), None, CARAS), (cabeza_simetrica(), ojos_de(OJOS), CARAS),
                                        (cabeza_generada(), None, CARAS), (cabeza_generada(), None, None)):
            plano = reparar.plano_propio(puntos, ojos, caras=con_caras)
            self.assertTrue(plano["fiable"])
            self.assertLess(plano["giro"], 0.05)
            self.assertLess(abs(plano["x"]), 0.001 * plano["ancho"])
            self.assertGreater(plano["normal"][0], 0.0)
            self.assertLess(plano["asimetria"], 0.2 * reparar.ASIMETRIA_PLANO)

    def test_movida_y_girada(self):
        base = cabeza_simetrica()
        casos = ((0.0, 1, (0.04, 0.0, 0.0), True), (5.0, 1, (0.0, 0.0, 0.0), True), (20.0, 1, (3.0, 0.0, 0.0), False),
                 (8.0, 2, (0.0, 0.0, 0.0), True), (3.0, 2, (1.0, 2.0, 0.0), False), (0.0, 1, (9.0, 0.0, 0.0), False),
                 (90.0, 1, (0.0, 0.0, 0.0), False), (25.0, 2, (0.0, 0.0, 0.0), False))
        for grados, eje, desplazamiento, tambien_sin_ojos in casos:
            puntos = mover(girar(base, eje, grados), desplazamiento)
            ojos = ojos_de([mover(girar([o], eje, grados), desplazamiento)[0] for o in OJOS])
            for con_ojos in ((ojos, None) if tambien_sin_ojos else (ojos,)):
                caso = (grados, eje, desplazamiento, bool(con_ojos))
                plano = reparar.plano_propio(puntos, con_ojos, caras=CARAS)
                normal = girar([(1.0, 0.0, 0.0)], eje, grados, centro=(0.0, 0.0, 0.0))[0]
                self.assertLess(_angulo(plano["normal"], normal), 0.01, caso)
                self.assertAlmostEqual(plano["giro"], grados, delta=0.01, msg=caso)
                self.assertTrue(plano["fiable"], caso)
                self.assertEqual(plano["simetria"], 1.0, caso)
                # su plano pasa por donde ha ido a parar el plano X = 0 de antes
                p = mover(girar([(0.0, 11.0, 0.0)], eje, grados), desplazamiento)[0]
                self.assertLess(abs(sum(a * b for a, b in zip(plano["normal"], p)) - plano["d"]), 1e-3, caso)

    def test_topologia_asimetrica(self):
        # sin parejas exactas, el plano sale igual por la forma (y sin las caras, por las normales de alrededor)
        puntos = mover(girar(cabeza_generada(), 1, 6.0), (2.0, 0.0, 0.0))
        for con_caras in (CARAS, None):
            reparar._ULTIMO.clear()
            plano = reparar.plano_propio(puntos, caras=con_caras)
            self.assertTrue(plano["fiable"])
            self.assertAlmostEqual(plano["giro"], 6.0, delta=0.02)
            self.assertLess(plano["simetria"], 0.2)

    def test_forma_asimetrica_no_es_fiable(self):
        # media cabeza inflada: no hay plano en el que se refleje
        puntos = [(x * (1.6 if x > 0 else 1.0), y, z) for x, y, z in cabeza_simetrica()]
        self.assertFalse(reparar.plano_propio(puntos, caras=CARAS)["fiable"])

    def test_centrar_no_cambia_la_forma(self):
        base = cabeza_simetrica()
        for eje, grados, desplazamiento in ((1, 7.0, (1.5, 0.0, 0.0)), (2, 4.0, (0.0, 0.0, 2.0)),
                                            (1, 0.0, (0.02, 0.0, 0.0))):
            puntos = mover(girar(base, eje, grados), desplazamiento)
            plano = reparar.plano_propio(puntos, caras=CARAS)
            transformacion = reparar.transformacion_centrar((plano["normal"], plano["d"]), plano["centro"])
            R, _ = transformacion
            # una rotación de verdad: ortonormal y sin espejo
            for i in range(3):
                for j in range(3):
                    self.assertAlmostEqual(sum(R[i][k] * R[j][k] for k in range(3)), 1.0 if i == j else 0.0)
            centrada = reparar.aplicar_transformacion(puntos, transformacion)
            # queda simétrica en X = 0 (cada vértice con su pareja exacta) ...
            self.assertEqual(espejo.simetria(centrada), 1.0)
            # ... y es la de antes, solo movida (en Y y Z: sin cambiar su forma)
            dy = sum(c[1] - b[1] for c, b in zip(centrada, base)) / len(base)
            dz = sum(c[2] - b[2] for c, b in zip(centrada, base)) / len(base)
            self.assertLess(max(math.dist(c, (b[0], b[1] + dy, b[2] + dz)) for c, b in zip(centrada, base)), 1e-3)

    def test_ya_centrada_no_se_mueve(self):
        plano = {"normal": (1.0, 0.0, 0.0), "d": 0.0}
        R, t = reparar.transformacion_centrar((plano["normal"], plano["d"]), (0.0, 11.0, 0.0))
        self.assertEqual(R, ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)))
        self.assertEqual(t, (0.0, 0.0, 0.0))

    def test_se_guarda_la_ultima(self):
        puntos = cabeza_generada(20, 30)
        a = reparar.plano_propio(puntos)
        a["giro"] = 99.0  # lo que se devuelve es una copia
        self.assertNotEqual(reparar.plano_propio(puntos)["giro"], 99.0)

    def test_normales(self):
        # las de las caras, hacia fuera (las caras van en el mismo sentido) y unitarias
        puntos = cabeza_simetrica()
        normales = reparar.normales_vertices(puntos, CARAS)
        for p, n in zip(puntos[N_LON:-N_LON], normales[N_LON:-N_LON]):
            self.assertAlmostEqual(math.sqrt(sum(c * c for c in n)), 1.0)
        signos = {math.copysign(1.0, sum((p[k] - (0.0, 11.0, 0.0)[k]) * n[k] for k in range(3)))
                  for p, n in zip(puntos[N_LON:-N_LON], normales[N_LON:-N_LON])}
        self.assertEqual(len(signos), 1)
        # sin caras, por los vértices de alrededor: casi las mismas (sin sentido)
        rejilla = reparar._rejilla(puntos)
        locales = reparar._NormalesLocales(puntos, rejilla, 2.5 * reparar.espaciado(puntos, rejilla))
        for i in range(N_LON * 10, N_LON * 11):
            self.assertGreater(abs(sum(a * b for a, b in zip(locales[i], normales[i]))), 0.97)


class Escena(unittest.TestCase):

    def test_cuerpo(self):
        cabeza = cabeza_simetrica()

        def cilindro(r, y0, y1, fondo=0.45):
            return [(r * math.cos(b), y0 + (y1 - y0) * i / 20.0, fondo * r * math.sin(b)) for i in range(21)
                    for b in [2.0 * math.pi * j / 40.0 for j in range(40)]]
        self.assertFalse(reparar.parece_cuerpo(cabeza))
        # con cuello, aunque sea largo, tampoco
        cuello = cilindro(2.5, -12.0, 2.0, 1.0)
        self.assertFalse(reparar.parece_cuerpo(cabeza + cuello))
        # ni un busto con los hombros (como CHICA_CARTOON)
        self.assertFalse(reparar.parece_cuerpo(cabeza + cilindro(2.5, -3.0, 2.0, 1.0) + cilindro(11.0, -8.0, -3.0)))
        # con un torso (hombros mucho más anchos que la cabeza y más alto que ella) debajo, sí; también girada
        torso = cilindro(18.0, -60.0, -3.0)
        self.assertTrue(reparar.parece_cuerpo(cabeza + cilindro(2.5, -3.0, 2.0, 1.0) + torso))
        self.assertTrue(reparar.parece_cuerpo(girar(cabeza + cilindro(2.5, -3.0, 2.0, 1.0) + torso, 2, 8.0)))
        # un sombrero de ala ancha encima no es un cuerpo
        ala = cilindro(14.0, 21.0, 21.5)
        self.assertFalse(reparar.parece_cuerpo(cabeza + ala))

    def test_ojos_sueltos(self):
        caja = ((-8.5, 0.0, -9.0), (8.5, 22.0, 11.5))

        def bola(c, r):
            return (tuple(v - r for v in c), tuple(v + r for v in c))
        cajas = {"ojo_a": bola((2.6, 13.5, 6.5), 1.2), "ojo_b": bola((-2.6, 13.5, 6.5), 1.2),
                 "pendiente": bola((8.0, 9.0, 0.0), 0.3), "pelo": ((-9.0, 10.0, -10.0), (9.0, 23.0, 8.0))}
        ojos = reparar.ojos_sueltos(caja, cajas)
        self.assertEqual(ojos["L"][0], (2.6, 13.5, 6.5))
        self.assertAlmostEqual(ojos["L"][1], 1.2)
        self.assertEqual(ojos["R"][0], (-2.6, 13.5, 6.5))
        # girada 90°: los ojos siguen siendo la pareja (de lado), los pendientes no
        girados = {k: (tuple(girar([c[0]], 1, 90.0)[0]), tuple(girar([c[1]], 1, 90.0)[0])) for k, c in cajas.items()}
        girados = {k: (tuple(min(a[i], b[i]) for i in range(3)), tuple(max(a[i], b[i]) for i in range(3)))
                   for k, (a, b) in girados.items()}
        ojos = reparar.ojos_sueltos(((-11.5, 0.0, -8.5), (9.0, 22.0, 8.5)), girados)
        self.assertIsNotNone(ojos)
        self.assertEqual({round(c[2], 3) for c, _ in ojos.values()}, {2.6, -2.6})
        self.assertIsNone(reparar.ojos_sueltos(caja, {"pendiente": cajas["pendiente"]}))

    def test_otras_cabezas(self):
        caja = ((-8.5, 0.0, -9.0), (8.5, 22.0, 11.5))

        def bola(c, r):
            return (tuple(v - r for v in c), tuple(v + r for v in c))
        mallas = {"ojo_L": (bola((2.6, 13.5, 6.5), 1.2), 400), "ojo_R": (bola((-2.6, 13.5, 6.5), 1.2), 400),
                  "pelo": (((-9.0, 10.0, -10.0), (9.0, 23.0, 8.0)), 9000)}
        self.assertEqual(reparar.otras_cabezas(caja, 8000, mallas, ojos=("ojo_L", "ojo_R")), [])
        # una LOD encima (casi la misma caja y los mismos vértices)
        lod = dict(mallas, cabeza_LOD1=(((-8.52, -0.03, -9.03), (8.52, 22.03, 11.53)), 8000))
        self.assertEqual(reparar.otras_cabezas(caja, 8000, lod, ojos=("ojo_L", "ojo_R")), ["cabeza_LOD1"])
        # otra cabeza al lado, con sus ojos
        dx = 26.0
        otra = dict(mallas, copia=(((-8.5 + dx, 0.0, -9.0), (8.5 + dx, 22.0, 11.5)), 8000),
                    copia_ojo1=(bola((2.6 + dx, 13.5, 6.5), 1.2), 400), copia_ojo2=(bola((-2.6 + dx, 13.5, 6.5), 1.2), 400))
        self.assertEqual(reparar.otras_cabezas(caja, 8000, otra, ojos=("ojo_L", "ojo_R")), ["copia"])
        # sin sus ojos (objetivos de una forma, por ejemplo) no es otra cabeza
        objetivo = dict(mallas, objetivo=(((-8.5 + dx, 0.0, -9.0), (8.5 + dx, 22.0, 11.5)), 8000))
        self.assertEqual(reparar.otras_cabezas(caja, 8000, objetivo, ojos=("ojo_L", "ojo_R")), [])
        # la otra cabeza con su pelo (también lleva los ojos dentro): se dice la cabeza, no también el pelo
        con_pelo = dict(otra, copia_pelo=(((-9.0 + dx, 4.0, -10.0), (9.0 + dx, 23.5, 9.0)), 9000))
        self.assertEqual(reparar.otras_cabezas(caja, 8000, con_pelo, ojos=("ojo_L", "ojo_R")), ["copia"])
        # dos cabezas más, una a cada lado: las dos
        dos = dict(otra, copia2=(((-8.5 - dx, 0.0, -9.0), (8.5 - dx, 22.0, 11.5)), 8000),
                   copia2_ojo1=(bola((2.6 - dx, 13.5, 6.5), 1.2), 400),
                   copia2_ojo2=(bola((-2.6 - dx, 13.5, 6.5), 1.2), 400))
        self.assertEqual(reparar.otras_cabezas(caja, 8000, dos, ojos=("ojo_L", "ojo_R")), ["copia", "copia2"])


# --- lo que decide la revisión -------------------------------------------------------------------------------------

CAJA = ((-8.5, 0.0, -9.0), (8.5, 22.0, 11.5))


def _datos(**cambios):
    datos = {"es_malla": True, "caras": 8000, "ngons": 0, "historial": False, "congelada": True,
             "pivote_origen": True, "caja": CAJA, "simetria": 1.0, "ojos": ojos_de(OJOS),
             "bordes": {"boca": {"hueco": 0.3}}, "boca_interior": True}
    datos.update(cambios)
    return datos


def _plano(x=0.0, giro=0.0, simetria=1.0, fiable=True):
    n = (math.cos(math.radians(giro)), 0.0, -math.sin(math.radians(giro)))
    return {"normal": n, "d": x * n[0], "simetria": simetria, "asimetria": 0.001, "fiable": fiable, "giro": giro,
            "x": x, "centro": (0.0, 11.0, 1.25), "ancho": 17.0}


def _por_clave(datos):
    return {r.clave: r for r in comprobaciones.revisar(datos)}


class Revision(unittest.TestCase):

    def test_estado_plano(self):
        self.assertIsNone(comprobaciones.estado_plano(_datos()))
        self.assertEqual(comprobaciones.estado_plano(_datos(simetria=0.64, plano=_plano(simetria=0.64))), "centrada")
        # movida un poco: no cambia la forma, pero en X = 0 casi no hay parejas
        self.assertEqual(comprobaciones.estado_plano(_datos(simetria=0.1, plano=_plano(x=0.05))), "centrar")
        self.assertEqual(comprobaciones.estado_plano(_datos(simetria=0.0, plano=_plano(x=4.0))), "centrar")
        self.assertEqual(comprobaciones.estado_plano(_datos(simetria=0.97, plano=_plano(giro=2.5, simetria=0.97))),
                         "centrar")
        self.assertEqual(comprobaciones.estado_plano(_datos(simetria=0.0, plano=_plano(giro=9.9))), "centrar")
        self.assertEqual(comprobaciones.estado_plano(_datos(simetria=0.0, plano=_plano(giro=10.5))), "girada")
        self.assertEqual(comprobaciones.estado_plano(_datos(simetria=0.5, plano=_plano(fiable=False))), "dudosa")

    def test_centrada_y_simetria_como_antes(self):
        # topología asimétrica (como la cabeza de tripo) pero en su sitio: «simetria», como siempre
        res = _por_clave(_datos(simetria=0.64, plano=_plano(x=0.001, giro=0.07, simetria=0.64)))
        self.assertEqual(res["chk_centrada"].estado, "bien")
        self.assertEqual((res["chk_simetria"].estado, res["chk_simetria"].arreglo), ("aviso", "simetria"))
        self.assertEqual(res["chk_orientacion"].estado, "bien")
        # sin plano (simétrica en X = 0), lo de antes
        res = _por_clave(_datos())
        self.assertEqual([res[k].estado for k in ("chk_centrada", "chk_simetria")], ["bien", "bien"])

    def test_movida_se_centra_y_no_se_refleja(self):
        for plano in (_plano(x=0.05), _plano(x=6.0), _plano(giro=5.0), _plano(x=2.0, giro=8.0)):
            res = _por_clave(_datos(simetria=0.02, plano=plano))
            self.assertEqual((res["chk_centrada"].estado, res["chk_centrada"].arreglo), ("aviso", "centrar"))
            # la simetría que cuenta es la de su plano: no se propone reflejarla
            self.assertEqual(res["chk_simetria"].estado, "bien")
            self.assertNotIn("simetria", comprobaciones.pendientes(list(res.values())))
            self.assertFalse(comprobaciones.bloquea(list(res.values())))
            self.assertEqual(res["chk_centrada"].valores, {"x": round(plano["x"], 2), "grados": plano["giro"]})
        # movida y además asimétrica en su plano: se centra, y «simetria» se propone ya centrada
        res = _por_clave(_datos(simetria=0.02, plano=_plano(x=3.0, simetria=0.6)))
        self.assertEqual((res["chk_simetria"].estado, res["chk_simetria"].arreglo), ("aviso", None))

    def test_girada_de_mas_para(self):
        res = _por_clave(_datos(simetria=0.0, plano=_plano(giro=20.0)))
        self.assertEqual((res["chk_centrada"].estado, res["chk_centrada"].arreglo), ("aviso", None))
        self.assertEqual(res["chk_orientacion"].estado, "error")
        self.assertEqual(res["chk_orientacion"].valores, {"grados": 20})
        self.assertTrue(comprobaciones.bloquea(list(res.values())))

    def test_dudosa_por_la_caja_y_los_ojos(self):
        res = _por_clave(_datos(simetria=0.5, plano=_plano(fiable=False, simetria=0.5)))
        self.assertEqual(res["chk_centrada"].estado, "bien")
        self.assertEqual(res["chk_simetria"].arreglo, "simetria")
        # con los ojos torcidos, no se refleja
        torcidos = ojos_de(((2.6, 13.8, 6.5), (-2.6, 13.2, 6.5)))
        res = _por_clave(_datos(simetria=0.5, plano=_plano(fiable=False, simetria=0.5), ojos=torcidos))
        self.assertIsNone(res["chk_simetria"].arreglo)
        # ni con unos ojos sin reconocer torcidos
        res = _por_clave(_datos(simetria=0.5, plano=_plano(fiable=False, simetria=0.5), ojos={},
                                ojos_sueltos=torcidos))
        self.assertIsNone(res["chk_simetria"].arreglo)
        # ni movida (por su caja)
        caja = ((-8.0, 0.0, -9.0), (9.0, 22.0, 11.5))
        res = _por_clave(_datos(simetria=0.5, plano=_plano(fiable=False, simetria=0.5), caja=caja))
        self.assertEqual(res["chk_centrada"].estado, "aviso")
        self.assertIsNone(res["chk_simetria"].arreglo)

    def test_de_espaldas_sin_ojos(self):
        detras = {"L": ((-2.6, 13.5, -6.5), 1.2), "R": ((2.6, 13.5, -6.5), 1.2)}
        res = _por_clave(_datos(ojos={}, ojos_sueltos=detras))
        self.assertEqual(res["chk_ojos"].estado, "aviso")
        self.assertEqual((res["chk_orientacion"].estado, res["chk_orientacion"].valores), ("error", {"grados": 180}))
        # con los ojos reconocidos, como siempre
        res = _por_clave(_datos(ojos=detras))
        self.assertEqual(res["chk_orientacion"].estado, "error")
        # sin ojos de ninguna clase, por los bordes grandes: todos detrás
        res = _por_clave(_datos(ojos={}, bordes_lados=(0, 3)))
        self.assertEqual(res["chk_orientacion"].valores, {"grados": 180})
        for lados in ((1, 3), (2, 0), (0, 1)):
            self.assertNotIn("chk_orientacion", _por_clave(_datos(ojos={}, bordes_lados=lados)))
        # unos pendientes (a los lados, a la altura de las orejas) no dicen hacia dónde mira
        pendientes = {"L": ((8.0, 9.0, 0.5), 0.3), "R": ((-8.0, 9.0, 0.5), 0.3)}
        self.assertNotIn("chk_orientacion", _por_clave(_datos(ojos={}, ojos_sueltos=pendientes)))
        # de lado, por su plano
        res = _por_clave(_datos(ojos={}, simetria=0.0, plano=_plano(giro=90.0)))
        self.assertEqual(res["chk_orientacion"].valores, {"grados": 90})
        # los ojos sin reconocer delante (inclinada unos grados): no para, se centra
        res = _por_clave(_datos(ojos={}, ojos_sueltos=ojos_de(OJOS), simetria=0.0, plano=_plano(giro=8.0)))
        self.assertNotIn("chk_orientacion", res)
        self.assertEqual(res["chk_centrada"].arreglo, "centrar")
        # inclinada 8° en Z, la caja se tuerce: su centro se va 2,2 cm de los ojos (como CHICA_CARTOON). Lo girada que
        # está lo dice su plano; los ojos, solo que mira hacia delante
        torcida = ((-9.0, -1.4, -10.0), (12.8, 27.1, 10.0))
        sueltos = ojos_de(((3.3, 16.3, 4.6), (-4.0, 15.3, 4.6)))
        self.assertGreater(comprobaciones._angulo_frente(sueltos, torcida), 20)  # por la caja, 26°
        res = _por_clave(_datos(ojos={}, ojos_sueltos=sueltos, caja=torcida, simetria=0.0, plano=_plano(giro=8.0)))
        self.assertNotIn("chk_orientacion", res)
        self.assertEqual(res["chk_centrada"].arreglo, "centrar")
        # y con los ojos detrás, de espaldas
        detras = {lado: ((c[0], c[1], -c[2]), r) for lado, (c, r) in sueltos.items()}
        res = _por_clave(_datos(ojos={}, ojos_sueltos=detras, caja=torcida, simetria=0.0, plano=_plano(giro=8.0)))
        self.assertEqual((res["chk_orientacion"].estado, res["chk_orientacion"].valores), ("error", {"grados": 172}))

    def test_tumbada(self):
        # la cabeza de prueba (caja 17 x 22 x 23, como CAJA), girada +90° en X: boca abajo, más honda que alta y con los
        # ojos debajo del centro; -90°: boca arriba
        def tumbar(p, signo):  # alrededor del centro de CAJA
            return (p[0], -signo * (p[2] - 1.25) + 11.0, signo * (p[1] - 11.0) + 1.25)
        (x0, y0, z0), (x1, y1, z1) = CAJA
        for signo, grados in ((1, 100), (-1, 80)):
            esquinas = [tumbar(p, signo) for p in ((x0, y0, z0), (x1, y1, z1))]
            caja = tuple(tuple(f(a[k], b[k]) for k in range(3)) for f in (min, max) for a, b in [esquinas])
            ojos = {lado: (tumbar(c, signo), r) for lado, (c, r) in ojos_de(OJOS).items()}
            for datos in (_datos(caja=caja, ojos=ojos), _datos(caja=caja, ojos={}, ojos_sueltos=ojos)):
                res = _por_clave(datos)
                self.assertEqual(res["chk_orientacion"].estado, "error")
                self.assertAlmostEqual(res["chk_orientacion"].valores["grados"], grados, delta=2)
                self.assertTrue(comprobaciones.bloquea(list(res.values())))
        # recta, como siempre
        self.assertEqual(_por_clave(_datos())["chk_orientacion"].estado, "bien")
        # con los ojos bajos (una cartoon de cráneo grande y sin cuello) pero más alta que honda, tampoco
        bajos = ojos_de(((2.6, 7.0, 6.5), (-2.6, 7.0, 6.5)))
        self.assertEqual(_por_clave(_datos(ojos=bajos))["chk_orientacion"].estado, "bien")
        # ni más honda que alta (una coleta) con los ojos donde siempre
        honda = ((-8.5, 0.0, -20.0), (8.5, 22.0, 11.5))
        self.assertEqual(_por_clave(_datos(caja=honda, ojos=ojos_de(((2.6, 13.5, 6.5), (-2.6, 13.5, 6.5)))))
                         ["chk_orientacion"].estado, "bien")

    def test_cuerpo_y_otra_cabeza(self):
        for ojos in ({}, ojos_de(OJOS)):  # con los ojos reconocidos, también
            res = _por_clave(_datos(ojos=ojos, cuerpo=True, caja=((-30.0, -80.0, -10.0), (30.0, 22.0, 11.5))))
            self.assertEqual(res["chk_cuerpo"].estado, "error")
            self.assertTrue(comprobaciones.bloquea(list(res.values())))
        self.assertNotIn("chk_cuerpo", _por_clave(_datos(cuerpo=False)))
        res = _por_clave(_datos(otras_cabezas=["cabeza_LOD1"], nombre_cabeza="cabeza"))
        self.assertEqual(res["chk_otra_cabeza"].estado, "aviso")
        self.assertEqual(res["chk_otra_cabeza"].valores, {"cabeza": "cabeza", "lista": "cabeza_LOD1"})
        self.assertFalse(comprobaciones.bloquea(list(res.values())))
        # la que se usa no está en el centro: puede que la buena sea la otra
        res = _por_clave(_datos(otras_cabezas=["cabeza"], nombre_cabeza="copia", simetria=0.0,
                                plano=_plano(x=26.0)))
        self.assertEqual(res["chk_otra_cabeza"].estado, "error")

    def test_ojos_del_lado_por_su_plano(self):
        dx = 6.0
        caja = ((-8.5 + dx, 0.0, -9.0), (8.5 + dx, 22.0, 11.5))
        ojos = ojos_de(((2.6 + dx, 13.5, 6.5), (-2.6 + dx, 13.5, 6.5)))

        def caja_ojo(c):
            return (tuple(v - 1.0 for v in c), tuple(v + 1.0 for v in c))
        piezas = {"ojo_L": caja_ojo(ojos["L"][0]), "ojo_R": caja_ojo(ojos["R"][0])}
        res = _por_clave(_datos(caja=caja, ojos=ojos, piezas=piezas, simetria=0.0, plano=_plano(x=dx)))
        self.assertEqual(res["chk_medidas"].estado, "bien")
        cambiados = {"ojo_L": piezas["ojo_R"], "ojo_R": piezas["ojo_L"]}
        res = _por_clave(_datos(caja=caja, ojos=ojos, piezas=cambiados, simetria=0.0, plano=_plano(x=dx)))
        self.assertEqual(res["chk_medidas"].estado, "error")

    def test_orden(self):
        orden = comprobaciones.ORDEN_ARREGLOS
        # se centra congelada y con el pivote en el origen, antes de escalar (que escala desde el origen) y mucho
        # antes de reflejar
        self.assertEqual(orden[orden.index("pivote") + 1], "centrar")
        self.assertLess(orden.index("centrar"), orden.index("escala"))
        self.assertLess(orden.index("centrar"), orden.index("simetria"))


# --- «Arreglar todo» y el botón «Preparar cabeza» ----------------------------------------------------------------

def _resultado(clave, estado, arreglo=None, **valores):
    return comprobaciones.Resultado(clave, estado, valores, arreglo)


class Simetrizar(unittest.TestCase):
    """``reparar.simetrizar`` no deja caras con vértices fuera de la malla (con CABEZA_3D_DEMO girada -4° en Y, o
    CHICO_REALISTA 20° en Z, Maya se caía al escribirla)."""

    @staticmethod
    def _validar(m):
        n, nu = len(m.puntos), len(m.uvs)
        for c in m.caras:
            for v in c:
                assert 0 <= v < n, (v, n)
        for c in m.caras_uv or []:
            for u in c or []:
                assert 0 <= u < nu, (u, nu)

    def test_ngono_con_un_vertice_suyo(self):
        # un pentágono en el borde: su vértice de arriba (el 6) no lo usa ninguna otra cara
        puntos = [(0, 0, 0), (1, 0, 0), (2, 0, 0), (0, 1, 0), (1, 1, 0), (2, 1, 0), (1.5, 1.8, 0), (3, 0, 0),
                  (3, 1, 0)]
        caras = [[0, 1, 4, 3], [1, 2, 5, 6, 4], [2, 7, 8, 5]]
        uvs = [(p[0] / 3.0, p[1] / 2.0) for p in puntos]
        m = reparar.Malla(puntos, caras, uvs, [list(c) for c in caras])
        posiciones = {puntos[v] for v in caras[1]}
        reparar._triangular_ngons(m)
        self._validar(m)
        self.assertEqual(len(m.caras), 2 + 3)
        triangulos = [c for c in m.caras if len(c) == 3]
        self.assertEqual({m.puntos[v] for c in triangulos for v in c}, posiciones)
        for c, cu in zip(m.caras, m.caras_uv):  # cada vértice con su UV de antes
            self.assertEqual([(m.puntos[v][0] / 3.0, m.puntos[v][1] / 2.0) for v in c], [m.uvs[u] for u in cu])

    def test_cabeza_girada(self):
        cabeza = girar(cabeza_simetrica(), 2, 20.0)
        m = reparar.Malla(cabeza, caras(), [(0.0, 0.0)] * len(cabeza), caras())
        self._validar(reparar.simetrizar(m, 1.0))


class Guias(unittest.TestCase):
    """Los bordes de la boca, los párpados y el cuello, respecto al eje de la propia cabeza (P12)."""

    CAJA = ((-8.0, 0.0, -11.0), (8.0, 22.0, 12.0))
    OJOS = {"L": ((2.6, 15.0, 8.0), 1.2), "R": ((-2.6, 15.0, 8.0), 1.2)}

    @staticmethod
    def _bucle(cx, cy, cz, a, b, n=16, plano="xy"):
        if plano == "xy":
            return [(cx + a * math.cos(t), cy + b * math.sin(t), cz) for t in [2.0 * math.pi * i / n for i in range(n)]]
        return [(cx + a * math.cos(t), cy, cz + b * math.sin(t)) for t in [2.0 * math.pi * i / n for i in range(n)]]

    def _bucles(self):
        return [self._bucle(0.0, 6.0, 10.0, 2.0, 0.4),  # la boca
                self._bucle(2.6, 14.8, 9.0, 1.3, 0.6), self._bucle(-2.6, 14.8, 9.0, 1.3, 0.6),  # los párpados
                self._bucle(0.0, 0.5, -1.0, 3.0, 3.0, plano="xz")]  # el cuello

    def test_cabeza_movida_como_centrada(self):
        from facerig import guias_maya
        centrada = comprobaciones.reconocer_bordes(self._bucles(), self.CAJA, self.OJOS)
        self.assertEqual(centrada["indices"]["boca"], 0)
        self.assertEqual((centrada["indices"]["L"], centrada["indices"]["R"]), (1, 2))
        mover = guias_maya._mover_x
        for dx in (2.4, -0.8, 0.05):  # 0,15, 0,05 y 0,003 anchos
            bordes = guias_maya.reconocer_bordes(mover(self._bucles(), dx), mover(self.CAJA, dx),
                                                 mover(self.OJOS, dx), None, None)
            self.assertEqual(bordes["indices"], centrada["indices"])
            for clave in ("izq", "der", "arriba", "abajo"):
                for a, b in zip(bordes["boca"][clave], mover(centrada["boca"][clave], dx)):
                    self.assertAlmostEqual(a, b)
            self.assertAlmostEqual(bordes["parpados"]["R"]["centro"][0], -2.6 + dx)
        # respecto a X = 0 del mundo, con la cabeza movida 0,15 anchos, el párpado derecho se tomaba por la boca
        mundo = comprobaciones.reconocer_bordes(mover(self._bucles(), 2.4), mover(self.CAJA, 2.4),
                                                mover(self.OJOS, 2.4))
        self.assertEqual(mundo["indices"].get("boca"), 2)

    def test_lados_de_los_ojos(self):
        from facerig import guias_maya
        # con la cabeza lejos de X = 0, los dos ojos quedan al mismo lado: el izquierdo es el de más X
        lados = guias_maya.lados_ojos([("o1", (10.0, 15.0, 8.0), 1.2), ("o2", (15.2, 15.0, 8.0), 1.2)])
        self.assertEqual((lados["L"][0], lados["R"][0]), ("o2", "o1"))
        self.assertEqual(guias_maya.eje_cabeza({"L": ((15.2, 0, 0), 1), "R": ((10.0, 0, 0), 1)}, self.CAJA), 12.6)
        # uno solo: por el lado de X = 0 (como antes)
        self.assertEqual(list(guias_maya.lados_ojos([("o", (-2.6, 15.0, 8.0), 1.2)])), ["R"])


class ArreglarTodo(unittest.TestCase):

    def _controlador(self, revisiones):
        import shutil
        import tempfile
        from unittest import mock
        from facerig import api
        from facerig.ajustes import Ajustes
        carpeta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, carpeta, True)
        c = api.Controlador(Ajustes(carpeta))
        hechos = []
        cola = list(revisiones)

        def revisar(self_):
            return cola.pop(0) if len(cola) > 1 else cola[0]
        parches = [mock.patch.object(api.Controlador, "revisar", revisar),
                   mock.patch.object(api.Controlador, "arreglar", lambda self_, que: hechos.append(que))]
        for p in parches:
            p.start()
            self.addCleanup(p.stop)
        return c, hechos

    def test_bloqueos(self):
        from facerig import api
        res = [_resultado("chk_labios", "error", "labios"), _resultado("chk_cuerpo", "error", alto=90.0),
               _resultado("chk_centrada", "aviso", "centrar", x=3.0, grados=0.0)]
        self.assertEqual([r.clave for r in api.bloqueos(res)], ["chk_cuerpo"])

    def test_con_un_error_no_arregla_nada(self):
        # la cara mira hacia atrás: ni se centra ni se refleja (la estropearía)
        res = [_resultado("chk_orientacion", "error", grados=180),
               _resultado("chk_simetria", "aviso", "simetria", pct=40.0),
               _resultado("chk_pivote", "aviso", "pivote")]
        c, hechos = self._controlador([res])
        self.assertEqual(c.arreglar_todo(), [])
        self.assertEqual(hechos, [])

    def test_volver_a_reconocer_si_se_hace(self):
        res = [_resultado("chk_datos_viejos", "aviso", "reiniciar"), _resultado("chk_cuerpo", "error", alto=90.0)]
        c, hechos = self._controlador([res])
        c.arreglar_todo()
        self.assertEqual(hechos, ["reiniciar"])

    def test_sin_errores_como_siempre(self):
        antes = [_resultado("chk_pivote", "aviso", "pivote"),
                 _resultado("chk_centrada", "aviso", "centrar", x=3.0, grados=5.0)]
        c, hechos = self._controlador([antes, antes, antes, antes, antes, antes, []])
        self.assertEqual(c.arreglar_todo(), ["pivote", "centrar"])

    def test_centrar_vuelve_a_buscar_lo_de_dentro(self):
        # el saco de la boca de una cabeza ya preparada se buscó con ella fuera de X = 0 y no se encontró: tras
        # centrarla se olvida lo encontrado, para que la revisión siguiente lo busque con la cabeza en su sitio
        import shutil
        import tempfile
        from unittest import mock
        from facerig import api
        from facerig.ajustes import Ajustes
        carpeta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, carpeta, True)
        c = api.Controlador(Ajustes(carpeta))
        ojos = {"L": ((14.8, 18.5, 5.0), 1.5), "R": ((7.6, 18.5, 5.0), 1.5)}
        plano = {"normal": (1.0, 0.0, 0.0), "d": 11.2, "centro": (11.2, 11.0, 0.0)}  # X = 11,2
        centradas, cambios = [], []
        parches = [
            mock.patch.object(api.Controlador, "_cabeza", lambda self_: "cabeza"),
            mock.patch.object(api.Controlador, "mallas", lambda self_: {"cabeza": "cabeza", "ojo_L": "ojo_L",
                                                                         "ojo_R": "ojo_R"}),
            mock.patch.object(api.Controlador, "construido", lambda self_: False),
            mock.patch.object(api.Controlador, "_ojos", lambda self_, mallas: ojos),
            mock.patch.object(api.malla_maya, "es_malla", lambda m: True),
            mock.patch.object(api.malla_maya, "respaldo", lambda m: None),
            mock.patch.object(api.malla_maya, "puntos", lambda m: []),
            mock.patch.object(api.malla_maya, "leer_mundo", lambda m: mock.Mock(caras=[])),
            mock.patch.object(api.guias_maya, "existen", lambda: False),
            mock.patch.object(api.reparar, "plano_propio", lambda *a, **k: plano),
            mock.patch.object(api.reparar_maya, "centrar", lambda mallas, tr: centradas.append((mallas, tr))),
            mock.patch.object(api.escena, "cambiar", lambda **k: cambios.append(k)),
            mock.patch.object(api.cmds, "flushUndo", lambda: None, create=True)]
        for p in parches:
            p.start()
            self.addCleanup(p.stop)
        c.arreglar("centrar")
        self.assertEqual([m for m, _ in centradas], [["cabeza", "ojo_L", "ojo_R"]])
        R, t = centradas[0][1]
        self.assertAlmostEqual(t[0], -11.2, 6)
        self.assertIn({"interior": None}, cambios)


class PanelNormal(unittest.TestCase):
    """El botón «Preparar cabeza» (modo Normal) con un controlador falso."""

    def setUp(self):
        import os
        import shutil
        import tempfile
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6 import QtWidgets
        from falsos import ControladorFalso
        from facerig.ajustes import Ajustes
        from facerig.panel import PanelFaceRig
        self.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        self.carpeta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.carpeta, True)
        ajustes = Ajustes(self.carpeta)
        ajustes["modo"] = "sencillo"
        self.c = ControladorFalso(ajustes, os.path.join(self.carpeta, "poses.json"))
        self.p = PanelFaceRig(self.c)
        self.detectadas = 0
        detectar = self.c.detectar

        def contar():
            self.detectadas += 1
            return detectar()
        self.c.detectar = contar

    def _textos(self):
        from PySide6 import QtWidgets
        return [etiqueta.text() for etiqueta in self.p.findChildren(QtWidgets.QLabel)]

    def test_para_sin_arreglar_y_vuelve_a_reconocer(self):
        from facerig.i18n import t
        malos = [_resultado("chk_cuerpo", "error", alto=95.0), _resultado("chk_pivote", "aviso", "pivote")]
        self.c.revisar = lambda: malos
        self.p.boton_preparar.click()
        self.assertNotIn(("arreglar_todo",), self.c.llamadas)
        self.assertFalse(self.c.hay_guias())
        self.assertTrue(any(t("chk_cuerpo_error", alto=95.0) in x for x in self._textos()))
        self.assertEqual(self.detectadas, 1)
        # la vez siguiente se vuelven a reconocer las piezas (con la cabeza ya separada, por ejemplo)
        self.c.revisar = lambda: [_resultado("chk_pivote", "bien")]
        self.p.boton_preparar.click()
        self.assertEqual(self.detectadas, 2)
        self.assertTrue(self.c.hay_guias())

    def test_dice_que_la_ha_centrado(self):
        from facerig.i18n import t
        antes = [_resultado("chk_centrada", "aviso", "centrar", x=3.2, grados=5.0),
                 _resultado("chk_restos", "aviso", lista="pCube1")]
        despues = [_resultado("chk_centrada", "bien"), _resultado("chk_restos", "aviso", lista="pCube1")]
        revisiones = [antes, despues]
        self.c.revisar = lambda: revisiones.pop(0) if len(revisiones) > 1 else revisiones[0]
        self.p.boton_preparar.click()
        self.assertIn(("arreglar_todo",), self.c.llamadas)
        textos = self._textos()
        self.assertTrue(any(t("n_aviso_centrar", x=3.2, grados=5.0) in x for x in textos))
        self.assertTrue(any(t("chk_restos_aviso", lista="pCube1") in x for x in textos))
        self.assertFalse(any(t("n_aviso_simetria") in x for x in textos))

    def test_con_guias_y_sin_centrar_para_antes_de_colocarlas(self):
        from facerig.i18n import t
        self.c._guias = True  # guías de antes
        colocadas = []
        colocar = self.c.colocar_guias
        self.c.colocar_guias = lambda plantilla=None: colocadas.append(plantilla) or colocar(plantilla)
        self.p._pregunta = lambda *a, **k: True  # «¿Volver a colocarlas?»
        movida = [_resultado("chk_centrada", "aviso", "centrar", x=0.93, grados=0.0)]
        self.c.revisar = lambda: movida
        self.p.boton_preparar.click()
        self.assertNotIn(("arreglar_todo",), self.c.llamadas)
        self.assertEqual(colocadas, [])
        self.assertTrue(any(t("n_centrar_con_guias", x=0.93, grados=0.0) in x for x in self._textos()))
        # centrada, como siempre: se vuelven a colocar
        self.c.revisar = lambda: [_resultado("chk_centrada", "bien")]
        self.p.boton_preparar.click()
        self.assertEqual(len(colocadas), 1)


if __name__ == "__main__":
    unittest.main()
