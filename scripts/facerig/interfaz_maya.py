"""Une FaceRig con Maya: panel acoplable, menú, órdenes para atajos, estante y avisos de la escena."""

import os

from maya import cmds, mel

import facerig
from facerig.ajustes import Ajustes
from facerig.errores import ErrorFaceRig
from facerig.i18n import t
from facerig.qt import QtCore, QtGui, QtWidgets, destruir, shiboken, sigue_vivo, ventana_maya

CONTROL = "FaceRigWorkspaceControl"
MENU = "FaceRigMenu"
COMANDOS = {
    "FaceRigPanel": ("cmd_panel", "alternar()"),
    "FaceRigExpresiones": ("cmd_expresiones", "expresiones()"),
    "FaceRigSeleccionarCara": ("cmd_seleccionar", "seleccionar_cara()"),
    "FaceRigClaveCara": ("cmd_clave", "clave_cara()"),
    "FaceRigRestablecerCara": ("cmd_restablecer", "restablecer_cara()"),
    "FaceRigEspejarPose": ("cmd_espejar", "espejar_pose()"),
}
EVENTOS_ESCENA = ("SceneOpened", "NewSceneOpened")

_estado = {"panel": None, "ajustes": None, "controlador": None, "trabajos": [], "pendiente": False}


# --- objetos compartidos -----------------------------------------------------------------------------

def carpeta_preferencias():
    return os.path.join(cmds.internalVar(userAppDir=True), "facerig")


def ajustes():
    if _estado["ajustes"] is None:
        _estado["ajustes"] = Ajustes(carpeta_preferencias())
    return _estado["ajustes"]


def controlador():
    if _estado["controlador"] is None:
        from facerig.api import Controlador
        _estado["controlador"] = Controlador(ajustes())
    return _estado["controlador"]


def panel():
    p = _estado["panel"]
    return p if sigue_vivo(p) else None


# --- panel acoplable ---------------------------------------------------------------------------------

def restaurar():
    """Maya lo llama al crear (o recuperar) el panel: mete el panel dentro."""
    from maya import OpenMayaUI as omui
    from facerig.panel import PanelFaceRig
    puntero = omui.MQtUtil.getCurrentParent()
    padre = shiboken.wrapInstance(int(puntero), QtWidgets.QWidget)
    p = panel()
    if p is None:
        p = PanelFaceRig(controlador(), padre_dialogos=ventana_maya())
        _estado["panel"] = p
    padre.layout().addWidget(p)


def mostrar():
    if cmds.workspaceControl(CONTROL, exists=True):
        cmds.workspaceControl(CONTROL, edit=True, restore=True, visible=True)
        if panel() is None:
            cmds.deleteUI(CONTROL)
        else:
            panel().refrescar()
            return panel()
    cmds.workspaceControl(CONTROL, label="FaceRig", retain=False, floating=True, initialWidth=430,
                          initialHeight=860, minimumWidth=330,
                          uiScript="import facerig.interfaz_maya as m\nm.restaurar()",
                          closeCommand="import facerig.interfaz_maya as m\nm.al_cerrar()")
    return panel()


def alternar():
    if cmds.workspaceControl(CONTROL, exists=True) and cmds.workspaceControl(CONTROL, query=True, visible=True):
        cmds.workspaceControl(CONTROL, edit=True, visible=False)
    else:
        mostrar()


def al_cerrar():
    p = panel()
    if p is not None:
        p.cerrar()
    _estado["panel"] = None


def _refrescar():
    _estado["pendiente"] = False
    p = panel()
    if p is not None:
        try:
            p.refrescar()
        except Exception as error:  # pragma: no cover - que un fallo no deje Maya con errores en cada clic
            print("FaceRig | {}".format(error))


def _refrescar_luego():
    if not _estado["pendiente"]:
        _estado["pendiente"] = True
        cmds.evalDeferred(_refrescar, lowestPriority=True)


def _escena_abierta():
    from facerig import espacio_maya
    if espacio_maya.activo():  # los visores eran de la escena anterior
        try:
            espacio_maya.salir()
        except Exception:
            pass
    _refrescar_luego()


# --- órdenes -------------------------------------------------------------------------------------------

def _avisar(texto):
    cmds.inViewMessage(assistMessage=texto, position="topCenter", fade=True, fadeStayTime=1800)


def _con_errores(funcion, *args):
    try:
        return funcion(*args)
    except ErrorFaceRig as error:
        _avisar(t(error.clave, **error.valores))
    except Exception as error:
        cmds.warning("FaceRig: {}".format(error))
    return None


def expresiones():
    p = mostrar()
    if p is not None:
        p.abrir_expresiones()


def seleccionar_cara():
    ctrls = _con_errores(controlador().seleccionar)
    if ctrls is not None:
        _avisar(t("seleccionados", n=len(ctrls)))


def clave_cara():
    n = _con_errores(controlador().poner_clave)
    if n is not None:
        _avisar(t("claves_puestas", n=n))


def restablecer_cara():
    _con_errores(controlador().restablecer)
    _refrescar_luego()


def espejar_pose():
    _con_errores(controlador().espejar_pose)
    _refrescar_luego()


def abrir_guia():
    raiz = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(os.path.join(raiz, "GUIA_DE_USO.md")))


def _icono():
    from facerig.iconos import asegurar_icono
    return asegurar_icono(carpeta_preferencias())


def anadir_a_estanteria():
    try:
        estanterias = mel.eval("$facerigTmp = $gShelfTopLevel")
        pestana = cmds.tabLayout(estanterias, query=True, selectTab=True)
        cmds.shelfButton(parent="{}|{}".format(estanterias, pestana), label="FaceRig",
                         annotation=t("cmd_panel"), image=_icono(), sourceType="python",
                         command="import facerig.interfaz_maya as m\nm.alternar()",
                         doubleClickCommand="import facerig.interfaz_maya as m\nm.expresiones()")
        _avisar(t("estanteria_hecho", estanteria=pestana))
    except Exception as error:
        QtWidgets.QMessageBox.warning(ventana_maya(), "FaceRig", str(error))


# --- menú ------------------------------------------------------------------------------------------------

def _crear_ordenes():
    for nombre, (clave, llamada) in COMANDOS.items():
        codigo = "import facerig.interfaz_maya as m\nm.{}".format(llamada)
        if cmds.runTimeCommand(nombre, exists=True):
            cmds.runTimeCommand(nombre, edit=True, command=codigo, commandLanguage="python", annotation=t(clave))
        else:
            cmds.runTimeCommand(nombre, command=codigo, commandLanguage="python", annotation=t(clave),
                                category="Custom Scripts.FaceRig")


def _crear_menu():
    quitar_menu()
    principal = mel.eval("$facerigTmp = $gMainWindow")
    cmds.menu(MENU, label="FaceRig", parent=principal, tearOff=True)
    cmds.menuItem(label=t("menu_panel"), command=lambda *_: mostrar(), annotation=t("cmd_panel"))
    cmds.menuItem(label=t("menu_expresiones"), command=lambda *_: expresiones(), annotation=t("cmd_expresiones"))
    cmds.menuItem(divider=True)
    cmds.menuItem(label=t("menu_seleccionar"), command=lambda *_: seleccionar_cara())
    cmds.menuItem(label=t("menu_clave"), command=lambda *_: clave_cara())
    cmds.menuItem(label=t("menu_restablecer"), command=lambda *_: restablecer_cara())
    cmds.menuItem(label=t("menu_espejar"), command=lambda *_: espejar_pose())
    cmds.menuItem(divider=True)
    cmds.menuItem(label=t("menu_estanteria"), command=lambda *_: anadir_a_estanteria())
    cmds.menuItem(label=t("menu_guia"), command=lambda *_: abrir_guia())
    cmds.menuItem(divider=True)
    cmds.menuItem(label=t("menu_acerca", version=facerig.__version__), enable=False)


def quitar_menu():
    if cmds.menu(MENU, exists=True):
        cmds.deleteUI(MENU)


def iniciar():
    _crear_ordenes()
    if cmds.about(batch=True):
        return
    _crear_menu()
    trabajos = []
    for evento in EVENTOS_ESCENA:
        trabajos.append(cmds.scriptJob(event=[evento, _escena_abierta]))
    for evento in ("Undo", "Redo"):
        trabajos.append(cmds.scriptJob(event=[evento, _refrescar_luego]))
    _estado["trabajos"] = trabajos


def detener():
    for trabajo in _estado["trabajos"]:
        if cmds.scriptJob(exists=trabajo):
            cmds.scriptJob(kill=trabajo, force=True)
    _estado["trabajos"] = []
    p = panel()
    if p is not None:
        p.cerrar()
    if cmds.workspaceControl(CONTROL, exists=True):
        cmds.deleteUI(CONTROL)
    if p is not None:
        destruir(p)
    _estado.update({"panel": None, "controlador": None})
    quitar_menu()
