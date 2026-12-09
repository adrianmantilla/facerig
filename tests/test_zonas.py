"""Zonas por la piel, pesos y formas con ellas, separar labios y autocomprobación (sin Maya)."""

import math
import unittest

import cara_malla
from facerig import autocomprobar, comprobaciones, formas, labios, pesos, plantillas, reparar, zonas


def _labio(m, mapa, lado, D, x_max=0.6):
    """Vértices de la piel de un labio (``lado``: "sup" o "inf") cerca del borde y lejos de las comisuras."""
    cx = mapa.media_boca()
    salida = []
    for i, p in enumerate(m.puntos):
        d, s = mapa.borde_boca(i), mapa.lado_boca(i)
        if d is None or s is None or d > 0.1 * D or abs(p[0]) > x_max * cx:
            continue
        if (s > 0) == (lado == "inf"):
            salida.append(i)
    return salida


class Mapa(unittest.TestCase):
    def test_boca_y_ojos(self):
        m = cara_malla.cara()
        mapa = zonas.Mapa(m, cara_malla.ojos())
        self.assertTrue(mapa.boca)
        self.assertEqual(sorted(mapa.ojos), ["L", "R"])
        arriba, abajo, (e0, e1) = mapa.boca
        self.assertGreater(min(m.puntos[v][1] for v in arriba), max(m.puntos[v][1] for v in abajo))
        self.assertAlmostEqual(mapa.media_boca(), 2.5, places=6)
        self.assertAlmostEqual(mapa.hueco(0.0), 0.3, places=6)
        self.assertAlmostEqual(mapa.y_linea(0.0), cara_malla.Y_BOCA, places=6)
        self.assertLess(mapa.hueco(2.4), 0.05)
        # por la piel, un vértice de encima de la boca es del labio de arriba y uno de debajo, del de abajo
        v_sup = min(range(len(m.puntos)), key=lambda i: math.dist(m.puntos[i], (0.0, 8.9, 8.0)))
        v_inf = min(range(len(m.puntos)), key=lambda i: math.dist(m.puntos[i], (0.0, 8.1, 8.0)))
        self.assertLess(mapa.lado_boca(v_sup), 0.0)
        self.assertGreater(mapa.lado_boca(v_inf), 0.0)
        self.assertLess(mapa.t_boca(v_sup), 0.5)
        self.assertGreater(mapa.t_boca(v_inf), 0.5)
        # la pareja de un vértice del labio de arriba está en el de abajo, enfrente
        j = mapa.pareja_labio(v_sup)
        self.assertGreater(mapa.lado_boca(j), 0.0)
        self.assertLess(abs(m.puntos[j][0] - m.puntos[v_sup][0]), 0.3)

    def test_parpados(self):
        m = cara_malla.cara()
        mapa = zonas.Mapa(m, cara_malla.ojos())
        arriba, abajo, _ = mapa.ojos["L"]
        encima = min(range(len(m.puntos)), key=lambda i: math.dist(m.puntos[i][:2], (2.8, 14.2)))
        debajo = min(range(len(m.puntos)), key=lambda i: math.dist(m.puntos[i][:2], (2.8, 12.8)))
        self.assertGreater(mapa.lado_ojo("L", encima), 0.0)
        self.assertLess(mapa.lado_ojo("L", debajo), 0.0)
        self.assertIsNone(mapa.lado_ojo("X", encima))

    def test_sin_borde_de_boca(self):
        m = cara_malla.cara(boca="cerrada")
        mapa = zonas.Mapa(m, cara_malla.ojos())
        self.assertIsNone(mapa.boca)
        self.assertIsNone(mapa.lado_boca(0))
        self.assertIsNone(mapa.y_linea(0.0))


class Pesos(unittest.TestCase):
    def _comprobar(self, curva):
        m = cara_malla.cara(curva=curva)
        pos = cara_malla.guias(curva)
        med = plantillas.medidas(pos)
        mapa = zonas.Mapa(m, cara_malla.ojos())
        lados = zonas.Lados(m.puntos, pos, med, mapa)
        tabla = pesos.calcular(m.puntos, pos, lados=lados)
        mand = tabla[pesos.MANDIBULA]
        D = med["D"]
        sup, inf = _labio(m, mapa, "sup", D, 0.8), _labio(m, mapa, "inf", D, 0.8)
        self.assertTrue(sup and inf)
        self.assertLess(max(mand[i] for i in sup), 0.05)
        self.assertGreater(min(mand[i] for i in inf if abs(m.puntos[i][0]) < 0.6 * 2.5), 0.9)
        for k, valores in tabla.items():
            self.assertTrue(all(-1e-9 <= v <= 1.0 + 1e-9 for v in valores), k)
        for i in range(len(m.puntos)):
            self.assertAlmostEqual(sum(t[i] for t in tabla.values()), 1.0, places=6)
        return m, pos, med, mand, sup, inf

    def test_boca_recta(self):
        self._comprobar(0.0)

    def test_boca_curvada_por_la_piel(self):
        """Con las comisuras altas, la línea recta de la boca deja el labio de abajo (cerca de las comisuras)
        por encima: sin las zonas no iría con la mandíbula. Con ellas, sí."""
        m, pos, med, mand, sup, inf = self._comprobar(0.15)
        altos = [i for i in inf if m.puntos[i][1] > med["y_boca"] + 0.1]
        self.assertTrue(altos)
        viejos = [pesos.peso_mandibula(m.puntos[i], pos, med) for i in altos]
        self.assertLess(min(viejos), 0.2)
        # junto a la comisura el peso se suaviza por la piel (también el borde de abajo, desde 0,6 medias bocas):
        # baja algo hacia la comisura, sin saltos
        cx = zonas.Mapa(m, cara_malla.ojos()).media_boca()
        self.assertGreater(min(mand[i] for i in altos if abs(m.puntos[i][0]) < 0.75 * cx), 0.9)
        self.assertGreater(min(mand[i] for i in altos), 0.7)

    def test_parpados_por_la_piel(self):
        m = cara_malla.cara()
        pos = cara_malla.guias()
        med = plantillas.medidas(pos)
        lados = zonas.Lados(m.puntos, pos, med, zonas.Mapa(m, cara_malla.ojos()))
        tabla = pesos.calcular(m.puntos, pos, lados=lados)
        mapa = lados.mapa
        arriba, abajo, _ = mapa.ojos["L"]
        self.assertGreater(min(tabla[pesos.parpado("L", "sup")][v] for v in arriba
                               if abs(m.puntos[v][0] - 2.8) < 0.5), 0.7)
        self.assertLess(max(tabla[pesos.parpado("L", "sup")][v] for v in abajo), 0.3)

    def test_sin_mapa_linea_curva_de_las_guias(self):
        m = cara_malla.cara(curva=0.15)
        pos = cara_malla.guias(0.15)
        med = plantillas.medidas(pos)
        lados = zonas.Lados(m.puntos, pos, med)  # sin mapa: parábola por el centro y las comisuras
        self.assertAlmostEqual(lados.linea(0.0), med["y_boca"], places=6)
        self.assertAlmostEqual(lados.linea(2.4), pos["L_comisura"][1], places=6)


class Formas(unittest.TestCase):
    def _zonas(self, hueco=0.3):
        m = cara_malla.cara(hueco=hueco)
        pos = cara_malla.guias()
        med = plantillas.medidas(pos)
        med["hueco"] = hueco
        mapa = zonas.Mapa(m, cara_malla.ojos())
        lados = zonas.Lados(m.puntos, pos, med, mapa)
        tabla = pesos.calcular(m.puntos, pos, lados=lados)
        return m, pos, med, mapa, formas.Zonas(lados, tabla[pesos.MANDIBULA])

    def test_cerrar_labios_se_tocan_en_toda_la_boca(self):
        m, pos, med, mapa, z = self._zonas()
        indices, deltas = formas.generar("cerrar_labios", m.puntos, pos, med=med, zonas=z)
        d = dict(zip(indices, deltas))
        arriba, abajo, _ = mapa.boca
        for v in arriba:
            x = m.puntos[v][0]
            w = min(abajo, key=lambda u: abs(m.puntos[u][0] - x))
            ya = m.puntos[v][1] + d.get(v, (0, 0, 0))[1]
            yb = m.puntos[w][1] + d.get(w, (0, 0, 0))[1]
            self.assertAlmostEqual(ya, yb, delta=1e-6)

    def test_mascaras_por_labio(self):
        m, pos, med, mapa, z = self._zonas()
        D = med["D"]
        sup, inf = _labio(m, mapa, "sup", D), _labio(m, mapa, "inf", D)
        indices, _ = formas.generar("labio_sup_arriba", m.puntos, pos, med=med, zonas=z)
        movidos = set(indices)
        self.assertTrue(movidos & set(sup))
        self.assertFalse(movidos & set(inf))
        indices, _ = formas.generar("labio_inf_abajo", m.puntos, pos, med=med, zonas=z)
        self.assertFalse(set(indices) & set(sup))

    def test_pegar_labios_con_pareja(self):
        m, pos, med, mapa, z = self._zonas()
        indices, deltas = formas.pegar_labios(m.puntos, pos, med, 1, zonas=z)
        self.assertTrue(indices)
        d = dict(zip(indices, deltas))
        arriba, abajo, _ = mapa.boca
        centro_sup = min(arriba, key=lambda v: abs(m.puntos[v][0]))
        centro_inf = min(abajo, key=lambda v: abs(m.puntos[v][0]))
        self.assertLess(d[centro_sup][1], 0.0)   # el de arriba baja
        self.assertGreater(d[centro_inf][1], 0.0)  # el de abajo sube (antes del giro de la mandíbula)

    def test_apertura_suelta(self):
        pos = cara_malla.guias()
        med = plantillas.medidas(pos)
        self.assertIsNone(formas.apertura_suelta(pos, dict(med, hueco=0.0)))
        poco = formas.apertura_suelta(pos, dict(med, hueco=0.2))
        mucho = formas.apertura_suelta(pos, dict(med, hueco=0.6))
        self.assertLess(poco, mucho)
        self.assertTrue(0.05 <= poco <= 1.0)
        self.assertEqual(formas.apertura_suelta(pos, dict(med, hueco=100.0)), 1.0)


class Labios(unittest.TestCase):
    def test_separar_con_guias(self):
        # sin dientes las guías valen aunque los labios no tengan muesca (con dientes, ver test_boca)
        self.assertGreater(labios.separar_labios(cara_malla.cara(boca="cerrada"), cara_malla.guias(),
                                                 cara_malla.ojos()), 10)
        m = cara_malla.cara(boca="cerrada", pliegue=0.25)
        ojos = cara_malla.ojos()
        self.assertNotIn("boca", reparar.reconocer(m, ojos)[2])
        cortados = labios.separar_labios(m, cara_malla.guias(), ojos)
        self.assertGreater(cortados, 10)
        mapa = zonas.Mapa(m, ojos)
        self.assertTrue(mapa.boca)
        arriba, abajo, (e0, e1) = mapa.boca
        self.assertEqual(len(arriba), cortados)
        self.assertEqual(len(abajo), cortados)
        self.assertGreater(mapa.hueco(0.0), 0.0)
        self.assertAlmostEqual(abs(m.puntos[e0][0]), 2.5, delta=0.3)
        self.assertAlmostEqual(mapa.y_linea(0.0), cara_malla.Y_BOCA, delta=0.15)
        self.assertEqual(reparar.no_manifold(m), [])

    def test_buscar_el_pliegue_sin_guias(self):
        m = cara_malla.cara(boca="cerrada", pliegue=0.25)
        linea = labios.buscar_linea(m, cara_malla.ojos())
        self.assertIsNotNone(linea)
        self.assertAlmostEqual(linea.y_centro, cara_malla.Y_BOCA, delta=0.2)
        self.assertGreater(linea.media, 1.0)
        self.assertGreater(labios.separar_labios(m, None, cara_malla.ojos()), 5)
        # sin pliegue no se adivina
        self.assertIsNone(labios.buscar_linea(cara_malla.cara(boca="cerrada"), cara_malla.ojos()))
        self.assertEqual(labios.separar_labios(cara_malla.cara(boca="cerrada"), None, cara_malla.ojos()), 0)

    def test_revisar_avisa_y_la_boca_tiene_que_estar_delante(self):
        m = cara_malla.cara()
        ojos = cara_malla.ojos()
        self.assertIn("boca", reparar.reconocer(m, ojos)[2])
        # un agujero dentro de la cabeza, a la altura de la boca, no es la boca
        ciclos = reparar.ciclos_borde(m)
        listas = [[m.puntos[v] for v in c] for c in ciclos]
        boca = max((lst for lst in listas if abs(sum(p[1] for p in lst) / len(lst) - 8.5) < 0.5), key=len)
        hundida = [(x, y, z - 6.0) for x, y, z in boca]
        r = comprobaciones.reconocer_bordes([hundida] + [lst for lst in listas if lst is not boca], m.caja(), ojos,
                                            m.puntos)
        self.assertIsNone(r["boca"])


class Ojos(unittest.TestCase):
    def test_ojos_abiertos_no_se_tocan(self):
        m = cara_malla.cara()
        for centro, radio in cara_malla.ojos().values():
            self.assertEqual(reparar.tapa_ojo(m, centro, radio), set())
        self.assertEqual(reparar.abrir_ojos(m, cara_malla.ojos()), {})

    def test_piel_sobre_el_ojo_se_quita(self):
        m = cara_malla.cara(ojos_tapados=True)
        ojos = cara_malla.ojos()
        _, _, indices = reparar.reconocer(m, ojos)
        self.assertNotIn("L", indices)
        datos = {"es_malla": True, "caja": m.caja(), "ojos": ojos,
                 "ojos_tapados": {lado: len(reparar.tapa_ojo(m, c, r)) for lado, (c, r) in ojos.items()}}
        res = {r.clave: r for r in comprobaciones.revisar(datos)}
        self.assertEqual(res["chk_ojos_tapados"].arreglo, "abrir_ojos")
        hechas = reparar.abrir_ojos(m, ojos)
        self.assertEqual(set(hechas), {"L", "R"})
        _, ciclos, indices = reparar.reconocer(m, ojos)
        for lado in ("L", "R"):
            self.assertIn(lado, indices)
            (cx, cy, _), _ = ojos[lado]
            self.assertTrue(comprobaciones._rodea([m.puntos[v] for v in ciclos[indices[lado]]], cx, cy))
        self.assertLess(comprobaciones.ORDEN_ARREGLOS.index("abrir_ojos"), comprobaciones.ORDEN_ARREGLOS.index("agujeros"))

    def test_parpado_es_el_borde_que_rodea_el_ojo(self):
        # una raja en el pliegue del párpado, más ancha que el ojo: no es el borde del párpado
        m = cara_malla.cara()
        ox, oy = cara_malla.OJO
        def centro(c):
            return [sum(m.puntos[v][k] for v in c) / len(c) for k in range(2)]
        raja = [f for f, c in enumerate(m.caras)  # una fila de caras por encima del hueco, sin tocarlo
                if abs(centro(c)[1] - (oy + 0.875)) < 0.01 and abs(abs(centro(c)[0]) - ox) < 1.4]
        self.assertTrue(raja)
        m.quitar_caras(raja)
        ojos = cara_malla.ojos()
        bordes, ciclos, indices = reparar.reconocer(m, ojos)
        for lado in ("L", "R"):
            (cx, cy, _), _ = ojos[lado]
            borde = [m.puntos[v] for v in ciclos[indices[lado]]]
            self.assertTrue(comprobaciones._rodea(borde, cx, cy))
            self.assertLess(max(p[1] for p in borde), oy + 0.7)


class Autocomprobar(unittest.TestCase):
    def _rig(self):
        m = cara_malla.cara()
        pos = cara_malla.guias()
        med = plantillas.medidas(pos)
        mapa = zonas.Mapa(m, cara_malla.ojos())
        tabla = pesos.calcular(m.puntos, pos, lados=zonas.Lados(m.puntos, pos, med, mapa))
        return m, pos, med, mapa, tabla

    @staticmethod
    def _abrir(m, pos, med, mand):
        salida = []
        for p, w in zip(m.puntos, mand):
            q = autocomprobar.mandibula_rigida(p, pos, med)
            salida.append(tuple((1 - w) * p[k] + w * q[k] for k in range(3)))
        return salida

    def test_pesos_bien_y_corregir_los_malos(self):
        m, pos, med, mapa, tabla = self._rig()
        mand = tabla[pesos.MANDIBULA]
        medidas = autocomprobar.medir(m.puntos, {"abrir": self._abrir(m, pos, med, mand)}, mapa, pos, med)
        self.assertLess(medidas["boca"]["baja_sup"], autocomprobar.BAJA_SUP)
        self.assertGreater(medidas["boca"]["sigue_inf"], 0.9)
        self.assertFalse(autocomprobar.hay_que_corregir(autocomprobar.correcciones(medidas)))
        self.assertEqual([r.estado for r in autocomprobar.resultados(medidas)], ["bien"])
        # se estropean: el labio de arriba con la mandíbula y el de abajo con la cabeza
        D = med["D"]
        sup, inf = _labio(m, mapa, "sup", D), _labio(m, mapa, "inf", D)
        autocomprobar.pasar_pesos(tabla, sup[:5], pesos.MANDIBULA, pesos.CABEZA)
        autocomprobar.pasar_pesos(tabla, inf[:5], pesos.CABEZA, pesos.MANDIBULA)
        mal = autocomprobar.medir(m.puntos, {"abrir": self._abrir(m, pos, med, tabla[pesos.MANDIBULA])}, mapa, pos,
                                  med)
        c = autocomprobar.correcciones(mal)
        self.assertEqual(set(c["a_cabeza"]), set(sup[:5]))
        self.assertTrue(set(inf[:5]) <= set(c["a_mandibula"]))
        self.assertEqual(autocomprobar.resultados(mal)[0].estado, "aviso")
        autocomprobar.pasar_pesos(tabla, c["a_cabeza"], pesos.CABEZA, pesos.MANDIBULA)
        autocomprobar.pasar_pesos(tabla, c["a_mandibula"], pesos.MANDIBULA, pesos.CABEZA)
        bien = autocomprobar.medir(m.puntos, {"abrir": self._abrir(m, pos, med, tabla[pesos.MANDIBULA])}, mapa, pos,
                                   med)
        self.assertFalse(bien["boca"]["sup_malos"])
        self.assertFalse(bien["boca"]["inf_flojos"])
        res = autocomprobar.resultados(bien, c)
        self.assertEqual((res[0].clave, res[0].estado), ("rig_boca_corregida", "bien"))

    def test_parpado(self):
        m, pos, med, mapa, tabla = self._rig()
        centro = pos["L_ojo"]
        arriba, abajo, _ = mapa.ojos["L"]

        def cerrar(grados):  # el párpado de arriba gira alrededor del ojo, hacia abajo
            a = math.radians(grados)
            salida = list(m.puntos)
            for v in arriba:
                p = m.puntos[v]
                y, z = p[1] - centro[1], p[2] - centro[2]
                salida[v] = (p[0], y * math.cos(a) - z * math.sin(a) + centro[1],
                             y * math.sin(a) + z * math.cos(a) + centro[2])
            return salida

        abierto = autocomprobar.medir_parpado(m.puntos, mapa, "L", centro)
        self.assertGreater(abierto, 5.0)
        justo = autocomprobar.medir_parpado(cerrar(abierto), mapa, "L", centro)
        self.assertAlmostEqual(justo, 0.0, delta=1.5)
        self.assertLess(autocomprobar.medir_parpado(cerrar(abierto + 10), mapa, "L", centro), -5.0)


if __name__ == "__main__":
    unittest.main()
