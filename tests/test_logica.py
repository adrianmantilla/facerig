"""Pruebas de la lógica sin Maya: guías, pesos, formas, espejo, controles, poses, comprobaciones."""

import json
import math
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

    def test_formas_no_atraviesan_los_dientes(self):
        D = self.med["D"]
        # unos «dientes» planos justo detrás de los labios
        z_dientes = self.med["z_boca"] - 0.12 * D
        y_boca, ancho = self.med["y_boca"], self.med["ancho_boca"]
        planos = [(x * 0.05 * D, y_boca + y * 0.05 * D, z_dientes) for x in range(-40, 41) for y in range(-8, 9)
                  if abs(x * 0.05 * D) < ancho * 0.6]
        dientes = formas.Dientes(planos, D)
        for nombre in ("fruncir_U", "vis_F", "labio_inf_dentro", "sonrisa_L"):
            i_sin, d_sin = formas.generar(nombre, self.pts, self.pos, self.nor, self.med)
            i_con, d_con = formas.generar(nombre, self.pts, self.pos, self.nor, self.med, dientes)
            self.assertEqual(i_sin, i_con)
            for i, a, b in zip(i_con, d_sin, d_con):
                p = self.pts[i]
                self.assertGreaterEqual(b[2], a[2] - 1e-9)  # solo adelanta
                self.assertEqual((a[0], a[1]), (b[0], b[1]))
                # lo que le falta para no meterse en los dientes (ver test_formas.Dientes) está cubierto
                self.assertGreaterEqual(b[2] - a[2], dientes.falta(p, a) - 1e-9, nombre)

    def test_dientes_no_tocan_el_interior(self):
        D = 1.0
        dientes = formas.Dientes([(x * 0.01, y * 0.01, 0.0) for x in range(-50, 51) for y in range(-20, 21)], D,
                                 interiores=[1])
        puntos = [(0.0, 0.0, 0.3), (0.0, 0.0, 0.3), (2.0, 0.0, 0.3), (0.0, 0.0, -0.5)]
        salida = {0: [0.0, 0.0, -0.5], 1: [0.0, 0.0, -0.5], 2: [0.0, 0.0, -0.5], 3: [0.0, 0.0, 0.2]}
        dientes.apartar(salida, puntos)
        self.assertAlmostEqual(puntos[0][2] + salida[0][2], formas.MARGEN_DIENTES * D)  # piel: delante
        self.assertEqual(salida[1], [0.0, 0.0, -0.5])  # interior de la boca: no se toca
        self.assertEqual(salida[2], [0.0, 0.0, -0.5])  # sin dientes delante: tampoco
        self.assertEqual(salida[3], [0.0, 0.0, 0.2])  # ya estaba detrás de los dientes

    def test_espejo_de_forma_que_pasa_del_centro(self):
        # boca estrecha: la sonrisa de un lado llega al otro lado de X = 0 y el espejo la copia entera
        parejas, _ = espejo.mapa(self.pts)
        pos = dict(self.pos)
        for lado in ("L", "R"):
            nombre = nombres.con_lado(lado, "comisura")
            if nombre in pos:
                x, y, z = pos[nombre]
                pos[nombre] = (x * 0.25, y, z)
        i_l, d_l = formas.generar("sonrisa_L", self.pts, pos, self.nor, self.med)
        i_r, d_r = formas.generar("sonrisa_R", self.pts, pos, self.nor, self.med)
        self.assertTrue(any(self.pts[i][0] < -1e-3 for i in i_l))
        i2, d2 = espejo.espejar_forma(i_l, d_l, parejas, self.pts, hacia="R")
        self.assertEqual(set(i_r), set(i2))
        copiada = dict(zip(i2, d2))
        for i, d in zip(i_r, d_r):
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
        reac = controles.reacciones(lista)
        # cada forma la mueve algún control o alguna reacción (la piel del ojo con la mirada, solo reacciones)
        comb = {f for f in lista if formas.combinacion(f)}
        self.assertEqual(set(cond) | set(reac) | comb, set(lista))
        for forma, entradas in cond.items():
            for ctrl, canal, factor in entradas:
                self.assertIn(ctrl, nombres_, forma)
                d = nombres_[ctrl]
                self.assertTrue(canal in d["canales"] or canal in [a[0] for a in d["atributos"]], (forma, canal))
        for forma, entradas in reac.items():
            for r in entradas:
                if r.fuente.endswith("_jnt"):  # la mirada: el joint del ojo de su lado
                    self.assertEqual(r.fuente, nombres.joint(nombres.lado_de(forma), "ojo"), forma)
                    continue
                self.assertIn(r.fuente, nombres_, forma)
                d = nombres_[r.fuente]
                self.assertTrue(r.canal in d["canales"] or r.canal in [a[0] for a in d["atributos"]], (forma, r))
                self.assertIn(r.dial, controles.DIALES)

    def test_curvas(self):
        for d in self.defs:
            pts, grado, cerrada = controles.puntos_curva(d["tipo"], 1.0, 0.5)
            self.assertGreaterEqual(len(pts), 3)

    def test_formas_y_flechas(self):
        defs = {d["nombre"]: d for d in self.defs}
        self.assertEqual(sorted(defs["L_comisura_CTRL"]["flechas"]), ["+x", "+y", "-y", "z"])  # X: solo estirar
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

    def test_agujeros_no_son_parpados_ni_boca(self):
        # mallas generadas: agujeritos más adelantados que el párpado o la boca
        caja = sintetica.caja()
        ojos = sintetica.rasgos()["ojos"]
        boca = self._borde((0.0, 8.5, 8.4), 2.4, 0.15)
        p_l = self._borde((2.8, 13.5, 7.5), 1.0, 0.5)
        p_r = self._borde((-2.8, 13.5, 7.5), 1.0, 0.5)
        cuello = self._borde((0.0, 0.5, -1.0), 4.0, 0.0)
        junto_ojo = self._borde((1.6, 13.9, 8.6), 0.15, 0.15, n=12)   # más delante que el párpado
        en_boca = self._borde((0.2, 9.2, 8.9), 0.1, 0.1, n=9)        # más delante que la boca
        diminuto = self._borde((3.5, 12.0, 7.9), 0.05, 0.05, n=3)
        r = comprobaciones.reconocer_bordes([junto_ojo, en_boca, diminuto, boca, p_l, p_r, cuello], caja, ojos)
        self.assertAlmostEqual(r["parpados"]["L"]["centro"][0], 2.8, places=3)
        self.assertAlmostEqual(r["parpados"]["L"]["sup"][1], 14.0, places=3)
        self.assertAlmostEqual(r["boca"]["hueco"], 0.3, places=2)
        self.assertEqual(len(r["agujeros"]), 3)

    def test_menton_en_el_perfil(self):
        # perfil: labio, hueco bajo el labio, barbilla hasta 0,65 D y después el cuello, muy atrás
        y_boca, D = 10.0, 4.0
        pts = []
        for i in range(160):
            k = 0.15 + i * 0.008
            z = 9.0 if k < 0.25 else (8.6 if k < 0.65 else 3.0)
            for x in (-0.1, 0.0, 0.1):
                pts.append((x, y_boca - k * D, z))
            pts.append((0.0, y_boca - k * D, -6.0))  # la nuca
        m = plantillas.buscar_menton(pts, y_boca, D)
        self.assertIsNotNone(m)
        self.assertAlmostEqual((y_boca - m[1]) / D, 0.575, delta=0.02)
        self.assertAlmostEqual(m[2], 8.6)
        # sin cuello por debajo (cabeza cortada en la barbilla): no se adivina
        self.assertIsNone(plantillas.buscar_menton([p for p in pts if p[1] > y_boca - 0.6 * D], y_boca, D))

    def test_caja_sin_hombros_y_pivote_ante_la_oreja(self):
        r = sintetica.rasgos()
        normal = plantillas.estimar(r)[0]
        # hombros: la caja de toda la malla es mucho más ancha que la cabeza
        (x0, y0, z0), (x1, y1, z1) = r["caja"]
        r["caja"] = ((3 * x0, y0 - 20, z0), (3 * x1, y1, z1))
        r["oreja"] = {"raiz": (7.5, 12.0, -1.0), "punta": (8.0, 15.0, -2.0)}
        r["menton"] = (0.0, 6.0, 7.0)
        pos, exactas = plantillas.estimar(r)
        self.assertLessEqual(pos["L_mandibula"][0], 0.85 * 7.5 + 1e-9)
        self.assertLess(pos["L_mandibula"][0], normal["L_mandibula"][0] * 1.2)
        self.assertEqual(pos["C_menton"], (0.0, 6.0, 7.0))
        self.assertIn("C_menton", exactas)
        pts = [(0.0, y, 0.0) for y in range(-10, 20)]
        self.assertEqual(plantillas.caja_cabeza(pts, 5.0)[0][1], 5.0)

    def test_revisar(self):
        datos = {"es_malla": True, "caras": 8000, "ngons": 0, "historial": False, "congelada": True,
                 "pivote_origen": True, "caja": sintetica.caja(), "simetria": 1.0,
                 "bordes": {"boca": None}, "ojos": sintetica.rasgos()["ojos"]}
        res = comprobaciones.revisar(datos)
        self.assertFalse(comprobaciones.bloquea(res))
        # sin borde de los labios: solo avisa de que están unidos (y propone separarlos)
        avisos = [r for r in res if r.estado != "bien"]
        self.assertEqual([(r.clave, r.arreglo) for r in avisos], [("chk_labios", "labios")])
        self.assertEqual(comprobaciones.pendientes(res), ["labios"])
        datos["bordes"] = {"boca": {"hueco": 0.3}}
        datos["boca_interior"] = True
        self.assertTrue(all(r.estado == "bien" for r in comprobaciones.revisar(datos)))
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


EXTRAS = TODOS + ["orejas", "retoque", "cartoon"]


def _con_orejas():
    """La cabeza sintética con una oreja de lámina a cada lado."""
    import math
    oreja = []
    for i in range(9):
        for j in range(5):
            y, z = 10.0 + 3.5 * i / 8, -1.5 + 1.0 * j / 4
            base = sintetica.RX * math.sqrt(max(0.0, 1 - ((y - 11) / 11) ** 2 - (z / 9) ** 2))
            for k in range(4):
                oreja.append((base + 0.2 + 1.4 * k / 3 * (0.5 + 0.5 * i / 8), y, z))
    return sintetica.puntos() + oreja + [(-x, y, z) for x, y, z in oreja]


class Orejas(unittest.TestCase):
    def setUp(self):
        self.pos = sintetica.guias()
        self.med = plantillas.medidas(self.pos)

    def test_buscar(self):
        D = self.med["D"]
        self.assertIsNone(plantillas.buscar_oreja(sintetica.rejilla_lateral(oreja=False), D, 4.0))  # sin orejas
        r = plantillas.buscar_oreja(sintetica.rejilla_lateral(), D, 4.0)
        self.assertIsNotNone(r)
        self.assertGreater(r["punta"][1], r["raiz"][1])
        self.assertGreater(r["punta"][0], r["raiz"][0] - 0.01)
        self.assertGreater(r["raiz"][0], 7.0)

    def test_guias(self):
        self.assertIn("L_oreja", plantillas.todas())
        self.assertNotIn("L_oreja", plantillas.todas(con_orejas=False))
        self.assertNotIn("orejas", plantillas.por_zona(con_orejas=False))
        self.assertNotIn("R_oreja_punta", plantillas.editables())

    def test_pesos(self):
        pts = _con_orejas()
        tabla = pesos.calcular(pts, self.pos, con_orejas=True)
        for i in range(len(pts)):
            self.assertAlmostEqual(sum(v[i] for v in tabla.values()), 1.0, places=6)
        punta = max(range(len(pts)), key=lambda i: pts[i][0] * (pts[i][1] > 12.5))
        self.assertGreater(tabla[pesos.oreja("L", 2)][punta], 0.5)
        self.assertEqual(tabla[pesos.oreja("R", 2)][punta], 0.0)
        cara = min(range(len(pts)), key=lambda i: abs(pts[i][0]) + abs(pts[i][1] - 11) - pts[i][2])
        self.assertEqual(tabla[pesos.oreja("L", 1)][cara], 0.0)

    def test_controles(self):
        defs = {d["nombre"]: d for d in controles.definir(self.pos, self.med, EXTRAS)}
        self.assertEqual(defs["L_oreja_punta_CTRL"]["padre"], "L_oreja_CTRL")
        self.assertEqual(defs["L_oreja_CTRL"]["canales"], {})
        self.assertFalse(controles.en_piel(defs["L_oreja_CTRL"]))
        self.assertNotIn("L_oreja_CTRL", {d["nombre"] for d in controles.definir(self.pos, self.med, TODOS)})


class Retoque(unittest.TestCase):
    def setUp(self):
        self.pts = sintetica.puntos()
        self.pos = sintetica.guias()
        self.med = plantillas.medidas(self.pos)
        self.retoque = controles.puntos_retoque(self.pos, EXTRAS)

    def test_puntos(self):
        self.assertEqual(len(self.retoque), 14)  # 8 en los labios y 3 por ceja
        sin_cejas = controles.puntos_retoque(self.pos, ["boca", "mandibula"])
        self.assertEqual(len(sin_cejas), 8)
        self.assertEqual(len(controles.puntos_retoque(self.pos, ["boca"])), 5)  # el de abajo va con la mandíbula
        for lado, sitio, p, zona, con in self.retoque:
            if lado == "L":
                self.assertGreater(p[0], 0.0)

    def test_pesos(self):
        tabla = pesos.calcular(self.pts, self.pos, retoque=self.retoque)
        for i in range(len(self.pts)):
            self.assertAlmostEqual(sum(v[i] for v in tabla.values()), 1.0, places=6)
            self.assertTrue(all(v[i] >= -1e-12 for v in tabla.values()))
        for lado, sitio, p, _, _ in self.retoque:
            jnt = controles.joint_retoque(lado, sitio)
            cerca = min(range(len(self.pts)), key=lambda i: sum((self.pts[i][k] - p[k]) ** 2 for k in range(3)))
            self.assertGreater(tabla[jnt][cerca], 0.2, jnt)
            lejos = max(range(len(self.pts)), key=lambda i: self.pts[i][1])
            self.assertEqual(tabla[jnt][lejos], 0.0)
        # el labio de arriba no se lleva el de abajo
        sup = tabla[controles.joint_retoque("C", "labio_sup")]
        y_boca = self.med["y_boca"]
        self.assertTrue(all(sup[i] < 0.05 for i, p in enumerate(self.pts) if p[1] < y_boca - 0.05 * self.med["D"]))

    def test_controles(self):
        defs = {d["nombre"]: d for d in controles.definir(self.pos, self.med, EXTRAS)}
        r = defs[controles.nombre_retoque("L", "comisura")]
        self.assertTrue(r["retoque"] and r["detalle"])
        self.assertEqual(r["sigue"], "medio")
        self.assertEqual(defs[controles.nombre_retoque("C", "labio_inf")]["sigue"], "mandibula")
        self.assertEqual(set(r["canales"]), {controles.TX, controles.TY, controles.TZ})
        self.assertTrue(poses.libre(r["nombre"]))
        self.assertEqual(poses.zona(controles.nombre_retoque("R", "ceja_ext")), "cejas")


class Extras(unittest.TestCase):
    """Los controles nuevos: párpado inferior, tramos y enrollar labios, boca entera, aletas, mentón,
    cuello, mirada en el mundo y cartoon."""

    def setUp(self):
        self.pts = sintetica.puntos()
        self.nor = sintetica.normales(self.pts)
        self.pos = sintetica.guias()
        self.med = plantillas.medidas(self.pos)
        self.med["hueco"] = 0.3
        self.defs = controles.definir(self.pos, self.med, EXTRAS, cerrar_labios=True)

    def test_nombres_conductores_y_zonas(self):
        por_nombre = {d["nombre"]: d for d in self.defs}
        self.assertEqual(len(por_nombre), len(self.defs))
        for n in por_nombre:
            if n.startswith("L_"):
                self.assertIn(nombres.espejo(n), por_nombre)
        lista = formas.lista(EXTRAS, cerrar_labios=True)
        cond = controles.conductores(lista)
        comb = {f for f in lista if formas.combinacion(f)}
        self.assertEqual(set(cond) | set(controles.reacciones(lista)) | comb, set(lista))
        for forma, entradas in cond.items():
            for ctrl, canal, _ in entradas:
                d = por_nombre[ctrl]
                self.assertTrue(canal in d["canales"] or canal in [a[0] for a in d["atributos"]], (forma, canal))
        for d in self.defs:
            self.assertEqual(poses.zona(d["nombre"]), d["zona"], d["nombre"])
            partes = controles.formas_control(d["tipo"], 1.0, 0.5, d["flechas"])
            self.assertTrue(partes, d["nombre"])

    def test_formas_nuevas(self):
        nuevas = ("labio_sup_tramo_arriba_L", "labio_inf_tramo_abajo_R", "labio_sup_fuera", "labio_inf_dentro",
                  "boca_lado_L", "boca_arriba", "boca_girar_L", "entrecerrar_L", "aleta_abrir_L", "aleta_cerrar_R",
                  "menton_arriba", "menton_abajo", "cuello_tension_L")
        lista = formas.lista(EXTRAS)
        for n in nuevas:
            self.assertIn(n, lista)
            indices, deltas = formas.generar(n, self.pts, self.pos, self.nor, self.med)
            self.assertTrue(indices, n)
        # los tramos y el entrecerrar van en su lado
        for n in ("labio_sup_tramo_arriba_L", "entrecerrar_L", "aleta_abrir_L"):
            indices, _ = formas.generar(n, self.pts, self.pos, self.nor, self.med)
            self.assertTrue(all(self.pts[i][0] > -0.3 for i in indices), n)
        # girar la boca: sube su comisura y baja la otra
        indices, deltas = formas.generar("boca_girar_L", self.pts, self.pos, self.nor, self.med)
        d = dict(zip(indices, deltas))
        cl = min(d, key=lambda i: sum((self.pts[i][k] - self.pos["L_comisura"][k]) ** 2 for k in range(3)))
        cr = min(d, key=lambda i: sum((self.pts[i][k] - self.pos["R_comisura"][k]) ** 2 for k in range(3)))
        self.assertGreater(d[cl][1], 0.0)
        self.assertLess(d[cr][1], 0.0)
        # el cuello está por debajo del mentón y en su lado
        indices, _ = formas.generar("cuello_tension_L", self.pts, self.pos, self.nor, self.med)
        self.assertTrue(any(self.pts[i][1] < self.pos["C_menton"][1] and self.pts[i][0] > 0 for i in indices))

    def test_espejo_de_giros(self):
        valores = {"C_boca_entera_CTRL.rotateZ": 12.0, "L_oreja_CTRL.rotateY": 10.0, "L_oreja_CTRL.rotateX": 5.0}
        e = poses.espejar(valores)
        self.assertEqual(e["C_boca_entera_CTRL.rotateZ"], -12.0)
        self.assertEqual(e["R_oreja_CTRL.rotateY"], -10.0)
        self.assertEqual(e["R_oreja_CTRL.rotateX"], 5.0)
        s = poses.simetrica({"L_oreja_punta_CTRL.rotateZ": 20.0})
        self.assertEqual(s["R_oreja_punta_CTRL.rotateZ"], -20.0)

    def test_pupila(self):
        import math
        esfera = []
        for i in range(1, 16):
            a = math.pi * i / 16
            for j in range(24):
                b = 2 * math.pi * j / 24
                esfera.append((math.sin(a) * math.cos(b), math.sin(a) * math.sin(b), math.cos(a)))
        indices, deltas = formas.pupila(esfera, (0.0, 0.0, 0.0), 0.6)
        self.assertTrue(indices)
        for i, d in zip(indices, deltas):
            p = esfera[i]
            q = [p[k] + d[k] for k in range(3)]
            self.assertAlmostEqual(sum(c * c for c in q), 1.0, places=6)   # sigue en la esfera
            self.assertGreater(p[2], 0.0)                                   # solo la parte de delante
            self.assertGreaterEqual(math.hypot(q[0], q[1]), math.hypot(p[0], p[1]) - 1e-9)  # se abre
        _, deltas_menos = formas.pupila(esfera, (0.0, 0.0, 0.0), -0.6)
        self.assertTrue(deltas_menos)

    def test_cartoon_y_mirada(self):
        por_nombre = {d["nombre"]: d for d in self.defs}
        self.assertIn("C_estirar_CTRL", por_nombre)
        self.assertIn("pupila", [a[0] for a in por_nombre["L_mirada_CTRL"]["atributos"]])
        self.assertIn("sigue_cabeza", [a[0] for a in por_nombre["C_mirada_CTRL"]["atributos"]])
        normal = {d["nombre"]: d for d in controles.definir(self.pos, self.med, TODOS)}
        self.assertNotIn("C_estirar_CTRL", normal)
        self.assertEqual(normal["L_mirada_CTRL"]["atributos"], [])
        self.assertTrue(poses.libre("C_estirar_CTRL"))


class Expresiones(unittest.TestCase):
    """Lo que piden las hojas de expresiones: apretar los ojos, cejas por tramos e inclinadas, comisuras
    dentro y fuera, labios apretados y poses de un solo lado."""

    def setUp(self):
        self.pts = sintetica.puntos()
        self.nor = sintetica.normales(self.pts)
        self.pos = sintetica.guias()
        self.med = plantillas.medidas(self.pos)
        self.med["hueco"] = 0.3
        self.lista = formas.lista(EXTRAS, cerrar_labios=True)
        self.cond = controles.conductores(self.lista)

    def _peso(self, forma, valores):
        """Peso de una forma con unos valores de los canales (como en Maya: ``controles.peso_forma``)."""
        total = sum(valores.get((ctrl, canal), 0.0) * f for ctrl, canal, f in self.cond[forma])
        return controles.peso_forma(total, len(self.cond[forma]))

    def test_formas_nuevas_mueven(self):
        for n in ("ojo_apretar_L", "ojo_apretar_R", "ceja_int_bajar_L", "ceja_ext_bajar_R", "comisura_dentro_L",
                  "comisura_fuera_R", "labios_apretar"):
            self.assertIn(n, self.lista)
            indices, _ = formas.generar(n, self.pts, self.pos, self.nor, self.med)
            self.assertTrue(indices, n)

    def test_inclinar_ceja(self):
        # girar la ceja izquierda +30 (vista de frente, a izquierdas): la punta de fuera sube y la de dentro baja
        v = {("L_ceja_CTRL", "rotateZ"): controles.GIRO_CEJA}
        self.assertEqual(self._peso("ceja_ext_subir_L", v), 1.0)
        self.assertEqual(self._peso("ceja_int_bajar_L", v), 1.0)
        self.assertEqual(self._peso("ceja_int_subir_L", v), 0.0)
        self.assertEqual(self._peso("ceja_ext_bajar_L", v), 0.0)
        # el derecho, en espejo (giro al revés): lo mismo en su lado
        v = {("R_ceja_CTRL", "rotateZ"): -controles.GIRO_CEJA}
        self.assertEqual(self._peso("ceja_ext_subir_R", v), 1.0)
        self.assertEqual(self._peso("ceja_int_bajar_R", v), 1.0)
        # bajar un tramo ya no baja la ceja entera
        v = {("L_ceja_int_CTRL", "translateY"): -1.0}
        self.assertEqual(self._peso("ceja_int_bajar_L", v), 1.0)
        self.assertEqual(self._peso("ceja_bajar_L", v), 0.0)

    def test_apretar_comisuras_y_labios(self):
        self.assertEqual(self._peso("ojo_apretar_L", {("L_parpado_CTRL", "apretar"): 1.0}), 1.0)
        self.assertEqual(self._peso("comisura_dentro_R", {("R_comisura_CTRL", "translateZ"): -1.0}), 1.0)
        self.assertEqual(self._peso("comisura_fuera_R", {("R_comisura_CTRL", "translateZ"): -1.0}), 0.0)
        self.assertEqual(self._peso("labios_apretar", {("C_boca_CTRL", "labios_apretar"): 0.5}), 0.5)

    def test_poses_asimetricas(self):
        guino = poses.INCLUIDAS["guino"]
        self.assertEqual(guino["L_parpado_CTRL.parpadeo"], 1.0)
        self.assertNotIn("R_parpado_CTRL.parpadeo", guino)
        otro = poses.espejar(guino)
        self.assertEqual(otro["R_parpado_CTRL.parpadeo"], 1.0)
        self.assertEqual(otro["C_boca_entera_CTRL.rotateZ"], -guino["C_boca_entera_CTRL.rotateZ"])
        for n in poses.ASIMETRICAS:
            self.assertNotEqual(poses.espejar(poses.INCLUIDAS[n]), poses.INCLUIDAS[n], n)
        # las simétricas siguen igual al espejarlas (giro de la ceja incluido)
        for n in ("rabia", "llanto", "grito"):
            self.assertEqual(poses.espejar(poses.INCLUIDAS[n]), poses.INCLUIDAS[n], n)

    def test_miniaturas(self):
        from facerig import miniaturas
        for n in poses.INCLUIDAS:
            self.assertIsNot(miniaturas.trazos(n), miniaturas.NEUTRA, n)


def _esfera(n_lat=16, n_lon=24, radio=10.0, centro=(0.0, 0.0, 0.0), desplazar=0.0):
    """Esfera de quads (triángulos en los polos), con UV. ``desplazar`` rompe la simetría."""
    pts, uvs = [(centro[0], centro[1] + radio, centro[2])], [(0.5, 1.0)]
    for i in range(1, n_lat):
        a = math.pi * i / n_lat
        for j in range(n_lon):
            b = 2 * math.pi * (j + desplazar) / n_lon
            pts.append((centro[0] + radio * math.sin(a) * math.sin(b), centro[1] + radio * math.cos(a),
                        centro[2] + radio * math.sin(a) * math.cos(b)))
            uvs.append((j / float(n_lon), 1.0 - i / float(n_lat)))
    pts.append((centro[0], centro[1] - radio, centro[2]))
    uvs.append((0.5, 0.0))
    sur = len(pts) - 1

    def v(i, j):
        return 1 + (i - 1) * n_lon + j % n_lon

    caras = []
    for j in range(n_lon):
        caras.append([0, v(1, j), v(1, j + 1)])
    for i in range(1, n_lat - 1):
        for j in range(n_lon):
            caras.append([v(i, j), v(i + 1, j), v(i + 1, j + 1), v(i, j + 1)])
    for j in range(n_lon):
        caras.append([v(n_lat - 1, j), sur, v(n_lat - 1, j + 1)])
    return pts, caras, uvs


class Reparar(unittest.TestCase):
    def setUp(self):
        from facerig import reparar
        self.r = reparar

    def _malla(self, **kw):
        pts, caras, uvs = _esfera(**kw)
        return self.r.Malla(pts, caras, uvs, [list(c) for c in caras])

    def test_esfera_cerrada(self):
        m = self._malla()
        self.assertEqual(self.r.ciclos_borde(m), [])
        self.assertEqual(self.r.no_manifold(m), [])

    def test_quita_aletas_y_tapa(self):
        m = self._malla()
        # una aleta: triángulo pegado a una arista que ya tiene dos caras
        a, b = m.caras[40][0], m.caras[40][1]
        m.anadir_cara([a, b, m.anadir_punto((0, 0, 0))], [0, 0, 0])
        # y un agujero de una cara
        m.quitar_caras([60])
        self.assertTrue(self.r.no_manifold(m))
        quitadas, tapados, separados, arrugas, solapas = self.r.arreglar_agujeros(m)
        self.assertEqual((quitadas, tapados, separados, arrugas, solapas), (1, 1, 0, 0, 0))
        self.assertEqual(self.r.no_manifold(m), [])
        self.assertEqual(self.r.ciclos_borde(m), [])
        self.assertTrue(all(cu for cu in m.caras_uv))

    def test_pellizco_se_separa(self):
        # dos esferas que se tocan en un vértice (el ecuador de una pegado al de la otra): todas las
        # aristas tienen dos caras pero el vértice tiene dos abanicos
        pa, ca, ua = _esfera(radio=5.0, centro=(5.0, 0.0, 0.0))
        pb, cb, ub = _esfera(radio=5.0, centro=(-5.0, 0.0, 0.0))
        n = len(pa)
        toca_a = min(range(n), key=lambda i: abs(pa[i][0]) + abs(pa[i][1]) + abs(pa[i][2]))
        toca_b = min(range(len(pb)), key=lambda i: abs(pb[i][0]) + abs(pb[i][1]) + abs(pb[i][2]))
        caras = [list(c) for c in ca] + [[toca_a if i == toca_b else i + n for i in c] for c in cb]
        caras_uv = [list(c) for c in ca] + [[i + len(ua) for i in c] for c in cb]
        m = self.r.Malla(pa + pb, caras, ua + ub, caras_uv)
        self.assertEqual(list(self.r.vertices_pellizco(m)), [toca_a])
        self.assertEqual(self.r.no_manifold(m), [])
        self.assertEqual(self.r.arreglar_agujeros(m), (0, 0, 1, 0, 0))
        self.assertEqual(self.r.vertices_pellizco(m), {})
        self.assertEqual(self.r.ciclos_borde(m), [])
        # los dos vértices ya no están en el mismo sitio, y cada uno se queda en su esfera
        a, b = m.puntos[toca_a], m.puntos[-1]
        self.assertGreater(math.dist(a, b), 1e-3)
        self.assertGreater(a[0], 0.0)
        self.assertLess(b[0], 0.0)

    def test_pellizco_en_un_borde(self):
        # lo mismo, pero la esfera A tiene un agujero junto al vértice que toca la otra (como un trozo de
        # piel cerrado pegado al borde del párpado)
        pa, ca, ua = _esfera(radio=5.0, centro=(5.0, 0.0, 0.0))
        pb, cb, ub = _esfera(radio=5.0, centro=(-5.0, 0.0, 0.0))
        n = len(pa)
        toca_a = min(range(n), key=lambda i: abs(pa[i][0]) + abs(pa[i][1]) + abs(pa[i][2]))
        toca_b = min(range(len(pb)), key=lambda i: abs(pb[i][0]) + abs(pb[i][1]) + abs(pb[i][2]))
        caras = [list(c) for c in ca] + [[toca_a if i == toca_b else i + n for i in c] for c in cb]
        caras_uv = [list(c) for c in ca] + [[i + len(ua) for i in c] for c in cb]
        m = self.r.Malla(pa + pb, caras, ua + ub, caras_uv)
        m.quitar_caras([next(i for i, c in enumerate(ca) if toca_a in c)])
        self.assertEqual(list(self.r.vertices_pellizco(m)), [toca_a])
        self.assertEqual(self.r.separar_pellizcos(m), 1)
        self.assertEqual(self.r.vertices_pellizco(m), {})
        ciclos = self.r.ciclos_borde(m)
        self.assertEqual(len(ciclos), 1)
        self.assertEqual(len(set(ciclos[0])), len(ciclos[0]))

    def test_arrugas_se_despliegan(self):
        # un plano de quads con un vértice pasado por encima de su vecino: las caras de alrededor quedan
        # dobladas sobre las de al lado
        n = 8
        pts = [(float(i), float(j), 0.0) for j in range(n + 1) for i in range(n + 1)]
        caras = [[j * (n + 1) + i, j * (n + 1) + i + 1, (j + 1) * (n + 1) + i + 1, (j + 1) * (n + 1) + i]
                 for j in range(n) for i in range(n)]
        m = self.r.Malla(pts, caras)
        v = 4 * (n + 1) + 4
        m.puntos[v] = (6.5, 4.0, 0.05)
        self.assertTrue(self.r.pliegues(m))
        self.assertGreater(self.r.desplegar(m), 0)
        self.assertEqual(self.r.pliegues(m), [])
        self.assertEqual(len(self.r.ciclos_borde(m)), 1)
        # los bordes no se mueven
        self.assertEqual(m.puntos[0], (0.0, 0.0, 0.0))

    def test_uv_sin_compartir(self):
        # simetrizar deja las UV de la mitad reflejada compartidas con la otra mitad; separar_uv les da UV
        # propias en el mismo sitio, y la cuenca y el saco de la boca ya salen con UV limpias
        m = self._malla(desplazar=0.5)
        s = self.r.simetrizar(m)
        self.assertGreater(self.r.uv_no_manifold(s), 0)
        antes = {(f, k): s.uvs[u] for f, cu in enumerate(s.caras_uv) if cu for k, u in enumerate(cu)}
        self.assertGreater(self.r.separar_uv(s), 0)
        self.assertEqual(self.r.uv_no_manifold(s), 0)
        despues = {(f, k): s.uvs[u] for f, cu in enumerate(s.caras_uv) if cu for k, u in enumerate(cu)}
        self.assertEqual(antes, despues)  # ninguna UV se mueve
        self.assertEqual(self.r.separar_uv(s), 0)

    def _plano_con_solapa(self):
        # plano de quads; un quad partido en dos triángulos y uno de ellos cambiado por un quad con un vértice
        # de más (v) y un triángulo doblado sobre él (comparten las dos aristas de v). Las UV, cosidas.
        n = 6
        pts = [(float(i), float(j), 0.0) for j in range(n + 1) for i in range(n + 1)]
        caras = [[j * (n + 1) + i, j * (n + 1) + i + 1, (j + 1) * (n + 1) + i + 1, (j + 1) * (n + 1) + i]
                 for j in range(n) for i in range(n)]
        p0, p1, p2, p3 = caras.pop(3 * n + 3)
        v = len(pts)
        pts.append((p0 % (n + 1) + 0.6, p0 // (n + 1) + 0.5, 0.0))
        caras += [[p0, p2, p3], [p0, p1, p2, v], [p2, p0, v]]
        uvs = [(x / n, y / n) for x, y, _ in pts]
        return self.r.Malla(pts, caras, uvs, [list(c) for c in caras]), v

    def test_solapa_se_quita(self):
        m, v = self._plano_con_solapa()
        self.assertEqual(self.r.no_manifold(m), [])
        self.assertEqual(self.r.vertices_pellizco(m), {})
        self.assertEqual(self.r.vertices_solapa(m), [v])
        self.assertEqual(len(self.r.caras_uv_diagonal(m)), 1)
        caras = len(m.caras)
        self.assertEqual(self.r.quitar_solapas(m), 1)
        self.assertEqual(self.r.vertices_solapa(m), [])
        self.assertEqual(self.r.caras_uv_diagonal(m), [])
        self.assertEqual(self.r.uv_no_manifold(m), 0)
        self.assertEqual(len(m.caras), caras - 1)
        self.assertEqual(len(m.puntos), v)
        self.assertEqual(len(self.r.ciclos_borde(m)), 1)
        self.assertTrue(all(len(c) == len(cu) for c, cu in zip(m.caras, m.caras_uv)))

    def test_uv_de_una_solapa_sin_tocar_la_malla(self):
        # con el rig hecho no se puede cambiar la malla: separar_uv suelta la cara en el mapa
        m, v = self._plano_con_solapa()
        caras = [list(c) for c in m.caras]
        antes = {(f, k): m.uvs[u] for f, cu in enumerate(m.caras_uv) for k, u in enumerate(cu)}
        self.assertGreater(self.r.uv_no_manifold(m), 0)
        self.assertGreater(self.r.separar_uv(m), 0)
        self.assertEqual(self.r.uv_no_manifold(m), 0)
        self.assertEqual(m.caras, caras)
        despues = {(f, k): m.uvs[u] for f, cu in enumerate(m.caras_uv) for k, u in enumerate(cu)}
        self.assertEqual(antes, despues)

    def test_pajarita_se_separa(self):
        m = self._malla()
        # dos caras que solo comparten un vértice
        f1 = m.caras[100]
        f2 = next(i for i, c in enumerate(m.caras) if f1[2] in c and len(set(c) & set(f1)) == 1)
        m.quitar_caras([100, f2])
        self.assertEqual(len(self.r.vertices_pajarita(m)), 1)
        ciclos = self.r.ciclos_borde(m)
        self.assertEqual(sorted(len(c) for c in ciclos), [4, 4])
        for c in ciclos:
            self.r.tapar(m, c)
        self.assertEqual(self.r.ciclos_borde(m), [])
        self.assertEqual(self.r.no_manifold(m), [])

    def test_simetrizar(self):
        m = self._malla(desplazar=0.37)
        self.assertLess(self.r.simetria(m), 0.5)
        s = self.r.simetrizar(m)
        self.assertEqual(self.r.simetria(s), 1.0)
        self.assertEqual(self.r.ciclos_borde(s), [])
        self.assertEqual(self.r.no_manifold(s), [])
        self.assertTrue(all(len(c) <= 4 for c in s.caras))
        self.assertTrue(all(cu and len(cu) == len(c) for c, cu in zip(s.caras, s.caras_uv)))

    def _cara_con_boca_y_ojos(self):
        m = self._malla(n_lat=32, n_lon=48)
        boca, ojos = [], []
        for i, c in enumerate(m.caras):
            x, y, z = [sum(m.puntos[v][k] for v in c) / len(c) for k in range(3)]
            if z > 0 and abs(x) < 3.0 and abs(y + 4.0) < 0.5:
                boca.append(i)
            if z > 0 and math.hypot(abs(x) - 3.5, y - 2.5) < 1.2:
                ojos.append(i)
        m.quitar_caras(boca + ojos)
        return m

    def test_reconoce_y_saco_de_boca(self):
        m = self._cara_con_boca_y_ojos()
        ojos = {"L": ((3.5, 2.5, 7.0), 1.5), "R": ((-3.5, 2.5, 7.0), 1.5)}
        rasgos, ciclos, ind = self.r.reconocer(m, ojos)
        self.assertIn("boca", ind)
        self.assertIn("L", ind)
        self.assertIn("R", ind)
        n = len(m.caras)
        self.r.saco_boca(m, ciclos[ind["boca"]], 6.5, ((-2.5, -5.5, 2.0), (2.5, -2.5, 8.0)))
        self.assertGreater(len(m.caras), n)
        self.assertEqual(self.r.no_manifold(m), [])
        self.assertTrue(all(e == self.r.BOCA for e in m.etiquetas[n:]))
        # el saco cierra la boca, pero para la piel el borde de los labios sigue ahí
        self.assertEqual(len(self.r.ciclos_borde(m)), 2)
        _, ciclos2, ind2 = self.r.reconocer(m, ojos)
        self.assertEqual(sorted(ciclos2[ind2["boca"]]), sorted(ciclos[ind["boca"]]))
        # todo el saco por dentro de la cabeza
        nuevos = {v for c in m.caras[n:] for v in c}
        self.assertTrue(all(math.sqrt(sum(x * x for x in m.puntos[v])) < 10.0 + 1e-6 for v in nuevos))

    def _ojo_con_cornea(self, centro, radio, n=24):
        """Puntos de un ojo: esfera de ``radio`` con una córnea que abomba delante (+Z) un 8 %."""
        pts = []
        for i in range(1, n):
            th = math.pi * i / n
            for j in range(2 * n):
                ph = math.pi * j / n
                r = radio * (1.0 + 0.08 * max(0.0, math.cos(th) - 0.8) / 0.2)
                pts.append((centro[0] + r * math.sin(th) * math.cos(ph), centro[1] + r * math.sin(th) * math.sin(ph),
                            centro[2] + r * math.cos(th)))
        return pts

    def test_ojo_con_cornea_no_se_hunde_por_los_lados(self):
        # piel que roza el ojo por los lados (a 1,0 radios de la esfera), con la córnea libre por delante
        c, r = (3.5, 2.5, 7.0), 1.0
        pts = self._ojo_con_cornea(c, r)
        caja = tuple((min(p[k] for p in pts) + max(p[k] for p in pts)) / 2.0 for k in range(3))
        rc = max(max(p[k] for p in pts) - min(p[k] for p in pts) for k in range(3)) / 2.0
        piel = []
        for a in range(0, 360, 10):
            for e in (0.55, 0.7):  # anillo del borde del párpado, a los lados de la córnea
                piel.append((c[0] + 1.0 * r * math.sin(e) * math.cos(math.radians(a)),
                             c[1] + 1.0 * r * math.sin(e) * math.sin(math.radians(a)), c[2] + r * math.cos(e) + 0.03))
        ojos = {"L": (caja, rc)}
        sin_perfil = self.r.ajuste_ojos(piel, ojos)["L"]
        con_perfil = self.r.ajuste_ojos(piel, ojos, perfiles={"L": self.r.perfil_ojo(pts, caja)})["L"]
        # con la caja (que envuelve la córnea) se hunde; con la forma de verdad, mucho menos
        self.assertLess(caja[2] - con_perfil[0][2], 0.5 * (caja[2] - sin_perfil[0][2]))
        # y la piel queda fuera del ojo ya movido (salvo lo poco que se tolera)
        d = con_perfil[0][2] - caja[2]
        movido = [(p[0], p[1], p[2] + d) for p in pts]
        perfil = self.r.perfil_ojo(movido, con_perfil[0])
        dentro = [p for p in piel if self.r._radio_perfil(perfil, [p[k] - con_perfil[0][k] for k in range(3)])[1]
                  < self.r._radio_perfil(perfil, [p[k] - con_perfil[0][k] for k in range(3)])[0] - 1e-6]
        self.assertLessEqual(len(dentro), self.r.TOLERA_VERTICES)

    def test_ojos_en_espejo_y_sin_atravesar(self):
        m = self._cara_con_boca_y_ojos()
        ojos = {"L": ((3.5, 2.5, 8.2), 1.6), "R": ((-3.4, 2.6, 7.9), 1.5)}
        piel = m.puntos
        self.assertLess(min(self.r.holgura_ojo(piel, c, r) for c, r in ojos.values()), 1.0)
        nuevos = self.r.ajuste_ojos(piel, ojos)
        (cl, rl), (cr, rr) = nuevos["L"], nuevos["R"]
        self.assertAlmostEqual(cl[0], -cr[0])
        self.assertEqual((cl[1], cl[2], rl), (cr[1], cr[2], rr))
        for c, r in nuevos.values():
            self.assertGreaterEqual(self.r.holgura_ojo(piel, c, r), self.r.HOLGURA_OJO - 1e-6)
        _, ciclos, ind = self.r.reconocer(m, nuevos)
        n = len(m.caras)
        anillo = self.r.cuenca(m, ciclos[ind["L"]], cl, rl)
        self.assertTrue(all(m.etiquetas[i] == self.r.CUENCA for i in range(n, len(m.caras))))
        for v in anillo:
            d = math.sqrt(sum((m.puntos[v][k] - cl[k]) ** 2 for k in range(3)))
            self.assertAlmostEqual(d, self.r.RADIO_CUENCA * rl)
        self.assertEqual(self.r.no_manifold(m), [])

    def test_auditoria_del_modelo(self):
        """Lo que salió en la cabeza del chico realista: formas ocultas que agrandan el ojo, piezas sin congelar,
        cuencas cerradas, boca hundida, datos viejos y restos."""
        caja = sintetica.caja()
        (x0, _, _), (x1, _, _) = caja
        ancho = x1 - x0
        ojos = sintetica.rasgos()["ojos"]
        (cl, rl) = ojos["L"]
        caja_ojo = (tuple(c - rl for c in cl), tuple(c + rl for c in cl))
        datos = {"es_malla": True, "caras": 8000, "ngons": 0, "historial": False, "congelada": True,
                 "pivote_origen": True, "caja": caja, "simetria": 1.0, "ojos": ojos,
                 "bordes": {"boca": {"hueco": 0.3}, "parpados": {"L": {}, "R": {}}}, "boca_interior": True,
                 "formas_sobrantes": {}, "sin_congelar": [], "piezas": {"ojo_L": caja_ojo},
                 "comisura_hundida": 0.05, "restos": [], "datos_viejos": {"faltan": [], "guias_fuera": 0}}
        self.assertTrue(all(r.estado == "bien" for r in comprobaciones.revisar(datos)))
        # un ojo tan grande como la cabeza (la forma intermedia de antes de congelar) bloquea
        datos["piezas"] = {"ojo_L": ((-10.0, 0.0, -5.0), (10.0, 60.0, 15.0))}
        res = {r.clave: r for r in comprobaciones.revisar(datos)}
        self.assertEqual(res["chk_medidas"].estado, "error")
        self.assertTrue(comprobaciones.bloquea(list(res.values())))
        # el ojo izquierdo en el lado derecho, también
        datos["piezas"] = {"ojo_L": (tuple((-c if i == 0 else c) - rl for i, c in enumerate(cl)),
                                     tuple((-c if i == 0 else c) + rl for i, c in enumerate(cl)))}
        self.assertEqual({r.clave: r for r in comprobaciones.revisar(datos)}["chk_medidas"].estado, "error")
        self.assertLess(rl, comprobaciones.MAX_RADIO_OJO * ancho)
        datos.update({"piezas": {"ojo_L": caja_ojo}, "formas_sobrantes": {"OJO": 1}, "sin_congelar": ["group1"],
                      "bordes": {"boca": {"hueco": 0.3}, "parpados": {}}, "comisura_hundida": 0.35,
                      "restos": ["OJO_copia"], "datos_viejos": {"faltan": ["cabeza"], "guias_fuera": 30}})
        res = {r.clave: r for r in comprobaciones.revisar(datos)}
        for clave, arreglo in (("chk_formas", "formas"), ("chk_piezas_congeladas", "congelar"),
                               ("chk_parpados", None), ("chk_comisura", None), ("chk_restos", None),
                               ("chk_datos_viejos", "reiniciar")):
            self.assertEqual((res[clave].estado, res[clave].arreglo), ("aviso", arreglo), clave)
        self.assertEqual(res["chk_parpados"].valores, {"lados": "L, R"})
        self.assertEqual(comprobaciones.pendientes(list(res.values())), ["reiniciar", "formas", "congelar"])
        # sin cabeza, los datos viejos se dicen igual (para poder empezar de cero)
        res = comprobaciones.revisar({"es_malla": False, "datos_viejos": {"faltan": ["cabeza"], "guias_fuera": 0}})
        self.assertEqual([r.clave for r in res], ["chk_malla", "chk_datos_viejos"])

    def test_pendientes_en_orden(self):
        R = comprobaciones.Resultado
        res = [R("chk_boca_interior", "aviso", {}, "boca"), R("chk_historial", "aviso", {}, "historial"),
               R("chk_simetria", "bien", {}, None), R("chk_ojos_dentro", "aviso", {}, "ojos"),
               R("chk_cuencas", "aviso", {}, "ojos")]
        self.assertEqual(comprobaciones.pendientes(res), ["historial", "ojos", "boca"])

    def test_revisar_propone_los_arreglos(self):
        datos = {"es_malla": True, "caras": 8000, "ngons": 0, "historial": False, "congelada": True,
                 "pivote_origen": True, "caja": sintetica.caja(), "simetria": 0.4, "ojos": sintetica.rasgos()["ojos"],
                 "bordes": {"boca": sintetica.rasgos()["boca"], "agujeros": [[(0, 0, 0)] * 5]},
                 "normales_bloqueadas": 10, "aristas_duras": 0, "no_manifold": 3, "boca_interior": False,
                 "ojos_holgura": {"L": 0.9, "R": 1.1}, "ojos_espejo": 0.2, "cuencas": {"L": (1.2, False)},
                 "uv_no_manifold": 12}
        res = {r.clave: r for r in comprobaciones.revisar(datos)}
        for clave, arreglo in (("chk_simetria", "simetria"), ("chk_normales", "normales"),
                               ("chk_agujeros", "agujeros"), ("chk_ojos_dentro", "ojos"),
                               ("chk_ojos_espejo", "ojos"), ("chk_cuencas", "ojos"), ("chk_boca_interior", "boca"),
                               ("chk_uv", "uv")):
            self.assertEqual((res[clave].estado, res[clave].arreglo), ("aviso", arreglo), clave)
        self.assertEqual(res["chk_ojos_dentro"].valores, {"pct": 10})
        datos.update({"simetria": 1.0, "normales_bloqueadas": 0, "no_manifold": 0, "boca_interior": True,
                      "ojos_holgura": {"L": 1.02, "R": 1.02}, "ojos_espejo": 0.0, "cuencas": {"L": (1.2, True)},
                      "uv_no_manifold": 0})
        datos["bordes"]["agujeros"] = []
        self.assertEqual(comprobaciones.pendientes(comprobaciones.revisar(datos)), [])
