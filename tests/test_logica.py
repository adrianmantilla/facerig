"""Pruebas de la lógica sin Maya: guías, pesos, formas, espejo, controles, poses, comprobaciones."""

import json
import os
import tempfile
import unittest

import sintetica
from facerig import (comprobaciones, controles, deteccion, espejo, formas, nombres, pesos, plantillas, poses)

TODOS = ["mandibula", "ojos", "cejas", "boca", "mejillas", "lengua"]


class Nombres(unittest.TestCase):
    def test_espejo(self):
        self.assertEqual(nombres.espejo("L_ceja_CTRL"), "R_ceja_CTRL")
        self.assertEqual(nombres.espejo("sonrisa_R"), "sonrisa_L")
        self.assertEqual(nombres.espejo("C_nariz_CTRL"), "C_nariz_CTRL")
        self.assertEqual(nombres.lado_de("sonrisa_L"), "L")
        self.assertEqual(nombres.lado_de("fruncir_O"), "C")


class Guias(unittest.TestCase):
    def test_estimar_todas_y_en_espejo(self):
        pos = sintetica.guias()
        self.assertEqual(set(pos), set(plantillas.todas()))
        for clave, p in pos.items():
            if clave.startswith("L_"):
                q = pos[nombres.espejo(clave)]
                self.assertAlmostEqual(p[0], -q[0])
                self.assertEqual(p[1:], q[1:])
                self.assertGreater(p[0], 0)
            elif clave.startswith("C_"):
                self.assertEqual(p[0], 0.0)

    def test_orden_vertical(self):
        pos = sintetica.guias()
        self.assertGreater(pos["L_ceja_med"][1], pos["L_ojo"][1])
        self.assertGreater(pos["L_ojo"][1], pos["C_nariz"][1])
        self.assertGreater(pos["C_nariz"][1], pos["C_labio_sup"][1])
        self.assertGreater(pos["C_labio_sup"][1], pos["C_labio_inf"][1])
        self.assertGreater(pos["C_labio_inf"][1], pos["C_menton"][1])

    def test_plantillas_distintas_sin_rasgos(self):
        r = {"caja": sintetica.caja()}
        a, _ = plantillas.estimar(r, "realista")
        b, _ = plantillas.estimar(r, "cartoon")
        self.assertNotEqual(a["L_ceja_med"], b["L_ceja_med"])

    def test_medidas(self):
        med = plantillas.medidas(sintetica.guias())
        self.assertGreater(med["D"], 3.0)
        self.assertGreater(med["ancho_boca"], 3.0)


class Pesos(unittest.TestCase):
    def setUp(self):
        self.pts = sintetica.puntos()
        self.pos = sintetica.guias()
        self.tabla = pesos.calcular(self.pts, self.pos)

    def test_normalizados(self):
        for i in range(len(self.pts)):
            total = sum(v[i] for v in self.tabla.values())
            self.assertAlmostEqual(total, 1.0, places=6)

    def test_regiones(self):
        alto = max(range(len(self.pts)), key=lambda i: self.pts[i][1])
        self.assertAlmostEqual(self.tabla[pesos.CABEZA][alto], 1.0)
        menton = min(range(len(self.pts)), key=lambda i: sum(
            (self.pts[i][k] - self.pos["C_menton"][k]) ** 2 for k in range(3)))
        self.assertGreater(self.tabla[pesos.MANDIBULA][menton], 0.6)
        labio_sup = min(range(len(self.pts)), key=lambda i: sum(
            (self.pts[i][k] - self.pos["C_labio_sup"][k]) ** 2 for k in range(3)))
        self.assertLess(self.tabla[pesos.MANDIBULA][labio_sup], 0.5)

    def test_parpados_solo_cerca_del_ojo(self):
        ojo = self.pos["L_ojo"]
        for i, p in enumerate(self.pts):
            lejos = sum((p[k] - ojo[k]) ** 2 for k in range(3)) ** 0.5 > 6.0
            if lejos:
                self.assertEqual(self.tabla[pesos.parpado("L", "sup")][i], 0.0)

    def test_sin_mandibula(self):
        tabla = pesos.calcular(self.pts, self.pos, con_parpados=False, con_mandibula=False)
        self.assertEqual(list(tabla), [pesos.CABEZA])


class Formas(unittest.TestCase):
    def setUp(self):
        self.pts = sintetica.puntos()
        self.nor = sintetica.normales(self.pts)
        self.pos = sintetica.guias()
        self.med = plantillas.medidas(self.pos)
        self.med["hueco"] = 0.3

    def test_todas_mueven_algo(self):
        for nombre in formas.lista(cerrar_labios=True):
            indices, deltas = formas.generar(nombre, self.pts, self.pos, self.nor, self.med)
            self.assertTrue(indices, nombre)
            self.assertEqual(len(indices), len(deltas))

    def test_lateral_en_su_lado(self):
        indices, _ = formas.generar("sonrisa_L", self.pts, self.pos, self.nor, self.med)
        self.assertTrue(all(self.pts[i][0] > -0.5 for i in indices))

    def test_lista_por_modulos(self):
        solo_cejas = formas.lista(["cejas"])
        self.assertTrue(all(formas.zona_de(n) == "cejas" for n in solo_cejas))
        self.assertNotIn("cerrar_labios", formas.lista())
        self.assertIn("cerrar_labios", formas.lista(cerrar_labios=True))

    def test_espejo_de_forma(self):
        parejas, exactos = espejo.mapa(self.pts)
        self.assertEqual(exactos, 1.0)
        i_l, d_l = formas.generar("sonrisa_L", self.pts, self.pos, self.nor, self.med)
        i_r, d_r = formas.generar("sonrisa_R", self.pts, self.pos, self.nor, self.med)
        i2, d2 = espejo.espejar_forma(i_l, d_l, parejas, self.pts, hacia="R")
        generada = dict(zip(i_r, d_r))
        copiada = dict(zip(i2, d2))
        self.assertEqual(set(generada), set(copiada))
        for i, d in generada.items():
            for k in range(3):
                self.assertAlmostEqual(d[k], copiada[i][k], places=5)

    def test_labios_pegajosos(self):
        y_boca = self.med["y_boca"]
        franjas = [dict(zip(*formas.pegar_labios(self.pts, self.pos, self.med, b)))
                   for b in range(1, formas.N_PEGAR + 1)]
        self.assertTrue(all(franjas))
        for franja in franjas:
            for i, d in franja.items():
                self.assertEqual(d[0], 0.0)
                # el labio de arriba baja y el de abajo sube (hacia el hueco)
                if self.pts[i][1] > y_boca + 0.05 * self.med["D"]:
                    self.assertLessEqual(d[1], 1e-9)
                elif self.pts[i][1] < y_boca - 0.05 * self.med["D"]:
                    self.assertGreaterEqual(d[1], -1e-9)
        # la del centro no llega a las comisuras y la de las comisuras no toca el centro
        cx = self.med["ancho_boca"] / 2.0
        self.assertTrue(all(abs(self.pts[i][0]) < 0.4 * cx for i in franjas[0]))
        self.assertTrue(all(abs(self.pts[i][0]) > 0.6 * cx for i in franjas[-1]))
        self.assertNotIn(formas.nombre_pegar(1), formas.lista(cerrar_labios=True))


class Controles(unittest.TestCase):
    def setUp(self):
        self.pos = sintetica.guias()
        self.med = plantillas.medidas(self.pos)
        self.defs = controles.definir(self.pos, self.med, TODOS, cerrar_labios=True)

    def test_nombres_unicos_y_pares(self):
        nombres_ = [d["nombre"] for d in self.defs]
        self.assertEqual(len(nombres_), len(set(nombres_)))
        for n in nombres_:
            if n.startswith("L_"):
                self.assertIn(nombres.espejo(n), nombres_)

    def test_conductores_existen(self):
        nombres_ = {d["nombre"]: d for d in self.defs}
        lista = formas.lista(TODOS, cerrar_labios=True)
        cond = controles.conductores(lista)
        self.assertEqual(set(cond), set(lista))
        for forma, entradas in cond.items():
            for ctrl, canal, factor in entradas:
                self.assertIn(ctrl, nombres_, forma)
                d = nombres_[ctrl]
                self.assertTrue(canal in d["canales"] or canal in [a[0] for a in d["atributos"]], (forma, canal))

    def test_curvas(self):
        for d in self.defs:
            pts, grado, cerrada = controles.puntos_curva(d["tipo"], 1.0, 0.5)
            self.assertGreaterEqual(len(pts), 3)

    def test_formas_y_flechas(self):
        defs = {d["nombre"]: d for d in self.defs}
        self.assertEqual(sorted(defs["L_comisura_CTRL"]["flechas"]), ["+x", "+y", "-x", "-y"])
        self.assertEqual(sorted(defs["C_mandibula_CTRL"]["flechas"]), ["+x", "-x", "-y"])  # abrir es bajar
        self.assertIn("z", defs["L_mejilla_CTRL"]["flechas"])                                 # hinchar: hacia delante
        for n in ("L_ceja_int_CTRL", "C_labio_sup_CTRL", "C_nariz_CTRL", "C_boca_CTRL"):
            self.assertTrue(defs[n]["detalle"], n)
            self.assertEqual(defs[n]["flechas"], [], n)
        for n in ("L_ceja_CTRL", "L_comisura_CTRL", "C_mandibula_CTRL", "L_parpado_CTRL", "C_mirada_CTRL"):
            self.assertFalse(defs[n]["detalle"], n)
        for d in self.defs:
            partes = controles.formas_control(d["tipo"], 1.0, 0.5, d["flechas"])
            self.assertEqual(len(partes), 1 + len(d["flechas"]) + {"diana": 4, "rombo_rayas": 3}.get(d["tipo"], 0))
            for pts, grado, cerrada in partes:
                self.assertTrue(cerrada or len(pts) > grado, d["nombre"])
                if cerrada:
                    self.assertEqual(len(pts), 8)  # se hacen con un círculo de 8 secciones
        # las flechas quedan fuera de la forma
        pts = controles.formas_control("circulo", 1.0, 1.0, ["+y"])[1][0]
        self.assertGreater(min(p[1] for p in pts), 0.5)

    def test_en_piel(self):
        en_piel = {d["nombre"] for d in self.defs if controles.en_piel(d)}
        for n in ("L_comisura_CTRL", "C_mandibula_CTRL", "L_ceja_CTRL", "C_boca_CTRL", "L_parpado_CTRL"):
            self.assertIn(n, en_piel)
        for n in ("C_cabeza_CTRL", "C_mirada_CTRL", "L_mirada_CTRL", "C_lengua01_CTRL"):
            self.assertNotIn(n, en_piel)

    def test_atributos_pegajosos(self):
        boca = {d["nombre"]: d for d in self.defs}["C_boca_CTRL"]
        self.assertNotIn("pegajosos", [a[0] for a in boca["atributos"]])
        defs = controles.definir(self.pos, self.med, TODOS + ["labios_pegajosos"])
        boca = {d["nombre"]: d for d in defs}["C_boca_CTRL"]
        self.assertIn("pegajosos", [a[0] for a in boca["atributos"]])
        self.assertIn("despegar", [a[0] for a in boca["atributos"]])

    def test_zonas_de_poses(self):
        for d in self.defs:
            self.assertEqual(poses.zona(d["nombre"]), d["zona"])


class Poses(unittest.TestCase):
    def setUp(self):
        pos = sintetica.guias()
        defs = controles.definir(pos, plantillas.medidas(pos), TODOS, cerrar_labios=True)
        self.canales = []
        self.defectos = {}
        for d in defs:
            for canal in list(d["canales"]) + [a[0] for a in d["atributos"]]:
                clave = d["nombre"] + "." + canal
                self.canales.append(clave)
            for a in d["atributos"]:
                self.defectos[d["nombre"] + "." + a[0]] = a[3]
            if d["zona"] in ("cabeza", "lengua") or "mirada" in d["nombre"]:
                self.canales += [d["nombre"] + ".translateX", d["nombre"] + ".rotateX"]

    def test_poses_incluidas_validas(self):
        for nombre, pose in poses.INCLUIDAS.items():
            for clave in pose:
                self.assertIn(clave, self.canales, (nombre, clave))

    def test_aplicar(self):
        pose = poses.INCLUIDAS["alegria"]
        mitad = poses.aplicar(pose, 0.5, self.canales, self.defectos)
        self.assertAlmostEqual(mitad["L_comisura_CTRL.translateY"], 0.45)
        self.assertNotIn("C_cabeza_CTRL.rotateX", mitad)
        self.assertNotIn("C_mirada_CTRL.translateX", mitad)
        self.assertEqual(mitad["C_boca_CTRL.cerrar_labios"], 1.0)
        solo_boca = poses.aplicar(pose, 1.0, self.canales, self.defectos, zonas=["boca"])
        self.assertTrue(all(poses.zona(k.split(".")[0]) == "boca" for k in solo_boca))

    def test_aplicar_desde_base(self):
        pose = {"L_comisura_CTRL.translateY": 1.0}
        base = {"L_comisura_CTRL.translateY": 0.5}
        v = poses.aplicar(pose, 0.5, ["L_comisura_CTRL.translateY"], {}, base=base)
        self.assertAlmostEqual(v["L_comisura_CTRL.translateY"], 0.75)

    def test_espejo_y_copia(self):
        valores = {"L_comisura_CTRL.translateX": 0.4, "R_comisura_CTRL.translateX": 0.0,
                   "C_mandibula_CTRL.translateX": 0.3}
        e = poses.espejar(valores)
        self.assertEqual(e["R_comisura_CTRL.translateX"], -0.4)
        self.assertEqual(e["C_mandibula_CTRL.translateX"], -0.3)
        self.assertEqual(poses.espejar(e), valores)
        c = poses.copiar_lado(valores, "L")
        self.assertEqual(c["R_comisura_CTRL.translateX"], -0.4)
        self.assertEqual(c["C_mandibula_CTRL.translateX"], 0.3)

    def test_biblioteca(self):
        carpeta = tempfile.mkdtemp()
        ruta = os.path.join(carpeta, "sub", "poses.json")
        b = poses.Biblioteca(ruta)
        b.anadir("mía", {"L_comisura_CTRL.translateY": 0.3})
        b2 = poses.Biblioteca(ruta)
        self.assertTrue(b2.es_propia("mía"))
        self.assertIn("alegria", b2.nombres())
        b2.borrar("mía")
        with open(ruta, encoding="utf-8") as f:
            self.assertEqual(json.load(f), {})

    def test_rango(self):
        marcas = poses.fotogramas_rango(1, 10)
        self.assertEqual(marcas[0][0], 1)
        self.assertEqual(marcas[-1][1], "neutra")
        self.assertEqual(marcas[1][0], 11)


class Comprobaciones(unittest.TestCase):
    def _borde(self, centro, rx, ry, n=16):
        import math
        return [(centro[0] + rx * math.cos(2 * math.pi * i / n), centro[1] + ry * math.sin(2 * math.pi * i / n),
                 centro[2]) for i in range(n)]

    def test_reconocer_boca_y_parpados(self):
        caja = sintetica.caja()
        ojos = sintetica.rasgos()["ojos"]
        boca = self._borde((0.0, 8.5, 8.4), 2.4, 0.15)
        p_l = self._borde((2.8, 13.5, 7.5), 1.0, 0.5)
        p_r = self._borde((-2.8, 13.5, 7.5), 1.0, 0.5)
        cuello = self._borde((0.0, 0.5, -1.0), 4.0, 0.0)
        r = comprobaciones.reconocer_bordes([boca, p_l, p_r, cuello], caja, ojos)
        self.assertIsNotNone(r["boca"])
        self.assertAlmostEqual(r["boca"]["hueco"], 0.3, places=2)
        self.assertEqual(set(r["parpados"]), {"L", "R"})
        self.assertIsNotNone(r["cuello"])

    def test_revisar(self):
        datos = {"es_malla": True, "caras": 8000, "ngons": 0, "historial": False, "congelada": True,
                 "pivote_origen": True, "caja": sintetica.caja(), "simetria": 1.0,
                 "bordes": {"boca": None}, "ojos": sintetica.rasgos()["ojos"]}
        res = comprobaciones.revisar(datos)
        self.assertFalse(comprobaciones.bloquea(res))
        self.assertTrue(all(r.estado == "bien" for r in res), [r for r in res if r.estado != "bien"])
        datos["ojos"] = {"L": ((2.8, 13.5, -5.0), 1.0)}
        self.assertTrue(comprobaciones.bloquea(comprobaciones.revisar(datos)))
        self.assertTrue(comprobaciones.bloquea(comprobaciones.revisar({"es_malla": False})))


class Deteccion(unittest.TestCase):
    def test_por_nombre(self):
        c = ((-8, 0, -9), (8, 22, 9))
        o_l = ((2, 13, 6), (4, 15, 8))
        o_r = ((-4, 13, 6), (-2, 15, 8))
        mallas = {"|CARA": (c, 8000), "|L_ojo_geo": (o_l, 400), "|R_ojo_geo": (o_r, 400),
                  "|DENTADURA_SUP": (((-2, 8.6, 5), (2, 9.4, 8)), 900),
                  "|DENTADURA_INFERIOR": (((-2, 7.6, 5), (2, 8.4, 8)), 900),
                  "|LENGUA": (((-1, 7.8, 3), (1, 8.4, 7)), 300)}
        r = deteccion.clasificar(mallas)
        self.assertEqual(r, {"cabeza": "|CARA", "ojo_L": "|L_ojo_geo", "ojo_R": "|R_ojo_geo",
                             "dientes_sup": "|DENTADURA_SUP", "dientes_inf": "|DENTADURA_INFERIOR",
                             "lengua": "|LENGUA"})

    def test_por_forma_y_sitio(self):
        c = ((-8, 0, -9), (8, 22, 9))
        mallas = {"pCube1": (c, 8000), "pSphere1": (((2, 13, 6), (4, 15, 8)), 400),
                  "pSphere2": (((-4, 13, 6), (-2, 15, 8)), 400),
                  "polySurface1": (((-2, 8.6, 5), (2, 9.4, 7)), 900),
                  "polySurface2": (((-2, 7.6, 5), (2, 8.4, 7)), 900),
                  "polySurface3": (((-1, 7.8, 2), (1, 8.3, 7)), 300)}
        r = deteccion.clasificar(mallas)
        self.assertEqual(r["cabeza"], "pCube1")
        self.assertEqual(r["ojo_L"], "pSphere1")
        self.assertEqual(r["ojo_R"], "pSphere2")
        self.assertEqual(r["lengua"], "polySurface3")
        self.assertEqual(r["dientes_sup"], "polySurface1")
        self.assertEqual(r["dientes_inf"], "polySurface2")


if __name__ == "__main__":
    unittest.main()
