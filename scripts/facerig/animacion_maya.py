"""Animar la cara en Maya: poses con porcentaje, claves por zona, espejo, reinicio y selección.

Los controles se encuentran por los conjuntos ``facerig_<zona>_SET`` que crea la construcción.
"""

from maya import cmds

from facerig import controles, nombres, poses


def controles_rig(zonas=None):
    """Controles del rig, de todas las zonas o de las dadas."""
    salida = []
    for zona in (zonas or controles.ZONAS):
        conjunto = nombres.conjunto(zona)
        if cmds.objExists(conjunto):
            salida.extend(sorted(cmds.sets(conjunto, query=True) or []))
    return salida


def canales(control):
    """Canales animables de un control (``translateY``, ``parpadeo``...)."""
    return [a for a in (cmds.listAttr(control, keyable=True, unlocked=True) or []) if "." not in a]


def todos_los_canales(zonas=None):
    return ["{}.{}".format(c, a) for c in controles_rig(zonas) for a in canales(c)]


def defecto(clave):
    control, canal = clave.split(".")
    try:
        return cmds.attributeQuery(canal, node=control, listDefault=True)[0]
    except (RuntimeError, IndexError, TypeError):
        return 0.0


def defectos(lista):
    return {k: defecto(k) for k in lista}


def leer(lista):
    return {k: cmds.getAttr(k) for k in lista}


def poner(valores, clave=False):
    for k, v in valores.items():
        try:
            cmds.setAttr(k, v)
        except RuntimeError:
            continue  # bloqueado o conectado: se salta
        if clave:
            cmds.setKeyframe(k)


class Deslizador(object):
    """Aplica una pose con un porcentaje que se arrastra: parte de lo que había al empezar."""

    def __init__(self, pose, zonas=None):
        self.pose = pose
        self.zonas = zonas
        self.lista = todos_los_canales()
        self.defectos = defectos(self.lista)
        self.base = leer(self.lista)
        cmds.undoInfo(openChunk=True, chunkName="facerig_pose")

    def mover(self, porcentaje):
        poner(poses.aplicar(self.pose, porcentaje, self.lista, self.defectos, self.zonas, base=self.base))

    def terminar(self, clave=False):
        if clave:
            poner(leer(list(poses.aplicar(self.pose, 1.0, self.lista, self.defectos, self.zonas))), clave=True)
        cmds.undoInfo(closeChunk=True)


def aplicar_pose(pose, porcentaje=1.0, zonas=None, clave=False):
    """Pone la pose al porcentaje desde el reposo (botón de la biblioteca)."""
    lista = todos_los_canales()
    valores = poses.aplicar(pose, porcentaje, lista, defectos(lista), zonas)
    cmds.undoInfo(openChunk=True, chunkName="facerig_pose")
    try:
        poner(valores, clave)
    finally:
        cmds.undoInfo(closeChunk=True)
    return len(valores)


def pose_actual():
    """La pose que se ve ahora (solo lo que no está en reposo)."""
    lista = todos_los_canales()
    return poses.diferencias(leer(lista), defectos(lista))


def espejar_pose(clave=False):
    """Cambia la pose de lado (la izquierda pasa a la derecha y al revés)."""
    lista = todos_los_canales()
    valores = poses.espejar(leer(lista))
    poner({k: v for k, v in valores.items() if k in set(lista)}, clave)


def copiar_lado(desde="L", clave=False):
    lista = todos_los_canales()
    poner(poses.copiar_lado(leer(lista), desde), clave)


def restablecer(zonas=None, clave=False):
    """Deja en reposo los controles de esas zonas (o de toda la cara)."""
    lista = todos_los_canales(zonas)
    poner(defectos(lista), clave)


def poner_clave(zonas=None):
    """Clave en todos los canales de los controles de esas zonas, sin seleccionarlos."""
    lista = todos_los_canales(zonas)
    for k in lista:
        cmds.setKeyframe(k)
    return len(lista)


def seleccionar(zonas=None, anadir=False):
    ctrls = controles_rig(zonas)
    cmds.select(ctrls, add=anadir, replace=not anadir)
    return ctrls


def animacion_rango(inicio=None, paso=10):
    """Coloca en la línea de tiempo la animación de rango. Devuelve (inicio, fin)."""
    if inicio is None:
        inicio = int(cmds.currentTime(query=True))
    lista = todos_los_canales()
    reposo = defectos(lista)
    marcas = poses.fotogramas_rango(inicio, paso)
    cmds.undoInfo(openChunk=True, chunkName="facerig_rango")
    try:
        for fotograma, _, pose in marcas:
            valores = poses.aplicar(pose, 1.0, lista, reposo)
            for k, v in valores.items():
                try:
                    cmds.setKeyframe(k, time=fotograma, value=v)
                except RuntimeError:
                    pass
        fin = marcas[-1][0]
        cmds.playbackOptions(minTime=inicio, maxTime=fin)
        cmds.currentTime(inicio)
    finally:
        cmds.undoInfo(closeChunk=True)
    return inicio, fin


def quitar_animacion(zonas=None):
    ctrls = controles_rig(zonas)
    if ctrls:
        cmds.cutKey(ctrls, clear=True)
    restablecer(zonas)


def controles_visibles(visible=None):
    """Enseña u oculta los controles de animación (las curvas NURBS de la cara) si se da ``visible``; devuelve si se
    ven ahora (None sin rig)."""
    grupo = nombres.GRUPO_CONTROLES
    if not cmds.objExists(grupo):
        return None
    if visible is not None:
        try:
            cmds.setAttr(grupo + ".visibility", bool(visible))
        except RuntimeError:
            pass
    return bool(cmds.getAttr(grupo + ".visibility"))
