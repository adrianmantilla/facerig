"""Une FaceRig con Maya: panel acoplable, menú, órdenes para atajos, estante y avisos de la escena."""

import os

from maya import cmds, mel

import facerig
from facerig.ajustes import Ajustes
from facerig.errores import ErrorFaceRig
from facerig.i18n import t
from facerig.qt import QtCore, QtGui, QtWidgets, destruir, shiboken, sigue_vivo, ventana_maya

CONTROL = "FaceRigWorkspaceControl"
CONTROL_EXPRESIONES = "FaceRigExpresionesWorkspaceControl"
CONTROL_PISTAS = "FaceRigPistasWorkspaceControl"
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

_estado = {"panel": None, "grande": None, "ajustes": None, "controlador": None, "trabajos": [], "pendiente": False,
          "cambio": False}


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


def grande():
    """El panel de expresiones grande, si está abierto."""
    g = _estado["grande"]
    return g if sigue_vivo(g) else None


# --- panel acoplable ---------------------------------------------------------------------------------

def _padre_actual():
    from maya import OpenMayaUI as omui
    return shiboken.wrapInstance(int(omui.MQtUtil.getCurrentParent()), QtWidgets.QWidget)


def _widget_de(control):
    from maya import OpenMayaUI as omui
    puntero = omui.MQtUtil.findControl(control)
    return shiboken.wrapInstance(int(puntero), QtWidgets.QWidget) if puntero else None


def _crear(control, llenar, lleno, etiqueta, ancho, alto, minimo, ui, cierre, sitio):
    """Crea el panel de Maya ``control`` (suelto o, con ``sitio``, encajado) y se asegura de que queda lleno.

    Antes borra lo que Maya recuerde de él: si una versión anterior dejó guardada una ventana vacía con ese nombre,
    Maya crea el panel con aquel estado y no llama a ``ui``. Si aun así queda vacío, se llena a mano."""
    if cmds.workspaceControl(control, exists=True):
        cmds.deleteUI(control)
    try:
        if cmds.workspaceControlState(control, exists=True):
            cmds.workspaceControlState(control, remove=True)
    except (RuntimeError, TypeError, AttributeError):
        pass
    opciones = dict(label=etiqueta, retain=False, initialWidth=ancho, initialHeight=alto, minimumWidth=minimo,
                    uiScript="import facerig.interfaz_maya as m\nm.{}()".format(ui),
                    closeCommand="import facerig.interfaz_maya as m\nm.{}()".format(cierre))
    opciones.update(sitio or {"floating": True})
    try:
        cmds.workspaceControl(control, loadImmediately=True, **opciones)
    except TypeError:  # Maya sin loadImmediately
        cmds.workspaceControl(control, **opciones)
    if lleno():
        return
    cmds.workspaceControl(control, edit=True, restore=True, visible=True)
    if not lleno():
        widget = _widget_de(control)
        if widget is not None and widget.layout() is not None:
            llenar(widget)


def restaurar(padre=None):
    """Maya lo llama al crear (o recuperar) el panel: mete el panel dentro."""
    from facerig.panel import PanelFaceRig
    padre = padre or _padre_actual()
    p = panel()
    if p is None:
        p = PanelFaceRig(controlador(), padre_dialogos=ventana_maya(), abrir_grande=expresiones,
                         abrir_pistas=pistas, cerrar_pistas=cerrar_pistas)
        _estado["panel"] = p
    padre.layout().addWidget(p)
    if grande() is not None:
        p.usar_grande(grande())
    _mirar_espacio_luego()


def mostrar(entrar=True, sitio=None):
    """Abre el panel de FaceRig (suelto o, con ``sitio``, encajado con esas opciones de ``workspaceControl``). Con ``entrar``, pasa además al espacio de trabajo de FaceRig (el de Normal o
    el de Avanzado, según los ajustes): así se abre desde el menú y el estante.

    Primero se monta el espacio (que ya abre el panel dentro) y luego se abre el panel si aún falta: abrirlo antes
    haría que Maya lo cerrara al cambiar de espacio y hubiera que abrirlo otra vez."""
    if entrar and not cmds.about(batch=True):
        from facerig import espacio_maya
        if not espacio_maya.activo():
            _con_errores(controlador().entrar_modo)
    if not (cmds.workspaceControl(CONTROL, exists=True) and _contiene(CONTROL, panel())):
        _crear(CONTROL, restaurar, lambda: _contiene(CONTROL, panel()), "FaceRig", 400, 860, 330, "restaurar",
               "al_cerrar", sitio)
    else:
        cmds.workspaceControl(CONTROL, edit=True, restore=True, visible=True)
    if panel() is not None:
        panel().refrescar()
    return panel()


def restaurar_expresiones(padre=None):
    """Maya lo llama al crear (o recuperar) el panel de expresiones grande: mete la cara dentro."""
    from facerig.panel import nuevo_grande
    padre = padre or _padre_actual()
    g = grande()
    if g is None:
        g = nuevo_grande(controlador())
        _estado["grande"] = g
    padre.layout().addWidget(g)
    if panel() is not None:
        panel().usar_grande(g)
    _mirar_espacio_luego()


def expresiones(sitio=None):
    """Abre el panel de expresiones grande: un panel de Maya que se puede encajar donde se quiera (arrastrándolo
    por la pestaña) o dejar flotando; con ``sitio``, se crea ya encajado con esas opciones de ``workspaceControl``.
    Devuelve la cara del panel."""
    if cmds.workspaceControl(CONTROL_EXPRESIONES, exists=True) and _contiene(CONTROL_EXPRESIONES, grande()):
        cmds.workspaceControl(CONTROL_EXPRESIONES, edit=True, restore=True, visible=True)
        return grande()
    _crear(CONTROL_EXPRESIONES, restaurar_expresiones, lambda: _contiene(CONTROL_EXPRESIONES, grande()),
           t("panel_expresiones"), 420, 540, 220, "restaurar_expresiones", "al_cerrar_expresiones", sitio)
    return grande()


def al_cerrar_expresiones():
    g = grande()
    if g is not None:
        g.picker.temporizador.stop()
    _estado["grande"] = None
    _mirar_espacio_luego()


def editor_pistas():
    return _estado.get("pistas") if _estado.get("pistas") is not None and sigue_vivo(_estado["pistas"]) else None


def restaurar_pistas(padre=None):
    """Maya lo llama al crear (o recuperar) el panel del editor de pistas."""
    from facerig.editor_pistas import EditorPistas, FondoMaya
    padre = padre or _padre_actual()
    e = editor_pistas()
    if e is None:
        e = EditorPistas(FondoMaya(controlador()))
        _estado["pistas"] = e
    padre.layout().addWidget(e)


def pistas(sitio=None):
    """Abre el editor de pistas del modo Animar (un panel de Maya, como el de expresiones): abajo, a lo ancho,
    si no se dice otro sitio."""
    from facerig import espacio_maya
    if cmds.workspaceControl(CONTROL_PISTAS, exists=True) and _contiene(CONTROL_PISTAS, editor_pistas()):
        cmds.workspaceControl(CONTROL_PISTAS, edit=True, restore=True, visible=True)
        if not _estado.get("pistas_encima"):
            # una vez por sesión: si un espacio guardado lo dejó debajo de la línea de tiempo de Maya, se sube
            _estado["pistas_encima"] = True
            _encima_de_la_linea()
        return editor_pistas()
    if sitio is None:
        # encima de la línea de tiempo de Maya (si se ve); si no, abajo a lo ancho
        sitio = espacio_maya.sitio([(espacio_maya.LINEA_TIEMPO, "top")], "bottom")
    _estado["pistas_encima"] = True
    _crear(CONTROL_PISTAS, restaurar_pistas, lambda: _contiene(CONTROL_PISTAS, editor_pistas()),
           t("panel_pistas"), 1100, 300, 160, "restaurar_pistas", "al_cerrar_pistas", sitio)
    return editor_pistas()


def _encima_de_la_linea():
    from facerig import espacio_maya
    linea = espacio_maya.LINEA_TIEMPO
    try:
        if cmds.workspaceControl(linea, exists=True) and cmds.workspaceControl(linea, query=True, visible=True) \
                and not cmds.workspaceControl(CONTROL_PISTAS, query=True, floating=True):
            cmds.workspaceControl(CONTROL_PISTAS, edit=True, dockToControl=(linea, "top"))
    except (RuntimeError, TypeError) as error:
        print("FaceRig (pistas): no se pudo poner encima de la línea de tiempo ({})".format(error))


def al_cerrar_pistas():
    """Al cerrar el editor se quita lo que se veía de la línea de tiempo (la línea queda guardada en la escena)."""
    e = editor_pistas()
    if e is not None:
        e.cerrar()
    _estado["pistas"] = None


def cerrar_pistas():
    e = editor_pistas()
    if e is not None:
        e.cerrar()
    if cmds.workspaceControl(CONTROL_PISTAS, exists=True):
        cmds.deleteUI(CONTROL_PISTAS)
    if e is not None:
        destruir(e)
    _estado["pistas"] = None


def alternar():
    """El botón del estante: entra en el espacio de FaceRig o, si ya se está dentro, sale."""
    from facerig import espacio_maya
    if espacio_maya.activo():
        _con_errores(controlador().salir_modo)
        if cmds.workspaceControl(CONTROL, exists=True):
            cmds.workspaceControl(CONTROL, edit=True, visible=False)
    else:
        mostrar()


def restablecer_espacios():
    from facerig import espacio_maya
    espacio_maya.restablecer_espacios()
    _avisar(t("espacios_restablecidos"))


def al_cerrar():
    """Maya lo llama al cerrar el panel: con su botón o porque se elige otro espacio de trabajo en el menú de Maya.
    Aquí no se cambia de espacio ni se tocan los visores (Maya 2027 se cuelga si se le pide cambiar de espacio
    mientras él está cambiando): se para el panel y se mira luego dónde se ha quedado Maya."""
    p = panel()
    if p is not None:
        p.cerrar(salir=False)
    _estado["panel"] = None
    _mirar_espacio_luego()


def _mirar_espacio_luego():
    """Pone FaceRig de acuerdo con el espacio de Maya cuando Maya termine lo que está haciendo (una sola vez aunque
    se pida varias: al cambiar de espacio, Maya cierra y abre los dos paneles de FaceRig seguidos)."""
    if cmds.about(batch=True) or _estado["cambio"]:
        return
    _estado["cambio"] = True
    cmds.evalDeferred(_mirar_espacio, lowestPriority=True)


def _mirar_espacio():
    """Después de que Maya abra o cierre los paneles de FaceRig.

    * Maya está en «FaceRig» o «FaceRig Avanzado» (elegido en su menú de espacios) con el panel abierto: FaceRig
      pasa a ese modo (vista Normal o Avanzada, visores del paso) sin volver a montar el espacio.
    * Se ha cerrado el panel dentro de un espacio de FaceRig: se sale y se vuelve al espacio de antes.
    * Maya está en otro espacio (elegido en su menú): se sale del modo FaceRig sin cambiar de espacio.
    """
    _estado["cambio"] = False
    from facerig import espacio_maya
    quitar_vacios()
    modo = espacio_maya.modo_del_espacio()
    p = panel()
    abierto = p is not None and cmds.workspaceControl(CONTROL, exists=True) and cmds.workspaceControl(
        CONTROL, query=True, visible=True)
    if modo is None or not abierto:
        if espacio_maya.activo():
            _con_errores(controlador().salir_modo)
        if p is not None:
            p.refrescar()
        return
    if espacio_maya.modo_actual() == modo and ajustes()["modo"] == modo:
        return
    if modo == "avanzado" and ajustes()["modo"] == "animar" and espacio_maya.modo_actual() == modo:
        return  # Animar va en el espacio de Avanzado
    _con_errores(controlador().entrar_modo, modo)
    p.poner_modo(modo)


def _contiene(control, widget):
    """True si el panel de Maya ``control`` lleva dentro ``widget`` (el widget de Qt de un panel de Maya se llama
    como el panel)."""
    if widget is None:
        return False
    padre = widget.parentWidget()
    while padre is not None:
        if padre.objectName() == control:
            return True
        padre = padre.parentWidget()
    return False


def quitar_vacios():
    """Quita los paneles de FaceRig que Maya ha abierto vacíos. Son los que quedaron guardados en un espacio de trabajo
    del usuario con una versión anterior de FaceRig (a veces sin la orden que los llena): al volver a ese espacio,
    Maya los abre otra vez como ventanas vacías. Devuelve los que ha quitado."""
    quitados = []
    for control, widget in ((CONTROL, panel()), (CONTROL_EXPRESIONES, grande())):
        if cmds.workspaceControl(control, exists=True) and not _contiene(control, widget):
            try:
                cmds.deleteUI(control)
                quitados.append(control)
            except RuntimeError:
                pass
    return quitados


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
    try:  # escenas de antes: apunta los ids de las piezas, para seguirlas si se renombran con el rig hecho
        controlador().al_abrir()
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
    cmds.menuItem(label=t("menu_restablecer_espacios"), command=lambda *_: restablecer_espacios())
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
    _mirar_espacio_luego()  # al arrancar Maya: paneles vacíos de otras versiones, o Maya ya en un espacio de FaceRig


def detener():
    for trabajo in _estado["trabajos"]:
        if cmds.scriptJob(exists=trabajo):
            cmds.scriptJob(kill=trabajo, force=True)
    _estado["trabajos"] = []
    cerrar_pistas()
    p = panel()
    if p is not None:
        p.cerrar()
    for control in (CONTROL_EXPRESIONES, CONTROL):
        if cmds.workspaceControl(control, exists=True):
            cmds.deleteUI(control)
    for widget in (grande(), p):
        if widget is not None:
            destruir(widget)
    _estado.update({"panel": None, "grande": None, "controlador": None})
    quitar_menu()
