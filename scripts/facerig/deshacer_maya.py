"""Ctrl+Z en lo que hace FaceRig.

* ``bloque``: lo que hace una acción, en un solo paso de la cola de deshacer de Maya (un Ctrl+Z la deshace entera y
  no se ven pasos a medias, como las poses con las que se comprueba el rig).
* ``hacer``: un cambio hecho por OpenMaya (los pesos del skin: ``MFnSkinCluster.setWeights`` no entra en la cola de
  deshacer) que sí se deshace, con el comando ``facerigDeshacible`` del plugin. Sin el plugin cargado, se hace sin más,
  como antes.
* ``sin_grabar``: lo que se hace y se deshace dentro (poner la cara en una pose para medirla y devolverla) no entra en
  la cola.

Fuera de Maya (las pruebas), ``maya.cmds`` no tiene órdenes: todo se hace sin cola de deshacer.
"""

import contextlib

from maya import cmds

COMANDO = "facerigDeshacible"
_pendientes = []


def _orden(nombre):
    return getattr(cmds, nombre, None)


def disponible():
    """¿Está el comando del plugin (``plug-ins/facerig_plugin.py``) que deja en la cola de deshacer lo que cambia
    OpenMaya?"""
    return _orden(COMANDO) is not None


def _grabando():
    undo = _orden("undoInfo")
    return bool(undo and undo(query=True, state=True))


def se_graba():
    """¿Entraría ahora en la cola de deshacer lo que se haga con ``hacer``? Si no, no hace falta guardar cómo
    estaba."""
    return disponible() and _grabando()


def hacer(hacer_, deshacer_):
    """Hace ``hacer_()`` y lo deja en la cola de deshacer de Maya: Ctrl+Z llama a ``deshacer_()`` y Rehacer, otra vez a
    ``hacer_()``. Sin el comando del plugin, o con el deshacer apagado, solo lo hace."""
    if not se_graba():
        hacer_()
        return
    _pendientes.append((hacer_, deshacer_))
    try:
        _orden(COMANDO)()
    finally:
        del _pendientes[:]


def tomar():
    """Para el comando del plugin: lo que ``hacer`` le ha dejado (``(hacer, deshacer)``)."""
    return _pendientes.pop()


@contextlib.contextmanager
def bloque(nombre):
    """Todo lo de dentro, un solo paso de la cola de deshacer (``facerig_<nombre>``). Se cierra aunque falle."""
    undo = _orden("undoInfo")
    if undo is None:
        yield
        return
    undo(openChunk=True, chunkName="facerig_" + nombre)
    try:
        yield
    finally:
        undo(closeChunk=True)


@contextlib.contextmanager
def sin_grabar():
    """Lo de dentro no entra en la cola de deshacer (sin vaciarla). Solo para lo que deja la escena como estaba (una
    pose para medir y vuelta a la de antes): si cambiara algo, deshacer lo de antes no casaría. Vuelve a grabar aunque
    falle."""
    undo = _orden("undoInfo")
    grabando = bool(undo and undo(query=True, state=True))
    if grabando:
        undo(stateWithoutFlush=False)
    try:
        yield
    finally:
        if grabando:
            undo(stateWithoutFlush=True)
