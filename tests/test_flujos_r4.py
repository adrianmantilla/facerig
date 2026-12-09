"""Ronda 4 de los flujos del panel: que las herramientas no rompan el rig ni pierdan el trabajo del usuario.

* Con el rig hecho, Construir, Importar guías y la boca en reposo no tocan nada; Exportar guías da las del rig.
* Con el rig hecho, Auditar solo mira.
* Mensajes de Restablecer forma y Quitar animación.
* Ctrl+Z: un paso por acción, los pesos escritos por OpenMaya se deshacen y las poses de medir no se graban.
* Escenas de antes: los ids de las piezas se apuntan al abrirlas; la cabeza que falta, por su nombre.
* Espejo de pesos por las parejas de espejo de la cabeza en reposo (no por el punto más cercano en la cara
  deformada, con los labios juntos), y aviso si la boca empeora.
* Volver a guías, mover una guía y construir: lo pintado va encima de los pesos de las guías nuevas; sin mover
  nada, lo mismo que antes.
* Pesos iniciales: la cara se queda en su pose y, si la comprobación falla, se rehace lo que sale de los pesos.
* Un rig de otra versión: al quitarlo se pregunta si se conservan sus formas de partida.
* Los pesos pintados de los accesorios vuelven al construir otra vez.

Sin Maya: lo de Maya hecho a mano.
"""

import contextlib
import json
import os
import shutil
import tempfile
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6 import QtWidgets  # noqa: E402

from facerig import api, comprobaciones, deshacer_maya, escena, nombres, pesos_pintados, rig_maya  # noqa: E402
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
                mock.patch.object(api.Controlador, "_cara_como_se_modelo", lambda self: contextlib.nullcontext()), \
                mock.patch.object(api.malla_maya, "es_malla", lambda m: True), \
                mock.patch.object(api.malla_maya, "y_dientes", lambda *a, **k: None), \
                mock.patch.object(api.malla_maya, "datos", lambda *a, **k: dict(info)), \
                mock.patch.object(api.malla_maya, "historial_de_modelado", lambda m: []), \
                mock.patch.object(api.comprobaciones, "revisar", lambda i: vistos.append(i) or res), \
                mock.patch.object(api.escena, "escribir", lambda d: None):
            salida = self.c.revisar()
        # el historial de la cabeza es su rig (sin modelado debajo) y la comisura es para colocar las guías
        self.assertFalse(vistos[0]["historial"])
        self.assertNotIn("comisura_hundida", vistos[0])
        self.assertEqual(comprobaciones.pendientes(salida), ["uv"])

    def _arreglar_todo(self, quedan, efecto):
        """``arreglar_todo`` con ``revisar`` y ``arreglar`` hechos a mano: ``quedan`` (los arreglos pendientes) cambia
        con ``efecto(que, quedan)`` en cada arreglo. Devuelve (lo hecho o el error, arreglos llamados, revisiones)."""
        r = comprobaciones.Resultado
        llamados, revisiones = [], []

        def revisar(c):
            revisiones.append(list(quedan))
            return [r("chk_" + a, "aviso", {}, a) for a in quedan]

        def arreglar(c, que):
            llamados.append(que)
            efecto(que, quedan)

        with mock.patch.object(api.Controlador, "revisar", revisar), \
                mock.patch.object(api.Controlador, "arreglar", arreglar):
            try:
                salida = self.c.arreglar_todo()
            except ErrorFaceRig as error:
                salida = error.clave
        return salida, llamados, revisiones

    def test_arreglar_todo_sin_nada_revisa_una_vez(self):
        # con el rig hecho no hay arreglos que cambien la malla: antes se revisaba la cabeza una vez por cada arreglo
        # de la lista (14 revisiones, 17 s en N1 con el rig)
        salida, llamados, revisiones = self._arreglar_todo([], lambda que, quedan: None)
        self.assertEqual((salida, llamados, len(revisiones)), ([], [], 1))

    def test_arreglar_todo_revisa_tras_cada_arreglo(self):
        def efecto(que, quedan):
            quedan.remove(que)
            if que == "simetria":  # al reflejar la mitad quedan agujeritos
                quedan.insert(0, "agujeros")
        salida, llamados, revisiones = self._arreglar_todo(["historial", "simetria", "uv"], efecto)
        self.assertEqual(salida, ["historial", "simetria", "uv"])
        self.assertEqual(llamados, ["historial", "simetria", "agujeros", "uv"])
        self.assertEqual(revisiones, [["historial", "simetria", "uv"], ["simetria", "uv"], ["agujeros", "uv"], ["uv"],
                                      []])

    def test_arreglar_todo_sin_labios_sigue_y_avisa(self):
        def efecto(que, quedan):
            if que == "labios":
                raise ErrorFaceRig("error_sin_labios")
            quedan.remove(que)
        salida, llamados, revisiones = self._arreglar_todo(["labios", "boca", "uv"], efecto)
        self.assertEqual(salida, "error_sin_labios")
        self.assertEqual(llamados, ["labios", "uv"])  # sin los labios separados, la boca no
        self.assertEqual(len(revisiones), 3)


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


# --- A · espejo de pesos por parejas ----------------------------------------------------------------------------


class EspejoPorParejas(unittest.TestCase):
    """``pesos_pintados.espejar``: cada vértice del otro lado toma los de su pareja con las influencias cambiadas de
    lado; los del centro y los del lado de partida no cambian."""

    PUNTOS = [(1.0, 0.0, 0.0), (-1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (2.0, 0.5, 0.0), (-2.0, 0.5, 0.01)]

    def test_parejas_exactas(self):
        parejas = [1, 0, 2, 4, 3]
        self.assertEqual(pesos_pintados.parejas_exactas(self.PUNTOS, parejas, 0.001), [True, True, True, False, False])
        self.assertEqual(pesos_pintados.parejas_exactas(self.PUNTOS, parejas, 0.1), [True] * 5)
        self.assertEqual(pesos_pintados.parejas_exactas(self.PUNTOS[:1], [-1], 0.1), [False])

    def test_de_izquierda_a_derecha(self):
        tabla = {"C_cabeza_jnt": [0.1, 0.9, 1.0, 0.3, 1.0], "L_retoque_comisura_jnt": [0.9, 0.0, 0.0, 0.7, 0.0],
                 "R_retoque_comisura_jnt": [0.0, 0.1, 0.0, 0.0, 0.0]}
        parejas = [1, 0, 2, 4, 3]
        exactas = [True, True, True, True, True]
        nueva, cambiados, sin_pareja = pesos_pintados.espejar(tabla, self.PUNTOS, parejas, exactas, nombres.espejo,
                                                              "L", 0.001)
        # los de -X toman los de su pareja de +X: la comisura L pasa a la R
        self.assertEqual([round(x, 6) for x in nueva["C_cabeza_jnt"]], [0.1, 0.1, 1.0, 0.3, 0.3])
        self.assertEqual([round(x, 6) for x in nueva["R_retoque_comisura_jnt"]], [0.0, 0.9, 0.0, 0.0, 0.7])
        self.assertEqual([round(x, 6) for x in nueva["L_retoque_comisura_jnt"]], [0.9, 0.0, 0.0, 0.7, 0.0])
        self.assertEqual((cambiados, sin_pareja), ([1, 4], []))
        self.assertEqual(tabla["C_cabeza_jnt"][1], 0.9)  # no cambia la de entrada
        # desde R, al revés
        nueva, cambiados, _ = pesos_pintados.espejar(tabla, self.PUNTOS, parejas, exactas, nombres.espejo, "R", 0.001)
        self.assertEqual([round(x, 6) for x in nueva["L_retoque_comisura_jnt"]], [0.1, 0.0, 0.0, 0.0, 0.0])
        self.assertEqual(cambiados, [0, 3])

    def test_sin_pareja_exacta_toma_los_cercanos(self):
        tabla = {"C_cabeza_jnt": [0.2, 1.0, 1.0, 0.5, 1.0], "L_ojo_jnt": [0.8, 0.0, 0.0, 0.5, 0.0],
                 "R_ojo_jnt": [0.0, 0.0, 0.0, 0.0, 0.0]}
        cercanos = {"C_cabeza_jnt": [0.2, 0.25, 1.0, 0.5, 0.6], "L_ojo_jnt": [0.8, 0.0, 0.0, 0.5, 0.0],
                    "R_ojo_jnt": [0.0, 0.75, 0.0, 0.0, 0.4]}
        exactas = [True, True, True, False, False]
        nueva, cambiados, sin_pareja = pesos_pintados.espejar(tabla, self.PUNTOS, [1, 0, 2, 4, 3], exactas,
                                                              nombres.espejo, "L", 0.001, cercanos)
        self.assertEqual(sin_pareja, [4])
        self.assertEqual([round(nueva[k][4], 6) for k in ("C_cabeza_jnt", "R_ojo_jnt")], [0.6, 0.4])
        self.assertEqual([round(nueva[k][1], 6) for k in ("C_cabeza_jnt", "R_ojo_jnt")], [0.2, 0.8])
        self.assertEqual(cambiados, [1, 4])
        # sin la tabla de los cercanos, la pareja aproximada
        nueva, _, _ = pesos_pintados.espejar(tabla, self.PUNTOS, [1, 0, 2, 4, 3], exactas, nombres.espejo, "L", 0.001)
        self.assertEqual([round(nueva[k][4], 6) for k in ("C_cabeza_jnt", "R_ojo_jnt")], [0.5, 0.5])

    def test_influencia_sin_espejo_y_suma_uno(self):
        # la del otro lado no está en el skin: lo suyo se reparte entre las demás
        tabla = {"C_cabeza_jnt": [0.4, 1.0], "L_oreja1_jnt": [0.6, 0.0]}
        nueva, _, _ = pesos_pintados.espejar(tabla, [(1.0, 0.0, 0.0), (-1.0, 0.0, 0.0)], [1, 0], [True, True],
                                             nombres.espejo, "L", 0.001)
        self.assertEqual(nueva, {"C_cabeza_jnt": [0.4, 1.0], "L_oreja1_jnt": [0.6, 0.0]})
        tabla = {"C_cabeza_jnt": [0.4, 0.7], "L_oreja1_jnt": [0.5, 0.0], "R_oreja1_jnt": [0.1, 0.3]}
        nueva, _, _ = pesos_pintados.espejar(tabla, [(1.0, 0.0, 0.0), (-1.0, 0.0, 0.0)], [1, 0], [True, True],
                                             nombres.espejo, "L", 0.001)
        self.assertAlmostEqual(sum(col[1] for col in nueva.values()), 1.0)
        self.assertEqual([round(nueva[k][1], 6) for k in ("C_cabeza_jnt", "L_oreja1_jnt", "R_oreja1_jnt")],
                         [0.4, 0.1, 0.5])


class EspejarPesos(unittest.TestCase):
    """``api.espejar_pesos``: por parejas sobre la malla en reposo; los que no tienen pareja exacta, por el punto más
    cercano con las formas apagadas (y la envolvente vuelve aunque falle); comprueba la boca antes y después."""

    def setUp(self):
        self.c, carpeta = _controlador()
        self.addCleanup(shutil.rmtree, carpeta, True)

    def _espejar(self, puntos, tabla, bocas=(None, None), copiar=None, copiados=None):
        """``copiados``: los pesos que deja copySkinWeights (los del punto más cercano)."""
        ll = _Llamadas()
        atributos = {nombres.BLENDSHAPE + ".envelope": 1.0}
        bocas = list(bocas)
        skin = {"pesos": tabla}

        def set_attr(plug, valor):
            ll.lista.append(("envolvente", (valor,), {}))
            atributos[plug] = valor

        def copiar_(**kwargs):
            ll.lista.append(("copySkinWeights", (atributos[nombres.BLENDSHAPE + ".envelope"],), kwargs))
            if copiar:
                raise copiar
            skin["pesos"] = copiados or tabla

        with mock.patch.object(api.cmds, "objExists", lambda n: True, create=True), \
                mock.patch.object(api.cmds, "getAttr", lambda plug: atributos[plug], create=True), \
                mock.patch.object(api.cmds, "setAttr", set_attr, create=True), \
                mock.patch.object(api.cmds, "copySkinWeights", copiar_, create=True), \
                mock.patch.object(api.Controlador, "_cabeza", lambda self: "cab"), \
                mock.patch.object(api.Controlador, "_boca_comprobada", lambda self: bocas.pop(0)), \
                mock.patch.object(api.rig_maya, "leer_pesos", lambda skin_, malla: skin["pesos"]), \
                mock.patch.object(api.rig_maya, "_cara_en_reposo", contextlib.nullcontext), \
                mock.patch.object(api.malla_maya, "puntos_base", lambda m: puntos), \
                mock.patch.object(api.rig_maya, "poner_pesos", ll("poner")), \
                mock.patch.object(api.Controlador, "_rehacer_de_los_pesos", ll("rehacer")):
            try:
                r = self.c.espejar_pesos("L")
            except Exception as error:  # noqa: BLE001
                r = error
        return r, ll, atributos

    def test_sin_pareja_por_el_mas_cercano_en_reposo(self):
        puntos = [(1.0, 0.0, 0.0), (-1.0, 0.0, 0.0), (2.0, 0.0, 0.0), (-2.0, 0.3, 0.0)]
        tabla = {"C_cabeza_jnt": [0.5, 1.0, 0.2, 1.0], "L_x_jnt": [0.5, 0.0, 0.8, 0.0], "R_x_jnt": [0.0] * 4}
        copiados = {"C_cabeza_jnt": [0.5, 0.5, 0.2, 0.3], "L_x_jnt": [0.5, 0.0, 0.8, 0.0],
                    "R_x_jnt": [0.0, 0.5, 0.0, 0.7]}
        r, ll, atributos = self._espejar(puntos, tabla, copiados=copiados)
        # el vértice 3 no tiene pareja exacta: copySkinWeights con las formas apagadas, y las formas vuelven
        self.assertEqual(ll.nombres(), ["envolvente", "copySkinWeights", "envolvente", "poner", "rehacer"])
        self.assertEqual(ll.lista[1][1], (0.0,))
        self.assertEqual(ll.lista[1][2]["surfaceAssociation"], "closestPoint")
        self.assertEqual(atributos[nombres.BLENDSHAPE + ".envelope"], 1.0)
        self.assertEqual((r["vertices"], r["sin_pareja"]), (2, 1))
        nueva = ll.lista[3][1][2]  # el 1, por su pareja; el 3, el más cercano en reposo
        self.assertEqual([round(nueva["R_x_jnt"][i], 6) for i in (1, 3)], [0.5, 0.7])
        # si copySkinWeights falla, la envolvente vuelve igual y no se escribe nada
        r, ll, atributos = self._espejar(puntos, tabla, copiar=RuntimeError("no"))
        self.assertIsInstance(r, RuntimeError)
        self.assertEqual(atributos[nombres.BLENDSHAPE + ".envelope"], 1.0)
        self.assertNotIn("poner", ll.nombres())

    def test_avisa_si_la_boca_empeora(self):
        puntos = [(1.0, 0.0, 0.0), (-1.0, 0.0, 0.0)]
        tabla = {"C_cabeza_jnt": [0.5, 1.0], "L_x_jnt": [0.5, 0.0], "R_x_jnt": [0.0, 0.0]}
        bien = comprobaciones.Resultado("rig_boca", "bien", {"baja": 2.4, "sigue": 97, "n": 4}, None)
        aviso = comprobaciones.Resultado("rig_boca", "aviso", {"baja": 14.2, "sigue": 97, "n": 4}, None)
        r, ll, _ = self._espejar(puntos, tabla, bocas=(bien, aviso))
        self.assertEqual(ll.nombres(), ["poner", "rehacer"])  # todas con pareja exacta: sin copySkinWeights
        self.assertEqual((r["boca"], r["boca_peor"]), ([2.4, 14.2], True))
        r, _, _ = self._espejar(puntos, tabla, bocas=(bien, bien))
        self.assertFalse(r["boca_peor"])

    def test_boca_peor(self):
        r = comprobaciones.Resultado
        self.assertFalse(api._boca_peor(None, r("rig_boca", "aviso", {}, None)))
        self.assertTrue(api._boca_peor(r("rig_boca", "bien", {"baja": 1.0}, None), r("rig_boca", "aviso", {}, None)))
        self.assertTrue(api._boca_peor(r("rig_boca", "aviso", {"baja": 5.0}, None),
                                       r("rig_boca", "aviso", {"baja": 6.5}, None)))
        self.assertTrue(api._boca_peor(r("rig_boca", "aviso", {"sigue": 90}, None),
                                       r("rig_boca", "aviso", {"sigue": 80}, None)))
        self.assertFalse(api._boca_peor(r("rig_boca", "bien", {"baja": 1.0, "sigue": 97}, None),
                                        r("rig_boca", "bien", {"baja": 1.5, "sigue": 95}, None)))


class PanelEspejo(_PanelBase, unittest.TestCase):
    """Espejo de pesos: dice cuántos vértices cambian y avisa si la boca empeora."""

    def test_mensajes_espejo(self):
        self.c.construir()
        self.p._espejo_pesos()
        self.assertEqual(self.p.mensaje.text(), t("pesos_espejados", n=12))
        self.c.espejo = {"vertices": 30, "sin_pareja": 0, "boca": [2.4, 14.2], "boca_peor": True}
        self.p._espejo_pesos()
        self.assertEqual(self.p.mensaje.text(), t("pesos_espejados_boca_peor", antes=2.4, despues=14.2))


# --- E · lo pintado sobre otras guías ---------------------------------------------------------------------------


class SobreOtrasGuias(unittest.TestCase):
    """``pesos_pintados.sobre_otras_guias``: los iniciales nuevos y, encima, lo que lo guardado se apartaba de los
    iniciales viejos."""

    def test_sin_pintar_los_nuevos(self):
        viejos = {"C": [1.0, 0.6], "M": [0.0, 0.4]}
        nuevos = {"C": [1.0, 0.3], "M": [0.0, 0.7]}
        salida, pintados = pesos_pintados.sobre_otras_guias(dict(viejos), viejos, nuevos)
        self.assertEqual((salida, pintados), (nuevos, []))

    def test_lo_pintado_se_queda(self):
        viejos = {"C": [1.0, 0.6, 0.5], "M": [0.0, 0.4, 0.5]}
        guardados = {"C": [0.7, 0.6, 0.0], "M": [0.3, 0.4, 1.0]}  # pintados el 0 y el 2
        nuevos = {"C": [1.0, 0.3, 0.6], "M": [0.0, 0.7, 0.4]}  # la guía movida cambia el 1 y el 2
        salida, pintados = pesos_pintados.sobre_otras_guias(guardados, viejos, nuevos)
        self.assertEqual(pintados, [0, 2])
        self.assertEqual([round(x, 6) for x in salida["C"]], [0.7, 0.3, 0.1])
        self.assertEqual([round(x, 6) for x in salida["M"]], [0.3, 0.7, 0.9])
        # con las mismas guías (nuevos = viejos), lo guardado tal cual
        salida, _ = pesos_pintados.sobre_otras_guias(guardados, viejos, viejos)
        self.assertEqual({k: [round(x, 9) for x in v] for k, v in salida.items()}, guardados)

    def test_sin_bajar_de_cero_y_otras_influencias(self):
        viejos = {"C": [0.5], "M": [0.5]}
        guardados = {"C": [1.0], "M": [0.0]}  # la mandíbula quitada a mano
        nuevos = {"C": [0.2], "M": [0.8], "R": [0.0]}  # con la guía movida la mandíbula pesa más (y hay otra)
        salida, _ = pesos_pintados.sobre_otras_guias(guardados, viejos, nuevos)
        self.assertEqual({k: round(v[0], 6) for k, v in salida.items()}, {"C": 0.7, "M": 0.3, "R": 0.0})
        # lo pintado en una influencia que ya no está se pierde y el vértice suma 1 con las demás
        salida, _ = pesos_pintados.sobre_otras_guias({"C": [0.5], "X": [0.5]}, {"C": [1.0], "X": [0.0]},
                                                     {"C": [0.6], "M": [0.4]})
        self.assertEqual({k: round(v[0], 6) for k, v in salida.items()}, {"C": 0.1 / 0.5, "M": 0.4 / 0.5})

    def test_mismas_guias(self):
        a = {"x": (0.0, 1.0, 2.0), "y": (1.0, 1.0, 1.0)}
        self.assertTrue(pesos_pintados.mismas_guias(a, dict(a), ["x", "y"], 1e-6))
        self.assertFalse(pesos_pintados.mismas_guias(a, dict(a, y=(1.0, 1.0, 1.1)), ["x", "y"], 1e-6))
        self.assertFalse(pesos_pintados.mismas_guias(a, {"x": a["x"]}, ["x", "y"], 1e-6))


class PesosDelRespaldo(unittest.TestCase):
    """``rig_maya._pesos_del_respaldo``: con las mismas guías, lo guardado tal cual (Volver → Construir sin tocar nada
    da lo mismo); con otras, lo pintado sobre los iniciales de las guías nuevas."""

    GUIAS = {"a": [0.0, 0.0, 0.0], "b": [1.0, 0.0, 0.0]}

    def _pesos(self, respaldo, tabla, pos, iniciales_viejos=None, falta=False):
        vistos = []

        def iniciales(mallas, cabeza, puntos, guias, med, influencias):
            vistos.append((guias, med.get("hueco"), sorted(influencias)))
            if falta:
                raise KeyError("C_labio_sup")
            return iniciales_viejos

        with mock.patch.object(rig_maya, "pesos_iniciales", iniciales), \
                mock.patch.object(rig_maya.plantillas, "medidas", lambda pos: {"D": 1.0}):
            salida = rig_maya._pesos_del_respaldo(respaldo, {k: list(v) for k, v in tabla.items()}, {}, "cab",
                                                  [(0.0, 0.0, 0.0)] * 2, pos, {"D": 1.0, "hueco": 0.0})
        return salida, vistos

    def test_mismas_guias_lo_guardado(self):
        respaldo = {"pesos": {"C": [0.3, 1.0], "M": [0.7, 0.0]}, "guias": self.GUIAS, "hueco": 0.0}
        tabla = {"C": [1.0, 1.0], "M": [0.0, 0.0]}
        pos = {k: tuple(v) for k, v in self.GUIAS.items()}
        salida, vistos = self._pesos(respaldo, tabla, pos)
        self.assertEqual((salida, vistos), (respaldo["pesos"], []))

    def test_guia_movida_lo_pintado_encima(self):
        respaldo = {"pesos": {"C": [0.3, 1.0], "M": [0.7, 0.0]}, "guias": self.GUIAS, "hueco": 0.0}
        tabla = {"C": [1.0, 0.5], "M": [0.0, 0.5]}  # con la guía nueva, el vértice 1 ya va con la mandíbula
        pos = {"a": (0.0, 0.0, 0.0), "b": (1.0, 0.2, 0.0)}
        viejos = {"C": [1.0, 1.0], "M": [0.0, 0.0]}  # el vértice 0 estaba pintado
        salida, vistos = self._pesos(respaldo, tabla, pos, viejos)
        self.assertEqual(vistos, [({"a": (0.0, 0.0, 0.0), "b": (1.0, 0.0, 0.0)}, 0.0, ["C", "M"])])
        self.assertEqual({k: [round(x, 6) for x in v] for k, v in salida.items()},
                         {"C": [0.3, 0.5], "M": [0.7, 0.5]})
        # otra boca (hueco) también cuenta como cambio
        respaldo = dict(respaldo, hueco=0.5)
        _, vistos = self._pesos(respaldo, tabla, {k: tuple(v) for k, v in self.GUIAS.items()}, viejos)
        self.assertEqual(vistos[0][1], 0.5)

    def test_sin_saber_las_guias_de_antes(self):
        tabla = {"C": [1.0, 0.5], "M": [0.0, 0.5]}
        pos = {"a": (0.0, 0.0, 0.0), "b": (1.0, 0.2, 0.0)}
        guardados = {"C": [0.3, 1.0], "M": [0.7, 0.0]}
        for respaldo, falta in (({"pesos": guardados}, False), ({"pesos": guardados, "guias": self.GUIAS}, True)):
            salida, _ = self._pesos(respaldo, tabla, pos, falta=falta)
            self.assertEqual(salida, guardados)  # como siempre: mandan los guardados


# --- grupos_r3.flujos · Pesos iniciales -------------------------------------------------------------------------


class RestablecerPesos(unittest.TestCase):
    """Si la comprobación falla tras poner los pesos iniciales, al menos se rehace lo que sale de ellos."""

    def test_si_la_comprobacion_falla(self):
        c, carpeta = _controlador()
        self.addCleanup(shutil.rmtree, carpeta, True)
        for comprobado, esperado in ((True, ["poner", "arco", "comprobar"]),
                                     (False, ["poner", "arco", "comprobar", "rehacer"])):
            ll = _Llamadas()
            with mock.patch.object(api.cmds, "objExists", lambda n: True, create=True), \
                    mock.patch.object(api.Controlador, "datos", lambda self: {"modulos": [], "mallas": {}}), \
                    mock.patch.object(api.Controlador, "_cabeza", lambda self: "cab"), \
                    mock.patch.object(api.Controlador, "influencias", lambda self: ["C_cabeza_jnt"]), \
                    mock.patch.object(api.Controlador, "_guias_del_rig", lambda self, d, l, o=False: {}), \
                    mock.patch.object(api.malla_maya, "puntos_base", lambda m: []), \
                    mock.patch.object(api.formas_maya, "medidas_del_rig", lambda d, p: {}), \
                    mock.patch.object(api.rig_maya, "pesos_iniciales", lambda *a: {"C_cabeza_jnt": []}), \
                    mock.patch.object(api.rig_maya, "poner_pesos", ll("poner")), \
                    mock.patch.object(api.rig_maya, "arco_con_los_pesos", ll("arco")), \
                    mock.patch.object(api.Controlador, "_comprobar_al_construir", ll("comprobar", comprobado)), \
                    mock.patch.object(api.Controlador, "_rehacer_de_los_pesos", ll("rehacer")):
                c.restablecer_pesos()
            self.assertEqual(ll.nombres(), esperado)


# --- J · un rig de otra versión ---------------------------------------------------------------------------------


class RespaldoFormasDeAntes(unittest.TestCase):
    """Con ``formas_de_antes`` el respaldo guarda también las formas de partida (como «anterior»), salvo las que FaceRig
    rehace solo y las que salen de los pesos; el estado ``version_rig`` dice si el rig es de otra versión."""

    def test_respaldo(self):
        datos = {"mallas": {"cabeza": "cab"}, "formas": {"sonrisa_L": "esculpida"}, "guias": {"a": [0, 0, 0]},
                 "boca": "entreabierta", "hueco": 0.2, "version_rig": None}
        todas = {"sonrisa_L": ([1], [(0.0, 1.0, 0.0)]), "sonrisa_R": ([2], [(0.0, 2.0, 0.0)]),
                 "pegar_labios_1": ([3], [(0.0, 3.0, 0.0)]), "boca_cerrada_corr": ([4], [(0.0, 4.0, 0.0)]),
                 "rendija_sup_L": ([5], [(0.0, 5.0, 0.0)])}
        with mock.patch.object(rig_maya, "_deforma", lambda nodo, malla: True), \
                mock.patch.object(rig_maya, "leer_pesos", lambda skin, malla: {"C_cabeza_jnt": [1.0]}), \
                mock.patch.object(rig_maya.formas_maya, "leer_todas", lambda: todas):
            normal = rig_maya.respaldo_actual(datos)
            de_antes = rig_maya.respaldo_actual(datos, formas_de_antes=True)
        self.assertEqual(sorted(normal["formas"]), ["sonrisa_L"])
        self.assertEqual(sorted(de_antes["formas"]), ["sonrisa_L", "sonrisa_R"])
        self.assertEqual(de_antes["estados"], {"sonrisa_L": "esculpida", "sonrisa_R": "anterior"})
        self.assertEqual((normal["guias"], normal["hueco"], normal["version"]), ({"a": [0, 0, 0]}, 0.2, None))

    def test_otra_version(self):
        c, carpeta = _controlador()
        self.addCleanup(shutil.rmtree, carpeta, True)
        for construido, version, esperado in ((True, None, True), (True, "0.0.9", True),
                                              (True, api.facerig.__version__, False), (False, None, False)):
            with mock.patch.object(api.Controlador, "construido", lambda self: construido), \
                    mock.patch.object(api.Controlador, "datos", lambda self: {"version_rig": version}):
                self.assertEqual(c.rig_de_otra_version(), esperado)

    def test_escena_de_antes_sin_version(self):
        self.assertIsNone(escena.DEFECTO["version_rig"])


class PanelOtraVersion(_PanelBase, unittest.TestCase):
    """Volver a guías con un rig de otra versión pregunta si se conservan sus formas."""

    def test_volver_con_un_rig_de_otra_version(self):
        self.c.construir()
        self.c.otra_version = True
        for respuesta, construido, llamada in ((None, True, None), (True, False, True)):
            self.p._formas_de_antes = lambda: respuesta
            self.c.llamadas = []
            self.p._volver()
            self.assertEqual(self.c.construido(), construido)
            self.assertEqual([x[1] for x in self.c.llamadas if x[0] == "volver_a_guias"],
                             [] if llamada is None else [llamada])
        self.assertEqual(self.p.mensaje.text(), t("vuelto_a_guias_formas_de_antes"))
        # con un rig de esta versión, sin preguntar: las formas de partida se rehacen igual
        self.c.construir()
        self.c.otra_version = False
        del self.p._formas_de_antes
        self.c.llamadas = []
        self.p._volver()
        self.assertEqual([x for x in self.c.llamadas if x[0] == "volver_a_guias"], [("volver_a_guias", False)])


class PanelNormalOtraVersion(_PanelBase, unittest.TestCase):
    """En Normal, volver de Animar a las guías con un rig de otra versión."""

    def setUp(self):
        super(PanelNormalOtraVersion, self).setUp()
        self.p.poner_modo("sencillo")

    def test_volver_desde_animar(self):
        self.c.construir()
        self.p.refrescar()
        preguntas = []
        self.p._pregunta = lambda *a, **k: preguntas.append(a) or True
        self.c.otra_version = True
        self.p._formas_de_antes = lambda: None  # no sigue
        self.p._elegir_normal(1)
        self.assertTrue(self.c.construido())
        self.p._formas_de_antes = lambda: True
        self.p._elegir_normal(1)
        self.assertFalse(self.c.construido())
        self.assertEqual(preguntas, [])  # la pregunta de la otra versión ya dice que se quita el rig
        self.assertIn(("volver_a_guias", True), self.c.llamadas)


# --- R2C-02 · accesorios pintados -------------------------------------------------------------------------------


class AccesoriosPintados(unittest.TestCase):
    """Los pesos pintados a mano de un accesorio se guardan al quitar el rig y vuelven al construir otra vez (después
    de la comprobación, que los copia de la piel), si el accesorio sigue con los mismos vértices."""

    def test_se_guardan_solo_los_pintados(self):
        tabla = {"C_cabeza_jnt": [1.0, 1.0]}
        actuales = {"|pelo": {"C_cabeza_jnt": [1.0], "C_mandibula_jnt": [0.0]},
                    "|barba": {"C_cabeza_jnt": [0.4], "C_mandibula_jnt": [0.6]}}
        copiados = {"|pelo": {"C_cabeza_jnt": [1.0]}, "|barba": {"C_cabeza_jnt": [1.0]}}
        with mock.patch.object(rig_maya.malla_maya, "puntos_base", lambda m, espacio=None: [(0.0, 1.0, 0.0)]), \
                mock.patch.object(rig_maya, "_accesorios_unidos", lambda datos: ["|pelo", "|barba"]), \
                mock.patch.object(rig_maya, "_skin_propio", lambda t: "frn_skin"), \
                mock.patch.object(rig_maya, "leer_pesos", lambda skin, t: actuales[t]), \
                mock.patch.object(rig_maya, "_pesos_accesorio", lambda t, *a: copiados[t]), \
                mock.patch.object(rig_maya.cmds, "ls", lambda t, uuid=False: ["UUID" + t], create=True):
            salida = rig_maya._accesorios_pintados({}, "cab", tabla)
        self.assertEqual(salida, [{"uuid": "UUID|barba", "largo": "|barba", "n": 1,
                                   "pesos": {"C_cabeza_jnt": [0.4], "C_mandibula_jnt": [0.6]}}])

    def test_van_en_el_respaldo(self):
        datos = {"mallas": {"cabeza": "cab"}, "formas": {}}
        with mock.patch.object(rig_maya, "_deforma", lambda nodo, malla: nodo == nombres.SKIN), \
                mock.patch.object(rig_maya, "leer_pesos", lambda skin, malla: {"C_cabeza_jnt": [1.0]}), \
                mock.patch.object(rig_maya, "_accesorios_pintados", lambda d, cabeza, tabla: [{"largo": "|barba"}]):
            self.assertEqual(rig_maya.respaldo_actual(datos)["accesorios"], [{"largo": "|barba"}])

    def test_vuelven_al_construir(self):
        ll = _Llamadas()
        respaldo = {"accesorios": [{"uuid": "U1", "largo": "|barba", "n": 1, "pesos": {"C_mandibula_jnt": [1.0]}},
                                   {"uuid": "U2", "largo": "|pelo", "n": 5, "pesos": {"C_cabeza_jnt": [1.0]}}]}
        cmds_ = mock.Mock()
        cmds_.ls = lambda nombre, long=False: {"U1": ["|grupo|barba"], "U2": ["|pelo"]}.get(nombre, [])
        cmds_.objExists = lambda n: True
        cmds_.skinCluster = lambda skin, query=False, influence=False: ["C_cabeza_jnt"]
        with mock.patch.object(rig_maya, "cmds", cmds_), \
                mock.patch.object(rig_maya, "_skin_propio", lambda t: "frn_skin"), \
                mock.patch.object(rig_maya.malla_maya, "puntos", lambda t: [(0.0, 0.0, 0.0)]), \
                mock.patch.object(rig_maya, "_anadir_influencia", ll("anadir")), \
                mock.patch.object(rig_maya, "poner_pesos", ll("poner")), \
                mock.patch.object(rig_maya, "accesorios_en_arco", ll("arco")):
            puestos = rig_maya.poner_accesorios_pintados(respaldo)
        # la barba, renombrada (por su UUID); el pelo tiene otros vértices: se queda como lo deja la comprobación
        self.assertEqual(puestos, ["|grupo|barba"])
        self.assertEqual(ll.nombres(), ["anadir", "poner", "arco"])
        self.assertEqual(ll.lista[0][1], ("frn_skin", "C_mandibula_jnt"))
        self.assertEqual(rig_maya.poner_accesorios_pintados({}), [])


if __name__ == "__main__":
    unittest.main()
