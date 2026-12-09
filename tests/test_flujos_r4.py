"""Ronda 4 de los flujos del panel: que las herramientas no rompan el rig ni pierdan el trabajo del usuario.

* Con el rig hecho, Construir, Importar guías y la boca en reposo no tocan nada; Exportar guías da las del rig.
* Con el rig hecho, Auditar solo mira.
* Mensajes de Restablecer forma y Quitar animación.
* Ctrl+Z: un paso por acción, los pesos escritos por OpenMaya se deshacen y las poses de medir no se graban.
* Escenas de antes: los ids de las piezas se apuntan al abrirlas; la cabeza que falta, por su nombre.

Sin Maya: lo de Maya hecho a mano.
"""

import json
import os
import shutil
import tempfile
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6 import QtWidgets  # noqa: E402

from facerig import api, comprobaciones, deshacer_maya, rig_maya  # noqa: E402
from facerig.ajustes import Ajustes  # noqa: E402
from facerig.errores import ErrorFaceRig  # noqa: E402
from facerig.i18n import t  # noqa: E402

from falsos import ControladorFalso  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


def _controlador():
    carpeta = tempfile.mkdtemp()
    return api.Controlador(Ajustes(carpeta)), carpeta


class _Llamadas(object):
    def __init__(self):
        self.lista = []

    def __call__(self, nombre, devuelve=None):
        def f(*args, **kwargs):
            self.lista.append((nombre, args, kwargs))
            return devuelve
        return f

    def nombres(self):
        return [x[0] for x in self.lista]


class _PanelBase(object):
    """El panel (Avanzado) con el controlador falso, con piezas y guías."""

    def setUp(self):
        from facerig.panel import PanelFaceRig
        self.carpeta = tempfile.mkdtemp()
        self.ajustes = Ajustes(self.carpeta)
        self.ajustes["modo"] = "avanzado"
        self.c = ControladorFalso(self.ajustes, os.path.join(self.carpeta, "poses.json"))
        self.p = PanelFaceRig(self.c)
        self.p.show()
        self.c.detectar()
        self.c.colocar_guias()

    def tearDown(self):
        self.p.cerrar()
        self.p.close()
        self.p.deleteLater()
        shutil.rmtree(self.carpeta, ignore_errors=True)


# --- K, B, C, F · con el rig hecho no se toca lo que es del rig -------------------------------------------------


class ConElRigHecho(unittest.TestCase):
    """Construir e Importar guías fallan antes de tocar nada; Exportar guías da las del rig; la boca en
    reposo no cambia."""

    def setUp(self):
        self.c, carpeta = _controlador()
        self.addCleanup(shutil.rmtree, carpeta, True)

    def test_construir_no_toca_nada(self):
        ll = _Llamadas()
        with mock.patch.object(api.Controlador, "construido", lambda self: True), \
                mock.patch.object(api.Controlador, "_nombres_al_dia", ll("nombres")), \
                mock.patch.object(api.Controlador, "guardar_guias_en_escena", ll("guardar_guias")), \
                mock.patch.object(api.rig_maya, "construir", ll("construir")):
            with self.assertRaises(ErrorFaceRig) as error:
                self.c.construir()
        self.assertEqual((error.exception.clave, ll.lista), ("error_ya_construido", []))

    def test_importar_guias(self):
        ruta = os.path.join(tempfile.mkdtemp(), "guias.json")
        self.addCleanup(shutil.rmtree, os.path.dirname(ruta), True)
        with open(ruta, "w") as f:
            json.dump({"facerig_guias": 1, "guias": {}}, f)
        with mock.patch.object(api.Controlador, "construido", lambda self: True), \
                mock.patch.object(api.guias_maya, "crear", mock.Mock(side_effect=AssertionError("crea guías"))):
            with self.assertRaises(ErrorFaceRig) as error:
                self.c.importar_guias(ruta)
        self.assertEqual(error.exception.clave, "error_ya_construido")

    def test_exportar_las_del_rig(self):
        ruta = os.path.join(tempfile.mkdtemp(), "guias.json")
        self.addCleanup(shutil.rmtree, os.path.dirname(ruta), True)
        del_rig = {"C_labio_sup": [0.0, 1.0, 2.0], "C_labio_inf": [0.0, 0.5, 2.0]}
        for construido, esperado in ((True, del_rig), (False, {"C_labio_sup": [0.0, 0.9, 2.0]})):
            with mock.patch.object(api.Controlador, "construido", lambda self: construido), \
                    mock.patch.object(api.Controlador, "datos", lambda self: {"plantilla": "realista"}), \
                    mock.patch.object(api.Controlador, "_cabeza", lambda self: "cab"), \
                    mock.patch.object(api.formas_maya, "guias_del_rig",
                                      lambda datos: {k: tuple(v) for k, v in del_rig.items()}), \
                    mock.patch.object(api.guias_maya, "leer",
                                      lambda con_orejas=False: {"C_labio_sup": (0.0, 0.9, 2.0)}), \
                    mock.patch.object(api.guias_maya, "nodo", lambda k: k), \
                    mock.patch.object(api.cmds, "objExists", lambda n: False, create=True), \
                    mock.patch.object(api.malla_maya, "caja", lambda m: ((0, 0, 0), (1, 1, 1))):
                self.c.exportar_guias(ruta)
            with open(ruta) as f:
                self.assertEqual(json.load(f)["guias"], esperado)

    def test_boca_en_reposo(self):
        cambios = []
        with mock.patch.object(api.Controlador, "construido", lambda self: True), \
                mock.patch.object(api.escena, "cambiar", lambda **k: cambios.append(k)):
            with self.assertRaises(ErrorFaceRig):
                self.c.cambiar(boca="cerrada")
            self.c.cambiar(paso=3)  # lo demás, sí
        self.assertEqual(cambios, [{"paso": 3}])


class PanelConElRig(_PanelBase, unittest.TestCase):
    """Con el rig hecho, la boca en reposo e Importar guías, desactivados."""

    def test_con_el_rig_hecho_boca_e_importar_desactivados(self):
        self.p.refrescar()
        self.p._refrescar_preparar()
        self.p._refrescar_guias()
        self.assertTrue(self.p.combo_boca.isEnabled())
        self.assertTrue(self.p.boton_importar_guias.isEnabled())
        self.c.construir()
        self.p._refrescar_preparar()
        self.p._refrescar_guias()
        self.assertFalse(self.p.combo_boca.isEnabled())
        self.assertEqual(self.p.combo_boca.toolTip(), t("boca_con_rig"))
        self.assertFalse(self.p.boton_importar_guias.isEnabled())


# --- D · Auditar con el rig hecho -------------------------------------------------------------------------------


class AuditarConElRig(unittest.TestCase):
    """Con el rig hecho la auditoría solo mira: sin arreglos que cambien la malla, sin contar el rig
    como historial ni medir la comisura en la cara deformada."""

    def setUp(self):
        self.c, carpeta = _controlador()
        self.addCleanup(shutil.rmtree, carpeta, True)

    def test_auditar_solo_mira(self):
        r = comprobaciones.Resultado
        res = [r("chk_historial", "aviso", {}, "historial"), r("chk_uv", "aviso", {"n": 3}, "uv"),
               r("chk_simetria", "aviso", {}, "simetria"), r("chk_ngons", "aviso", {}, None)]
        self.assertEqual([x.arreglo for x in api._sin_arreglos_con_rig(res)], [None, "uv", None, None])
        vistos = []
        info = {"es_malla": True, "historial": True, "comisura_hundida": 0.4, "bordes": {}}
        with mock.patch.object(api.Controlador, "datos", lambda self: {"mallas": {"cabeza": "cab"}}), \
                mock.patch.object(api.Controlador, "construido", lambda self: True), \
                mock.patch.object(api.Controlador, "_datos_viejos", lambda self, d: {}), \
                mock.patch.object(api.Controlador, "_ojos", lambda self, m: {}), \
                mock.patch.object(api.malla_maya, "es_malla", lambda m: True), \
                mock.patch.object(api.malla_maya, "y_dientes", lambda *a, **k: None), \
                mock.patch.object(api.malla_maya, "datos", lambda *a, **k: dict(info)), \
                mock.patch.object(api.malla_maya, "historial_de_modelado", lambda m: []), \
                mock.patch.object(api.comprobaciones, "revisar", lambda i: vistos.append(i) or res), \
                mock.patch.object(api.escena, "escribir", lambda d: None):
            salida = self.c.revisar()
        # el historial de la cabeza es su rig (sin modelado debajo) y la comisura se mediría deformada
        self.assertFalse(vistos[0]["historial"])
        self.assertNotIn("comisura_hundida", vistos[0])
        self.assertEqual(comprobaciones.pendientes(salida), ["uv"])


class PanelAuditar(_PanelBase, unittest.TestCase):
    def test_auditar_con_el_rig(self):
        self.c.construir()
        self.p._revisar()
        self.assertEqual(self.p.mensaje.text(), t("revisar_con_rig"))


# --- H · mensajes -----------------------------------------------------------------------------------------------


class PanelMensajes(_PanelBase, unittest.TestCase):
    """Restablecer forma y Quitar animación dicen lo que han hecho."""

    def test_mensajes(self):
        self.c.construir()
        self.p._pregunta = lambda *a, **k: True
        self.p._forma_actual = lambda: "sonrisa_L"
        self.p._restablecer_forma()
        self.assertEqual(self.p.mensaje.text(), t("forma_restablecida", forma=t("forma_sonrisa_L")))
        self.p._quitar_anim()
        self.assertEqual(self.p.mensaje.text(), t("animacion_quitada"))


# --- I · Ctrl+Z -------------------------------------------------------------------------------------------------


class _CmdsDeshacer(object):
    """``undoInfo`` (bloques y grabar) y el comando del plugin, apuntados."""

    def __init__(self, grabando=True, comando=True):
        self.grabando = grabando
        self.lista = []
        self.deshacer = None
        if comando:
            self.facerigDeshacible = self._comando

    def undoInfo(self, query=False, state=False, **kwargs):
        if query:
            return self.grabando
        if "stateWithoutFlush" in kwargs:
            self.grabando = kwargs["stateWithoutFlush"]
            self.lista.append(("graba", self.grabando))
        elif kwargs.get("openChunk"):
            self.lista.append(("abre", kwargs.get("chunkName")))
        elif kwargs.get("closeChunk"):
            self.lista.append(("cierra",))

    def _comando(self):
        hacer, self.deshacer = deshacer_maya.tomar()
        self.lista.append(("comando",))
        hacer()


class Deshacer(unittest.TestCase):
    def test_hacer_con_el_comando_del_plugin(self):
        cmds_ = _CmdsDeshacer()
        valor = {"x": 0}
        with mock.patch.object(deshacer_maya, "cmds", cmds_):
            self.assertTrue(deshacer_maya.se_graba())
            deshacer_maya.hacer(lambda: valor.update(x=1), lambda: valor.update(x=0))
            self.assertEqual((valor["x"], cmds_.lista), (1, [("comando",)]))
            cmds_.deshacer()  # Ctrl+Z
            self.assertEqual(valor["x"], 0)
        # sin el comando, o sin grabar, solo se hace
        for cmds_ in (_CmdsDeshacer(comando=False), _CmdsDeshacer(grabando=False)):
            with mock.patch.object(deshacer_maya, "cmds", cmds_):
                self.assertFalse(deshacer_maya.se_graba())
                deshacer_maya.hacer(lambda: valor.update(x=2), lambda: valor.update(x=0))
            self.assertEqual((valor["x"], cmds_.lista), (2, []))
        self.assertEqual(deshacer_maya._pendientes, [])

    def test_bloque_y_sin_grabar_se_cierran_aunque_falle(self):
        cmds_ = _CmdsDeshacer()
        with mock.patch.object(deshacer_maya, "cmds", cmds_):
            with self.assertRaises(ValueError):
                with deshacer_maya.bloque("construir"):
                    with deshacer_maya.sin_grabar():
                        raise ValueError
        self.assertEqual(cmds_.lista, [("abre", "facerig_construir"), ("graba", False), ("graba", True), ("cierra",)])
        cmds_ = _CmdsDeshacer(grabando=False)  # sin grabar ya: no lo enciende al salir
        with mock.patch.object(deshacer_maya, "cmds", cmds_):
            with deshacer_maya.sin_grabar():
                pass
        self.assertEqual(cmds_.lista, [])

    def test_un_paso_por_accion(self):
        for nombre in ("construir", "volver_a_guias", "reconstruir", "comprobar_rig", "espejar_pesos",
                       "restablecer_pesos", "restablecer_forma", "importar_guias", "quitar_animacion"):
            self.assertTrue(hasattr(getattr(api.Controlador, nombre), "__wrapped__"), nombre)
        c, carpeta = _controlador()
        self.addCleanup(shutil.rmtree, carpeta, True)
        cmds_ = _CmdsDeshacer()
        with mock.patch.object(deshacer_maya, "cmds", cmds_), \
                mock.patch.object(api.Controlador, "construido", lambda self: True):
            with self.assertRaises(ErrorFaceRig):
                c.construir()
        self.assertEqual(cmds_.lista, [("abre", "facerig_construir"), ("cierra",)])

    def test_posar_y_leer_sin_grabar(self):
        cmds_ = _CmdsDeshacer()
        puestos = []
        rig_cmds = mock.Mock()
        rig_cmds.objExists = lambda a: True
        rig_cmds.getAttr = lambda a, settable=False: True if settable else 0.0
        rig_cmds.setAttr = lambda a, v: puestos.append((a, v, cmds_.grabando))
        with mock.patch.object(deshacer_maya, "cmds", cmds_), mock.patch.object(rig_maya, "cmds", rig_cmds), \
                mock.patch.object(rig_maya, "_puntos_mundo", lambda cabeza: "puntos"):
            self.assertEqual(rig_maya.posar_y_leer("cab", {"C_mandibula_CTRL.translateY": -1.0}), "puntos")
        self.assertEqual(puestos, [("C_mandibula_CTRL.translateY", -1.0, False), ("C_mandibula_CTRL.translateY", 0.0,
                                                                                    False)])
        self.assertTrue(cmds_.grabando)

    def test_lo_que_sale_de_lo_pintado_no_se_graba(self):
        # al dejar de pintar, lo que se rehace no entra en la cola: el primer Ctrl+Z deshace la última pincelada
        c, carpeta = _controlador()
        self.addCleanup(shutil.rmtree, carpeta, True)
        cmds_ = _CmdsDeshacer()
        grabando = []
        trabajos = {}
        api_cmds = mock.Mock()
        api_cmds.about = lambda batch=False: False
        api_cmds.currentCtx = lambda: "selectSuperContext"
        api_cmds.scriptJob = lambda event=None, killWithScene=False, exists=None, kill=None, force=False: (
            trabajos.setdefault(1, event[1]) and 1 if event else (exists in trabajos if exists else None))
        api_cmds.evalDeferred = lambda f: None
        with mock.patch.object(deshacer_maya, "cmds", cmds_), mock.patch.object(api, "cmds", api_cmds), \
                mock.patch.object(api.Controlador, "_rehacer_de_los_pesos", lambda self: grabando.append(
                    cmds_.grabando)):
            c._al_dejar_de_pintar("artAttrSkinContext")
            trabajos[1]()
        self.assertEqual(grabando, [False])
        self.assertTrue(cmds_.grabando)


class PanelDeshacer(_PanelBase, unittest.TestCase):
    """Cada acción del panel, un bloque de deshacer."""

    def test_un_bloque_de_deshacer_por_accion(self):
        self.c.bloques = []
        self.p.hacer(self.c.construir)
        self.assertEqual(self.c.bloques, ["construir"])
        self.p.hacer(lambda: None)
        self.assertEqual(self.c.bloques[-1], "lambda")


# --- G · escenas de antes ---------------------------------------------------------------------------------------


class CabezaQueFalta(unittest.TestCase):
    """Escenas de antes: los ids de las piezas se apuntan al abrirlas; la cabeza que falta, por su nombre."""

    def setUp(self):
        self.c, carpeta = _controlador()
        self.addCleanup(shutil.rmtree, carpeta, True)

    def test_la_cabeza_que_falta_por_su_nombre(self):
        for cabeza, clave, valores in (("|grupo|cabeza_geo", "error_cabeza_no_esta", {"nombre": "cabeza_geo"}),
                                       ("", "error_sin_cabeza", {})):
            with mock.patch.object(api.Controlador, "datos", lambda self: {"mallas": {"cabeza": cabeza}}), \
                    mock.patch.object(api.malla_maya, "es_malla", lambda m: False):
                with self.assertRaises(ErrorFaceRig) as error:
                    self.c._cabeza()
            self.assertEqual((error.exception.clave, error.exception.valores), (clave, valores))

    def test_ids_al_abrir(self):
        estado = {"modificada": False}
        cmds_ = mock.Mock()
        cmds_.file = lambda query=False, modified=None: estado["modificada"] if query else estado.update(
            modificada=modified)
        for hay, escribe, esperado in ((False, True, False), (True, False, False), (True, True, True)):
            estado["modificada"] = False
            llamadas = []
            with mock.patch.object(api, "cmds", cmds_), \
                    mock.patch.object(api.escena, "hay_proyecto", lambda: hay), \
                    mock.patch.object(api.Controlador, "_nombres_al_dia",
                                      lambda self: llamadas.append(1) or escribe):
                self.assertEqual(self.c.al_abrir(), esperado)
            self.assertEqual(len(llamadas), 1 if hay else 0)
            self.assertFalse(estado["modificada"])  # apuntar los ids no da la escena por cambiada


if __name__ == "__main__":
    unittest.main()
