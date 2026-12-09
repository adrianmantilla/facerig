"""Guías en la escena: crearlas, colocarlas, espejo en vivo, pegarlas a la piel, leerlas."""

import math

from maya import cmds

from facerig import comprobaciones, labios, malla_maya, nombres, plantillas
from facerig.errores import ErrorFaceRig

COLOR_GUIA = (1.0, 0.55, 0.15)
COLOR_ESPEJO = (0.55, 0.55, 0.55)


def nodo(clave):
    """Nombre del nodo de una guía a partir de su clave (``L_ceja_med`` → ``L_ceja_med_guia``)."""
    return clave + "_guia"


def _color(nodo_, rgb):
    for forma in cmds.listRelatives(nodo_, shapes=True, fullPath=True) or []:
        cmds.setAttr(forma + ".overrideEnabled", 1)
        cmds.setAttr(forma + ".overrideRGBColors", 1)
        cmds.setAttr(forma + ".overrideColorRGB", *rgb)


def _crear_bola(nombre, radio):
    t = cmds.createNode("transform", name=nombre)
    for normal in ((1, 0, 0), (0, 1, 0), (0, 0, 1)):
        c = cmds.circle(normal=normal, radius=radio, sections=10, constructionHistory=False)[0]
        forma = cmds.listRelatives(c, shapes=True, fullPath=True)[0]
        cmds.parent(forma, t, shape=True, relative=True)
        cmds.delete(c)
    for i, forma in enumerate(cmds.listRelatives(t, shapes=True, fullPath=True)):
        cmds.rename(forma, "{}Shape{}".format(nombre, i + 1))
    return t


def existen():
    return cmds.objExists(nombres.GRUPO_GUIAS)


def borrar():
    if cmds.objExists(nombres.GRUPO_GUIAS):
        cmds.delete(nombres.GRUPO_GUIAS)


def crear(posiciones, cabeza=None, espejo=True, pegar=True, con_lengua=True):
    """Crea (o recrea) todas las guías en ``posiciones``."""
    borrar()
    pos = plantillas.completar_espejo(posiciones)
    med = plantillas.medidas(pos)
    radio = 0.035 * med["D"]
    grupo = cmds.createNode("transform", name=nombres.GRUPO_GUIAS)
    for clave in plantillas.todas(con_lengua):
        g = _crear_bola(nodo(clave), radio)
        cmds.parent(g, grupo)
        cmds.xform(g, worldSpace=True, translation=pos[clave])
        _color(g, COLOR_ESPEJO if clave.startswith("R_") and espejo else COLOR_GUIA)
        for canal in ("rotate", "scale"):
            for eje in "XYZ":
                cmds.setAttr("{}.{}{}".format(g, canal, eje), lock=True, keyable=False)
    if espejo:
        activar_espejo(True, con_lengua)
    if pegar and cabeza:
        pegar_a_piel(cabeza, True, con_lengua)
    return grupo


def activar_espejo(activo, con_lengua=True):
    """Las guías R siguen a las L (multiplyDivide con X = -1) o quedan libres."""
    for clave in plantillas.todas(con_lengua):
        if not clave.startswith("R_"):
            continue
        r, l = nodo(clave), nodo(nombres.espejo(clave))
        if not cmds.objExists(r):
            continue
        md = clave + "_espejo_md"
        if activo:
            if not cmds.objExists(md):
                cmds.createNode("multiplyDivide", name=md)
                cmds.setAttr(md + ".input2", -1, 1, 1, type="double3")
            cmds.connectAttr(l + ".translate", md + ".input1", force=True)
            cmds.connectAttr(md + ".output", r + ".translate", force=True)
            cmds.setAttr(r + ".template", 1)
            _color(r, COLOR_ESPEJO)
        else:
            posicion = cmds.xform(r, query=True, worldSpace=True, translation=True)
            if cmds.objExists(md):
                cmds.delete(md)
            cmds.setAttr(r + ".template", 0)
            cmds.xform(r, worldSpace=True, translation=posicion)
            _color(r, COLOR_GUIA)


def pegar_a_piel(cabeza, activo, con_lengua=True):
    """Las guías de piel se deslizan sobre la cabeza (geometryConstraint) mientras se mueven."""
    for clave in plantillas.editables(con_lengua):
        g = nodo(clave)
        if not cmds.objExists(g) or not plantillas.definicion(clave).superficie:
            continue
        existentes = cmds.listRelatives(g, type="geometryConstraint") or []
        if activo and not existentes:
            cmds.geometryConstraint(malla_maya.transform_de(cabeza), g, name=clave + "_piel_gc")
        elif not activo and existentes:
            posicion = cmds.xform(g, query=True, worldSpace=True, translation=True)
            cmds.delete(existentes)
            cmds.xform(g, worldSpace=True, translation=posicion)


def leer(con_lengua=True, con_orejas=False):
    """Posiciones actuales de las guías (las R recalculadas en espejo si lo están)."""
    pos = {}
    for clave in plantillas.todas(con_lengua, con_orejas):
        g = nodo(clave)
        if not cmds.objExists(g):
            raise ErrorFaceRig("error_faltan_guias", guia=g)
        pos[clave] = tuple(cmds.xform(g, query=True, worldSpace=True, translation=True))
    return pos


def mostrar(visible):
    if cmds.objExists(nombres.GRUPO_GUIAS):
        cmds.setAttr(nombres.GRUPO_GUIAS + ".visibility", 1 if visible else 0)


def mostrar_zona(zona, visible):
    """Enseña u oculta las guías de una zona (las orejas solo se ven si el rig las lleva)."""
    for clave in plantillas.todas():
        if plantillas.definicion(clave).zona == zona and cmds.objExists(nodo(clave)):
            cmds.setAttr(nodo(clave) + ".visibility", 1 if visible else 0)


def completar(posiciones, cabeza=None, espejo=True, pegar=True):
    """Crea las guías que falten (escenas de antes de que existieran, como las de las orejas)."""
    if not existen():
        return []
    pos = plantillas.completar_espejo(posiciones)
    med = plantillas.medidas(pos)
    nuevas = []
    for clave in plantillas.todas():
        if cmds.objExists(nodo(clave)) or clave not in pos:
            continue
        g = _crear_bola(nodo(clave), 0.035 * med["D"])
        cmds.parent(g, nombres.GRUPO_GUIAS)
        cmds.xform(g, worldSpace=True, translation=pos[clave])
        _color(g, COLOR_ESPEJO if clave.startswith("R_") and espejo else COLOR_GUIA)
        for canal in ("rotate", "scale"):
            for eje in "XYZ":
                cmds.setAttr("{}.{}{}".format(g, canal, eje), lock=True, keyable=False)
        nuevas.append(clave)
    if nuevas and espejo:
        activar_espejo(True)
    return nuevas


# --- colocación automática -------------------------------------------------------------------------

def rasgos(mallas):
    """Rasgos de la malla para ``plantillas.estimar``."""
    cabeza = mallas["cabeza"]
    c = malla_maya.caja(cabeza)
    ojos = {}
    for clave in ("ojo_L", "ojo_R"):
        m = mallas.get(clave)
        if m and cmds.objExists(m):
            centro, radio = malla_maya.centro_y_radio(m)
            ojos["L" if centro[0] >= 0 else "R"] = (centro, radio)
    puntos = malla_maya.puntos(cabeza)
    y_dientes = malla_maya.y_dientes(mallas, ojos)
    bucles = malla_maya.bucles_borde(cabeza)
    bordes = comprobaciones.reconocer_bordes(bucles, c, ojos, puntos, y_dientes)
    salida = {"caja": c, "ojos": ojos, "boca": bordes["boca"]}
    parpados = {lado: {"sup": b["sup"], "inf": b["inf"]} for lado, b in bordes["parpados"].items()}
    if "L" not in parpados and "R" in parpados:
        parpados["L"] = {k: plantillas.espejar(v) for k, v in parpados["R"].items()}
    salida["parpados"] = parpados
    (x0, y0, z0), (x1, y1, z1) = c
    y_ojo = ojos["L"][0][1] if "L" in ojos else (ojos["R"][0][1] if "R" in ojos else y0 + 0.62 * (y1 - y0))
    y_boca = None
    if bordes["boca"]:
        y_boca = (bordes["boca"]["arriba"][1] + bordes["boca"]["abajo"][1]) / 2.0
        salida["borde_boca"] = bucles[bordes["indices"]["boca"]]
    else:  # labios unidos: el pliegue junto a los dientes (o a su altura), como al separarlos
        linea = labios.buscar_linea(malla_maya.leer_mundo(cabeza), ojos, y_dientes)
        if linea is not None:
            y_boca = linea.y_centro
        elif y_dientes is not None:
            y_boca = y_dientes
        else:
            y_boca = y_ojo - 0.21 * (y1 - y0)
        salida["y_boca"] = y_boca
    salida["nariz"] = malla_maya.punta_nariz(cabeza, y_boca + 0.15 * (y_ojo - y_boca), y_ojo)
    lengua = mallas.get("lengua")
    if lengua and cmds.objExists(lengua):
        salida["lengua"] = malla_maya.caja(lengua)
    D = max(y_ojo - y_boca, 1e-3)
    menton = plantillas.buscar_menton(puntos, y_boca, D)
    if menton:
        salida["menton"] = menton
        # sin el cuello largo ni los hombros, que harían la cabeza más ancha de lo que es
        recortada = plantillas.caja_cabeza(puntos, menton[1] - 0.35 * D)
        if recortada:
            salida["caja"] = c = recortada
    oreja = plantillas.buscar_oreja(puntos, c, y_ojo, y_boca)
    if oreja:
        salida["oreja"] = oreja
    return salida, bordes


def estimar(mallas, plantilla):
    """Posiciones de todas las guías, con las de piel proyectadas sobre la cabeza desde delante."""
    r, bordes = rasgos(mallas)
    pos, exactas = plantillas.estimar(r, plantilla)
    cabeza = mallas["cabeza"]
    (_, _, z0), (_, _, z1) = r["caja"]
    zc = (z0 + z1) / 2.0
    for clave in plantillas.editables():
        if clave in exactas or not plantillas.definicion(clave).superficie:
            continue
        x, y, _ = pos[clave]
        p = malla_maya.rayo_frontal(cabeza, x, y, z_min=zc)
        if p is not None:
            pos[clave] = p
    # la comisura, en la esquina de la silueta de los labios vista de frente (el borde de la boca puede seguir más
    # allá, metido detrás de la piel) y en la piel
    boca = r.get("boca")
    if boca and r.get("borde_boca"):
        D = max(pos["L_ojo"][1] - (boca["arriba"][1] + boca["abajo"][1]) / 2.0, 1e-3)
        p = labios.comisura(r["borde_boca"], D, malla_maya.vista_frontal(cabeza, z_min=zc))
        if p is not None:
            pos["L_comisura"] = p
    # boca hundida (el borde de los labios se mete hacia dentro): la comisura, a la piel que se ve de frente
    if boca and (malla_maya.comisura_hundida(cabeza, {"izq": pos["L_comisura"], "der": boca["der"]}) or 0.0) \
            > comprobaciones.COMISURA_HUNDIDA:
        x, y, _ = pos["L_comisura"]
        p = malla_maya.rayo_frontal(cabeza, x, y, z_min=zc)
        if p is not None:
            pos["L_comisura"] = p
    return plantillas.completar_espejo(pos), bordes


def distancia(a, b):
    return math.sqrt(sum((a[i] - b[i]) ** 2 for i in range(3)))
