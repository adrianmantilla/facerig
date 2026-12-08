"""Espacios de trabajo de FaceRig: «FaceRig» (Normal) y «FaceRig Avanzado».

Son espacios de trabajo de Maya de verdad (salen en su menú de espacios): se montan sobre el espacio
de partida de Maya (panel de FaceRig a la izquierda del visor; en Avanzado, además, el panel de expresiones
y el Channel Box a la derecha) y se guardan con ``workspaceLayoutManager``.

Dentro del espacio, los visores cambian según el paso (``paso``). Al entrar se guarda el espacio
del usuario y la disposición de sus visores; al salir se devuelve todo tal cual. Nada de esto toca
el rig: si algo falla, solo se avisa.
"""

import json
import os

from maya import cmds, mel

from facerig import nombres

OPCION = "facerig_espacio_guardado"
OPCION_ANTERIOR = "facerig_espacio_anterior"
ESPACIOS = {"sencillo": "FaceRig", "avanzado": "FaceRig Avanzado"}
# El espacio de partida de Maya: «Maya Classic» o, en Maya 2027 recién instalado, «General».
BASES = ("Maya Classic", "General")
# Paneles de Maya que se ven (True) o se esconden (False) en cada espacio
PANELES_MAYA = {
    "sencillo": {"ChannelBoxLayerEditor": False, "AttributeEditor": False, "ToolSettings": False,
                 "Outliner": False},
    "avanzado": {"ChannelBoxLayerEditor": True, "AttributeEditor": False, "ToolSettings": False},
}
CAMARA_NEUTRA = "facerig_neutra_cam"
REFERENCIA = "facerig_neutra_REF"
LINEA_TIEMPO = "TimeSlider"

# Qué visores lleva cada paso: configuración de Maya y papel de cada hueco.
DISPOSICION = {
    "preparar": ("single", ("persp",)),
    "guias": ("vertical2", ("frente", "persp")),
    "construir": ("single", ("persp",)),
    "formas": ("vertical2", ("persp", "neutra")),
    "ajustar": ("single", ("persp",)),
    "probar": ("single", ("persp",)),
}

_estado = {"guardado": None, "modo": None}


def _principal():
    return mel.eval("$facerigTmp = $gMainPane")


def activo():
    return _estado["guardado"] is not None


def _panel_en(hueco):
    principal = _principal()
    control = cmds.paneLayout(principal, query=True, **{"pane{}".format(hueco): True})
    if not control:
        return None
    return cmds.getPanel(containing=control) or control.split("|")[-1]


def _guardar():
    principal = _principal()
    config = cmds.paneLayout(principal, query=True, configuration=True)
    n = cmds.paneLayout(principal, query=True, numberOfVisiblePanes=True)
    paneles = [_panel_en(i + 1) for i in range(n)]
    camaras = {p: cmds.modelPanel(p, query=True, camera=True) for p in cmds.getPanel(type="modelPanel") or []}
    linea = None
    if cmds.workspaceControl(LINEA_TIEMPO, exists=True):
        linea = cmds.workspaceControl(LINEA_TIEMPO, query=True, visible=True)
    return {"config": config, "paneles": paneles, "camaras": camaras, "linea": linea}


def entrar(modo="sencillo"):
    """Entra en el espacio de FaceRig de ``modo`` (sencillo | avanzado), o cambia de uno a otro."""
    if not activo():
        guardado = _guardar()
        _estado["guardado"] = guardado
        cmds.optionVar(stringValue=(OPCION, json.dumps(guardado)))
        anterior = espacio_actual()
        if anterior and anterior not in ESPACIOS.values():
            cmds.optionVar(stringValue=(OPCION_ANTERIOR, anterior))
    _estado["modo"] = modo
    try:
        _poner_espacio(modo)
    except RuntimeError as error:
        cmds.warning("FaceRig: no se pudo montar el espacio de trabajo ({})".format(error))


def modo_actual():
    """El espacio de FaceRig en el que se está (sencillo | avanzado), o None."""
    return _estado["modo"] if activo() else None


def modo_del_espacio(nombre=None):
    """sencillo | avanzado si ``nombre`` (por defecto, el espacio en el que está Maya) es uno de FaceRig; si no, None."""
    nombre = espacio_actual() if nombre is None else nombre
    for modo, espacio in ESPACIOS.items():
        if espacio == nombre:
            return modo
    return None


def base():
    """El espacio de partida de Maya que haya en esta versión, o None."""
    espacios = _espacios()
    return next((nombre for nombre in BASES if nombre in espacios), None)


def espacio_actual():
    try:
        return cmds.workspaceLayoutManager(query=True, current=True)
    except (RuntimeError, TypeError):
        return None


def _espacios():
    """Los espacios que tiene Maya. ``listLayouts`` va sin ``query`` (con ``query`` devuelve una lista vacía)."""
    try:
        return [os.path.splitext(e)[0] for e in (cmds.workspaceLayoutManager(listLayouts=True) or [])]
    except (RuntimeError, TypeError):
        return []


def _poner_espacio(modo):
    """Monta el espacio de ``modo`` y lo guarda con su nombre (así sale en el menú de espacios de Maya).

    Nunca se vuelve a elegir con ``setCurrent`` un espacio guardado de FaceRig: se parte del espacio de partida de
    Maya (que no tiene sus paneles) y, para pasar de Normal a Avanzado, solo se abren, cierran y encajan paneles.
    Elegirlos en el menú de Maya sí vale: ``interfaz_maya._mirar_espacio`` pone FaceRig de acuerdo después.
    Lo que cuelga Maya 2027 es pedirle un cambio de espacio mientras está haciendo otro (desde el cierre de un
    panel, por ejemplo).

    Antes de abrir ningún panel se guarda ya el espacio con el nombre de FaceRig, que pasa a ser el actual: así los
    paneles de FaceRig se quedan en su espacio y Maya no los guarda en el del usuario (si no, al volver a ese espacio
    Maya los abre otra vez, vacíos). Los paneles se crean ya encajados, sin ventana suelta."""
    from facerig import interfaz_maya
    nombre = ESPACIOS[modo]
    if espacio_actual() == nombre:
        return
    actual, partida = espacio_actual(), base()
    if partida and actual not in ESPACIOS.values() and actual != partida:
        _elegir(partida)
    _guardar_como(nombre)
    for control, ver in PANELES_MAYA[modo].items():
        if cmds.workspaceControl(control, exists=True):
            cmds.workspaceControl(control, edit=True, visible=ver)
    junto_panel, junto_expresiones = (("ToolBox", "right"),), (("ChannelBoxLayerEditor", "left"),)
    interfaz_maya.mostrar(entrar=False, sitio=sitio(junto_panel, "left"))
    if cmds.workspaceControl(interfaz_maya.CONTROL, query=True, floating=True):
        _acoplar(interfaz_maya.CONTROL, junto_panel, "left", 400)
    if modo == "avanzado":
        interfaz_maya.expresiones(sitio=sitio(junto_expresiones, "right"))
        if cmds.workspaceControl(interfaz_maya.CONTROL_EXPRESIONES, query=True, floating=True):
            _acoplar(interfaz_maya.CONTROL_EXPRESIONES, junto_expresiones, "right", 380)
    elif cmds.workspaceControl(interfaz_maya.CONTROL_EXPRESIONES, exists=True):
        cmds.workspaceControl(interfaz_maya.CONTROL_EXPRESIONES, edit=True, close=True)
    _guardar_como(nombre)


def _guardar_como(nombre):
    try:
        cmds.workspaceLayoutManager(saveAs=nombre)
    except (RuntimeError, TypeError) as error:
        cmds.warning("FaceRig: no se pudo guardar el espacio «{}» ({})".format(nombre, error))


def sitio(junto_a, lado):
    """Opciones de ``workspaceControl`` para crear un panel ya encajado: junto al primer panel de ``junto_a``
    (``(panel, lado)``) que se vea, o en el borde ``lado`` de la ventana de Maya."""
    for otro, donde in junto_a:
        if cmds.workspaceControl(otro, exists=True) and cmds.workspaceControl(otro, query=True, visible=True):
            return {"dockToControl": (otro, donde)}
    return {"dockToMainWindow": (lado, False)}


def _elegir(nombre):
    """Pasa al espacio ``nombre`` solo si Maya lo tiene: con un nombre que no existe, Maya 2027 se cuelga en vez de
    dar un error."""
    if not nombre or nombre not in _espacios():
        return False
    try:
        cmds.workspaceLayoutManager(setCurrent=nombre)
    except (RuntimeError, TypeError):
        return False
    return espacio_actual() == nombre


def _acoplar(control, junto_a, lado, ancho):
    """Encaja ``control`` al lado de otro panel de Maya (o del borde de la ventana) y le da su ancho."""
    if not cmds.workspaceControl(control, exists=True):
        return
    hecho = False
    for otro, donde in junto_a:
        if cmds.workspaceControl(otro, exists=True) and cmds.workspaceControl(otro, query=True, visible=True):
            try:
                cmds.workspaceControl(control, edit=True, dockToControl=(otro, donde))
                hecho = True
                break
            except RuntimeError:
                pass
    if not hecho:
        try:
            cmds.workspaceControl(control, edit=True, dockToMainWindow=(lado, False))
        except RuntimeError:
            pass
    try:
        cmds.workspaceControl(control, edit=True, resizeWidth=ancho)
    except (RuntimeError, TypeError):
        pass


def restablecer_espacios():
    """Borra los espacios guardados de FaceRig: la próxima vez se vuelven a montar desde cero."""
    actual = espacio_actual()
    for nombre in ESPACIOS.values():
        if nombre == actual:
            continue
        try:
            cmds.workspaceLayoutManager(delete=nombre)
        except (RuntimeError, TypeError):
            pass


def salir():
    guardado = _estado["guardado"]
    if guardado is None:
        try:
            guardado = json.loads(cmds.optionVar(query=OPCION) or "null")
        except (ValueError, TypeError):
            guardado = None
    _estado["guardado"] = None
    _estado["modo"] = None
    anterior = cmds.optionVar(query=OPCION_ANTERIOR) if cmds.optionVar(exists=OPCION_ANTERIOR) else None
    if espacio_actual() in ESPACIOS.values():
        if not (_elegir(anterior) or _elegir(base())):
            cmds.warning("FaceRig: no se pudo volver a tu espacio de trabajo ({})".format(anterior))
    cmds.optionVar(remove=OPCION_ANTERIOR)
    if guardado:
        try:
            _poner(guardado["config"], guardado["paneles"])
        except RuntimeError as error:
            cmds.warning("FaceRig: no se pudo devolver la disposición de los visores ({})".format(error))
        for panel, camara in guardado.get("camaras", {}).items():
            if cmds.modelPanel(panel, exists=True) and camara and cmds.objExists(camara):
                cmds.modelPanel(panel, edit=True, camera=camara)
                cmds.isolateSelect(panel, state=False)
        if guardado.get("linea") is not None and cmds.workspaceControl(LINEA_TIEMPO, exists=True):
            cmds.workspaceControl(LINEA_TIEMPO, edit=True, visible=guardado["linea"])
    cmds.optionVar(remove=OPCION)
    borrar_referencia()
    for camara in (nombres.CAMARA_CARA, CAMARA_NEUTRA):
        if cmds.objExists(camara):
            cmds.delete(camara)


def _poner(config, paneles):
    principal = _principal()
    cmds.paneLayout(principal, edit=True, configuration=config)
    for i, panel in enumerate(paneles):
        actual = _panel_en(i + 1)
        if panel and actual and actual != panel and cmds.panel(panel, exists=True):
            cmds.panel(panel, edit=True, replacePanel=actual)


def _panel_persp():
    for p in cmds.getPanel(type="modelPanel") or []:
        if cmds.modelPanel(p, query=True, camera=True).split("|")[-1] in ("persp", "perspShape"):
            return p
    return "modelPanel4"


def _otro_panel(evitar):
    for candidato in ("modelPanel3", "modelPanel2", "modelPanel1"):
        if candidato not in evitar and cmds.modelPanel(candidato, exists=True):
            return candidato
    for p in cmds.getPanel(type="modelPanel") or []:
        if p not in evitar:
            return p
    return None


def _camara_frente(cabeza):
    if not cmds.objExists(nombres.CAMARA_CARA):
        cam = cmds.camera(name=nombres.CAMARA_CARA, orthographic=True)[0]
        cmds.rename(cam, nombres.CAMARA_CARA)
        cmds.setAttr(nombres.CAMARA_CARA + ".visibility", 0)
    if cabeza and cmds.objExists(cabeza):
        bb = cmds.exactWorldBoundingBox(cabeza)
        alto = bb[4] - bb[1]
        cmds.xform(nombres.CAMARA_CARA, worldSpace=True, translation=(0.0, bb[1] + 0.55 * alto, bb[5] + 10 * alto),
                   rotation=(0, 0, 0))
        forma = cmds.listRelatives(nombres.CAMARA_CARA, shapes=True)[0]
        cmds.setAttr(forma + ".orthographicWidth", 0.9 * alto)
        cmds.setAttr(forma + ".farClipPlane", 100 * alto)
    return nombres.CAMARA_CARA


def referencia_neutra(cabeza):
    """Copia sin deformar de la cabeza al lado de la original, para comparar al esculpir."""
    if not cabeza or not cmds.objExists(cabeza):
        return None
    if not cmds.objExists(REFERENCIA):
        from facerig import malla_maya
        t = cmds.duplicate(malla_maya.transform_de(cabeza), name=REFERENCIA)[0]
        formas_ = cmds.listRelatives(t, shapes=True, fullPath=True) or []
        originales = [f for f in formas_ if cmds.getAttr(f + ".intermediateObject") and "Orig" in f.split("|")[-1]]
        quedar = originales[0] if originales else next(
            (f for f in formas_ if not cmds.getAttr(f + ".intermediateObject")), None)
        for f in formas_:
            if f != quedar:
                cmds.delete(f)
        if quedar:
            cmds.setAttr(quedar + ".intermediateObject", 0)
            cmds.sets(quedar, edit=True, forceElement="initialShadingGroup")
        for hijo in cmds.listRelatives(t, children=True, fullPath=True, type="transform") or []:
            cmds.delete(hijo)
        for canal in ("translate", "rotate", "scale"):
            for eje in "XYZ":
                cmds.setAttr("{}.{}{}".format(t, canal, eje), lock=False)
        if cmds.listRelatives(t, parent=True):
            t = cmds.parent(t, world=True)[0]
        bb = cmds.exactWorldBoundingBox(cabeza)
        cmds.xform(t, worldSpace=True, translation=(-(bb[3] - bb[0]) * 1.4, 0, 0))
        cmds.setAttr(t + ".overrideEnabled", 1)
        cmds.setAttr(t + ".overrideDisplayType", 2)  # referencia: no se puede seleccionar
    return REFERENCIA


def borrar_referencia():
    if cmds.objExists(REFERENCIA):
        cmds.delete(REFERENCIA)


def _camara_neutra():
    if not cmds.objExists(CAMARA_NEUTRA):
        cam = cmds.camera(name=CAMARA_NEUTRA)[0]
        cmds.rename(cam, CAMARA_NEUTRA)
        cmds.setAttr(CAMARA_NEUTRA + ".visibility", 0)
    return CAMARA_NEUTRA


def encuadrar(cabeza):
    if cabeza and cmds.objExists(cabeza) and cmds.objExists(nombres.CAMARA_CARA):
        _camara_frente(cabeza)


def paso(nombre, cabeza=None):
    """Pone los visores del paso ``nombre`` (preparar, guias, construir, formas, ajustar, probar)."""
    if not activo():
        return
    try:
        _paso(nombre, cabeza)
    except RuntimeError as error:
        cmds.warning("FaceRig: no se pudieron colocar los visores ({})".format(error))


def _paso(nombre, cabeza):
    config, papeles = DISPOSICION[nombre]
    persp = _panel_persp()
    paneles = []
    for papel in papeles:
        if papel == "persp":
            paneles.append(persp)
            continue
        otro = _otro_panel(paneles + [persp])
        if otro is None:
            continue
        if papel == "frente":
            cmds.modelPanel(otro, edit=True, camera=_camara_frente(cabeza))
            cmds.isolateSelect(otro, state=False)
        elif papel == "neutra":
            ref = referencia_neutra(cabeza)
            cam = _camara_neutra()
            cmds.modelPanel(otro, edit=True, camera=cam)
            if ref:
                _encuadrar_camara(cam, ref, 0.85)
                seleccion = cmds.ls(selection=True)
                cmds.select(clear=True)
                cmds.isolateSelect(otro, state=True)
                cmds.isolateSelect(otro, addDagObject=ref)
                if seleccion:
                    cmds.select(seleccion, replace=True)
        paneles.append(otro)
    if len(paneles) < len(papeles):
        config = "single"
        paneles = [persp]
    _poner(config, paneles)
    if nombre != "formas":
        borrar_referencia()
    if cmds.workspaceControl(LINEA_TIEMPO, exists=True):
        cmds.workspaceControl(LINEA_TIEMPO, edit=True, visible=(nombre == "probar") or bool(
            (_estado["guardado"] or {}).get("linea")))
    if nombre == "guias" and cabeza and cmds.objExists(cabeza):
        _encuadrar_camara(cmds.modelPanel(persp, query=True, camera=True), cabeza, 0.9)


def _encuadrar_camara(camara, objeto, factor):
    seleccion = cmds.ls(selection=True)
    cmds.select(objeto, replace=True)
    cmds.viewFit(camara, fitFactor=factor)
    if seleccion:
        cmds.select(seleccion, replace=True)
    else:
        cmds.select(clear=True)
