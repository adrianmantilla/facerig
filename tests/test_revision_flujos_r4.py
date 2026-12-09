"""Revisión de la ronda 4 de los flujos: lo que la revisión encontró y arregló.

* Espejo de pesos: los vértices sin pareja exacta toman los pesos del punto más cercano en la malla en reposo
  también con la cara en otra pose (antes se buscaba en la cara posada y el espejo cambiaba con la pose).
* Ctrl+Z y Rehacer devuelven también la piel que va en arco (los ``blendWeights``, escritos por OpenMaya): deshacer
  Pesos iniciales o Espejo después de pintar los párpados ya no deja la mezcla de los pesos deshechos.
* Después de pintar, un Ctrl+Z o un Rehacer que cambie los pesos vuelve a rehacer lo que sale de ellos (fuera de la
  cola): ya no se queda calculado con los pesos de una pincelada deshecha.

Sin Maya: lo de Maya hecho a mano.
"""

import contextlib
import os
import shutil
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from facerig import api, deshacer_maya, nombres, pesos, rig_maya  # noqa: E402

from test_flujos_r4 import _CmdsDeshacer, _controlador  # noqa: E402


# --- espejo: el más cercano, con la cara en reposo --------------------------------------------------------------


class EspejoEnReposo(unittest.TestCase):
    def setUp(self):
        self.c, carpeta = _controlador()
        self.addCleanup(shutil.rmtree, carpeta, True)

    def _cercanos(self, falla=None):
        orden = []
        envolvente = {"v": 1.0}

        @contextlib.contextmanager
        def en_reposo():
            orden.append("reposo")
            try:
                yield
            finally:
                orden.append("pose")

        def copiar(**kwargs):
            orden.append(("copySkinWeights", envolvente["v"]))
            if falla:
                raise falla

        def poner(plug, valor):
            envolvente["v"] = valor
            orden.append(("envolvente", valor))

        with mock.patch.object(api.cmds, "objExists", lambda n: True, create=True), \
                mock.patch.object(api.cmds, "getAttr", lambda plug: envolvente["v"], create=True), \
                mock.patch.object(api.cmds, "setAttr", poner, create=True), \
                mock.patch.object(api.cmds, "copySkinWeights", copiar, create=True), \
                mock.patch.object(api.rig_maya, "_cara_en_reposo", en_reposo), \
                mock.patch.object(api.rig_maya, "leer_pesos", lambda skin, malla: {"C_cabeza_jnt": [1.0]}):
            try:
                r = self.c._pesos_mas_cercanos("cab", "L")
            except RuntimeError as error:
                r = error
        return r, orden, envolvente["v"]

    def test_copia_con_la_cara_en_reposo_y_las_formas_apagadas(self):
        r, orden, envolvente = self._cercanos()
        self.assertEqual(r, {"C_cabeza_jnt": [1.0]})
        self.assertEqual(orden, ["reposo", ("envolvente", 0.0), ("copySkinWeights", 0.0), ("envolvente", 1.0),
                                 "pose"])
        self.assertEqual(envolvente, 1.0)

    def test_si_falla_vuelven_la_pose_y_las_formas(self):
        r, orden, envolvente = self._cercanos(falla=RuntimeError("no"))
        self.assertIsInstance(r, RuntimeError)
        self.assertEqual(orden[0], "reposo")
        self.assertEqual(orden[-2:], [("envolvente", 1.0), "pose"])
        self.assertEqual(envolvente, 1.0)


# --- la piel en arco se deshace ---------------------------------------------------------------------------------


class _Componente(object):
    def __init__(self):
        self.indices = []

    def create(self, tipo):
        return self

    def addElements(self, indices):
        self.indices = list(indices)


class _Seleccion(object):
    def add(self, nombre):
        self.nombre = nombre

    def getDependNode(self, i):
        return self.nombre


class _OM(object):
    """Lo de ``maya.api.OpenMaya`` que usa ``rig_maya._poner_mezcla``."""

    class MFn(object):
        kMeshVertComponent = "vtx"

    MSelectionList = _Seleccion
    MFnSingleIndexedComponent = _Componente

    @staticmethod
    def MDoubleArray(valores):
        return list(valores)


class _SkinFalso(object):
    def __init__(self, mezcla):
        self.mezcla = list(mezcla)
        self.escrituras = 0

    def getBlendWeights(self, malla, comp):
        return [self.mezcla[i] for i in comp.indices]

    def setBlendWeights(self, malla, comp, valores):
        self.escrituras += 1
        for i, v in zip(comp.indices, valores):
            self.mezcla[i] = v


class MezclaDeshacible(unittest.TestCase):
    def _con_maya(self, skin, cmds_):
        oma = mock.Mock()
        oma.MFnSkinCluster = lambda nodo: skin
        return [mock.patch.object(rig_maya, "om", _OM), mock.patch.object(rig_maya, "oma", oma),
                mock.patch.object(rig_maya.malla_maya, "dag", lambda x: x),
                mock.patch.object(rig_maya.malla_maya, "forma_de", lambda x: x),
                mock.patch.object(deshacer_maya, "cmds", cmds_)]

    def test_ctrl_z_y_rehacer_devuelven_la_mezcla(self):
        skin = _SkinFalso([0.0, 0.0, 1.0, 0.0])
        cmds_ = _CmdsDeshacer()
        with contextlib.ExitStack() as pila:
            for p in self._con_maya(skin, cmds_):
                pila.enter_context(p)
            rig_maya._poner_mezcla("frn_skin", "cab", [1, 2], [1.0, 0.0])
            self.assertEqual(skin.mezcla, [0.0, 1.0, 0.0, 0.0])
            self.assertEqual(cmds_.lista, [("comando",)])  # entra en la cola
            cmds_.deshacer()  # Ctrl+Z
            self.assertEqual(skin.mezcla, [0.0, 0.0, 1.0, 0.0])
        # sin grabar (o sin el plugin): se escribe sin más
        skin = _SkinFalso([0.0, 0.0])
        cmds_ = _CmdsDeshacer(grabando=False)
        with contextlib.ExitStack() as pila:
            for p in self._con_maya(skin, cmds_):
                pila.enter_context(p)
            rig_maya._poner_mezcla("frn_skin", "cab", range(2), [1.0, 1.0])
        self.assertEqual((skin.mezcla, skin.escrituras, cmds_.lista), ([1.0, 1.0], 1, []))

    def test_la_mezcla_del_arco_pasa_por_poner_mezcla(self):
        sup, inf = pesos.parpado("L", "sup"), pesos.parpado("L", "inf")
        tabla = {pesos.CABEZA: [1.0, 0.5, 0.4], sup: [0.0, 0.5, 0.0], inf: [0.0, 0.0, 0.6]}
        puestos, atributos = [], {"frn_skin.skinningMethod": 0}
        cmds_ = mock.Mock()
        cmds_.getAttr = lambda plug: atributos[plug]
        cmds_.setAttr = lambda plug, valor: atributos.__setitem__(plug, valor)
        with mock.patch.object(rig_maya, "leer_pesos", lambda skin, malla: tabla), \
                mock.patch.object(rig_maya, "cmds", cmds_), \
                mock.patch.object(rig_maya, "_poner_mezcla",
                                  lambda skin, malla, indices, valores: puestos.append((list(indices), list(valores)))):
            n = rig_maya._mezcla_en_skin("frn_skin", "cab")
        self.assertEqual(puestos, [([0, 1, 2], pesos.mezcla_ojos(tabla))])
        self.assertEqual(n, sum(1 for b in pesos.mezcla_ojos(tabla) if b > 0.0))
        self.assertEqual(atributos["frn_skin.skinningMethod"], 2)


# --- después de pintar, Ctrl+Z vuelve a rehacer lo que sale de los pesos --------------------------------------


class _CmdsVigilar(object):
    """``scriptJob``, ``undoInfo`` y ``evalDeferred`` apuntados (los de ``_vigilar_deshacer``)."""

    def __init__(self):
        self.trabajos = {}
        self.diferidos = []
        self.nombre = ""

    def scriptJob(self, event=None, killWithScene=False, exists=None, kill=None, force=False):
        if event:
            self.trabajos[len(self.trabajos) + 1] = event
            return len(self.trabajos)
        if exists is not None:
            return exists in self.trabajos
        return None

    def undoInfo(self, query=False, redoName=False, undoName=False):
        return self.nombre

    def evalDeferred(self, f, lowestPriority=False):
        self.diferidos.append(f)

    def objExists(self, nombre):
        return True

    def disparar(self, evento, nombre):
        self.nombre = nombre
        for ev, f in self.trabajos.values():
            if ev == evento:
                f()


class VigilarDeshacer(unittest.TestCase):
    def setUp(self):
        self.c, carpeta = _controlador()
        self.addCleanup(shutil.rmtree, carpeta, True)

    def test_el_gancho_de_pintar_deja_vigilado_el_deshacer(self):
        hecho = []
        api_cmds = mock.Mock()
        api_cmds.about = lambda batch=False: False
        api_cmds.currentCtx = lambda: "selectSuperContext"
        trabajos = {}
        api_cmds.scriptJob = lambda event=None, killWithScene=False, exists=None, kill=None, force=False: (
            trabajos.setdefault(1, event[1]) and 1 if event else (exists in trabajos if exists else None))
        api_cmds.evalDeferred = lambda f: None
        with mock.patch.object(deshacer_maya, "cmds", _CmdsDeshacer()), mock.patch.object(api, "cmds", api_cmds), \
                mock.patch.object(api.Controlador, "_rehacer_de_los_pesos", lambda self: hecho.append("rehacer")), \
                mock.patch.object(api.Controlador, "_vigilar_deshacer", lambda self: hecho.append("vigilar")):
            self.c._al_dejar_de_pintar("artAttrSkinContext")
            trabajos[1]()
        self.assertEqual(hecho, ["rehacer", "vigilar"])

    def test_un_ctrl_z_ajeno_rehace_y_uno_de_facerig_solo_apunta(self):
        cmds_ = _CmdsVigilar()
        firmas = iter([1, 2, 3, 3])
        rehecho = []
        with mock.patch.object(api, "cmds", cmds_), \
                mock.patch.object(api.Controlador, "_firma_pesos", lambda self: next(firmas)), \
                mock.patch.object(api.Controlador, "_resincronizar", lambda self, ajeno=True: rehecho.append(ajeno)):
            self.c._vigilar_deshacer()
            self.assertEqual(self.c._firma_rehecha, 1)
            self.assertEqual(sorted(ev for ev, _ in cmds_.trabajos.values()), ["Redo", "Undo"])
            self.c._vigilar_deshacer()  # otra vez: los mismos trabajos, la firma nueva
            self.assertEqual((len(cmds_.trabajos), self.c._firma_rehecha), (2, 2))
            # dos Ctrl+Z seguidos (una acción de FaceRig y una pincelada): se mira una vez, al final
            cmds_.disparar("Undo", "facerig_espejar_pesos")
            cmds_.disparar("Undo", "artAttrSkinPaint")
            self.assertEqual(len(cmds_.diferidos), 1)
            cmds_.diferidos.pop()()
            # solo una acción de FaceRig: lo que sale de los pesos ya vuelve con ella
            cmds_.disparar("Redo", "facerig_espejar_pesos")
            cmds_.diferidos.pop()()
        self.assertEqual(rehecho, [True, False])

    def _resincronizar(self, firma, ajeno=True, pintando=False, falla=None):
        grabando = []
        cmds_ = _CmdsDeshacer()

        def rehacer(self_):
            grabando.append(cmds_.grabando)
            if falla:
                raise falla

        with mock.patch.object(deshacer_maya, "cmds", cmds_), \
                mock.patch.object(api.cmds, "warning", lambda texto: grabando.append("aviso"), create=True), \
                mock.patch.object(api.Controlador, "construido", lambda self: True), \
                mock.patch.object(api.Controlador, "_pintando", lambda self: pintando), \
                mock.patch.object(api.Controlador, "_firma_pesos", lambda self: firma), \
                mock.patch.object(api.Controlador, "_rehacer_de_los_pesos", rehacer):
            r = self.c._resincronizar(ajeno)
        return r, grabando, cmds_

    def test_resincronizar(self):
        self.c._firma_rehecha = 1
        # los pesos ya no son con los que se rehizo: se rehace fuera de la cola y se apunta la firma nueva
        r, grabando, cmds_ = self._resincronizar(2)
        self.assertEqual((r, grabando, self.c._firma_rehecha), (True, [False], 2))
        self.assertTrue(cmds_.grabando)
        # los mismos pesos: nada
        r, grabando, _ = self._resincronizar(2)
        self.assertEqual((r, grabando), (False, []))
        # deshecha una acción de FaceRig: solo la firma
        r, grabando, _ = self._resincronizar(3, ajeno=False)
        self.assertEqual((r, grabando, self.c._firma_rehecha), (False, [], 3))
        # mientras se pinta: nada (lo hace el gancho al dejar el pincel), y la firma se queda
        r, grabando, _ = self._resincronizar(4, pintando=True)
        self.assertEqual((r, grabando, self.c._firma_rehecha), (False, [], 3))
        # si falla, se avisa sin romper nada y vuelve a grabar
        r, grabando, cmds_ = self._resincronizar(5, falla=RuntimeError("no"))
        self.assertEqual((r, grabando, self.c._firma_rehecha), (False, [False, "aviso"], 5))
        self.assertTrue(cmds_.grabando)

    def test_sin_rig_no_hay_firma(self):
        with mock.patch.object(api.cmds, "objExists", lambda n: n != nombres.SKIN, create=True):
            self.assertIsNone(self.c._firma_pesos())


if __name__ == "__main__":
    unittest.main()
