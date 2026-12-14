"""FaceRig: la primera vez que se abre una versión de Maya después de instalar (el instalador se arrastró en otra
versión, o esta aún no se había abierto), carga el plugin y lo marca para que se cargue siempre. Las siguientes veces
manda el Plug-in Manager: si se le quita la carga automática, esto no lo vuelve a cargar.

Maya ejecuta todos los ``userSetup.py`` que encuentra en las carpetas de scripts; este llega por el módulo
``facerig.mod``, que comparten todas las versiones.
"""


def _facerig_primera_vez():
    from maya import cmds

    marca = "FaceRigCargadoUnaVez"  # la misma que pone instalar.py
    if cmds.about(batch=True) or cmds.optionVar(exists=marca):
        return
    cmds.optionVar(intValue=(marca, 1))
    try:
        if not cmds.pluginInfo("facerig_plugin", query=True, loaded=True):
            cmds.loadPlugin("facerig_plugin.py")
        cmds.pluginInfo("facerig_plugin", edit=True, autoload=True)
        print("FaceRig | cargado por primera vez en esta versión de Maya")
    except Exception as error:  # noqa: BLE001 - que un fallo aquí no estropee el arranque de Maya
        print("FaceRig | no se pudo cargar: {}".format(error))


try:
    from maya import utils as _utils
    _utils.executeDeferred(_facerig_primera_vez)
except Exception:  # noqa: BLE001
    pass
