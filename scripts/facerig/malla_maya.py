"""Lectura y arreglos de mallas en Maya (OpenMaya 2.0)."""

import re

import maya.api.OpenMaya as om
from maya import cmds

from facerig import comprobaciones, espejo, labios, nombres, reparar
from facerig.errores import ErrorFaceRig


def dag(nombre):
    sel = om.MSelectionList()
    try:
        sel.add(nombre)
    except RuntimeError:
        raise ErrorFaceRig("error_no_existe", nombre=nombre)
    return sel.getDagPath(0)


# atributo de las copias de respaldo (``respaldo``): el UUID de la malla de la que son copia
RESPALDO_DE = "facerig_respaldo_de"


def forma_de(nombre):
    """La malla (shape) de un transform o de la propia malla; None si no es una malla o si el nombre ya no es único
    (otro nodo con el mismo nombre corto en otro grupo): mejor «no está» que un error de Maya."""
    if not nombre or len(cmds.ls(nombre) or []) != 1:
        return None
    if cmds.nodeType(nombre) == "mesh":
        return nombre
    hijos = cmds.listRelatives(nombre, shapes=True, noIntermediate=True, fullPath=True, type="mesh") or []
    return hijos[0] if hijos else None


def es_malla(nombre):
    return forma_de(nombre) is not None


def transform_de(nombre):
    if cmds.nodeType(nombre) == "mesh":
        return cmds.listRelatives(nombre, parent=True, fullPath=True)[0]
    return nombre


def puntos(nombre, espacio=om.MSpace.kWorld):
    pts = om.MFnMesh(dag(forma_de(nombre))).getPoints(espacio)
    return [(p.x, p.y, p.z) for p in pts]


def _historia(nombre, tipo):
    """Nodos de ``tipo`` en el historial de la malla, sin entrar en otras mallas (objetivos de un blendShape,
    joints...)."""
    forma = forma_de(nombre)
    return cmds.ls(cmds.listHistory(forma, pruneDagObjects=True) or [], type=tipo) if forma else []


def historial_de_modelado(nombre):
    """Nodos de modelado (cortes, proyecciones de UV, uniones...) en el historial de la malla."""
    return _historia(nombre, "polyBase")


def deformadores(nombre):
    return _historia(nombre, "geometryFilter")


def forma_original(nombre):
    """La malla sin deformar (la «Orig» que alimenta a los deformadores), o la propia malla si no tiene.

    Con historial de modelado, la malla intermedia es la de antes de modelar (otra topología, otras UV),
    no la de un rig: entonces es la propia malla."""
    t = transform_de(nombre)
    if historial_de_modelado(nombre):
        return forma_de(nombre)
    for s in cmds.listRelatives(t, shapes=True, fullPath=True, type="mesh") or []:
        if not cmds.getAttr(s + ".intermediateObject"):
            continue
        if cmds.listConnections(s + ".inMesh", source=True, destination=False):
            continue
        if cmds.listConnections(s + ".worldMesh", source=False, destination=True) or \
                cmds.listConnections(s + ".outMesh", source=False, destination=True):
            return s
    return forma_de(nombre)


def puntos_base(nombre, espacio=om.MSpace.kObject):
    """Puntos de la malla en reposo, aunque el rig esté en una pose."""
    pts = om.MFnMesh(dag(forma_original(nombre))).getPoints(espacio)
    return [(p.x, p.y, p.z) for p in pts]


def normales(nombre):
    fn = om.MFnMesh(dag(forma_de(nombre)))
    return [(n.x, n.y, n.z) for n in fn.getVertexNormals(False, om.MSpace.kWorld)]


def normales_base(nombre):
    """Normales de la malla en reposo (la de ``forma_original``), en el mundo: las mismas que daba ``normales``
    al construir, antes de las formas y el skin, aunque el rig esté en una pose."""
    fn = om.MFnMesh(dag(forma_original(nombre)))
    return [(n.x, n.y, n.z) for n in fn.getVertexNormals(False, om.MSpace.kWorld)]


def caja(nombre):
    """Caja en el mundo de la malla que se ve: sin otras formas que cuelguen del mismo nodo (una forma
    intermedia que queda al congelar o al unir mallas puede ser mucho mayor que la pieza)."""
    bb = cmds.exactWorldBoundingBox(forma_de(nombre) or nombre)
    return (bb[0], bb[1], bb[2]), (bb[3], bb[4], bb[5])


def centro_y_radio(nombre):
    (x0, y0, z0), (x1, y1, z1) = caja(nombre)
    return ((x0 + x1) / 2.0, (y0 + y1) / 2.0, (z0 + z1) / 2.0), max(x1 - x0, y1 - y0, z1 - z0) / 2.0


def esfera_ojo(nombre):
    """``(centro, radio)`` del ojo ``nombre`` sin el abultamiento de la córnea (``reparar.esfera_ojo``)."""
    return reparar.esfera_ojo(puntos(nombre)) or centro_y_radio(nombre)


def contar_caras(nombre):
    it = om.MItMeshPolygon(dag(forma_de(nombre)))
    total = tris = ngons = 0
    while not it.isDone():
        n = it.polygonVertexCount()
        total += 1
        if n == 3:
            tris += 1
        elif n > 4:
            ngons += 1
        it.next()
    return total, tris, ngons


def bucles_borde(nombre):
    """Bucles de aristas abiertas de la piel (sin lo que FaceRig añade por dentro), cada uno como
    lista ordenada de puntos del mundo. Dos bucles que se tocan en un vértice salen separados."""
    m = leer_mundo(nombre)
    return [[m.puntos[v] for v in c] for c in reparar.ciclos_borde(m, m.piel)]


def _caras_del_conjunto(conjunto, forma):
    if not cmds.objExists(conjunto):
        return []
    corta = forma.split("|")[-1]
    padre = cmds.listRelatives(forma, parent=True)[0]
    salida = []
    for c in cmds.ls(cmds.sets(conjunto, query=True) or [], flatten=True):
        nodo, _, comp = c.rpartition(".")
        if nodo.split("|")[-1] not in (corta, padre):
            continue
        r = re.match(r"f\[(\d+)\]$", comp)
        if r:
            salida.append(int(r.group(1)))
    return salida


def leer(nombre, espacio=om.MSpace.kObject, con_uv=True):
    """La malla como ``reparar.Malla``: puntos, caras, UV del juego actual, material de cada cara y
    las caras que FaceRig añadió por dentro (por los conjuntos ``nombres.INTERIOR``)."""
    forma = forma_de(nombre)
    fn = om.MFnMesh(dag(forma))
    pts = fn.getPoints(espacio)
    cuentas, ids = fn.getVertices()
    cuentas, ids = list(cuentas), list(ids)
    caras, k = [], 0
    for n in cuentas:
        caras.append(list(ids[k:k + n]))
        k += n
    uvs = caras_uv = None
    if con_uv:
        juego = fn.currentUVSetName()
        if juego and fn.numUVs(juego):
            us, vs = fn.getUVs(juego)
            uvs = list(zip(us, vs))
            cuentas_uv, ids_uv = fn.getAssignedUVs(juego)
            cuentas_uv, ids_uv = list(cuentas_uv), list(ids_uv)
            caras_uv, k = [], 0
            for n in cuentas_uv:
                caras_uv.append(list(ids_uv[k:k + n]) if n else None)
                k += n
    materiales = [None] * len(caras)
    try:
        grupos, indices = fn.getConnectedShaders(0)
        nombres_sg = [om.MFnDependencyNode(grupos[i]).name() for i in range(len(grupos))]
        materiales = [nombres_sg[i] if 0 <= i < len(nombres_sg) else None for i in list(indices)]
    except RuntimeError:
        pass
    etiquetas = [None] * len(caras)
    for etiqueta, conjunto in nombres.INTERIOR.items():
        for i in _caras_del_conjunto(conjunto, forma):
            if i < len(etiquetas):
                etiquetas[i] = etiqueta
    return reparar.Malla([(p.x, p.y, p.z) for p in pts], caras, uvs, caras_uv, materiales, etiquetas)


def leer_mundo(nombre):
    """La malla con los puntos en el mundo y sin UV (para reconocer cosas, no para volver a escribirla)."""
    return leer(nombre, espacio=om.MSpace.kWorld, con_uv=False)


def _rangos(indices):
    """[3, 4, 5, 9] -> ["3:5", "9"] (para nombrar componentes sin una lista enorme)."""
    salida = []
    indices = sorted(indices)
    i = 0
    while i < len(indices):
        j = i
        while j + 1 < len(indices) and indices[j + 1] == indices[j] + 1:
            j += 1
        salida.append("{}:{}".format(indices[i], indices[j]) if j > i else str(indices[i]))
        i = j + 1
    return salida


def caras_componentes(nombre, indices):
    t = transform_de(nombre)
    return ["{}.f[{}]".format(t, r) for r in _rangos(indices)]


def material_boca():
    """Grupo de sombreado del interior de la boca (lo crea la primera vez): rojo oscuro, mate."""
    sg = nombres.MATERIAL_BOCA + "SG"
    if cmds.objExists(sg):
        return sg
    color = (0.32, 0.07, 0.08)
    try:
        mat = cmds.shadingNode("openPBRSurface", asShader=True, name=nombres.MATERIAL_BOCA)
        cmds.setAttr(mat + ".baseColor", *color, type="double3")
        cmds.setAttr(mat + ".specularRoughness", 0.55)
    except RuntimeError:
        mat = cmds.shadingNode("lambert", asShader=True, name=nombres.MATERIAL_BOCA)
        cmds.setAttr(mat + ".color", *color, type="double3")
    sg = cmds.sets(renderable=True, noSurfaceShader=True, empty=True, name=sg)
    cmds.connectAttr(mat + ".outColor", sg + ".surfaceShader", force=True)
    return sg


def es_respaldo(nombre):
    """¿Es una copia de respaldo de FaceRig (de ahora, marcada, o de antes, dentro de ``nombres.ORIGINALES``)?"""
    largos = cmds.ls(nombre, long=True) or []
    if len(largos) != 1:
        return False
    t = transform_de(largos[0])
    return cmds.attributeQuery(RESPALDO_DE, node=t, exists=True) or nombres.ORIGINALES in t.split("|")


def buscar_respaldo(nombre):
    """La copia de respaldo de una malla (ruta larga) o None. Se busca por el UUID que lleva marcado, así que se
    encuentra aunque la malla cambie de nombre; en escenas de antes, la copia «<nombre>_original» dentro de
    ``nombres.ORIGINALES`` (que se marca al encontrarla). Una malla del usuario que se llame «..._original» no lo es."""
    t = cmds.ls(transform_de(nombre), long=True)[0]
    uuid = (cmds.ls(t, uuid=True) or [""])[0]
    for plug in sorted(cmds.ls("*." + RESPALDO_DE, recursive=True) or []):
        nodo = plug.rsplit(".", 1)[0]
        if cmds.getAttr(plug) == uuid:
            return cmds.ls(nodo, long=True)[0]
    viejo = "|{}|{}_original".format(nombres.ORIGINALES, t.split("|")[-1])
    if len(cmds.ls(viejo) or []) == 1:
        _marcar_respaldo(viejo, uuid)
        return cmds.ls(viejo, long=True)[0]
    return None


def _marcar_respaldo(copia, uuid):
    if not cmds.attributeQuery(RESPALDO_DE, node=copia, exists=True):
        cmds.addAttr(copia, longName=RESPALDO_DE, dataType="string")
    cmds.setAttr(copia + "." + RESPALDO_DE, uuid, type="string")


def respaldo(nombre):
    """Guarda una copia oculta de la malla en ``nombres.ORIGINALES`` (solo la primera vez) y la devuelve (ruta
    larga). La copia se llama «<nombre>_frRespaldo» y lleva el UUID de la malla (``RESPALDO_DE``)."""
    t = cmds.ls(transform_de(nombre), long=True)[0]
    copia = buscar_respaldo(t)
    if copia:
        return copia
    grupo = "|" + nombres.ORIGINALES
    if not cmds.objExists(grupo):
        cmds.group(empty=True, world=True, name=nombres.ORIGINALES)
        cmds.setAttr(grupo + ".visibility", 0)
    corto = t.split("|")[-1].split(":")[-1]
    copia = cmds.duplicate(t, name=corto + "_frRespaldo")[0]
    copia = cmds.ls(cmds.parent(copia, grupo)[0], long=True)[0]
    _marcar_respaldo(copia, (cmds.ls(t, uuid=True) or [""])[0])
    return copia


def escribir(nombre, m):
    """Sustituye la geometría de la malla por ``m`` (mismo nodo, mismos materiales) y deja las normales
    suaves y sin bloquear. No se puede deshacer con Ctrl+Z: antes guarda una copia (``respaldo``)."""
    respaldo(nombre)
    t = transform_de(nombre)
    if tiene_historial(t):
        cmds.delete(t, constructionHistory=True)
    # las normales bloqueadas y las aristas duras se guardan por cara y vértice: con otra topología
    # dejarían datos que no casan (y al final se suavizan igual)
    suavizar_normales(t)
    forma = forma_de(t)
    juego = _juego_uv_valido(t) if m.con_uv else None
    fn = om.MFnMesh(dag(forma))
    puntos = om.MPointArray([om.MPoint(*p) for p in m.puntos])
    cuentas = [len(c) for c in m.caras]
    ids = [v for c in m.caras for v in c]
    try:
        fn.createInPlace(puntos, cuentas, ids)
    except (AttributeError, RuntimeError):
        # sin createInPlace, o si Maya no la acepta: forma nueva en el mismo transform y fuera la vieja
        nueva = om.MFnMesh().create(puntos, cuentas, ids, parent=dag(t).node())
        nombre_forma = forma.split("|")[-1]
        cmds.delete(forma)
        forma = cmds.rename(om.MFnDagNode(nueva).fullPathName(), nombre_forma)
        fn = om.MFnMesh(dag(forma))
    if m.con_uv:
        reparar.separar_uv(m)  # cada UV de un solo vértice y un solo abanico (si no, Unfold no va)
        juego = _preparar_juego_uv(fn, juego)
        fn.setUVs([u for u, _ in m.uvs], [v for _, v in m.uvs], juego)
        cuentas_uv = [len(c) if c else 0 for c in m.caras_uv]
        fn.assignUVs(cuentas_uv, [u for c in m.caras_uv if c for u in c], juego)
    fn.updateSurface()
    # materiales: cada cara a su grupo; las del interior de la boca, al suyo
    por_grupo = {}
    for i, mat in enumerate(m.materiales):
        if mat == reparar.MATERIAL_BOCA:
            mat = material_boca()
        if mat and cmds.objExists(mat):
            por_grupo.setdefault(mat, []).append(i)
    for sg, caras in por_grupo.items():
        if len(caras) == len(m.caras):
            cmds.sets(t, edit=True, forceElement=sg)
        else:
            cmds.sets(caras_componentes(t, caras), edit=True, forceElement=sg)
    escribir_etiquetas(t, m)
    suavizar_normales(t)


def escribir_etiquetas(nombre, m):
    """Los conjuntos de las caras de dentro (``nombres.INTERIOR``) según las etiquetas de ``m``, que tiene que ser
    la misma malla (mismas caras). No toca la geometría."""
    t = transform_de(nombre)
    for etiqueta, conjunto in nombres.INTERIOR.items():
        if cmds.objExists(conjunto):
            cmds.delete(conjunto)
        caras = [i for i, e in enumerate(m.etiquetas) if e == etiqueta]
        if caras:
            cmds.sets(caras_componentes(t, caras), name=conjunto)


def _nombre_valido(nombre):
    limpio = re.sub(r"[^A-Za-z0-9_]", "_", nombre or "")
    return limpio if re.match(r"[A-Za-z_]", limpio) else "uv_" + limpio


def _juego_uv_valido(t):
    """El juego de UV actual, con un nombre que Maya acepta (los FBX de algunas webs traen guiones)."""
    juego = om.MFnMesh(dag(forma_de(t))).currentUVSetName()
    valido = _nombre_valido(juego)
    if juego and valido != juego:
        try:
            cmds.polyUVSet(t, rename=True, uvSet=juego, newUVSet=valido)
            if tiene_historial(t):
                cmds.delete(t, constructionHistory=True)
            juego = valido
        except RuntimeError:
            pass
    return juego


def _preparar_juego_uv(fn, juego):
    """Tras cambiar la topología: deja un solo juego de UV, vacío y actual, y devuelve su nombre."""
    for otro in list(fn.getUVSetNames()):
        if otro != juego:  # sus UV ya no casan con las caras nuevas
            try:
                fn.deleteUVSet(otro)
            except RuntimeError:
                pass
    try:
        fn.clearUVs(juego)
        return juego
    except (RuntimeError, ValueError):
        pass
    nuevo = "map1" if juego != "map1" else "map1_facerig"
    if nuevo not in list(fn.getUVSetNames()):
        nuevo = fn.createUVSet(nuevo)
    fn.setCurrentUVSetName(nuevo)
    try:
        fn.deleteUVSet(juego)
    except (RuntimeError, ValueError):
        pass
    fn.clearUVs(nuevo)
    return nuevo


def soltar_animacion(nombre):
    """Quita las claves de traslación, giro, escala y visibilidad de una pieza (las mallas importadas a veces
    traen curvas fijas que impiden congelar). Si queda otra conexión (una restricción...), avisa."""
    t = transform_de(nombre)
    canales = [a + e for a in ("translate", "rotate", "scale") for e in "XYZ"] + ["visibility"]
    for canal in canales:
        for fuente in cmds.listConnections(t + "." + canal, source=True, destination=False, plugs=False) or []:
            if cmds.nodeType(fuente).startswith("animCurve"):
                cmds.delete(fuente)
    for canal in canales[:-1] + ["translate", "rotate", "scale"]:
        if cmds.listConnections(t + "." + canal, source=True, destination=False):
            raise ErrorFaceRig("error_pieza_conectada", nombre=t.split("|")[-1])
        if cmds.getAttr(t + "." + canal, lock=True):
            cmds.setAttr(t + "." + canal, lock=False)


def suavizar_normales(nombre):
    t = transform_de(nombre)
    cmds.polyNormalPerVertex(t, unFreezeNormal=True)
    cmds.polySoftEdge(t, angle=180, constructionHistory=False)
    cmds.delete(t, constructionHistory=True)


def estado_normales(nombre):
    """(normales bloqueadas, aristas duras)."""
    d = dag(forma_de(nombre))
    fn = om.MFnMesh(d)
    try:
        bloqueadas = sum(1 for i in range(len(fn.getNormals())) if fn.isNormalLocked(i))
    except RuntimeError:
        bloqueadas = 0
    duras = 0
    it = om.MItMeshEdge(d)
    while not it.isDone():
        if not it.isSmooth and not it.onBoundary():  # las del borde abierto cuentan siempre como duras
            duras += 1
        it.next()
    return bloqueadas, duras


def tiene_historial(nombre):
    forma = forma_de(nombre)
    entradas = cmds.listConnections(forma + ".inMesh", source=True, destination=False) or []
    return bool(entradas)


# lo que dejan los deformadores al quitarlos entre la forma de partida y la que se ve, y por dónde les entra la malla
_RESTOS_DEFORMAR = {"groupParts": "inputGeometry", "tweak": "input[0].inputGeometry"}


def restos_de_deformar(nombre):
    """Si a la malla solo la alimentan restos de deformadores ya quitados (un skin, un blendShape...): su forma de
    partida (una malla intermedia sin entrada, la «Orig») y los nodos que quedan entre ella y la que se ve
    (``groupParts``, ``tweak``), cada uno sin dar la malla a nada más. Devuelve esos nodos, la forma de partida la
    última, o [] (sin historial, o con historial de verdad: de modelado, un deformador...)."""
    forma = forma_de(nombre)
    if not forma:
        return []
    salida, anterior, plug = [], cmds.ls(forma, long=True)[0], forma + ".inMesh"
    while len(salida) < 64:
        entradas = cmds.listConnections(plug, source=True, destination=False, shapes=True) or []
        if not entradas:
            return []
        nodo = cmds.ls(entradas[0], long=True)[0]
        tipo = cmds.nodeType(nodo)
        sale = "outMesh" if tipo == "mesh" else "outputGeometry"
        destinos = cmds.ls(cmds.listConnections(nodo + "." + sale, source=False, destination=True, shapes=True) or [],
                           long=True)
        if tipo == "mesh":
            destinos += cmds.ls(cmds.listConnections(nodo + ".worldMesh", source=False, destination=True,
                                                     shapes=True) or [], long=True)
        if set(destinos) != {anterior}:  # da la malla a algo más: no es solo un resto
            return []
        salida.append(nodo)
        if tipo == "mesh":
            partida = cmds.getAttr(nodo + ".intermediateObject") and \
                not cmds.listConnections(nodo + ".inMesh", source=True, destination=False)
            return salida if partida else []
        if tipo not in _RESTOS_DEFORMAR:
            return []
        anterior, plug = nodo, "{}.{}".format(nodo, _RESTOS_DEFORMAR[tipo])
    return []


def quitar_restos_de_deformar(nombre):
    """Deja la malla como antes de deformarla: si solo le quedan restos de deformadores ya quitados
    (``restos_de_deformar``), borra su historial (los puntos no cambian y los materiales por caras se quedan). Solo el
    de su forma: borrar el del transform borraría también el de las mallas que cuelgan de él (su historial de
    modelado o el skin de otro rig). Devuelve si lo ha hecho."""
    if not restos_de_deformar(nombre):
        return False
    try:
        cmds.delete(forma_de(nombre), constructionHistory=True)
    except RuntimeError:  # de una referencia, por ejemplo: la forma de partida se queda, sin mover nada
        return False
    return True


def congelada(nombre):
    t = transform_de(nombre)
    tr = cmds.getAttr(t + ".translate")[0]
    ro = cmds.getAttr(t + ".rotate")[0]
    es = cmds.getAttr(t + ".scale")[0]
    return all(abs(v) < 1e-5 for v in tr + ro) and all(abs(v - 1.0) < 1e-5 for v in es)


def pivote_en_origen(nombre):
    t = transform_de(nombre)
    piv = cmds.xform(t, query=True, worldSpace=True, rotatePivot=True)
    return all(abs(v) < 1e-4 for v in piv)


def _identidad(t):
    tr = cmds.getAttr(t + ".translate")[0]
    ro = cmds.getAttr(t + ".rotate")[0]
    es = cmds.getAttr(t + ".scale")[0]
    return all(abs(v) < 1e-5 for v in tr + ro) and all(abs(v - 1.0) < 1e-5 for v in es)


def padres(nombre):
    """Los grupos por encima de la malla, del más cercano al más alto."""
    salida = []
    actual = cmds.listRelatives(transform_de(nombre), parent=True, fullPath=True)
    while actual:
        salida.append(actual[0])
        actual = cmds.listRelatives(actual[0], parent=True, fullPath=True)
    return salida


def sin_congelar(nombre):
    """La malla y los grupos por encima que no están congelados (nombres cortos)."""
    t = transform_de(nombre)
    return [n.split("|")[-1] for n in [t] + padres(t) if not _identidad(n)]


def formas_sobrantes(nombre):
    """Otras formas (shapes) colgadas del nodo de la malla que no alimentan nada: las intermedias que quedan
    al congelar o al unir mallas y las mallas de más. Las intermedias de un deformador (la forma de
    partida de un skin o un blendShape) no son sobrantes."""
    t = transform_de(nombre)
    buena = forma_de(t)
    salida = []
    for forma in cmds.listRelatives(t, shapes=True, fullPath=True) or []:
        if forma == buena:
            continue
        if cmds.getAttr(forma + ".intermediateObject"):
            destinos = [n for n in cmds.listConnections(forma, source=False, destination=True) or []
                        if cmds.nodeType(n) != "shadingEngine"]
            if destinos:
                continue
        salida.append(forma)
    return salida


def quitar_formas_sobrantes(nombre):
    formas = formas_sobrantes(nombre)
    if formas:
        cmds.delete(formas)
    return len(formas)


def arreglar(nombre, que):
    t = transform_de(nombre)
    if que == "historial":
        cmds.delete(t, constructionHistory=True)
    elif que == "congelar":
        # primero los grupos de encima (congelar un grupo congela también lo que lleva dentro)
        for padre in reversed(padres(t)):
            if not _identidad(padre):
                soltar_animacion(padre)
                cmds.makeIdentity(padre, apply=True, translate=True, rotate=True, scale=True, normal=0)
        soltar_animacion(t)
        cmds.makeIdentity(t, apply=True, translate=True, rotate=True, scale=True, normal=0)
    elif que == "pivote":
        cmds.xform(t, worldSpace=True, pivots=(0, 0, 0))
    else:
        raise ValueError(que)


def puntos_piel(m):
    """Los vértices de las caras de la piel de una ``reparar.Malla`` (sin lo añadido por dentro)."""
    usados = {v for i, c in enumerate(m.caras) if m.piel(i) for v in c}
    return [m.puntos[v] for v in sorted(usados)]


def datos(cabeza, ojos=None, y_dientes=None, ojos_sueltos=None):
    """Lo que necesita ``comprobaciones.revisar`` (y los rasgos para colocar guías). ``y_dientes``: altura del hueco
    entre los incisivos (``y_dientes``), si se sabe. ``ojos_sueltos``: sin ojos reconocidos, unos que podrían serlo
    (con la cabeza girada no se reconocen), para saber hacia dónde mira y dónde está su plano de simetría.

    Si la topología no es simétrica en X = 0, también el plano de simetría de la propia cabeza (``plano``,
    ``reparar.plano_propio``): dice si está movida o girada. Si parece unida a un cuerpo (``cuerpo``) y, sin ojos,
    cuántos bordes grandes quedan delante y detrás de su centro (``bordes_lados``)."""
    if not es_malla(cabeza):
        return {"es_malla": False}
    ojos = ojos or {}
    total, tris, ngons = contar_caras(cabeza)
    pts = puntos(cabeza)
    simetria = espejo.simetria(pts)  # lo mismo que espejo.mapa, sin buscar las parejas que no son exactas
    c = caja(cabeza)
    m = leer(cabeza, espacio=om.MSpace.kWorld)
    bordes, ciclos, indices = reparar.reconocer(m, ojos, y_dientes)
    bloqueadas, duras = estado_normales(cabeza)
    salida = {"es_malla": True, "caras": total, "tris": tris, "ngons": ngons, "historial": tiene_historial(cabeza),
              "congelada": congelada(cabeza), "pivote_origen": pivote_en_origen(cabeza), "caja": c,
              "simetria": simetria, "bordes": bordes, "ojos": ojos, "vertices": len(pts),
              "normales_bloqueadas": bloqueadas, "aristas_duras": duras,
              "no_manifold": len(reparar.no_manifold(m))
              + len(set(reparar.vertices_pajarita(m, m.piel)) | set(reparar.vertices_pellizco(m))
                    | set(reparar.vertices_solapa(m))),
              "boca_interior": reparar.BOCA in m.etiquetas, "uv_no_manifold": reparar.uv_no_manifold(m),
              "y_dientes": y_dientes}
    pareja = ojos if len(ojos) == 2 else (ojos_sueltos if ojos_sueltos and len(ojos_sueltos) == 2 else None)
    if simetria < comprobaciones.SIMETRIA_MINIMA:
        salida["plano"] = reparar.plano_propio(pts, pareja, caras=m.caras)
    salida["cuerpo"] = reparar.parece_cuerpo(pts)
    if not ojos:
        if ojos_sueltos:
            salida["ojos_sueltos"] = ojos_sueltos
        salida["bordes_lados"] = _bordes_lados(m, ciclos, indices, c)
    if bordes.get("boca"):
        salida["comisura_hundida"] = comisura_hundida(cabeza, bordes["boca"])
    if ojos:
        piel = puntos_piel(m)
        salida["ojos_holgura"] = {lado: reparar.holgura_ojo(piel, cc, r) for lado, (cc, r) in ojos.items()}
        salida["ojos_tapados"] = {lado: len(reparar.tapa_ojo(m, cc, r)) for lado, (cc, r) in ojos.items()}
        if len(ojos) == 2:
            (cl, rl), (cr, rr) = ojos["L"], ojos["R"]
            r = (rl + rr) / 2.0
            salida["ojos_espejo"] = max(abs(cl[0] + cr[0]), abs(cl[1] - cr[1]), abs(cl[2] - cr[2]),
                                        abs(rl - rr)) / max(r, 1e-6)
        cuencas = {}
        for lado, (cc, r) in ojos.items():
            if lado in indices:
                hueco = reparar.hueco_parpado(m, ciclos[indices[lado]], cc, r)
                con = any(e == reparar.CUENCA and m.puntos[m.caras[i][0]][0] * cc[0] > 0
                          for i, e in enumerate(m.etiquetas))
                cuencas[lado] = (hueco, con)
        salida["cuencas"] = cuencas
    return salida


def _bordes_lados(m, ciclos, indices, c):
    """Cuántos bordes grandes (párpados, boca: de al menos ``comprobaciones.MIN_PUNTOS_BORDE`` puntos y una décima del
    ancho de la cabeza) quedan delante y detrás del centro de su caja, sin contar el del cuello: ``(delante, detrás)``."""
    (x0, _, z0), (x1, _, z1) = c
    zc, ancho = (z0 + z1) / 2.0, x1 - x0
    delante = detras = 0
    for k, ciclo in enumerate(ciclos):
        if k == indices.get("cuello") or len(ciclo) < comprobaciones.MIN_PUNTOS_BORDE:
            continue
        pts = [m.puntos[v] for v in ciclo]
        if max(p[0] for p in pts) - min(p[0] for p in pts) < 0.1 * ancho:
            continue
        if sum(p[2] for p in pts) / len(pts) > zc:
            delante += 1
        else:
            detras += 1
    return delante, detras


def caras_interiores(nombre):
    """Índices de las caras que FaceRig añadió por dentro (interior de la boca, cuencas)."""
    forma = forma_de(nombre)
    salida = set()
    for conjunto in nombres.INTERIOR.values():
        salida.update(_caras_del_conjunto(conjunto, forma))
    return salida


def vertices_interiores(nombre):
    """Vértices que solo están en caras de dentro (interior de la boca, cuencas): no son piel."""
    interiores = caras_interiores(nombre)
    if not interiores:
        return set()
    fn = om.MFnMesh(dag(forma_de(nombre)))
    cuentas, lista = fn.getVertices()
    dentro, piel, k = set(), set(), 0
    for i, n in enumerate(cuentas):
        (dentro if i in interiores else piel).update(lista[k:k + n])
        k += n
    return dentro - piel


def rayo_frontal(cabeza, x, y, z_min=None):
    """Primer punto de la piel al mirar desde delante (+Z hacia -Z) en (x, y). None si no hay.

    No cuenta lo que hay por dentro (el interior de la boca, las cuencas)."""
    fn = om.MFnMesh(dag(forma_de(cabeza)))
    (_, _, _), (_, _, z1) = caja(cabeza)
    origen = om.MFloatPoint(x, y, z1 + 10.0)
    dentro = caras_interiores(cabeza)
    hits = fn.allIntersections(origen, om.MFloatVector(0, 0, -1), om.MSpace.kWorld, 1e6, False, sortHits=True)
    if not hits:
        return None
    for p, cara in zip(hits[0], hits[2]):
        if cara in dentro:
            continue
        if z_min is not None and p.z < z_min:
            return None
        return (p.x, p.y, p.z)
    return None


def vista_frontal(cabeza, z_min=None):
    """Función ``(x, y) -> z`` de lo primero de la piel que se ve desde delante en (x, y), sin lo de dentro (el
    interior de la boca, las cuencas); None si no se ve piel (o queda por detrás de ``z_min``). Para muchos rayos
    seguidos: lee la malla y sus conjuntos una sola vez."""
    fn = om.MFnMesh(dag(forma_de(cabeza)))
    z_alto = caja(cabeza)[1][2] + 10.0
    dentro = caras_interiores(cabeza)
    abajo = om.MFloatVector(0, 0, -1)

    def z_en(x, y):
        hits = fn.allIntersections(om.MFloatPoint(x, y, z_alto), abajo, om.MSpace.kWorld, 1e6, False,
                                   sortHits=True)
        if not hits:
            return None
        for p, cara in zip(hits[0], hits[2]):
            if cara in dentro:
                continue
            return None if z_min is not None and p.z < z_min else p.z
        return None
    return z_en


def y_dientes(mallas, ojos=None, reposo=False):
    """Altura del hueco entre los incisivos de arriba y los de abajo (``labios.hueco_incisivos``), o None si
    faltan los dientes o no cuadran con los ojos (la boca tiene que quedar entre 0,4 y 2,5 veces la separación
    de los ojos por debajo de ellos). Con ``reposo``, la de los dientes sin deformar (``puntos_base``): con el
    rig hecho, los de abajo van con la mandíbula y en una pose el hueco estaría en otro sitio."""
    sup, inf = (mallas or {}).get("dientes_sup"), (mallas or {}).get("dientes_inf")
    if not es_malla(sup) or not es_malla(inf) or transform_de(sup) == transform_de(inf):
        return None
    leer_ = (lambda m: puntos_base(m, om.MSpace.kWorld)) if reposo else puntos
    y = labios.hueco_incisivos(leer_(sup), leer_(inf))
    if y is None or not ojos:
        return y
    y_ojo = sum(c[1] for c, _ in ojos.values()) / len(ojos)
    sep = abs(ojos["L"][0][0] - ojos["R"][0][0]) if len(ojos) == 2 else 2.0 * abs(list(ojos.values())[0][0][0])
    if sep > 0.0 and not 0.4 * sep <= y_ojo - y <= 2.5 * sep:
        return None
    return y


def comisura_hundida(cabeza, boca):
    """Cuánto queda la comisura (el extremo del borde de la boca) por detrás de la piel que se ve de frente en
    ese sitio, en anchos de boca. None si de frente no se ve piel ahí."""
    izq = boca["izq"] if boca["izq"][0] >= boca["der"][0] else boca["der"]
    ancho = max(abs(boca["izq"][0] - boca["der"][0]), 1e-6)
    p = rayo_frontal(cabeza, izq[0], izq[1])
    if p is None:
        return None
    return max(p[2] - izq[2], 0.0) / ancho


def restos(asignadas, excluir_grupos=()):
    """Mallas de la escena que no son piezas pero se parecen a una: se llaman como una pieza (ojo, cabeza...) o
    tienen sus mismos vértices (copias). Pueden confundir al reconocer piezas o ser restos de otra versión."""
    from facerig import deteccion
    asignadas = [transform_de(m) for m in asignadas if es_malla(m)]
    largos = {cmds.ls(m, long=True)[0] for m in asignadas}
    copias = {m.split("|")[-1] + s for m in asignadas for s in ("_original", "_frRespaldo")}
    vertices = {cmds.polyEvaluate(m, vertex=True) for m in asignadas}
    palabras = [p for grupo in deteccion._NOMBRES.values() for p in grupo]
    salida = []
    for forma in cmds.ls(type="mesh", long=True, noIntermediate=True) or []:
        t = cmds.listRelatives(forma, parent=True, fullPath=True)[0]
        grupos = t.split("|")[1:-1]
        # los grupos de FaceRig y los de copias de respaldo (originales_facerig_GRP, originales_GRP...)
        if t in largos or any(g in excluir_grupos or "original" in g.lower() for g in grupos) or \
                cmds.attributeQuery(RESPALDO_DE, node=t, exists=True):
            continue
        corto = t.split("|")[-1]
        if corto in copias:  # la copia de respaldo que guarda FaceRig antes de arreglar una pieza
            continue
        nombre = deteccion._palabras(corto)
        if deteccion._empieza(nombre, palabras) or cmds.polyEvaluate(t, vertex=True) in vertices:
            if corto not in salida:
                salida.append(corto)
    return sorted(salida)


def punto_mas_cercano(cabeza, p):
    fn = om.MFnMesh(dag(forma_de(cabeza)))
    q, _ = fn.getClosestPoint(om.MPoint(*p), om.MSpace.kWorld)
    return (q.x, q.y, q.z)


def punta_nariz(cabeza, y_min, y_max):
    """El vértice más adelantado cerca del eje entre dos alturas (para la punta de la nariz)."""
    (x0, _, _), (x1, _, _) = caja(cabeza)
    banda = 0.04 * (x1 - x0)
    mejor = None
    for p in puntos(cabeza):
        if abs(p[0]) < banda and y_min < p[1] < y_max and (mejor is None or p[2] > mejor[2]):
            mejor = p
    return mejor


def escribir_uv(nombre, m):
    """Escribe solo las UV de ``m`` (la misma malla, con las UV cambiadas) en el juego de UV actual. Con el
    rig hecho van a la malla en reposo, y los deformadores las pasan tal cual."""
    t = transform_de(nombre)
    forma = forma_original(nombre)
    if forma == forma_de(nombre) and tiene_historial(t):
        if deformadores(t):  # historial de modelado debajo del rig: borrarlo se llevaría el rig
            raise ErrorFaceRig("error_uv_historial", malla=t.split("|")[-1])
        cmds.delete(t, constructionHistory=True)  # si no, lo que hay antes en el historial las pisaría
        forma = forma_de(nombre)
    fn = om.MFnMesh(dag(forma))
    juego = fn.currentUVSetName()
    fn.setUVs([u for u, _ in m.uvs], [v for _, v in m.uvs], juego)
    fn.assignUVs([len(c) if c else 0 for c in m.caras_uv], [u for c in m.caras_uv if c for u in c], juego)
    fn.updateSurface()


def escribir_puntos(nombre, pts, espacio=om.MSpace.kWorld):
    fn = om.MFnMesh(dag(forma_de(nombre)))
    fn.setPoints(om.MPointArray([om.MPoint(*p) for p in pts]), espacio)
