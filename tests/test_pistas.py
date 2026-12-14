"""Editor de pistas (modo Animar): bloques, transiciones, parpadeo y guardado. Sin Maya."""

import unittest

from facerig import pistas

BOCA = "L_comisura_CTRL.translateY"
CEJA = "L_ceja_CTRL.translateY"
PARP = "L_parpado_CTRL.parpadeo"
CABEZA = "C_cabeza_CTRL.rotateY"
CANALES = (BOCA, CEJA, PARP, CABEZA, "R_parpado_CTRL.parpadeo", "L_mejilla_CTRL.translateX")
DEFECTOS = {k: 0.0 for k in CANALES}
SONRISA = {BOCA: 1.0}
ENFADO = {CEJA: -1.0}


class Bloques(unittest.TestCase):
    def setUp(self):
        self.l = pistas.nueva(24)
        self.cara = self.l["pistas"][0]["id"]

    def test_nueva_tiene_cara_parpadeo_y_audio(self):
        self.assertEqual([p["tipo"] for p in self.l["pistas"]], ["expresion", "parpadeo", "audio"])
        boca = pistas.anadir_pista(self.l, "expresion", "boca")
        self.assertEqual(self.l["pistas"][1]["id"], boca["id"])  # las de expresión van antes

    def test_no_se_solapan_en_la_misma_pista(self):
        a = pistas.anadir_expresion(self.l, self.cara, "sonrisa", SONRISA, 10, 20)
        b = pistas.anadir_expresion(self.l, self.cara, "enfado", ENFADO, 15, 10)
        self.assertTrue(pistas.fin(b) <= a["inicio"] or b["inicio"] >= pistas.fin(a))
        pistas.mover(self.l, b["id"], 0)
        self.assertLessEqual(pistas.fin(b), a["inicio"])

    def test_estirar_y_comprimir(self):
        a = pistas.anadir_expresion(self.l, self.cara, "sonrisa", SONRISA, 10, 20)
        pistas.estirar(self.l, a["id"], "fin", 50)
        self.assertEqual(a["duracion"], 40)
        self.assertAlmostEqual(a["entrada"], 8.0)   # se escala con el bloque
        pistas.estirar(self.l, a["id"], "inicio", 49.5)
        self.assertEqual(a["duracion"], pistas.DURACION_MINIMA)
        b = pistas.anadir_expresion(self.l, self.cara, "enfado", ENFADO, 60, 10)
        pistas.estirar(self.l, a["id"], "fin", 100)
        self.assertEqual(pistas.fin(a), b["inicio"])  # no pasa del vecino

    def test_cortar_se_ve_igual(self):
        a = pistas.anadir_expresion(self.l, self.cara, "sonrisa", SONRISA, 0, 40)
        antes = [pistas.evaluar(self.l, t, CANALES, DEFECTOS)[BOCA] for t in range(0, 41)]
        uno, dos = pistas.cortar(self.l, a["id"], 20)
        self.assertEqual((uno["duracion"], dos["inicio"]), (20, 20))
        despues = [pistas.evaluar(self.l, t, CANALES, DEFECTOS)[BOCA] for t in range(0, 41)]
        for x, y in zip(antes, despues):
            self.assertAlmostEqual(x, y)

    def test_borrar_lo_quita_de_la_animacion(self):
        a = pistas.anadir_expresion(self.l, self.cara, "sonrisa", SONRISA, 0, 40)
        self.assertIn(BOCA, pistas.muestrear(self.l, CANALES, DEFECTOS))
        pistas.borrar(self.l, a["id"])
        self.assertEqual(pistas.muestrear(self.l, CANALES, DEFECTOS), {})

    def test_duplicar(self):
        a = pistas.anadir_expresion(self.l, self.cara, "sonrisa", SONRISA, 0, 10)
        b = pistas.duplicar(self.l, a["id"])
        self.assertEqual(b["inicio"], 10)
        self.assertNotEqual(a["id"], b["id"])


class Valores(unittest.TestCase):
    def setUp(self):
        self.l = pistas.nueva(24)
        self.cara = self.l["pistas"][0]["id"]

    def valor(self, t, k=BOCA, limites=None):
        return pistas.evaluar(self.l, t, CANALES, DEFECTOS, limites)[k]

    def test_entrada_sostiene_y_salida(self):
        pistas.anadir_expresion(self.l, self.cara, "sonrisa", SONRISA, 10, 20)
        self.assertEqual(self.valor(5), 0.0)
        self.assertEqual(self.valor(10), 0.0)
        self.assertAlmostEqual(self.valor(12), 0.5)
        self.assertEqual(self.valor(20), 1.0)
        self.assertEqual(self.valor(30), 0.0)
        # la pose fija su zona: lo que no nombra va al reposo; la cabeza no la toca
        self.assertEqual(self.valor(20, CEJA), 0.0)

    def test_intensidad_y_espejo(self):
        b = pistas.anadir_expresion(self.l, self.cara, "sonrisa", SONRISA, 0, 20, intensidad=1.5)
        self.assertEqual(self.valor(10), 1.5)
        self.assertEqual(self.valor(10, limites={BOCA: (-1.0, 1.0)}), 1.0)
        pistas.poner(self.l, b["id"], espejo=True, intensidad=1.0)
        v = pistas.evaluar(self.l, 10, CANALES + ("R_comisura_CTRL.translateY",),
                           dict(DEFECTOS, **{"R_comisura_CTRL.translateY": 0.0}))
        self.assertEqual(v["R_comisura_CTRL.translateY"], 1.0)
        self.assertEqual(v[BOCA], 0.0)

    def test_transicion_entre_pistas(self):
        otra = pistas.anadir_pista(self.l, "expresion")["id"]
        pistas.anadir_expresion(self.l, self.cara, "sonrisa", SONRISA, 0, 40)
        pistas.anadir_expresion(self.l, otra, "triste", {BOCA: -1.0}, 30, 40)
        self.assertEqual(self.valor(20), 1.0)
        self.assertAlmostEqual(self.valor(35), 0.0, places=9)   # en medio del solape, mitad y mitad
        self.assertLess(self.valor(33), 1.0)
        self.assertGreater(self.valor(33), 0.0)
        self.assertEqual(self.valor(50), -1.0)
        # sin saltos a lo largo del solape
        vals = [self.valor(t / 4.0) for t in range(110, 170)]
        self.assertLess(max(abs(a - b) for a, b in zip(vals, vals[1:])), 0.15)

    def test_zonas_distintas_se_suman(self):
        cejas = pistas.anadir_pista(self.l, "expresion", "cejas")["id"]
        boca = pistas.anadir_pista(self.l, "expresion", "boca")["id"]
        pistas.anadir_expresion(self.l, boca, "sonrisa", SONRISA, 0, 40)
        pistas.anadir_expresion(self.l, cejas, "enfado", dict(ENFADO, **SONRISA), 10, 40)
        self.assertEqual(self.valor(25), 1.0)          # la pista de cejas no toca la boca
        self.assertEqual(self.valor(25, CEJA), -1.0)

    def test_silencio_y_solo(self):
        otra = pistas.anadir_pista(self.l, "expresion", "cejas")
        pistas.anadir_expresion(self.l, self.cara, "sonrisa", SONRISA, 0, 40)
        pistas.anadir_expresion(self.l, otra["id"], "enfado", ENFADO, 0, 40)
        otra["solo"] = True
        self.assertEqual(self.valor(20), 0.0)
        self.assertEqual(self.valor(20, CEJA), -1.0)
        otra["solo"], otra["silencio"] = False, True
        self.assertEqual(self.valor(20), 1.0)
        self.assertEqual(self.valor(20, CEJA), 0.0)

    def test_parpadeo(self):
        parp = self.l["pistas"][1]["id"]
        pistas.anadir_expresion(self.l, self.cara, "entrecerrar", {PARP: 0.3}, 0, 40)
        b = pistas.anadir_parpadeo(self.l, parp, 10, 6)
        cerrado = 10 + 6 * pistas.PARPADEO_CIERRA
        self.assertAlmostEqual(self.valor(cerrado, PARP), 1.0)
        self.assertAlmostEqual(self.valor(cerrado, "R_parpado_CTRL.parpadeo"), 1.0)
        self.assertAlmostEqual(self.valor(25, PARP), 0.3)    # fuera del parpadeo, lo de la expresión
        pistas.poner(self.l, b["id"], intensidad=0.5)
        self.assertAlmostEqual(self.valor(cerrado, "R_parpado_CTRL.parpadeo"), 0.5)

    def test_parpadeo_automatico(self):
        parp = self.l["pistas"][1]["id"]
        nuevos = pistas.parpadeos_automaticos(self.l, parp, 0, 24 * 30, semilla=3)
        self.assertGreater(len(nuevos), 5)
        bloques = self.l["pistas"][1]["bloques"]
        for a, b in zip(bloques, bloques[1:]):
            self.assertLessEqual(pistas.fin(a), b["inicio"])
        self.assertEqual([b["inicio"] for b in nuevos],
                         [b["inicio"] for b in pistas.parpadeos_automaticos(self.l, parp, 0, 24 * 30, semilla=3)])

    def test_simplificar(self):
        curva = [(float(t), 0.1 * t) for t in range(20)] + [(20.0, 1.0)]
        self.assertEqual(len(pistas.simplificar(curva)), 3)


class Guardar(unittest.TestCase):
    def test_ida_y_vuelta(self):
        l = pistas.nueva(25)
        a = pistas.anadir_expresion(l, l["pistas"][0]["id"], "sonrisa", SONRISA, 3, 12)
        pistas.evaluar(l, 5, CANALES, DEFECTOS)   # deja cachés que no se guardan
        otra = pistas.de_texto(pistas.a_texto(l))
        self.assertEqual(otra["fps"], 25)
        self.assertEqual(otra["pistas"][0]["bloques"][0]["inicio"], a["inicio"])
        self.assertNotIn("_valores", pistas.a_texto(l))
        self.assertGreater(otra["siguiente"], a["id"])

    def test_texto_roto(self):
        self.assertEqual(len(pistas.de_texto("{no")["pistas"]), 3)
        self.assertEqual(len(pistas.de_texto("")["pistas"]), 3)



class Retocar(unittest.TestCase):

    def setUp(self):
        self.l = pistas.nueva(24)
        self.cara = self.l["pistas"][0]["id"]
        self.canales = ["L_comisura_CTRL.translateY", "R_comisura_CTRL.translateY", "L_ceja_CTRL.translateY"]
        self.defectos = {c: 0.0 for c in self.canales}

    def test_lleno_queda_como_se_ha_dejado(self):
        b = pistas.anadir_expresion(self.l, self.cara, "x", {"L_comisura_CTRL.translateY": 0.5}, 0, 40)
        hechos = pistas.retocar(self.l, b["id"], 20, {"L_comisura_CTRL.translateY": 0.8,
                                                      "L_ceja_CTRL.translateY": 0.3}, self.defectos)
        self.assertEqual(sorted(hechos), ["L_ceja_CTRL.translateY", "L_comisura_CTRL.translateY"])
        v = pistas.evaluar(self.l, 20, self.canales, self.defectos)
        self.assertAlmostEqual(v["L_comisura_CTRL.translateY"], 0.8)
        self.assertAlmostEqual(v["L_ceja_CTRL.translateY"], 0.3)
        self.assertTrue(b["retocada"])

    def test_con_intensidad_entrada_y_espejo(self):
        b = pistas.anadir_expresion(self.l, self.cara, "x", {"L_comisura_CTRL.translateY": 0.5}, 0, 40,
                                    intensidad=0.5, espejo=True)
        t = 2.0  # dentro de la entrada: pesa menos
        pistas.retocar(self.l, b["id"], t, {"R_comisura_CTRL.translateY": 0.2}, self.defectos)
        v = pistas.evaluar(self.l, t, self.canales, self.defectos)
        self.assertAlmostEqual(v["R_comisura_CTRL.translateY"], 0.2)
        self.assertIn("L_comisura_CTRL.translateY", b["valores"])  # guardado en el lado de la pose

    def test_sin_peso_no_toca_y_restaurar(self):
        b = pistas.anadir_expresion(self.l, self.cara, "x", {"L_comisura_CTRL.translateY": 0.5}, 10, 40)
        self.assertEqual(pistas.retocar(self.l, b["id"], 10, {"L_comisura_CTRL.translateY": 0.9},
                                        self.defectos), [])
        pistas.retocar(self.l, b["id"], 30, {"L_comisura_CTRL.translateY": 0.9}, self.defectos)
        pistas.restaurar_pose(self.l, b["id"], {"L_comisura_CTRL.translateY": 0.5})
        self.assertEqual(b["valores"], {"L_comisura_CTRL.translateY": 0.5})
        self.assertNotIn("retocada", b)

    def test_solo_su_zona(self):
        boca = pistas.anadir_pista(self.l, "expresion", "boca")["id"]
        b = pistas.anadir_expresion(self.l, boca, "x", {"L_comisura_CTRL.translateY": 0.5}, 0, 40)
        self.assertEqual(pistas.canales_de(self.l, b["id"], self.canales),
                         ["L_comisura_CTRL.translateY", "R_comisura_CTRL.translateY"])
        self.assertEqual(pistas.retocar(self.l, b["id"], 20, {"L_ceja_CTRL.translateY": 0.3}, self.defectos), [])

if __name__ == "__main__":
    unittest.main()


class Mezcla(unittest.TestCase):
    def test_reparte_como_estaba(self):
        linea = pistas.nueva(24)
        p = pistas.anadir_pista(linea)
        b = pistas.anadir_expresion(linea, p["id"], "alegria", {}, 0, 40)
        pistas.poner(linea, b["id"], entrada=6, salida=2)
        pistas.poner_mezcla(linea, b["id"], 0.5)
        self.assertAlmostEqual(b["entrada"], 15.0)
        self.assertAlmostEqual(b["salida"], 5.0)
        self.assertAlmostEqual(pistas.mezcla(b), 0.5)
        pistas.poner_mezcla(linea, b["id"], 0.0)
        self.assertEqual((b["entrada"], b["salida"]), (0.0, 0.0))
        pistas.poner_mezcla(linea, b["id"], 1.0)   # sin transición previa: a medias
        self.assertAlmostEqual(b["entrada"], 20.0)
        self.assertAlmostEqual(b["salida"], 20.0)
