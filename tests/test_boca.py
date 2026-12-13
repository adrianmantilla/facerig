"""La boca sin Maya: el hueco entre los dientes, la línea entre los labios cerca de él, cuándo valen las guías
de los labios, dónde van las de la boca sin su borde, la comisura en la silueta y el interior de la boca y las
cuencas que han perdido su etiqueta."""

import math
import unittest

import cara_malla
import sintetica
from facerig import comprobaciones, labios, plantillas, reparar

OJOS = cara_malla.ojos()
Y_OJOS = cara_malla.OJO[1]


def _cara(pliegues=()):
    """Cara cerrada (la piel pasa de un labio a otro) con pliegues horizontales ``(y, media anchura, hondo)``."""
    X0, X1, Y0, Y1, PASO = cara_malla.X0, cara_malla.X1, cara_malla.Y0, cara_malla.Y1, cara_malla.PASO
    nx, ny = int(round((X1 - X0) / PASO)) + 1, int(round((Y1 - Y0) / PASO)) + 1
    puntos = []
    for j in range(ny):
        for i in range(nx):
            x, y = X0 + i * PASO, Y0 + j * PASO
            z = sintetica.sobre(x, y)[2]
            for yp, media, hondo in pliegues:
                if abs(x) < media:
                    z -= hondo * (1.0 - (x / media) ** 2) * math.exp(-((y - yp) / 0.18) ** 2)
            puntos.append((x, y, z))
    caras = []
    for j in range(ny - 1):
        for i in range(nx - 1):
            cx, cy = X0 + (i + 0.5) * PASO, Y0 + (j + 0.5) * PASO
            ox = cara_malla.OJO[0] * (1 if cx > 0 else -1)
            if (cx - ox) ** 2 + ((cy - cara_malla.OJO[1]) / 0.45) ** 2 < 1.0:
                continue
            a = j * nx + i
            caras.append([a, a + 1, a + nx + 1, a + nx])
    return reparar.Malla(puntos, caras)


def _dientes(y_hueco, z_delante=9.0):
    """Arcadas de puntos: incisivos de arriba hasta 0,05 por encima de ``y_hueco`` y de abajo hasta 0,05 por debajo.
    La de abajo lleva detrás una encía más alta que los incisivos y muelas más altas a los lados (no cuentan)."""
    sup, inf = [], []
    for k in range(-15, 16):
        x = 0.1 * k
        z = z_delante - 0.6 * x * x
        for t in range(6):
            sup.append((x, y_hueco + 0.05 + 0.2 * t, z))
            inf.append((x, y_hueco - 0.05 - 0.2 * t, z - 0.05))
    inf += [(0.1 * k, y_hueco + 0.3, z_delante - 1.0) for k in range(-3, 4)]   # encía de detrás
    inf += [(s * 1.5, y_hueco + 0.4, z_delante - 1.4) for s in (-1, 1)]       # muelas
    return sup, inf


def _guias(y, media=2.4):
    pos = dict(sintetica.guias())
    pos["C_labio_sup"] = (0.0, y + 0.3, sintetica.sobre(0.0, y + 0.3)[2])
    pos["C_labio_inf"] = (0.0, y - 0.3, sintetica.sobre(0.0, y - 0.3)[2])
    pos["L_comisura"] = (media, y, sintetica.sobre(media, y)[2])
    pos["R_comisura"] = (-media, y, pos["L_comisura"][2])
    return pos


def _con_saco():
    """Cara con la boca abierta y su saco (``saco_boca``): ``(malla, caras del saco, borde de la boca)``."""
    m = cara_malla.cara()
    _, ciclos, ind = reparar.reconocer(m, OJOS)
    n = len(m.caras)
    reparar.saco_boca(m, ciclos[ind["boca"]], Y_OJOS - cara_malla.Y_BOCA)
    return m, set(range(n, len(m.caras))), ciclos[ind["boca"]]


def _juntar(m, a, b):
    """Junta el vértice ``b`` con ``a`` (como al soldar vértices): las caras que los tienen a los dos pierden uno."""
    caras = []
    for c in m.caras:
        c = [a if v == b else v for v in c]
        c = [v for k, v in enumerate(c) if v != c[k - 1]]
        caras.append(c)
    m.caras = caras


class Dientes(unittest.TestCase):
    def test_hueco_entre_los_incisivos(self):
        sup, inf = _dientes(8.0)
        self.assertAlmostEqual(labios.hueco_incisivos(sup, inf), 8.0, delta=0.01)
        # arcadas cambiadas, una sola o vacías: no se sabe
        self.assertIsNone(labios.hueco_incisivos(inf, sup))
        self.assertIsNone(labios.hueco_incisivos(sup + inf, sup + inf))
        self.assertIsNone(labios.hueco_incisivos(sup, []))


class Linea(unittest.TestCase):
    # los labios en y = 7.3 y otro pliegue bajo la nariz, en 9.0: sin dientes gana el de debajo de la nariz (está
    # más cerca de donde suele estar la boca); con dientes, el que está a su altura
    PLIEGUES = ((7.3, 2.4, 0.25), (9.0, 2.0, 0.25))

    def test_el_pliegue_mas_cercano_a_los_dientes(self):
        m = _cara(self.PLIEGUES)
        self.assertAlmostEqual(labios.buscar_linea(m, OJOS).y_centro, 9.0, delta=0.1)
        linea = labios.buscar_linea(m, OJOS, y_dientes=7.4)
        self.assertAlmostEqual(linea.y_centro, 7.3, delta=0.1)
        self.assertGreater(linea.media, 1.5)

    def test_sin_pliegue_a_la_altura_de_los_dientes(self):
        linea = labios.buscar_linea(_cara(), OJOS, y_dientes=8.0)
        self.assertEqual(linea.y_centro, 8.0)
        self.assertAlmostEqual(linea.media, labios.MEDIA_BOCA * (Y_OJOS - 8.0))
        self.assertIsNone(labios.buscar_linea(_cara(), OJOS))

    def test_guias_en_la_muesca_y_a_la_altura_de_los_dientes(self):
        m = _cara(self.PLIEGUES)
        D = Y_OJOS - 7.3
        self.assertTrue(labios.linea_valida(m, labios.Linea(7.3, 2.4, 7.3, 0.0), D))
        self.assertTrue(labios.linea_valida(m, labios.Linea(7.3, 2.4, 7.3, 0.0), D, y_dientes=7.4))
        # en el otro pliegue: en una muesca, pero lejos de los dientes
        self.assertTrue(labios.linea_valida(m, labios.Linea(9.0, 2.4, 9.0, 0.0), Y_OJOS - 9.0))
        self.assertFalse(labios.linea_valida(m, labios.Linea(9.0, 2.4, 9.0, 0.0), Y_OJOS - 9.0, y_dientes=7.4))
        # en la piel lisa entre los dos pliegues: no es la boca
        self.assertFalse(labios.linea_valida(m, labios.Linea(8.15, 2.4, 8.15, 0.0), Y_OJOS - 8.15))

    def test_separar_con_guias_malas_corta_junto_a_los_dientes(self):
        m = _cara(self.PLIEGUES)
        cortados = labios.separar_labios(m, _guias(9.0), OJOS, y_dientes=7.4)
        self.assertGreater(cortados, 10)
        boca = reparar.reconocer(m, OJOS)[0]["boca"]
        self.assertAlmostEqual((boca["arriba"][1] + boca["abajo"][1]) / 2.0, 7.3, delta=0.15)
        # con las guías buenas, por ellas
        m = _cara(self.PLIEGUES)
        self.assertGreater(labios.separar_labios(m, _guias(7.3), OJOS, y_dientes=7.4), 10)
        boca = reparar.reconocer(m, OJOS)[0]["boca"]
        self.assertAlmostEqual((boca["arriba"][1] + boca["abajo"][1]) / 2.0, 7.3, delta=0.15)

    def test_sin_dientes_las_guias_en_labios_lisos(self):
        # sin muesca entre los labios y con un pliegue en la barbilla: se corta por las guías, no por la barbilla
        for pliegues in (((6.0, 2.4, 0.25),), ()):
            m = _cara(pliegues)
            self.assertGreater(labios.separar_labios(m, _guias(8.5), OJOS), 10)
            boca = reparar.reconocer(m, OJOS)[0]["boca"]
            self.assertAlmostEqual((boca["arriba"][1] + boca["abajo"][1]) / 2.0, 8.5, delta=0.15)


class Comisura(unittest.TestCase):
    BORDE = ([(2.4 * math.cos(math.pi * k / 24), 8.5 + 0.15 * math.sin(math.pi * k / 24), 8.6) for k in range(48)])

    def test_esquina_de_la_silueta(self):
        # de frente, la boca abierta solo llega a 2.0: el borde sigue 0.4 más allá metido detrás de la piel
        def frente(x, y):
            return None if abs(x) < 2.0 else 9.0
        x, y, z = labios.comisura(self.BORDE, 5.0, frente)
        self.assertAlmostEqual(x, 2.0, delta=0.06)
        self.assertAlmostEqual(y, 8.5, delta=0.05)
        self.assertEqual(z, 9.0)  # en la piel que se ve, no en el borde

    def test_sin_hueco_de_frente_el_extremo_del_borde(self):
        x, y, z = labios.comisura(self.BORDE, 5.0, lambda x, y: 9.0)
        self.assertAlmostEqual(x, 2.4)
        self.assertEqual(z, 9.0)
        # lo que se ve queda demasiado lejos del borde: no es su piel
        self.assertEqual(labios.comisura(self.BORDE, 5.0, lambda x, y: 20.0)[2], 8.6)

    def test_con_una_d_absurda_pocos_rayos(self):
        rayos = []

        def frente(x, y):
            rayos.append(x)
            return None if abs(x) < 2.0 else 9.0
        x, _, _ = labios.comisura(self.BORDE, 1e-3, frente)  # la D mínima de guias_maya
        self.assertAlmostEqual(x, 2.0, delta=0.01)
        self.assertLess(len(rayos), 1000)


class Guias(unittest.TestCase):
    def test_sin_borde_la_boca_donde_se_encontro_la_linea(self):
        rasgos = sintetica.rasgos()
        rasgos["boca"] = None  # labios unidos
        rasgos["y_boca"] = 7.9
        pos, exactas = plantillas.estimar(rasgos)
        self.assertAlmostEqual((pos["C_labio_sup"][1] + pos["C_labio_inf"][1]) / 2.0, 7.9)
        self.assertAlmostEqual(pos["L_comisura"][1], 7.9)
        self.assertNotIn("L_comisura", exactas)
        # sin ella, por proporciones (como antes)
        del rasgos["y_boca"]
        pos, _ = plantillas.estimar(rasgos)
        self.assertAlmostEqual(pos["L_comisura"][1], 13.5 - plantillas.PLANTILLAS["realista"]["D_cabeza"] * 22.0)


class Rayos(unittest.TestCase):
    def test_cortes_en_orden(self):
        m = reparar.Malla([(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (0, 0, -1), (1, 0, -1), (1, 1, -1), (0, 1, -1)],
                          [[0, 1, 2, 3], [4, 5, 6, 7]])
        r = reparar.Rayos(m)
        cortes = r.cortes((0.2, 0.3, 5.0), (0.0, 0.0, -1.0))
        self.assertEqual([f for _, f in cortes], [0, 1])
        self.assertAlmostEqual(cortes[0][0], 5.0)
        self.assertAlmostEqual(cortes[1][0], 6.0)
        self.assertEqual(r.primero((0.2, 0.3, 5.0), (0.0, 0.0, -1.0))[1], 0)
        self.assertEqual(r.primero((0.2, 0.3, 5.0), (0.0, 0.0, -1.0), excluir=(0,))[1], 1)
        self.assertIsNone(r.primero((0.2, 0.3, 5.0), (0.0, 0.0, -1.0), largo=4.0))
        self.assertEqual(r.cortes((3.0, 0.3, 5.0), (0.0, 0.0, -1.0)), [])

    def test_malla_plana(self):
        # sin volumen: la rejilla no se hace de celdas diminutas (antes no acababa)
        n = 40
        m = reparar.Malla([(i, j, 0.0) for j in range(n + 1) for i in range(n + 1)],
                          [[j * (n + 1) + i, j * (n + 1) + i + 1, (j + 1) * (n + 1) + i + 1, (j + 1) * (n + 1) + i]
                           for j in range(n) for i in range(n)])
        r = reparar.Rayos(m)
        self.assertLessEqual(max(r.n), reparar.MAX_CELDAS)
        self.assertAlmostEqual(r.primero((10.5, 20.5, 3.0), (0.0, 0.0, -1.0))[0], 3.0)

    def test_rangos(self):
        self.assertEqual(reparar.rangos([9, 3, 4, 5]), [[3, 5], [9, 9]])
        self.assertEqual(reparar.de_rangos(reparar.rangos([9, 3, 4, 5])), [3, 4, 5, 9])
        self.assertEqual(reparar.de_rangos(None), [])


class Interior(unittest.TestCase):
    def test_saco_de_facerig_sin_etiquetas(self):
        m, saco, borde = _con_saco()
        m.etiquetas = [None] * len(m.caras)
        self.assertNotIn("boca", reparar.reconocer(m, OJOS)[2])  # el saco cierra la boca
        hallados = reparar.saco_de_facerig(m)
        self.assertEqual(len(hallados), 1)
        self.assertEqual(hallados[0][0], saco)
        self.assertEqual(hallados[0][1], set(borde))
        hechas = reparar.reconocer_interior(m, OJOS, cara_malla.Y_BOCA)
        self.assertEqual(hechas, {reparar.BOCA: saco})
        _, ciclos, ind = reparar.reconocer(m, OJOS)
        self.assertEqual(sorted(ciclos[ind["boca"]]), sorted(borde))
        # con lo que ya tiene etiqueta no hace nada
        self.assertEqual(reparar.reconocer_interior(m, OJOS, cara_malla.Y_BOCA), {})

    def test_saco_con_vertices_soldados(self):
        # como en una cabeza en la que, después, se soldaron vértices del borde de los labios
        m, saco, borde = _con_saco()
        m.etiquetas = [None] * len(m.caras)
        _juntar(m, borde[3], borde[4])
        _juntar(m, borde[20], borde[21])
        hallados = reparar.saco_de_facerig(m)
        self.assertEqual(len(hallados), 1)
        self.assertEqual(hallados[0][0], saco)

    def test_saco_en_otro_sitio_no_vale(self):
        # un saco de FaceRig lejos de los dientes (cosido a un corte falso) no es la boca
        m, saco, _ = _con_saco()
        m.etiquetas = [None] * len(m.caras)
        self.assertEqual(reparar.reconocer_interior(m, OJOS, cara_malla.Y_BOCA - 2.0), {})

    def test_cuencas_de_facerig_sin_etiquetas(self):
        m = cara_malla.cara()
        _, ciclos, ind = reparar.reconocer(m, OJOS)
        hechas = {}
        for lado, (c, r) in sorted(OJOS.items()):
            n = len(m.caras)
            reparar.cuenca(m, ciclos[ind[lado]], c, r)
            hechas[lado] = set(range(n, len(m.caras)))
        m.etiquetas = [None] * len(m.caras)
        self.assertEqual(reparar.cuencas_de_facerig(m, OJOS), hechas)
        self.assertEqual(reparar.reconocer_interior(m, OJOS), {reparar.CUENCA: hechas["L"] | hechas["R"]})

    def test_cavidad_modelada(self):
        # un interior de la boca que no es de FaceRig (todo triángulos): se reconoce como cavidad
        m, saco, borde = _con_saco()
        caras, cavidad = [], set()
        for f, c in enumerate(m.caras):
            partes = [[c[0], c[1], c[2]], [c[0], c[2], c[3]]] if f in saco and len(c) == 4 else [c]
            if f in saco:
                cavidad.update(range(len(caras), len(caras) + len(partes)))
            caras += partes
        m = reparar.Malla(m.puntos, caras)
        self.assertEqual(reparar.saco_de_facerig(m), [])
        hallada = reparar.saco_existente(m, cara_malla.Y_BOCA, Y_OJOS - cara_malla.Y_BOCA)
        self.assertIsNotNone(hallada)
        self.assertTrue(cavidad <= hallada)
        self.assertLess(len(hallada - cavidad), 0.05 * len(cavidad))
        self.assertEqual(len(reparar.bordes_nuevos(m, hallada)), 1)
        # con la boca cerrada no hay cavidad
        self.assertIsNone(reparar.saco_existente(cara_malla.cara(boca="cerrada"), cara_malla.Y_BOCA, 5.0))


class Bordes(unittest.TestCase):
    def _bucle(self, y, media, n=12, alto=0.1):
        return [(media * math.cos(2 * math.pi * k / n), y + alto * math.sin(2 * math.pi * k / n),
                 sintetica.sobre(media * math.cos(2 * math.pi * k / n), y)[2]) for k in range(n)]

    def test_la_boca_es_la_que_esta_a_la_altura_de_los_dientes(self):
        m = cara_malla.cara(boca="cerrada")
        caja, pts = m.caja(), m.puntos
        falsa, buena = self._bucle(6.0, 2.5), self._bucle(8.5, 1.0)
        sin = comprobaciones.reconocer_bordes([falsa, buena], caja, OJOS, pts)
        self.assertEqual(sin["indices"]["boca"], 0)  # la más ancha
        con = comprobaciones.reconocer_bordes([falsa, buena], caja, OJOS, pts, y_dientes=8.5)
        self.assertEqual(con["indices"]["boca"], 1)

    def test_un_desgarro_lejos_de_los_dientes_no_es_la_boca(self):
        m = cara_malla.cara(boca="cerrada")
        desgarro = self._bucle(6.0, 0.4, n=10)
        sin = comprobaciones.reconocer_bordes([desgarro], m.caja(), OJOS, m.puntos)
        self.assertEqual(sin["indices"].get("boca"), 0)
        con = comprobaciones.reconocer_bordes([desgarro], m.caja(), OJOS, m.puntos, y_dientes=8.5)
        self.assertIsNone(con["boca"])
        self.assertEqual(con["indices"]["agujeros"], [0])

    def test_lo_que_esta_a_la_altura_de_los_dientes_no_se_tapa(self):
        m = cara_malla.cara(boca="cerrada")
        boca, cerca = self._bucle(8.5, 2.4), self._bucle(8.2, 0.3, n=9, alto=0.05)
        r = comprobaciones.reconocer_bordes([boca, cerca], m.caja(), OJOS, m.puntos, y_dientes=8.5)
        self.assertEqual(r["indices"]["boca"], 0)
        self.assertEqual(r["indices"]["protegidos"], [1])
        self.assertEqual(r["agujeros"], [])
        # sin dientes, es un agujero más
        r = comprobaciones.reconocer_bordes([boca, cerca], m.caja(), OJOS, m.puntos)
        self.assertEqual(r["indices"]["agujeros"], [1])

    def test_un_agujerito_entre_los_labios_se_tapa_antes_de_separarlos(self):
        # con los labios unidos, una cara que falta en la línea de la boca, junto a los dientes: si no se tapa,
        # «Separar labios» corta por su lado (no corta por los bordes) y se queda abierta junto a la boca
        m = cara_malla.cara(boca="cerrada", pliegue=0.25)
        P = m.puntos
        m.quitar_caras([min(range(len(m.caras)), key=lambda f: sum(
            abs(P[v][0]) + abs(P[v][1] - cara_malla.Y_BOCA) for v in m.caras[f]))])
        _, ciclos, ind = reparar.reconocer(m, OJOS, cara_malla.Y_BOCA)
        self.assertEqual([len(ciclos[i]) for i in ind["agujeros"]], [4])
        self.assertEqual(ind["protegidos"], [])
        self.assertEqual(reparar.arreglar_agujeros(m, OJOS, y_dientes=cara_malla.Y_BOCA)[1], 1)
        self.assertGreater(labios.separar_labios(m, None, OJOS, cara_malla.Y_BOCA), 10)
        _, ciclos, ind = reparar.reconocer(m, OJOS, cara_malla.Y_BOCA)
        self.assertIn("boca", ind)
        self.assertEqual((ind["agujeros"], ind["protegidos"]), ([], []))

    def test_aviso_si_la_boca_no_esta_a_la_altura_de_los_dientes(self):
        datos = {"es_malla": True, "caras": 8000, "ngons": 0, "historial": False, "congelada": True,
                 "pivote_origen": True, "caja": sintetica.caja(), "simetria": 1.0, "boca_interior": True,
                 "bordes": {"boca": {"hueco": 0.3, "arriba": (0, 8.65, 9), "abajo": (0, 8.35, 9)}},
                 "ojos": sintetica.rasgos()["ojos"]}
        for y, aviso in ((8.5, False), (None, False), (7.5, True)):
            datos["y_dientes"] = y
            claves = {r.clave for r in comprobaciones.revisar(datos) if r.estado != comprobaciones.BIEN}
            self.assertEqual("chk_boca_dientes" in claves, aviso)


if __name__ == "__main__":
    unittest.main()
