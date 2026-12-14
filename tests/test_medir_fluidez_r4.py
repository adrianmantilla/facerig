"""Pruebas de herramientas/medir_fluidez.py y comparar_fluidez.py (ronda 4; sin Maya, con el numpy de mayapy): las
medidas de la revisión de fluidez de v3 (saltos, vueltas, tirones, rango, pliegues de paso) y lo nuevo: los topes de
giro, el resumen de cada escena, la zona de lo peor de cada barrido y la comparación de dos tandas."""
import os
import sys
import unittest

try:
    import numpy as np
except ImportError:  # herramientas de medida: solo para desarrollar, con numpy (Maya 2027)
    raise unittest.SkipTest("sin numpy")

HERRAMIENTAS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "herramientas")
sys.path.insert(0, HERRAMIENTAS)

import comparar_fluidez as cf  # noqa: E402
import medir_fluidez as mf  # noqa: E402

T = 24
t = np.arange(T + 1) / float(T)


def tray(*curvas):
    """Trayectorias de vértices que se mueven por X según cada curva (en D)."""
    X = np.zeros((T + 1, len(curvas), 3))
    for k, c in enumerate(curvas):
        X[:, k, 0] = c
    return X


def suave(u):
    u = np.clip(u, 0.0, 1.0)
    return u * u * (3.0 - 2.0 * u)


class PruebaMedidas(unittest.TestCase):

    def medir(self, curva):
        r, _ = mf.analizar(tray(curva), 1.0, None, "x")
        return r

    def test_uniforme_y_suave_son_fluidos(self):
        for curva in (0.1 * t, 0.1 * suave(t)):
            r = self.medir(curva)
            self.assertEqual(r["puntos"], 0.0)
            self.assertEqual(r["saltos"]["n_bruscos"], 0)
            self.assertEqual(r["vueltas"]["n"], 0)
            self.assertFalse(r["muertas"])
            self.assertFalse(r["satura"])

    def test_salto_en_un_paso(self):
        r = self.medir(0.1 * t + 0.03 * (t >= 0.5))
        self.assertEqual(r["saltos"]["n_bruscos"], 1)
        self.assertAlmostEqual(r["saltos"]["exceso_brusco_D"], 0.03, places=3)
        self.assertEqual(r["saltos"]["peor"]["paso"], 11)

    def test_concentrado_no_es_brusco(self):
        """Un movimiento suave metido en un tercio del rango: no salta de golpe, pero acaba pronto."""
        r = self.medir(0.1 * suave(t / 0.33))
        self.assertEqual(r["saltos"]["n_bruscos"], 0)
        self.assertTrue(r["satura"])
        self.assertTrue(r["muertas"])

    def test_vuelta_atras(self):
        r = self.medir(0.1 * np.where(t < 0.5, t, 1.0 - t))
        self.assertEqual(r["vueltas"]["n"], 1)
        self.assertAlmostEqual(r["vueltas"]["max_D"], 0.05, places=3)

    def test_camino_corto_no_cuenta_como_vuelta(self):
        """Un vértice que apenas se mueve (menos de VUELTA_LEJOS) y vuelve no es una vuelta que se vea."""
        r = self.medir(0.02 * np.where(t < 0.5, t, 1.0 - t) * 2.0)
        self.assertEqual(r["vueltas"]["n"], 0)

    def test_tope_frena_en_seco(self):
        r = self.medir(0.1 * np.minimum(t, 0.5))
        self.assertEqual(r["tirones"]["n"], 1)
        self.assertEqual(r["muertas"], [[0.5, 1.0]])

    def test_sin_movimiento(self):
        r = self.medir(0.001 * t)
        self.assertEqual(r["mueven"], 0)
        self.assertEqual(r["puntos"], 0.0)

    def test_zonas_y_lo_de_dentro(self):
        """Lo de dentro de la boca se mide por zonas pero no da puntos."""
        X = tray(0.1 * t + 0.05 * (t >= 0.5), 0.1 * t)
        zonas = np.array([mf.ZONA["interior"], mf.ZONA["labio_sup"]])
        r, _ = mf.analizar(X, 1.0, zonas)
        self.assertEqual(r["puntos"], 0.0)
        self.assertIn("interior", r["zonas"])
        self.assertEqual(r["zonas"]["interior"]["bruscos"], 1)


class PruebaCurvas(unittest.TestCase):

    def test_curva_quieta(self):
        self.assertIsNone(mf.analizar_curva(np.zeros(T + 1), 0.02))

    def test_curva_con_salto_tope_y_vuelta(self):
        self.assertIn("salto", mf.analizar_curva(1.0 * (t >= 0.5), 0.02))
        r = mf.analizar_curva(np.minimum(2.0 * t, 1.0), 0.02)
        self.assertIn("frenazo", r)
        self.assertEqual(r["muertas"], [[0.5, 1.0]])
        self.assertIn("vuelta", mf.analizar_curva(np.where(t < 0.5, t, 1.0 - t), 0.02))


class PruebaPliegues(unittest.TestCase):

    def test_pliegue_de_paso(self):
        """Un vértice que cruza la diagonal a mitad del camino y vuelve: la cara se da la vuelta solo de paso."""
        base = np.array([[0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0]], float)
        X = np.repeat(base[None], T + 1, axis=0)
        X[:, 1, 0] = 1.0 - 2.5 * np.sin(np.pi * t)
        r = mf.pliegues(X, [3, 3], [0, 1, 2, 0, 2, 3])
        self.assertEqual(r["de_paso"], 1)
        self.assertEqual(r["final"], 0)
        self.assertEqual(r["caras_de_paso"], [0])

    def test_sin_pliegues(self):
        base = np.array([[0, 0, 0], [1, 0, 0], [1, 1, 0]], float)
        X = np.repeat(base[None], T + 1, axis=0)
        X[:, 1, 1] = 0.3 * t
        self.assertIsNone(mf.pliegues(X, [3], [0, 1, 2]))


class PruebaRango(unittest.TestCase):

    def test_uso_del_rango(self):
        S = np.zeros((T, 1))
        S[6:12, 0] = 1.0
        curva, muertas, f05, f95 = mf.uso_del_rango(S, T)
        self.assertAlmostEqual(sum(curva), 1.0)
        self.assertEqual(len(muertas), 2)
        self.assertAlmostEqual(f05, 7 / 24.0)
        self.assertAlmostEqual(f95, 0.5)

    def test_tramos(self):
        self.assertEqual(mf.tramos([True, True, False, True]), [(0, 2), (3, 4)])
        self.assertEqual(mf.tramos([False]), [])

    def test_chispa(self):
        self.assertEqual(len(mf.chispa([0.0, 0.5, 1.0])), 3)
        self.assertEqual(mf.chispa([0.0, 0.0]), "··")


class PruebaBarridos(unittest.TestCase):

    def test_valores_en(self):
        b = {"quietos": {"a.b": 1.0}, "inicio": {"c.d": 0.0}, "fin": {"c.d": -1.0}}
        self.assertEqual(mf.valores_en(b, 0.25), {"a.b": 1.0, "c.d": -0.25})

    def test_quietos_mirada(self):
        q = mf._quietos({"{L}_parpado_CTRL.parpadeo": 1.0, "C_mirada_CTRL.translateY": "arriba"}, (-4.0, 4.0), "R")
        self.assertEqual(q, {"R_parpado_CTRL.parpadeo": 1.0, "C_mirada_CTRL.translateY": 4.0})


def fila(nombre, puntos, malla="cabeza", tipo="canal", rango=0.0, salto=None, vuelta=None, tiron=None):
    """Una fila del JSON de medir_fluidez: su malla peor con lo que se le dé (``(D, zona)`` de cada término)."""
    m = {"mueven": 1, "saltos": {"exceso_brusco_D": 0.0}, "vueltas": {"max_D": 0.0}, "tirones": {"max_D": 0.0}}
    if salto:
        m["saltos"] = {"exceso_brusco_D": salto[0], "peor": {"brusco": True, "zona": salto[1]}}
    if vuelta:
        m["vueltas"] = {"max_D": vuelta[0], "peor": {"zona": vuelta[1]}}
    if tiron:
        m["tirones"] = {"max_D": tiron[0], "peor": {"zona": tiron[1]}}
    return {"nombre": nombre, "tipo": tipo, "puntos": puntos, "rango": rango, "peor_malla": malla if puntos else None,
            "mallas": {malla: m} if puntos else {}}


class PruebaTopes(unittest.TestCase):

    def test_rango_de_giro(self):
        self.assertEqual(mf.rango_de_giro((-180.0, 180.0)), (-mf.GIRO_LIBRE, mf.GIRO_LIBRE))
        self.assertEqual(mf.rango_de_giro([-25.0, 40.0]), (-25.0, 40.0))

    def test_dentro_de_topes(self):
        self.assertEqual(mf.dentro_de_topes(-30.0, (-20.0, 35.0)), -20.0)
        self.assertEqual(mf.dentro_de_topes(50.0, (-20.0, 35.0)), 35.0)
        self.assertEqual(mf.dentro_de_topes(10.0, (-20.0, 35.0)), 10.0)
        self.assertEqual(mf.dentro_de_topes(-30.0, (-180.0, 180.0)), -30.0)


class PruebaResumen(unittest.TestCase):

    def test_zona_principal(self):
        self.assertIsNone(cf.zona_principal(fila("a", 0.0)))
        self.assertEqual(cf.zona_principal(fila("a", 1.0, salto=(0.004, "labio_inf"), vuelta=(0.006, "menton"))),
                         "menton")
        self.assertEqual(cf.zona_principal(fila("a", 1.0, salto=(0.008, "labio_inf"), tiron=(0.01, "menton"))),
                         "labio_inf")
        self.assertEqual(cf.zona_principal(fila("a", 1.0, malla="lengua", salto=(0.01, "lengua"))), "lengua")

    def test_resumen_escena(self):
        barridos = [fila("a", 0.0), fila("b", 0.5, salto=(0.005, "labio_inf"), tipo="pose"),
                    fila("c", 0.1, vuelta=(0.001, "menton"), rango=0.2), fila("d", 0.6, salto=(0.006, "labio_inf"))]
        r = mf.resumen_escena(barridos)
        self.assertAlmostEqual(r["nota"], 0.3)
        self.assertEqual(r["n_barridos"], 4)
        self.assertEqual(r["limpios"], 1)
        self.assertEqual(r["mal"], 2)
        self.assertEqual(r["peor"], ["d", 0.6])
        self.assertEqual(r["por_tipo"], {"canal": round(0.7 / 3, 4), "pose": 0.5})
        self.assertEqual(r["por_zona"], {"labio_inf": {"barridos": 2, "puntos": 1.1},
                                         "menton": {"barridos": 1, "puntos": 0.1}})
        self.assertAlmostEqual(sum(z["puntos"] for z in r["por_zona"].values()), 4 * r["nota"])
        self.assertEqual(mf.resumen_escena([])["nota"], 0.0)


class PruebaComparar(unittest.TestCase):

    def test_nombres(self):
        self.assertEqual(cf.clave("CABEZA_3D_C_preparada_facerig"), "CABEZA_3D_C")
        self.assertEqual(cf.corto("CABEZA_3D_C_preparada_facerig"), "O4")
        self.assertEqual(cf.corto("CHICO_REALISTA_facerig"), "N1")
        self.assertEqual(cf.corto("OTRA_facerig"), "OTRA")

    def test_comparar_cabeza(self):
        antes = {"barridos": [fila("a", 1.0, salto=(0.01, "labio_inf")), fila("b", 0.0), fila("c", 0.2),
                              fila("solo_antes", 3.0)]}
        despues = {"barridos": [fila("a", 0.2), fila("b", 0.9, vuelta=(0.009, "parpado_sup_L")), fila("c", 0.4),
                                fila("nuevo", 2.0)]}
        c = cf.comparar_cabeza(antes, despues, 0.3)
        self.assertEqual(c["comunes"], ["a", "b", "c"])
        self.assertEqual(c["solo_antes"], ["solo_antes"])
        self.assertEqual(c["solo_despues"], ["nuevo"])
        self.assertAlmostEqual(c["antes"]["nota"], 0.4)
        self.assertAlmostEqual(c["despues"]["nota"], 0.5)
        self.assertEqual([x[1] for x in c["empeoran"]], ["b"])     # c empeora 0.2: no pasa de 0.3
        self.assertEqual([x[1] for x in c["mejoran"]], ["a"])
        self.assertEqual(c["por_zona"], {"labio_inf": [0, 1], "parpado_sup_L": [1, 0]})

    def test_tabla(self):
        escenas = {"CABEZA_3D_C": {"plantilla": "realista", "barridos": [fila("a", 0.0), fila("b", 0.5, rango=0.2)]}}
        lineas = cf.tabla(escenas)
        self.assertEqual(len(lineas), 3)
        self.assertTrue(lineas[1].startswith("O4"))
        self.assertIn("b 0.5", lineas[1])
        self.assertEqual(lineas[2], "TOTAL (suma de las notas) 0.25")

    def test_main(self):
        import io
        import json
        import tempfile
        from contextlib import redirect_stdout
        d = tempfile.mkdtemp()
        rutas = []
        for nombre, puntos in (("a.json", 0.2), ("b.json", 0.9)):
            ruta = os.path.join(d, nombre)
            with open(ruta, "w", encoding="utf-8") as f:
                json.dump([{"nombre": "CHICO_REALISTA_facerig", "barridos": [fila("x", puntos, salto=(0.01, "nariz"))]},
                           {"nombre": "MALA", "error": "no abre"}], f)
            rutas.append(ruta)
        salida = io.StringIO()
        with redirect_stdout(salida):
            self.assertEqual(cf.main(["--antes", rutas[0], "--despues", rutas[1]]), 0)
        texto = salida.getvalue()
        self.assertIn("== N1", texto)
        self.assertIn("empeoran > 0.3: 1", texto)
        self.assertIn("nariz 1/0", texto)


if __name__ == "__main__":
    unittest.main()
