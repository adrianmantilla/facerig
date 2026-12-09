"""Pruebas de la revisión de la ronda 4 de las herramientas de medida (sin Maya): comparar_fluidez.py también avisa
de lo que los puntos no ven (el rango perdido, las caras dadas la vuelta de paso y los barridos nuevos que no están
bien) y dice qué tiene cada barrido que cambia."""
import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout

HERRAMIENTAS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "herramientas")
sys.path.insert(0, HERRAMIENTAS)

import comparar_fluidez as cf  # noqa: E402


def fila(nombre, puntos=0.0, rango=0.0, malla="cabeza", salto=None, vuelta=None, tiron=None, muertas=None,
         satura=None, pliegues=0):
    """Una fila (barrido) como las de ``medir_fluidez``: ``salto``, ``vuelta`` y ``tiron`` son ``(D, zona, paso)`` de
    la malla peor; ``muertas``, ``satura`` (el f95) y ``rango``, de la malla ``malla``; ``pliegues``, las caras de la
    cabeza dadas la vuelta de paso."""
    m = {"rango": rango}
    if salto:
        m["saltos"] = {"exceso_brusco_D": salto[0], "peor": {"brusco": True, "exceso_D": salto[0], "zona": salto[1],
                                                           "paso": salto[2]}}
    if vuelta:
        m["vueltas"] = {"max_D": vuelta[0], "peor": {"caida_D": vuelta[0], "zona": vuelta[1], "paso": vuelta[2]}}
    if tiron:
        m["tirones"] = {"max_D": tiron[0], "peor": {"cambio_D": tiron[0], "zona": tiron[1], "paso": tiron[2]}}
    if muertas:
        m["muertas"] = muertas
    if satura is not None:
        m.update({"satura": True, "f95": satura})
    mallas = {malla: m}
    if pliegues:
        mallas.setdefault("cabeza", {})["pliegues"] = {"de_paso": pliegues, "max": pliegues + 3, "paso_max": 12}
    return {"nombre": nombre, "tipo": "canal", "puntos": puntos, "rango": rango,
            "peor_malla": malla if puntos else None, "mallas": mallas}


class PruebaMal(unittest.TestCase):

    def test_mal(self):
        self.assertFalse(cf.mal(fila("a")))
        self.assertFalse(cf.mal(fila("a", 0.15, rango=0.1)))
        self.assertTrue(cf.mal(fila("a", 0.16)))
        self.assertTrue(cf.mal(fila("a", rango=0.11)))
        self.assertFalse(cf.mal(fila("a", rango=0.11), rango=0.2))
        self.assertTrue(cf.mal(fila("a", pliegues=1)))

    def test_resumen_cuenta_pliegues(self):
        r = cf.resumen([fila("a"), fila("b", pliegues=2), fila("c", 0.3, pliegues=1)])
        self.assertEqual(r["pliegues"], 2)
        self.assertEqual(r["limpios"], 2)    # los pliegues no quitan lo de limpio (como antes)
        self.assertEqual(r["mal"], 1)


class PruebaComparar(unittest.TestCase):

    def comparar(self):
        antes = {"barridos": [fila("muere", rango=0.05), fila("poco", rango=0.05), fila("revive", rango=0.4),
                              fila("pliega"), fila("despliega", pliegues=3), fila("igual", 0.2, pliegues=1)]}
        despues = {"barridos": [fila("muere", rango=0.3, muertas=[[0.5, 1.0]], satura=0.46),
                                fila("poco", rango=0.14), fila("revive", rango=0.1), fila("pliega", pliegues=2),
                                fila("despliega"), fila("igual", 0.2, pliegues=1),
                                fila("nuevo_limpio"), fila("nuevo_puntos", 0.4), fila("nuevo_rango", rango=0.2),
                                fila("nuevo_pliegue", pliegues=1)]}
        return cf.comparar_cabeza(antes, despues)

    def test_rango_que_empeora_y_mejora(self):
        c = self.comparar()
        self.assertEqual([x[1] for x in c["rango_empeora"]], ["muere"])     # "poco" sube 0.09: no pasa de 0.1
        self.assertAlmostEqual(c["rango_empeora"][0][0], 0.25)
        self.assertEqual([x[1] for x in c["rango_mejora"]], ["revive"])
        self.assertAlmostEqual(c["rango_mejora"][0][0], -0.3)
        self.assertFalse(c["empeoran"])    # los puntos no cambian: sin esto no se veía nada
        self.assertFalse(c["mejoran"])

    def test_pliegues_de_paso(self):
        c = self.comparar()
        self.assertEqual([(x[0], x[1]) for x in c["pliegues"]], [(2, "pliega"), (-3, "despliega")])
        self.assertEqual(c["antes"]["pliegues"], 2)
        self.assertEqual(c["despues"]["pliegues"], 2)

    def test_nuevos_que_no_estan_bien(self):
        c = self.comparar()
        self.assertEqual(c["solo_despues"], ["nuevo_limpio", "nuevo_puntos", "nuevo_rango", "nuevo_pliegue"])
        self.assertEqual(c["nuevos_mal"], ["nuevo_puntos", "nuevo_rango", "nuevo_pliegue"])

    def test_umbral_de_rango(self):
        antes = {"barridos": [fila("poco", rango=0.05)]}
        despues = {"barridos": [fila("poco", rango=0.14)]}
        self.assertFalse(cf.comparar_cabeza(antes, despues)["rango_empeora"])
        self.assertEqual(len(cf.comparar_cabeza(antes, despues, rango=0.05)["rango_empeora"]), 1)


class PruebaDescribir(unittest.TestCase):

    def test_limpio(self):
        self.assertEqual(cf.describir(fila("a")), "-")

    def test_puntos(self):
        texto = cf.describir(fila("a", 1.2, salto=(0.02, "labio_sup", 5), vuelta=(0.11, "labio_sup", 12),
                                  tiron=(0.024, "menton", 8)))
        self.assertEqual(texto, "salto 0.02 D labio_sup p5; vuelta 0.11 D labio_sup p12; tirón 0.024 D menton p8")

    def test_otra_malla(self):
        texto = cf.describir(fila("a", 0.5, malla="lengua", salto=(0.01, "lengua", 3)))
        self.assertEqual(texto, "[lengua] salto 0.01 D lengua p3")

    def test_rango_y_pliegues(self):
        texto = cf.describir(fila("a", rango=0.6, muertas=[[0.5, 1.0]], satura=0.458, pliegues=2))
        self.assertIn("muerto en 0.5–1.0", texto)
        self.assertIn("95 % hecho en 0.458", texto)
        self.assertIn("2 caras dadas la vuelta de paso (máx 5 en el paso 12)", texto)

    def test_rango_de_otra_malla(self):
        f = fila("a", rango=0.3, malla="dientes_inf", muertas=[[0.0, 0.25]])
        f["mallas"]["cabeza"] = {"rango": 0.0}
        self.assertEqual(cf.describir(f), "[dientes_inf] muerto en 0.0–0.25")


class PruebaMain(unittest.TestCase):

    def test_avisa_de_rango_pliegues_y_nuevos(self):
        d = tempfile.mkdtemp()
        tandas = {"a.json": [fila("x", rango=0.0), fila("y")],
                  "b.json": [fila("x", rango=0.5, muertas=[[0.4, 1.0]]), fila("y", pliegues=4),
                             fila("z", 0.9, salto=(0.01, "nariz", 7))]}
        rutas = []
        for nombre, barridos in tandas.items():
            ruta = os.path.join(d, nombre)
            with open(ruta, "w", encoding="utf-8") as f:
                json.dump([{"nombre": "CHICO_REALISTA_facerig", "barridos": barridos}], f)
            rutas.append(ruta)
        salida = io.StringIO()
        with redirect_stdout(salida):
            self.assertEqual(cf.main(["--antes", rutas[0], "--despues", rutas[1]]), 0)
        texto = salida.getvalue()
        self.assertIn("empeoran > 0.3: 0", texto)
        self.assertIn("rango perdido: empeora > 0.1: 1 · mejora > 0.1: 0 · pliegues de paso: más en 1, menos en 0",
                      texto)
        self.assertIn("muerto en 0.4–1.0", texto)
        self.assertIn("4 caras dadas la vuelta de paso", texto)
        self.assertIn("solo después y no están bien: 1", texto)
        self.assertIn("salto 0.01 D nariz p7", texto)
        # y en los totales
        self.assertIn("pliegues de paso: más en 1, menos en 0 · solo después y no están bien: 1", texto)
        salida = io.StringIO()
        with redirect_stdout(salida):
            cf.main(["--antes", rutas[0], "--despues", rutas[1], "--rango", "0.6"])
        self.assertIn("rango perdido: empeora > 0.6: 0", salida.getvalue())


if __name__ == "__main__":
    unittest.main()
