"""Lectura y arreglos de mallas en Maya (OpenMaya 2.0)."""

import maya.api.OpenMaya as om
from maya import cmds

from facerig import comprobaciones, espejo
from facerig.errores import ErrorFaceRig


def dag(nombre):
    sel = om.MSelectionList()
    try:
        sel.add(nombre)
    except RuntimeError:
        raise ErrorFaceRig("error_no_existe", nombre=nombre)
    return sel.getDagPath(0)


def forma_de(nombre):
    """La malla (shape) de un transform o de la propia malla; None si no es una malla."""
    if not nombre or not cmds.objExists(nombre):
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


def forma_original(nombre):
    """La malla sin deformar (la «Orig» que alimenta a los deformadores), o la propia malla si no tiene."""
    t = transform_de(nombre)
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


def caja(nombre):
    bb = cmds.exactWorldBoundingBox(nombre)
    return (bb[0], bb[1], bb[2]), (bb[3], bb[4], bb[5])


def centro_y_radio(nombre):
    (x0, y0, z0), (x1, y1, z1) = caja(nombre)
    return ((x0 + x1) / 2.0, (y0 + y1) / 2.0, (z0 + z1) / 2.0), max(x1 - x0, y1 - y0, z1 - z0) / 2.0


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
    """Bucles de aristas abiertas, cada uno como lista de puntos del mundo."""
    d = dag(forma_de(nombre))
    pts = om.MFnMesh(d).getPoints(om.MSpace.kWorld)
    padre = {}

    def raiz(x):
        while padre.setdefault(x, x) != x:
            padre[x] = padre[padre[x]]
            x = padre[x]
        return x

    it = om.MItMeshEdge(d)
    while not it.isDone():
        if it.onBoundary():
            a, b = it.vertexId(0), it.vertexId(1)
            padre[raiz(a)] = raiz(b)
        it.next()
    grupos = {}
    for v in list(padre):
        grupos.setdefault(raiz(v), []).append(v)
    return [[(pts[v].x, pts[v].y, pts[v].z) for v in vs] for vs in grupos.values()]


def tiene_historial(nombre):
    forma = forma_de(nombre)
    entradas = cmds.listConnections(forma + ".inMesh", source=True, destination=False) or []
    return bool(entradas)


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


def arreglar(nombre, que):
    t = transform_de(nombre)
    if que == "historial":
        cmds.delete(t, constructionHistory=True)
    elif que == "congelar":
        cmds.makeIdentity(t, apply=True, translate=True, rotate=True, scale=True, normal=0)
    elif que == "pivote":
        cmds.xform(t, worldSpace=True, pivots=(0, 0, 0))
    else:
        raise ValueError(que)


def datos(cabeza, ojos=None):
    """Lo que necesita ``comprobaciones.revisar`` (y los rasgos para colocar guías)."""
    if not es_malla(cabeza):
        return {"es_malla": False}
    total, tris, ngons = contar_caras(cabeza)
    pts = puntos(cabeza)
    _, simetria = espejo.mapa(pts)
    c = caja(cabeza)
    bordes = comprobaciones.reconocer_bordes(bucles_borde(cabeza), c, ojos)
    return {"es_malla": True, "caras": total, "tris": tris, "ngons": ngons, "historial": tiene_historial(cabeza),
            "congelada": congelada(cabeza), "pivote_origen": pivote_en_origen(cabeza), "caja": c,
            "simetria": simetria, "bordes": bordes, "ojos": ojos or {}, "vertices": len(pts)}


def rayo_frontal(cabeza, x, y, z_min=None):
    """Primer punto de la piel al mirar desde delante (+Z hacia -Z) en (x, y). None si no hay."""
    fn = om.MFnMesh(dag(forma_de(cabeza)))
    (_, _, _), (_, _, z1) = caja(cabeza)
    origen = om.MFloatPoint(x, y, z1 + 10.0)
    hit = fn.closestIntersection(origen, om.MFloatVector(0, 0, -1), om.MSpace.kWorld, 1e6, False)
    if hit is None or hit[2] == -1:
        return None
    p = hit[0]
    if z_min is not None and p.z < z_min:
        return None
    return (p.x, p.y, p.z)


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


def escribir_puntos(nombre, pts, espacio=om.MSpace.kWorld):
    fn = om.MFnMesh(dag(forma_de(nombre)))
    fn.setPoints(om.MPointArray([om.MPoint(*p) for p in pts]), espacio)
