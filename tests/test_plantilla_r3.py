"""La plantilla (ronda 3): las cejas en el arco de la ceja de la propia cabeza, la plantilla que sugiere la cabeza
(un índice con su duda), el módulo cartoon que sigue a la plantilla, las escenas de antes y el selector con
«Automático» en Normal y en Avanzado."""

import math
import os
import shutil
import tempfile
import unittest
from unittest import mock

from facerig import api, escena, plantillas

import sintetica

D = 1.0


def perfil(z_de_y, y0=-0.1, y1=1.0, paso=0.01):
    """Un perfil como los de ``guias_maya.perfiles_ceja``: ``[(y, z)]`` de abajo arriba."""
    n = int(round((y1 - y0) / paso)) + 1
    return [(y0 + paso * i, z_de_y(y0 + paso * i)) for i in range(n)]


def con_pliegue(y):
    """Párpado que sale hasta y 0,08, pliegue hondo en 0,14 y el arco de la ceja en 0,32; la frente se va atrás."""
    if y < 0.0:
        return None
    if y <= 0.08:
        return 1.0 + 0.5 * y                      # el párpado sale hacia delante
    if y <= 0.14:
        return 1.04 - 2.0 * (y - 0.08)            # baja al pliegue: 0,92 en 0,14
    if y <= 0.32:
        return 0.92 + 1.5 * (y - 0.14)            # sube al arco: 1,19 en 0,32
    return 1.19 - 0.8 * (y - 0.32)                # la frente se va hacia atrás


class ArcoCeja(unittest.TestCase):
    def test_sube_por_encima_del_pliegue_hasta_el_arco(self):
        y, z = plantillas.arco_ceja(perfil(con_pliegue), 0.0, 0.10, D)
        self.assertAlmostEqual(y, 0.32, delta=0.011)
        self.assertAlmostEqual(z, 1.19, delta=0.02)

    def test_frente_lisa_lo_mas_bajo_que_puede_ir(self):
        y, _ = plantillas.arco_ceja(perfil(lambda y: 1.0), 0.0, 0.15, D)
        self.assertAlmostEqual(y, 0.15, delta=0.011)
        y, _ = plantillas.arco_ceja(perfil(lambda y: 1.0 - 0.5 * y), 0.0, 0.15, D)  # frente que se va atrás
        self.assertAlmostEqual(y, 0.15, delta=0.011)

    def test_frente_que_sale_poco_no_es_arco(self):
        # sale hacia delante menos que CEJA_PENDIENTE por unidad de altura: se queda abajo
        y, _ = plantillas.arco_ceja(perfil(lambda y: 1.0 + 0.2 * y), 0.0, 0.15, D)
        self.assertAlmostEqual(y, 0.15, delta=0.011)
        # sale más: sube con ella hasta donde se busca
        y, _ = plantillas.arco_ceja(perfil(lambda y: 1.0 + 0.5 * y), 0.0, 0.15, D)
        self.assertAlmostEqual(y, 0.15 + plantillas.CEJA_BUSCAR * D, delta=0.011)

    def test_no_busca_mas_arriba(self):
        lejos = 0.15 + plantillas.CEJA_BUSCAR * D + 0.1

        def con_bulto(y):
            return 1.0 + (0.5 if abs(y - lejos) < 0.03 else 0.0)
        y, _ = plantillas.arco_ceja(perfil(con_bulto), 0.0, 0.15, D)
        self.assertAlmostEqual(y, 0.15, delta=0.011)

    def test_se_queda_por_proporciones_si_ya_esta_bien(self):
        # en la subida al arco, saliendo menos de CEJA_HUNDIDA D menos que él: no se mueve (None)
        y_bien = 0.32 - 0.5 * plantillas.CEJA_HUNDIDA / 1.5
        self.assertIsNone(plantillas.arco_ceja(perfil(con_pliegue), 0.0, 0.10, D, y_bien))
        self.assertIsNone(plantillas.arco_ceja(perfil(lambda y: 1.0), 0.0, 0.15, D, 0.2))  # frente lisa
        # más abajo en la subida (hundida en la cuenca), en el pliegue o por debajo de lo mínimo: al arco
        y_hundida = 0.32 - 2.0 * plantillas.CEJA_HUNDIDA / 1.5
        for y_propia in (y_hundida, 0.12, 0.05):
            y, _ = plantillas.arco_ceja(perfil(con_pliegue), 0.0, 0.10, D, y_propia)
            self.assertAlmostEqual(y, 0.32, delta=0.011, msg=y_propia)
        # sin piel en esa altura (un agujero en el perfil): al arco
        con_hueco = [(y, None if abs(y - y_bien) < 0.015 else z) for y, z in perfil(con_pliegue)]
        y, _ = plantillas.arco_ceja(con_hueco, 0.0, 0.10, D, y_bien)
        self.assertAlmostEqual(y, 0.32, delta=0.011)

    def test_sin_piel_encima_del_parpado(self):
        self.assertIsNone(plantillas.arco_ceja(perfil(lambda y: None), 0.0, 0.1, D))
        self.assertIsNone(plantillas.arco_ceja([(-0.05, 1.0)], 0.0, 0.1, D))

    def test_altura_minima(self):
        prop = {"ceja_alto": 0.13}
        self.assertAlmostEqual(plantillas.altura_ceja(prop, 10.0, 1.0), 1.3)
        self.assertAlmostEqual(plantillas.altura_ceja(prop, 10.0, 3.0), plantillas.CEJA_SOBRE_PARPADO * 3.0)

    def test_borde_de_la_columna(self):
        abertura = {"x": [0.0, 1.0, 2.0, 3.0], "columnas": {1: (5.0, 4.0, None, None), 2: (5.4, 4.1, None, None)}}
        self.assertEqual(plantillas.borde_columna(abertura, 2.2, 9.0), 5.4)
        self.assertEqual(plantillas.borde_columna(abertura, 0.0, 9.0), 5.0)  # fuera: la esquina más cercana
        self.assertEqual(plantillas.borde_columna(None, 2.2, 9.0), 9.0)
        self.assertEqual(plantillas.x_cejas((2.0, 0.0, 0.0), 1.0),
                         [("L_ceja_int", 1.2), ("L_ceja_med", 2.05), ("L_ceja_ext", 2.95)])


class EstimarCejas(unittest.TestCase):
    """``plantillas.estimar`` con los perfiles de la ceja de la cabeza sintética y un arco encima del ojo."""

    def rasgos(self, con_perfiles=True, arco=None, caida=1.5):
        """Con el arco de la ceja en ``arco`` (1,4 por encima del párpado si no se da; D = 5): un bulto de 0,6 que
        cae ``caida`` por unidad de altura."""
        r = sintetica.rasgos()
        (ojo, radio) = r["ojos"]["L"]
        r["parpados"] = {"L": {"sup": (ojo[0], ojo[1] + 0.9 * radio, ojo[2] + 0.5 * radio),
                               "inf": (ojo[0], ojo[1] - 0.9 * radio, ojo[2] + 0.5 * radio)}}
        self.borde = ojo[1] + 0.9 * radio
        self.arco = self.borde + 1.4 if arco is None else arco
        if con_perfiles:
            perfiles = {}
            for nombre, x in plantillas.x_cejas(ojo, radio):
                pts = []
                for i in range(111):
                    y = ojo[1] - 0.5 + 0.05 * i
                    z = sintetica.sobre(x, y)[2] + max(0.0, 0.6 - caida * abs(y - self.arco))
                    pts.append((y, z))
                perfiles[nombre] = pts
            r["perfiles_ceja"] = perfiles
        return r

    def test_en_el_arco_y_exactas(self):
        pos, exactas = plantillas.estimar(self.rasgos())
        for lado in ("L", "R"):
            for tramo in ("int", "med", "ext"):
                nombre = "{}_ceja_{}".format(lado, tramo)
                self.assertAlmostEqual(pos[nombre][1], self.arco, delta=0.06, msg=nombre)
                self.assertIn(nombre, exactas)
        self.assertEqual(pos["R_ceja_med"][0], -pos["L_ceja_med"][0])

    def test_por_la_plantilla_si_ahi_ya_esta_el_arco(self):
        # el arco a la altura de la plantilla (ceja_alto D sobre el párpado) y el párpado más bajo en las esquinas
        # (como en las cabezas reales): las guías no se mueven y se pegan a la piel desde delante como las demás (no
        # son exactas)
        r = self.rasgos(con_perfiles=False)
        D_ = r["ojos"]["L"][0][1] - (r["boca"]["arriba"][1] + r["boca"]["abajo"][1]) / 2.0  # la D de ``estimar``
        alto = plantillas.PLANTILLAS["realista"]["ceja_alto"]
        x = dict(plantillas.x_cejas(*r["ojos"]["L"]))
        y = {n: self.borde + (alto + plantillas._CEJA[n][2]) * D_ for n in x}
        abertura = {"x": [x["L_ceja_int"], x["L_ceja_med"], x["L_ceja_ext"]],
                    "columnas": {0: (self.borde - 0.5, None), 1: (self.borde, None), 2: (self.borde - 0.5, None)}}
        r = self.rasgos(arco=y["L_ceja_med"], caida=0.5)
        r["abertura"] = abertura
        pos, exactas = plantillas.estimar(r)
        for nombre in x:
            self.assertEqual(pos[nombre][0], x[nombre])
            self.assertAlmostEqual(pos[nombre][1], y[nombre], places=6, msg=nombre)
            self.assertNotIn(nombre, exactas)
        # un arco más marcado 0,5 más arriba: la ceja de la plantilla queda hundida y sube a él
        r = self.rasgos(arco=y["L_ceja_med"] + 0.5)
        r["abertura"] = abertura
        pos, exactas = plantillas.estimar(r)
        for nombre in x:
            self.assertIn(nombre, exactas)
            self.assertAlmostEqual(pos[nombre][1], self.arco, delta=0.06, msg=nombre)

    def test_las_dos_plantillas_iguales_con_perfiles(self):
        a, _ = plantillas.estimar(self.rasgos(), "realista")
        b, _ = plantillas.estimar(self.rasgos(), "cartoon")
        for nombre in ("L_ceja_int", "L_ceja_med", "L_ceja_ext"):
            self.assertEqual(a[nombre], b[nombre])

    def test_sin_perfiles_por_proporciones_y_al_menos_lo_minimo(self):
        r = self.rasgos(con_perfiles=False)
        pos, exactas = plantillas.estimar(r, "cartoon")
        D_ = plantillas.medidas(pos)["D"]
        (_, radio) = r["ojos"]["L"]
        minimo = plantillas.altura_ceja(plantillas.PLANTILLAS["cartoon"], D_, radio)
        self.assertNotIn("L_ceja_med", exactas)
        self.assertGreaterEqual(pos["L_ceja_med"][1] - self.borde, minimo)


class Sugerencia(unittest.TestCase):
    # radio del ojo / D y abertura / D medidos como en el panel (con «Arreglar todo»): (r, a, plantilla, dudosa)
    CABEZAS = {"N1": (0.16307, 0.30169, "realista", False), "O2": (0.18830, 0.32012, "realista", True),
               "N2/O5": (0.20008, 0.36014, "cartoon", False), "O3": (0.23235, 0.36014, "cartoon", False),
               "N3/O1": (0.24282, 0.38851, "cartoon", False), "O4": (0.27677, 0.42900, "cartoon", False)}
    # la misma cabeza inclinada 4° y 8° hacia delante o hacia atrás (giro en X), con «Arreglar todo»
    INCLINADAS = {"N1": [(0.16163, 0.29093), (0.16729, 0.30948), (0.15858, 0.28544)],
                  "N2/O5": [(0.19451, 0.35011), (0.20628, 0.36099), (0.19043, 0.33325)],
                  "N3/O1": [(0.23371, 0.37394), (0.25297, 0.40476), (0.22666, 0.36266)],
                  "O2": [(0.18260, 0.31042), (0.19423, 0.33020), (0.17608, 0.30815)]}

    def test_las_ocho(self):
        for nombre, (r, a, plantilla, dudosa) in self.CABEZAS.items():
            s = plantillas.sugerir_plantilla(r * 10.0, a * 10.0, 10.0)
            self.assertEqual((s["plantilla"], s["dudosa"]), (plantilla, dudosa), nombre)
            self.assertAlmostEqual(s["indice"], plantillas.indice_ojo(r, a), places=3)

    def test_inclinada_nunca_dice_lo_contrario_sin_dudar(self):
        for nombre, medidas in self.INCLINADAS.items():
            esperada = self.CABEZAS[nombre][2]
            for r, a in medidas:
                s = plantillas.sugerir_plantilla(r, a, 1.0)
                self.assertTrue(s["plantilla"] == esperada or s["dudosa"], (nombre, r, a, s))

    def test_la_duda_es_mas_ancha_que_el_ruido(self):
        ruido = max(abs(math.log(plantillas.indice_ojo(r, a) / plantillas.indice_ojo(*self.CABEZAS[n][:2])))
                    for n, medidas in self.INCLINADAS.items() for r, a in medidas[:2])  # 4°
        self.assertGreater(plantillas.SUGERIR_DUDA, ruido)

    def test_escala_y_limite(self):
        a = plantillas.sugerir_plantilla(2.0, 3.6, 10.0)
        for k in (0.43, 2.3):
            self.assertEqual(plantillas.sugerir_plantilla(2.0 * k, 3.6 * k, 10.0 * k), a)
        self.assertAlmostEqual(plantillas.indice_ojo(plantillas.SUGERIR_OJO, plantillas.SUGERIR_ABERTURA), 1.0)
        # un ojo pequeño con una abertura justo en su límite ya no queda en el aire: el índice lo deja claro
        self.assertFalse(plantillas.sugerir_plantilla(1.0, 10.0 * plantillas.SUGERIR_ABERTURA, 10.0)["dudosa"])

    def test_sin_datos(self):
        self.assertIsNone(plantillas.sugerir_plantilla(None, 3.0, 10.0))
        self.assertIsNone(plantillas.sugerir_plantilla(2.0, None, 10.0))
        self.assertIsNone(plantillas.sugerir_plantilla(2.0, 3.0, 0.0))


class ModuloDePlantilla(unittest.TestCase):
    """``api._modulo_de_plantilla``: el módulo cartoon sigue a la plantilla sin quitar el que puso el usuario."""

    def datos(self, **k):
        d = {"plantilla": "realista", "modulos": ["mandibula", "ojos"], "plantilla_modulos": None,
             "cartoon_de_plantilla": False}
        d.update(k)
        return d

    def test_pone_y_quita_el_suyo(self):
        d = self.datos(plantilla="cartoon")
        api._modulo_de_plantilla(d)
        self.assertIn("cartoon", d["modulos"])
        self.assertTrue(d["cartoon_de_plantilla"])
        self.assertEqual(d["plantilla_modulos"], "cartoon")
        d["plantilla"] = "realista"
        api._modulo_de_plantilla(d)
        self.assertNotIn("cartoon", d["modulos"])
        self.assertFalse(d["cartoon_de_plantilla"])

    def test_el_del_usuario_se_queda(self):
        d = self.datos(modulos=["mandibula", "cartoon"], plantilla_modulos="realista")  # lo puso el usuario
        for plantilla in ("cartoon", "realista", "cartoon", "realista"):
            d["plantilla"] = plantilla
            api._modulo_de_plantilla(d)
            self.assertIn("cartoon", d["modulos"], plantilla)
            self.assertFalse(d["cartoon_de_plantilla"])

    def test_sin_cambio_de_plantilla_no_toca_nada(self):
        # el usuario quitó el que puso la plantilla: al volver a colocar con la misma, no vuelve
        d = self.datos(plantilla="cartoon", plantilla_modulos="cartoon", cartoon_de_plantilla=True)
        api._modulo_de_plantilla(d)
        self.assertNotIn("cartoon", d["modulos"])
        self.assertFalse(d["cartoon_de_plantilla"])
        # lo vuelve a poner él: es suyo
        d["modulos"].append("cartoon")
        d["plantilla"] = "realista"
        api._modulo_de_plantilla(d)
        self.assertIn("cartoon", d["modulos"])


class _CmdsDatos(object):
    """Lo justo de ``maya.cmds`` para ``escena.leer``: el nodo de datos con ``guardado`` (None: sin nodo)."""

    def __init__(self, guardado):
        import json
        self.texto = None if guardado is None else json.dumps(guardado)

    def objExists(self, nombre):
        return self.texto is not None

    def getAttr(self, plug):
        return self.texto


class EscenasDeAntes(unittest.TestCase):
    def leer(self, guardado):
        with mock.patch.object(escena, "cmds", _CmdsDatos(guardado)):
            return escena.leer()

    def test_la_realista_de_antes_va_en_automatico_y_la_cartoon_queda_elegida(self):
        d = self.leer({"plantilla": "realista", "modulos": ["mandibula", "cartoon"]})
        self.assertFalse(d["plantilla_elegida"])
        self.assertEqual(d["plantilla_modulos"], "realista")
        self.assertFalse(d["cartoon_de_plantilla"])  # el módulo cartoon de una escena realista lo puso el usuario
        d = self.leer({"plantilla": "cartoon", "modulos": ["mandibula", "cartoon"]})
        self.assertTrue(d["plantilla_elegida"])
        self.assertTrue(d["cartoon_de_plantilla"])

    def test_las_de_ahora_como_estan(self):
        d = self.leer({"plantilla": "realista", "plantilla_elegida": True, "plantilla_modulos": "cartoon",
                       "cartoon_de_plantilla": True})
        self.assertTrue(d["plantilla_elegida"])
        self.assertEqual(d["plantilla_modulos"], "cartoon")
        self.assertTrue(d["cartoon_de_plantilla"])
        self.assertIsNone(self.leer(None)["plantilla_modulos"])


try:
    from PySide6 import QtWidgets  # noqa: F401
    HAY_QT = True
except ImportError:  # python sin Qt: las pruebas del panel se saltan
    HAY_QT = False


@unittest.skipUnless(HAY_QT, "sin PySide6")
class Selector(unittest.TestCase):
    """El selector de la plantilla con «Automático», en Normal y en Avanzado, con un controlador falso que coloca las
    guías como ``api.colocar_guias`` (la cabeza sugiere ``sugerida``)."""

    def setUp(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6 import QtWidgets
        self.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        from falsos import ControladorFalso
        from facerig.ajustes import Ajustes
        from facerig.panel import PanelFaceRig

        class ControladorConPlantilla(ControladorFalso):
            def __init__(self, *a):
                super(ControladorConPlantilla, self).__init__(*a)
                self.sugerida = {"plantilla": "cartoon", "r_D": 0.2, "abertura_D": 0.36, "indice": 1.055,
                                 "dudosa": False}
                self.colocadas = []
                self._datos.update(plantilla_elegida=False, sugerencia=None, plantilla_modulos=None,
                                   cartoon_de_plantilla=False)

            def colocar_guias(self, plantilla=None):
                n = super(ControladorConPlantilla, self).colocar_guias(plantilla)
                self.colocadas.append(plantilla)
                d = self._datos
                if plantilla:
                    d.update(plantilla=plantilla, plantilla_elegida=True)
                d["sugerencia"] = dict(self.sugerida)
                if not d["plantilla_elegida"] and not self.sugerida["dudosa"]:
                    d["plantilla"] = self.sugerida["plantilla"]
                api._modulo_de_plantilla(d)
                return n

        self.carpeta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.carpeta, True)
        ajustes = Ajustes(self.carpeta)
        ajustes["modo"] = "sencillo"
        self.c = ControladorConPlantilla(ajustes, os.path.join(self.carpeta, "poses.json"))
        self.p = PanelFaceRig(self.c)
        self.preguntas = []
        self.respuesta = True
        self.p._pregunta = lambda *a, **k: self.preguntas.append(a) or self.respuesta

    def tearDown(self):
        self.p.cerrar()
        self.p.close()
        self.p.deleteLater()

    def test_automatico_de_entrada_y_tras_preparar(self):
        sel = self.p.selector_plantilla
        self.assertEqual(sorted(sel.botones), ["auto", "cartoon", "realista"])
        self.assertEqual(sel.valor(), "auto")
        self.assertIn("Automático", self.p.etiqueta_plantilla.text())
        self.p.boton_preparar.click()
        self.assertEqual(self.c.colocadas, [None])
        d = self.c.datos()
        self.assertEqual((d["plantilla"], d["plantilla_elegida"]), ("cartoon", False))
        self.assertIn("cartoon", d["modulos"])
        self.assertEqual(sel.valor(), "auto")
        self.assertIn("1.055", self.p.etiqueta_plantilla.text())   # lo que sugiere la cabeza
        self.assertTrue(sel.isEnabled())                            # con guías se puede cambiar

    def test_cambiar_tras_preparar_pregunta_y_vuelve_a_colocar(self):
        self.p.boton_preparar.click()
        self.p.selector_plantilla.botones["realista"].click()
        self.assertEqual(self.preguntas[-1][:2], ("plantilla_cambiar_titulo", "plantilla_cambiar"))
        self.assertEqual(self.c.colocadas, [None, "realista"])
        d = self.c.datos()
        self.assertEqual((d["plantilla"], d["plantilla_elegida"]), ("realista", True))
        self.assertNotIn("cartoon", d["modulos"])  # lo había puesto la plantilla
        self.assertEqual(self.p.selector_plantilla.valor(), "realista")
        # y de vuelta a Automático: otra vez la que sugiere la cabeza
        self.p.selector_plantilla.botones["auto"].click()
        self.assertEqual(self.c.colocadas, [None, "realista", None])
        d = self.c.datos()
        self.assertEqual((d["plantilla"], d["plantilla_elegida"]), ("cartoon", False))
        self.assertEqual(self.p.selector_plantilla.valor(), "auto")

    def test_si_dice_que_no_se_queda_como_estaba(self):
        self.p.boton_preparar.click()
        self.respuesta = False
        self.p.selector_plantilla.botones["realista"].click()
        self.assertEqual(self.c.colocadas, [None])
        self.assertFalse(self.c.datos()["plantilla_elegida"])
        self.assertEqual(self.p.selector_plantilla.valor(), "auto")

    def test_sin_guias_solo_se_apunta(self):
        self.p.selector_plantilla.botones["cartoon"].click()
        self.assertEqual(self.preguntas, [])
        self.assertEqual(self.c.colocadas, [])
        d = self.c.datos()
        self.assertEqual((d["plantilla"], d["plantilla_elegida"]), ("cartoon", True))
        self.p.selector_plantilla.botones["auto"].click()
        self.assertFalse(self.c.datos()["plantilla_elegida"])

    def test_con_rig_no_se_cambia(self):
        self.p.boton_preparar.click()
        self.c._rig = True
        self.p.refrescar()
        self.assertFalse(self.p.selector_plantilla.isEnabled())

    def test_avanzado_igual(self):
        combo = self.p.combo_plantilla
        self.assertEqual([combo.itemData(i) for i in range(combo.count())], ["auto", "realista", "cartoon"])
        self.p.boton_preparar.click()
        self.p._refrescar_preparar()
        self.assertEqual(combo.currentData(), "auto")
        combo.setCurrentIndex(combo.findData("cartoon"))
        self.assertEqual(self.preguntas[-1][:2], ("plantilla_cambiar_titulo", "plantilla_cambiar"))
        self.assertEqual(self.c.colocadas, [None, "cartoon"])
        self.assertEqual((self.c.datos()["plantilla"], self.c.datos()["plantilla_elegida"]), ("cartoon", True))
        self.assertEqual(self.p.selector_plantilla.valor(), "cartoon")


if __name__ == "__main__":
    unittest.main()
