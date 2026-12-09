"""Plugin de Maya para FaceRig.

Aparece en el Plug-in Manager como «facerig_plugin». Al cargarlo crea el menú
FaceRig en la barra de Maya y las órdenes para el Editor de atajos; al
descargarlo lo quita todo. El instalador lo marca para que se cargue solo.

También registra ``facerigDeshacible``: deja en la cola de deshacer de Maya lo que
FaceRig cambia por OpenMaya (los pesos del skin), para que Ctrl+Z lo deshaga
(``facerig.deshacer_maya``).
"""

import maya.api.OpenMaya as om
from maya import cmds


def maya_useNewAPI():
    pass


class Deshacible(om.MPxCommand):
    """Un cambio de FaceRig hecho por OpenMaya, con su deshacer (``facerig.deshacer_maya.hacer``)."""

    NOMBRE = "facerigDeshacible"

    def __init__(self):
        om.MPxCommand.__init__(self)
        self._hacer = self._deshacer = None

    @staticmethod
    def crear():
        return Deshacible()

    def doIt(self, argumentos):
        from facerig import deshacer_maya
        self._hacer, self._deshacer = deshacer_maya.tomar()
        self._hacer()

    def redoIt(self):
        self._hacer()

    def undoIt(self):
        self._deshacer()

    def isUndoable(self):
        return True


def initializePlugin(objeto):
    import facerig
    plugin = om.MFnPlugin(objeto, "FaceRig", facerig.__version__, "Any")
    try:
        plugin.registerCommand(Deshacible.NOMBRE, Deshacible.crear)
    except Exception as error:
        cmds.warning("FaceRig: los pesos no se podrán deshacer: {}".format(error))
    try:
        from facerig import interfaz_maya
        cmds.evalDeferred(interfaz_maya.iniciar, lowestPriority=True)
    except Exception as error:
        cmds.warning("FaceRig no se pudo cargar: {}".format(error))
    return plugin


def uninitializePlugin(objeto):
    try:
        om.MFnPlugin(objeto).deregisterCommand(Deshacible.NOMBRE)
    except Exception:
        pass
    try:
        from facerig import interfaz_maya
        interfaz_maya.detener()
    except Exception:
        pass
