"""Lo que une las partes de FaceRig, sin Maya (o con lo de Maya hecho a mano): la boca del mapa a la altura de los
dientes y una sola lista de caras de piel, la plantilla de las escenas de antes y las formas que FaceRig rehace solo
(ni se exportan ni se importan)."""

import json
import os
import shutil
import tempfile
import unittest
from unittest import mock

import cara_malla
import sintetica
from facerig import api, escena, formas, formas_maya, plantillas, reparar, rig_maya, zonas
from facerig.ajustes import Ajustes

OJOS = cara_malla.ojos()


def _media(puntos, cara, eje):
    return sum(puntos[v][eje] for v in cara) / len(cara)


def _con_desgarro(boca, y=6.0, media=0.5, alto=0.15):
    """Cara de ``cara_malla`` con un agujero en el centro, a la altura del mentón (lejos de los dientes)."""
    m = cara_malla.cara(boca=boca)
    P = m.puntos
    m.quitar_caras([f for f, c in enumerate(m.caras)
                    if abs(_media(P, c, 0)) < media and abs(_media(P, c, 1) - y) < alto])
    return m


class MapaConDientes(unittest.TestCase):
    """``zonas.Mapa`` reconoce la boca como al revisar la cabeza: el borde a la altura de los dientes."""

    def test_un_desgarro_lejos_de_los_dientes_no_es_la_boca(self):
        m = _con_desgarro("cerrada")
        sin = zonas.Mapa(m, OJOS)
        self.assertAlmostEqual(sin.media_boca(), 0.5)  # sin los dientes, el desgarro del mentón hace de boca
        self.assertLess(max(m.puntos[v][1] for v in sin.boca[0] + sin.boca[1]), 6.5)
        con = zonas.Mapa(m, OJOS, cara_malla.Y_BOCA)
        self.assertIsNone(con.boca)  # con ellos no hay boca: las zonas salen de las guías
        lados = zonas.Lados(m.puntos, cara_malla.guias(), plantillas.medidas(cara_malla.guias()), con)
        self.assertFalse(lados.con_boca())

    def test_con_la_boca_abierta_es_la_de_los_dientes(self):
        m = _con_desgarro("abierta")
        mapa = zonas.Mapa(m, OJOS, cara_malla.Y_BOCA)
        ys = [m.puntos[v][1] for v in mapa.boca[0] + mapa.boca[1]]
        self.assertLess(abs(min(ys) - cara_malla.Y_BOCA), 0.3)
        self.assertLess(abs(max(ys) - cara_malla.Y_BOCA), 0.3)
        self.assertAlmostEqual(mapa.media_boca(), 2.5)

    def test_una_sola_lista_de_caras_de_piel(self):
        # con el saco de la boca sin etiquetar (de la propia malla) hay piel que no se ve de frente: ``tapados``
        # la busca con las mismas caras de piel que usan los párpados (``caras_piel``)
        m = cara_malla.cara()
        _, ciclos, ind = reparar.reconocer(m, OJOS)
        reparar.saco_boca(m, ciclos[ind["boca"]], cara_malla.OJO[1] - cara_malla.Y_BOCA)
        m.etiquetas = [None] * len(m.caras)
        mapa = zonas.Mapa(m, OJOS)
        self.assertFalse(hasattr(mapa, "_caras_piel"))
        self.assertEqual(mapa.caras_piel, [c for f, c in enumerate(m.caras) if m.piel(f)])
        caja = (-3.0, 3.0, cara_malla.Y_BOCA - 1.5, cara_malla.Y_BOCA + 1.5)
        self.assertTrue(mapa.tapados(caja, 0.05))
        mapa.caras_piel = []
        self.assertEqual(mapa.tapados(caja, 0.05), set())


class _CmdsDatos(object):
    """Lo de ``maya.cmds`` que usa ``escena``: el nodo de datos con su texto."""

    def __init__(self, guardado=None):
        self.texto = None if guardado is None else json.dumps(guardado)

    def objExists(self, nodo):
        return self.texto is not None

    def getAttr(self, plug):
        return self.texto

    def createNode(self, tipo, name=None):
        self.texto = ""
        return name

    def addAttr(self, *args, **kwargs):
        pass

    def setAttr(self, plug, valor, type=None):
        self.texto = valor


class EscenasDeAntes(unittest.TestCase):
    """Escenas guardadas antes de ``plantilla_elegida``: la plantilla guardada cuenta como elegida."""

    def _leer(self, guardado):
        with mock.patch.object(escena, "cmds", _CmdsDatos(guardado)):
            return escena.leer()

    def test_la_plantilla_guardada_cuenta_como_elegida(self):
        for plantilla in ("realista", "cartoon"):
            datos = self._leer({"plantilla": plantilla, "guias": {"C_cuello": [0, 1, 2]}})
            self.assertEqual(datos["plantilla"], plantilla)
            self.assertTrue(datos["plantilla_elegida"])

    def test_las_de_ahora_se_quedan_como_estan(self):
        self.assertFalse(self._leer({"plantilla": "realista", "plantilla_elegida": False})["plantilla_elegida"])
        self.assertTrue(self._leer({"plantilla": "cartoon", "plantilla_elegida": True})["plantilla_elegida"])
        self.assertFalse(self._leer(None)["plantilla_elegida"])          # sin nodo de datos
        self.assertFalse(self._leer({})["plantilla_elegida"])            # nodo vacío
        self.assertFalse(self._leer({"paso": 1})["plantilla_elegida"])   # sin plantilla guardada

    def _colocar(self, guardado):
        """``colocar_guias`` en una escena con esos datos, con una cabeza que sugiere claramente cartoon."""
        cmds_ = _CmdsDatos(guardado)
        pos = sintetica.guias()
        sugerencia = {"plantilla": "cartoon", "r_D": 0.3, "abertura_D": 0.5, "dudosa": False}
        carpeta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, carpeta, True)
        c = api.Controlador(Ajustes(carpeta))
        with mock.patch.object(escena, "cmds", cmds_), \
                mock.patch.object(api.deteccion_maya, "resolver", lambda d: d), \
                mock.patch.object(api.guias_maya, "rasgos", lambda mallas: {}), \
                mock.patch.object(api.guias_maya, "estimar", lambda mallas, plantilla, medidos=None: (pos, None)), \
                mock.patch.object(api.guias_maya, "sugerencia", lambda medidos, p: dict(sugerencia)), \
                mock.patch.object(api.guias_maya, "crear", lambda *a, **k: None), \
                mock.patch.object(api.guias_maya, "mostrar_zona", lambda *a, **k: None), \
                mock.patch.object(api.Controlador, "_cabeza", lambda self: "cabeza"), \
                mock.patch.object(api.Controlador, "construido", lambda self: False), \
                mock.patch.object(api.Controlador, "_encuadrar_guias", lambda self: None):
            c.colocar_guias()
            return escena.leer()

    def test_colocar_guias_no_cambia_sola_la_plantilla_de_antes(self):
        datos = self._colocar({"plantilla": "realista", "mallas": {"cabeza": "cabeza"}})
        self.assertEqual(datos["plantilla"], "realista")
        self.assertTrue(datos["plantilla_elegida"])
        self.assertEqual(datos["sugerencia"]["plantilla"], "cartoon")  # se sigue enseñando en el panel
        # una escena de ahora sin plantilla elegida sí toma la sugerida
        datos = self._colocar({"plantilla": "realista", "plantilla_elegida": False, "mallas": {"cabeza": "cabeza"}})
        self.assertEqual(datos["plantilla"], "cartoon")
        self.assertFalse(datos["plantilla_elegida"])


class FormasAutomaticas(unittest.TestCase):
    """Las formas que FaceRig rehace solo no son del usuario: ni se exportan ni se importan."""

    AUTOMATICAS = ([formas.nombre_pegar(b) for b in range(1, formas.N_PEGAR + 1)]
                   + [rig_maya._RENDIJA.format(cual, lado) for lado in "LR" for cual in ("sup", "inf")]
                   + [rig_maya._TAMANO_OJO.format(lado) for lado in "LR"])

    def test_cuales_son(self):
        for n in self.AUTOMATICAS:
            self.assertTrue(formas_maya.automatica(n), n)
        for n in formas.lista(cerrar_labios=True):  # las que se esculpen (las del panel)
            self.assertFalse(formas_maya.automatica(n), n)

    def test_exportar_e_importar(self):
        carpeta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, carpeta, True)
        ruta = os.path.join(carpeta, "formas.json")
        suyas = ["sonrisa_L", "boca_cerrada_corr", "cerrar_labios"]
        todas = {n: ([1, 2], [(0.1, 0.0, 0.0), (0.0, 0.2, 0.0)]) for n in suyas + self.AUTOMATICAS}
        with mock.patch.object(formas_maya, "leer_todas", lambda bs=None: todas):
            self.assertEqual(formas_maya.exportar(ruta, 10), len(suyas))
        with open(ruta, encoding="utf-8") as f:
            self.assertEqual(sorted(json.load(f)["formas"]), sorted(suyas))
        # un archivo de antes con las automáticas: solo se cargan las del usuario
        with open(ruta, "w", encoding="utf-8") as f:
            json.dump({"facerig_formas": 1, "vertices": 10,
                       "formas": {n: {"i": [1], "d": [[0.0, 0.3, 0.0]]} for n in todas}}, f)
        escritas = []
        with mock.patch.object(formas_maya, "alias", lambda bs=None: {n: i for i, n in enumerate(todas)}), \
                mock.patch.object(formas_maya, "escribir", lambda n, i, d, bs=None: escritas.append(n)):
            cargadas = formas_maya.importar(ruta, 10)
        self.assertEqual(sorted(cargadas), sorted(suyas))
        self.assertEqual(sorted(escritas), sorted(suyas))


if __name__ == "__main__":
    unittest.main()
