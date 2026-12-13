"""El editor de pistas en Maya: guardar la línea de tiempo en la escena, verla en el visor sin claves (vista previa),
crear la animación de verdad en una capa aparte y el sonido.

Vista previa: FaceRig pone en cada canal que se mueve una curva propia (marcada con ``facerig_previa``) con el valor de
cada fotograma, y la rehace entera con cada cambio de la línea. No son claves del usuario: no salen en la capa base
ni se quedan al salir del modo Animar (se quitan y el canal vuelve a como estaba; si tenía una curva suya, se le
devuelve). «Crear animación» pasa lo que se ve a claves en una capa de animación nueva, que se puede quitar entera.
"""

import math
import os
import wave

from maya import cmds

from facerig import animacion_maya, escena, nombres, pistas

ATRIBUTO = "pistas"              # en el nodo facerig_datos: la línea de tiempo (JSON)
MARCA = "facerig_previa"         # en las curvas de la vista previa
ORIGINAL = "facerig_original"    # en ellas: la curva del usuario que había en el canal (para devolvérsela)
CAPA = "FaceRig_animacion"
TOLERANCIA_PREVIA = 1e-4             # al quitar claves de la vista previa que salen interpolando
HUELLA = "facerig_huella"         # en la capa: cómo dejó FaceRig sus claves (si no cuadra, se han tocado a mano)
PREFIJO_AUDIO = "facerig_audio_"
AUDIO = (".wav", ".aif", ".aiff")


# --- guardar en la escena ------------------------------------------------------------------------------------

def fps():
    unidades = {"game": 15.0, "film": 24.0, "pal": 25.0, "ntsc": 30.0, "show": 48.0, "palf": 50.0, "ntscf": 60.0}
    u = cmds.currentUnit(query=True, time=True)
    if u in unidades:
        return unidades[u]
    try:
        return float(u.replace("fps", ""))
    except ValueError:
        return 24.0


def leer():
    """La línea de tiempo guardada en la escena (una nueva si no hay)."""
    nodo = nombres.DATOS
    texto = ""
    if cmds.objExists(nodo) and cmds.attributeQuery(ATRIBUTO, node=nodo, exists=True):
        texto = cmds.getAttr(nodo + "." + ATRIBUTO) or ""
    return pistas.de_texto(texto, fps())


def guardar(linea):
    nodo = escena._nodo(crear=True)
    if not cmds.attributeQuery(ATRIBUTO, node=nodo, exists=True):
        cmds.addAttr(nodo, longName=ATRIBUTO, dataType="string")
    cmds.setAttr(nodo + "." + ATRIBUTO, pistas.a_texto(linea), type="string")


def escala_mirada():
    """Para la vida: cuánto mover la mirada. Unas 3,5 veces lo que separa los dos controles de los ojos (la mirada
    está unas 2,5 cabezas por delante: así las sacadas son de unos pocos grados)."""
    try:
        a = cmds.xform("L_mirada_CTRL", query=True, worldSpace=True, translation=True)
        b = cmds.xform("R_mirada_CTRL", query=True, worldSpace=True, translation=True)
    except (RuntimeError, ValueError):
        return 1.0
    return 3.5 * math.sqrt(sum((x - y) ** 2 for x, y in zip(a, b))) or 1.0


# --- canales del rig -----------------------------------------------------------------------------------------

def canales():
    """``(canales, defectos, límites)`` de los controles del rig."""
    lista = animacion_maya.todos_los_canales()
    limites = {}
    for k in lista:
        control, canal = k.split(".")
        try:
            mn = cmds.attributeQuery(canal, node=control, minimum=True)[0] \
                if cmds.attributeQuery(canal, node=control, minExists=True) else None
            mx = cmds.attributeQuery(canal, node=control, maximum=True)[0] \
                if cmds.attributeQuery(canal, node=control, maxExists=True) else None
        except (RuntimeError, TypeError, IndexError):
            mn = mx = None
        if mn is None or mx is None:
            # los canales de translate de los controles tienen su tope en transformLimits
            mn, mx = _limites_transform(control, canal, mn, mx)
        if mn is not None or mx is not None:
            limites[k] = (-math.inf if mn is None else mn, math.inf if mx is None else mx)
    return lista, animacion_maya.defectos(lista), limites


def _limites_transform(control, canal, mn, mx):
    banderas = {"translateX": "translationX", "translateY": "translationY", "translateZ": "translationZ",
                "rotateX": "rotationX", "rotateY": "rotationY", "rotateZ": "rotationZ"}
    if canal not in banderas:
        return mn, mx
    b = banderas[canal]
    try:
        activos = cmds.transformLimits(control, query=True, **{"enable" + b[0].upper() + b[1:]: True})
        valores = cmds.transformLimits(control, query=True, **{b: True})
    except (RuntimeError, TypeError):
        return mn, mx
    if activos and valores:
        if activos[0] and mn is None:
            mn = valores[0]
        if activos[1] and mx is None:
            mx = valores[1]
    return mn, mx


# --- vista previa --------------------------------------------------------------------------------------------

def curvas_previa():
    """``{"control.canal": curva}`` de la vista previa que hay en la escena."""
    salida = {}
    for curva in cmds.ls(type="animCurve") or []:
        if not cmds.attributeQuery(MARCA, node=curva, exists=True):
            continue
        destino = cmds.listConnections(curva + ".output", source=False, destination=True, plugs=True) or []
        if destino:
            salida[destino[0]] = curva
        else:
            cmds.delete(curva)
    return salida


def _entrada(plug):
    entradas = cmds.listConnections(plug, source=True, destination=False, plugs=True, skipConversionNodes=True)
    return entradas[0] if entradas else None


def _tipo_curva(plug):
    tipo = cmds.getAttr(plug, type=True)
    if tipo == "doubleAngle":
        return "animCurveTA"
    if tipo == "doubleLinear":
        return "animCurveTL"
    return "animCurveTU"


def _quitar(plug, curva, defecto=None):
    """Quita una curva de la vista previa y devuelve el canal a como estaba."""
    original = cmds.getAttr(curva + "." + ORIGINAL) if cmds.attributeQuery(ORIGINAL, node=curva, exists=True) else ""
    cmds.delete(curva)
    if original and cmds.objExists(original):
        try:
            cmds.connectAttr(original + ".output", plug, force=True)
            return
        except RuntimeError:
            pass
    if defecto is not None:
        try:
            cmds.setAttr(plug, defecto)
        except RuntimeError:
            pass


def _poner_curva(plug, puntos, curva=None):
    """Pone (o rehace) la curva de vista previa de ``plug`` con ``puntos`` ``[(fotograma, valor)]``."""
    if curva is not None:
        # se rehace entera (quitarle todas las claves borraría el nodo)
        original = cmds.getAttr(curva + "." + ORIGINAL) if cmds.attributeQuery(ORIGINAL, node=curva, exists=True) \
            else ""
        cmds.delete(curva)
    else:
        entrada = _entrada(plug)
        original = ""
        if entrada is not None:
            nodo = entrada.split(".")[0]
            if not cmds.objectType(nodo, isAType="animCurve"):
                return None   # el canal va con otra cosa (una restricción, una expresión): no se toca
            original = nodo
            for origen in cmds.listConnections(plug, source=True, destination=False, plugs=True) or []:
                cmds.disconnectAttr(origen, plug)
    curva = cmds.createNode(_tipo_curva(plug), name="facerig_previa_" + plug.replace(".", "_"), skipSelect=True)
    cmds.addAttr(curva, longName=MARCA, attributeType="bool", defaultValue=True)
    cmds.addAttr(curva, longName=ORIGINAL, dataType="string")
    cmds.setAttr(curva + "." + ORIGINAL, original, type="string")
    cmds.connectAttr(curva + ".output", plug, force=True)
    _claves_rapidas(curva, puntos)
    return curva


def _claves_rapidas(curva, puntos):
    """Las claves de una curva de golpe (con la API: con setKeyframe uno a uno, una línea larga tarda segundos)."""
    try:
        import maya.api.OpenMaya as om
        import maya.api.OpenMayaAnim as oma
        sel = om.MSelectionList()
        sel.add(curva)
        fn = oma.MFnAnimCurve(sel.getDependNode(0))
        unidad = om.MTime.uiUnit()
        tiempos = om.MTimeArray([om.MTime(t, unidad) for t, _ in puntos])
        if fn.animCurveType == oma.MFnAnimCurve.kAnimCurveTA:
            valores = [om.MAngle(v, om.MAngle.kDegrees).asRadians() for _, v in puntos]
        elif fn.animCurveType == oma.MFnAnimCurve.kAnimCurveTL:
            valores = [om.MDistance(v, om.MDistance.uiUnit()).asCentimeters() for _, v in puntos]
        else:
            valores = [v for _, v in puntos]
        fn.addKeys(tiempos, om.MDoubleArray(valores), oma.MFnAnimCurve.kTangentLinear,
                   oma.MFnAnimCurve.kTangentLinear)
    except Exception:  # sin la API, despacio
        for t, v in puntos:
            cmds.setKeyframe(curva, time=t, value=v)
        cmds.keyTangent(curva, inTangentType="linear", outTangentType="linear")


def vista_previa(linea, datos_canales=None):
    """Pone en el visor lo que hace la línea de tiempo (sin claves del usuario) y quita lo que ya no está.
    Devuelve los canales que mueve."""
    lista, defectos, limites = datos_canales or canales()
    curvas = pistas.muestrear(linea, lista, defectos, limites)
    viejas = curvas_previa()
    for plug, curva in viejas.items():
        if plug not in curvas:
            _quitar(plug, curva, defectos.get(plug))
    puestas = []
    for plug, puntos in curvas.items():
        # solo las claves que hacen falta: con una por fotograma, la barra de tiempo de Maya enseñaba siempre las
        # mismas marcas aunque se movieran o borraran los bloques
        puntos = pistas.simplificar(puntos, TOLERANCIA_PREVIA)
        if _poner_curva(plug, puntos, viejas.get(plug)) is not None:
            puestas.append(plug)
    return puestas


def refrescar_visor():
    """Que el visor enseñe enseguida lo nuevo: vacía la caché de reproducción (con «Cached Playback» Maya podía
    seguir reproduciendo la animación de antes) y redibuja."""
    try:
        if cmds.evaluator(query=True, name="cache", enable=True):
            cmds.cacheEvaluator(flushCache="destroy")
    except (RuntimeError, TypeError, AttributeError):
        pass
    try:
        cmds.refresh(currentView=True)
    except RuntimeError:
        pass


def ajenos(lista):
    """De ``lista``, los canales que mueve algo que no es la vista previa (una curva del usuario, una restricción):
    al retocar con los tiradores no se miran, porque no dan lo que calcula la línea de tiempo."""
    salida = set()
    for plug in lista:
        entrada = _entrada(plug)
        if entrada is not None and not cmds.attributeQuery(MARCA, node=entrada.split(".")[0], exists=True):
            salida.add(plug)
    return salida


def quitar_vista_previa():
    """Quita toda la vista previa: los canales vuelven a su curva de antes o a su reposo."""
    for plug, curva in curvas_previa().items():
        _quitar(plug, curva, animacion_maya.defecto(plug))


def hay_vista_previa():
    return bool(curvas_previa())


# --- crear la animación --------------------------------------------------------------------------------------

def crear_animacion(linea, nombre=CAPA, tolerancia=1e-3):
    """Pasa la línea de tiempo a claves en una capa de animación nueva (``nombre``, o ``nombre1``... si ya hay una) y
    quita la vista previa. Las claves son las justas para dibujar la misma curva (``pistas.simplificar``). La capa
    queda marcada con su huella para que ``actualizar_animacion`` la siga con la línea. Devuelve la capa, o None si
    la línea no mueve nada."""
    lista, defectos, limites = canales()
    curvas = pistas.muestrear(linea, lista, defectos, limites)
    quitar_vista_previa()
    if not curvas:
        return None
    capa = cmds.animLayer(_libre(nombre))
    cmds.animLayer(capa, edit=True, attribute=sorted(curvas))
    for plug, puntos in curvas.items():
        claves = pistas.simplificar(puntos, tolerancia)
        t0, v0 = claves[0]
        cmds.setKeyframe(plug, time=t0, value=v0, animLayer=capa)
        curva = (cmds.animLayer(capa, query=True, findCurveForPlug=plug) or [None])[0]
        if curva and len(claves) > 1:
            _claves_rapidas(curva, claves[1:])
        else:
            for t, v in claves[1:]:
                cmds.setKeyframe(plug, time=t, value=v, animLayer=capa)
    _poner_huella(capa)
    return capa


def _huella(capa):
    """Resumen de las claves de la capa (para saber si alguien las ha tocado desde que FaceRig las puso)."""
    import zlib
    partes = []
    for curva in sorted(cmds.animLayer(capa, query=True, animCurves=True) or []):
        tiempos = cmds.keyframe(curva, query=True, timeChange=True) or []
        valores = cmds.keyframe(curva, query=True, valueChange=True) or []
        partes.append(curva + ":" + ",".join("{:.3f}/{:.4f}".format(t, v) for t, v in zip(tiempos, valores)))
    return str(zlib.crc32("|".join(partes).encode("utf-8")))


def _poner_huella(capa):
    if not cmds.attributeQuery(HUELLA, node=capa, exists=True):
        cmds.addAttr(capa, longName=HUELLA, dataType="string")
    cmds.setAttr(capa + "." + HUELLA, _huella(capa), type="string")


def capa_al_dia(capa):
    """True si las claves de la capa son las que puso FaceRig (nadie las ha tocado a mano): se puede rehacer sin
    perder nada. Las capas de antes, sin huella, no lo están."""
    if not cmds.objExists(capa) or not cmds.attributeQuery(HUELLA, node=capa, exists=True):
        return False
    return cmds.getAttr(capa + "." + HUELLA) == _huella(capa)


def actualizar_animacion(linea, capa, forzar=False):
    """Rehace la capa ``capa`` con lo que hace ahora la línea, con su mismo nombre, peso y silencio. Sin ``forzar``,
    solo si nadie ha tocado sus claves a mano (``capa_al_dia``). Devuelve la capa, None si la línea ya no mueve nada
    (la capa se quita) o False si no se ha tocado porque tiene cambios a mano."""
    if not cmds.objExists(capa):
        return crear_animacion(linea, capa)
    if not forzar and not capa_al_dia(capa):
        return False
    peso = cmds.animLayer(capa, query=True, weight=True)
    mudo = cmds.animLayer(capa, query=True, mute=True)
    quitar_capa(capa)
    nueva = crear_animacion(linea, capa)
    if nueva:
        cmds.animLayer(nueva, edit=True, weight=peso, mute=mudo)
    return nueva


def _libre(nombre):
    if not cmds.objExists(nombre):
        return nombre
    n = 1
    while cmds.objExists("{}{}".format(nombre, n)):
        n += 1
    return "{}{}".format(nombre, n)


def capas():
    """Las capas de animación que ha creado FaceRig."""
    return [c for c in cmds.ls(type="animLayer") or [] if c.startswith(CAPA)]


def quitar_capa(capa):
    """Quita la capa. Maya deja en cada canal el valor que tenía en ese fotograma: los que no lleva nada más
    vuelven a su reposo (si no, la capa siguiente se sumaría encima)."""
    if not cmds.objExists(capa):
        return
    plugs = cmds.animLayer(capa, query=True, attribute=True) or []
    cmds.delete(capa)
    for plug in plugs:
        if cmds.objExists(plug) and _entrada(plug) is None:
            try:
                cmds.setAttr(plug, animacion_maya.defecto(plug))
            except (RuntimeError, ValueError, TypeError):
                pass


def poner_rango(linea):
    """Ajusta el rango de reproducción a la línea de tiempo."""
    r = pistas.rango(linea)
    if r is not None:
        cmds.playbackOptions(minTime=math.floor(r[0]), maxTime=math.ceil(r[1]))


def poner_bucle(a, z):
    """Reproduce en bucle de ``a`` a ``z``. Devuelve lo que había (para ``quitar_bucle``)."""
    antes = {"min": cmds.playbackOptions(query=True, minTime=True), "max": cmds.playbackOptions(query=True, maxTime=True),
             "loop": cmds.playbackOptions(query=True, loop=True)}
    cmds.playbackOptions(minTime=math.floor(a), maxTime=math.ceil(z), loop="continuous")
    if not (math.floor(a) <= cmds.currentTime(query=True) <= math.ceil(z)):
        cmds.currentTime(math.floor(a))
    return antes


def quitar_bucle(antes):
    if antes:
        cmds.playbackOptions(minTime=antes["min"], maxTime=antes["max"], loop=antes["loop"])


def ruta_video():
    """Dónde proponer el playblast: la carpeta movies del proyecto, con el nombre de la escena."""
    escena_ = cmds.file(query=True, sceneName=True, shortName=True) or "facerig"
    carpeta = os.path.join(cmds.workspace(query=True, rootDirectory=True) or os.path.expanduser("~"), "movies")
    return os.path.join(carpeta, os.path.splitext(escena_)[0] + "_tiradores.mov")


def playblast_tiradores(ruta, tramo=None):
    """Un playblast del visor activo con las curvas (los tiradores) a la vista, del ``tramo`` (o del rango de
    reproducción). Deja el visor como estaba. Devuelve el archivo hecho."""
    panel = cmds.getPanel(withFocus=True)
    if not panel or cmds.getPanel(typeOf=panel) != "modelPanel":
        visibles = [p for p in cmds.getPanel(visiblePanels=True) or [] if cmds.getPanel(typeOf=p) == "modelPanel"]
        if not visibles:
            raise RuntimeError("no hay ningún visor 3D a la vista")
        panel = visibles[0]
    antes = cmds.modelEditor(panel, query=True, nurbsCurves=True)
    cmds.modelEditor(panel, edit=True, nurbsCurves=True)
    if tramo is None:
        tramo = (cmds.playbackOptions(query=True, minTime=True), cmds.playbackOptions(query=True, maxTime=True))
    carpeta = os.path.dirname(ruta)
    if carpeta and not os.path.isdir(carpeta):
        os.makedirs(carpeta)
    base, ext = os.path.splitext(ruta)
    if cmds.about(macOS=True):
        formato, compresion, salida = "avfoundation", "H.264", base + ".mov"
    elif cmds.about(windows=True):
        formato, compresion, salida = "avi", "none", base + ".avi"
    else:
        formato, compresion, salida = "qt", "H.264", base + ".mov"
    try:
        cmds.setFocus(panel)
        hecho = cmds.playblast(filename=salida, format=formato, compression=compresion, quality=100, percent=100,
                               startTime=math.floor(tramo[0]), endTime=math.ceil(tramo[1]), forceOverwrite=True,
                               viewer=True, showOrnaments=False, offScreen=True, clearCache=True)
    finally:
        cmds.modelEditor(panel, edit=True, nurbsCurves=antes)
    return hecho or salida


# --- sonido --------------------------------------------------------------------------------------------------

def es_audio(ruta):
    return os.path.splitext(ruta)[1].lower() in AUDIO


def duracion_audio(ruta, fps_=None):
    """Lo que dura el archivo, en fotogramas."""
    fps_ = fps_ or fps()
    try:
        with wave.open(ruta, "rb") as w:
            return w.getnframes() / float(w.getframerate()) * fps_
    except (wave.Error, EOFError, OSError):
        pass
    nodo = cmds.sound(file=ruta, name="facerig_audio_medir")
    try:
        return float(cmds.sound(nodo, query=True, length=True))
    finally:
        cmds.delete(nodo)


def picos(ruta, n=400):
    """La forma de onda (``n`` alturas de 0 a 1) de un WAV o un AIFF, para dibujarla. Vacía si no se puede leer."""
    if ruta.lower().endswith((".aif", ".aiff", ".aifc")):
        try:
            from facerig import voz
            muestras, _sr = voz.leer(ruta)
        except Exception:  # noqa: BLE001
            return []
        if not len(muestras):
            return []
        paso = max(1, len(muestras) // n)
        return [min(float(abs(muestras[i:i + paso]).max()), 1.0) for i in range(0, len(muestras), paso)][:n]
    try:
        with wave.open(ruta, "rb") as w:
            canales_, ancho, total = w.getnchannels(), w.getsampwidth(), w.getnframes()
            datos = w.readframes(total)
    except (wave.Error, EOFError, OSError):
        return []
    if ancho not in (1, 2, 4) or not total:
        return []
    import array
    tipo = {1: "b", 2: "h", 4: "i"}[ancho]
    muestras = array.array(tipo, datos if ancho != 1 else bytes((b - 128) & 0xFF for b in datos))
    escala = float(2 ** (8 * ancho - 1))
    paso = max(1, len(muestras) // n)
    salida = []
    for i in range(0, len(muestras), paso):
        trozo = muestras[i:i + paso:canales_] or muestras[i:i + 1]
        salida.append(min(max(abs(x) for x in trozo) / escala, 1.0))
    return salida[:n]


def poner_audio(linea):
    """Un nodo de sonido por bloque de audio (en su sitio) y el primero en la línea de tiempo de Maya. Quita los que
    ya no están."""
    quedan = set()
    primero = None
    for p in linea["pistas"]:
        if p["tipo"] != "audio" or p.get("silencio"):
            continue
        for b in p["bloques"]:
            nodo = PREFIJO_AUDIO + str(b["id"])
            quedan.add(nodo)
            if not cmds.objExists(nodo):
                nodo = cmds.sound(file=b["ruta"], name=nodo, offset=b["inicio"])
            else:
                cmds.setAttr(nodo + ".offset", b["inicio"])
            if primero is None or b["inicio"] < primero[1]:
                primero = (nodo, b["inicio"])
    for nodo in cmds.ls(PREFIJO_AUDIO + "*", type="audio") or []:
        if nodo not in quedan:
            cmds.delete(nodo)
    if primero is not None and not cmds.about(batch=True):
        try:
            import maya.mel as mel
            control = mel.eval("$tmp = $gPlayBackSlider")
            cmds.timeControl(control, edit=True, sound=primero[0], displaySound=True)
        except RuntimeError:
            pass
    return sorted(quedan)
