"""Reconocer las piezas en Maya: qué mallas se ven, cómo son por dentro (rayos, puntos y caras, para ``deteccion``)
y cómo se guardan para volver a encontrarlas aunque cambien de nombre o de grupo (UUID y ruta larga).
"""

import maya.api.OpenMaya as om
from maya import cmds

from facerig import deteccion, espacio_maya, malla_maya, nombres

# lo de FaceRig nunca es una pieza: el rig, las copias de antes de los arreglos y las referencias
EXCLUIDOS = (nombres.GRUPO, nombres.ORIGINALES, nombres.GRUPO_REFERENCIA, espacio_maya.REFERENCIA)


def _atributo(nodo, atributo, defecto):
    try:
        valor = cmds.getAttr(nodo + "." + atributo)
    except (RuntimeError, ValueError):
        return defecto
    return defecto if valor is None else valor


def visible(nodo):
    """¿Se ve en el visor? Mira el nodo y todos los de encima: ``visibility``, ``lodVisibility``, plantilla
    (``template``) y el override de visualización (oculto o en plantilla), que es también por donde lo esconde su
    capa de visualización. Una forma intermedia no se ve nunca."""
    largos = cmds.ls(nodo, long=True) or []
    if len(largos) != 1:
        return False
    actual = largos[0]
    if cmds.nodeType(actual) == "mesh" and _atributo(actual, "intermediateObject", False):
        return False
    while actual:
        if not _atributo(actual, "visibility", True) or not _atributo(actual, "lodVisibility", True) or \
                _atributo(actual, "template", False):
            return False
        if _atributo(actual, "overrideEnabled", False) and (not _atributo(actual, "overrideVisibility", True) or
                                                            _atributo(actual, "overrideDisplayType", 0) == 1):
            return False
        padre = cmds.listRelatives(actual, parent=True, fullPath=True)
        actual = padre[0] if padre else None
    return True


def de_facerig(nodo):
    """¿Es de FaceRig? Está en uno de sus grupos (o es su referencia) o es una copia de respaldo."""
    largo = (cmds.ls(nodo, long=True) or [nodo])[0]
    return any(p.split(":")[-1] in EXCLUIDOS for p in largo.split("|") if p) or malla_maya.es_respaldo(largo)


def _corto(largo):
    """El nombre más corto que distingue al nodo: el corto si es único; si no, con los grupos que hagan falta (y la
    ruta larga, empezando por «|», si ni con todos)."""
    partes = [p for p in largo.split("|") if p]
    for k in range(len(partes) - 1, -1, -1):
        nombre = "|".join(partes[k:])
        if len(cmds.ls(nombre) or []) == 1:
            return nombre
    return largo


def referencia(nodo):
    """``(nombre, uuid, ruta larga)`` para guardar un nodo: el nombre más corto que lo distingue hoy, su UUID y su
    ruta larga (la segunda vía si el UUID cambia, como en una referencia que se recarga)."""
    largo = cmds.ls(nodo, long=True)[0]
    return _corto(largo), (cmds.ls(largo, uuid=True) or [""])[0], largo


def nombre_actual(nombre, ids=None):
    """El nombre de hoy de un nodo guardado como ``nombre`` con ``ids`` = ``[uuid, ruta larga]``: por su UUID, por su
    ruta o por su nombre si sigue siendo único (o si solo se ve uno de los que se llaman así). Si no se encuentra o no
    se sabe cuál es, el nombre tal cual."""
    uuid, ruta = (list(ids) + ["", ""])[:2] if ids else ("", "")
    if uuid:
        nodos = cmds.ls(uuid, long=True) or []
        if len(nodos) == 1:
            return _corto(nodos[0])
    if ruta and len(cmds.ls(ruta) or []) == 1:
        return _corto(cmds.ls(ruta, long=True)[0])
    if nombre:
        nodos = cmds.ls(nombre, long=True) or []
        if len(nodos) == 1:
            return _corto(nodos[0])
        vistos = [n for n in nodos if visible(malla_maya.forma_de(n) or n) and not de_facerig(n)]
        if len(vistos) == 1:
            return _corto(vistos[0])
    return nombre


def resolver(datos):
    """Pone al día en ``datos`` (sin escribir en la escena) los nombres de las piezas y de sus partes, por si se han
    cambiado de nombre o de grupo, o su nombre corto ya no es único. ``datos["ids"]`` queda con los nombres nuevos y
    el UUID y la ruta de hoy de cada uno (también los de una escena de antes, que no los tenía)."""
    ids = datos.get("ids") or {}
    nuevos = {}

    def uno(nombre):
        if not nombre:
            return nombre
        ref = ids.get(nombre)
        actual = nombre_actual(nombre, ref)
        largos = cmds.ls(actual, long=True) or []
        if len(largos) == 1:
            nuevos[actual] = [(cmds.ls(largos[0], uuid=True) or [""])[0], largos[0]]
        elif ref:
            nuevos[actual] = list(ref)
        return actual

    for clave in deteccion.PIEZAS:  # la unión al cuerpo no es una malla: se queda como está
        datos["mallas"][clave] = uno(datos["mallas"].get(clave, ""))
    datos["partes"] = {k: [uno(n) for n in v] for k, v in (datos.get("partes") or {}).items()}
    if datos.get("accesorios") is not None:  # None: aún no se han buscado (escenas de antes)
        datos["accesorios"] = [uno(n) for n in datos["accesorios"]]
    datos["ids"] = nuevos
    return datos


def poner(datos, clave, nodo):
    """Guarda ``nodo`` (o nada) como la pieza ``clave`` en ``datos``: el nombre que lo distingue y, en
    ``datos["ids"]``, su UUID y su ruta larga. Devuelve el nombre guardado."""
    if not nodo:
        datos["mallas"][clave] = ""
        return ""
    nombre, uuid, largo = referencia(nodo)
    datos["mallas"][clave] = nombre
    datos.setdefault("ids", {})[nombre] = [uuid, largo]
    return nombre


def poner_partes(datos, partes):
    """Guarda ``{pieza: [nodos]}`` como las partes de cada pieza (con su UUID y su ruta, como las piezas)."""
    datos["partes"] = {}
    for clave, nodos in sorted(partes.items()):
        lista = []
        for nodo in nodos:
            nombre, uuid, largo = referencia(nodo)
            datos.setdefault("ids", {})[nombre] = [uuid, largo]
            lista.append(nombre)
        if lista:
            datos["partes"][clave] = lista
    limpiar_ids(datos)


def limpiar_ids(datos):
    """Quita de ``datos["ids"]`` lo que ya no es ninguna pieza, ninguna parte ni ningún accesorio."""
    usados = {n for n in datos["mallas"].values() if n}
    usados |= {n for lista in (datos.get("partes") or {}).values() for n in lista}
    usados |= set(datos.get("accesorios") or [])
    datos["ids"] = {n: v for n, v in (datos.get("ids") or {}).items() if n in usados}


def poner_accesorios(datos, nodos):
    """Guarda ``nodos`` como los accesorios (con su UUID y su ruta larga, como las piezas)."""
    lista = []
    for nodo in nodos:
        nombre, uuid, largo = referencia(nodo)
        if nombre not in lista:
            datos.setdefault("ids", {})[nombre] = [uuid, largo]
            lista.append(nombre)
    datos["accesorios"] = lista
    limpiar_ids(datos)


# --- las mallas que pueden ser piezas ----------------------------------------------------------------------

def _formas_visibles(seleccion=None, ademas=()):
    """Formas de malla (ruta larga) que se ven, fuera de lo de FaceRig: las de lo seleccionado o, sin selección, todas.
    Y la de cada malla de ``ademas`` (piezas que ya había) aunque esté oculta."""
    if seleccion:
        formas = []
        for n in cmds.ls(seleccion, long=True, objectsOnly=True) or []:
            if cmds.nodeType(n) == "mesh":
                formas.append(n)
            formas += cmds.listRelatives(n, allDescendents=True, fullPath=True, type="mesh") or []
    else:
        formas = cmds.ls(type="mesh", long=True, noIntermediate=True) or []
    salida = []
    for f in sorted(set(formas)):
        if not _atributo(f, "intermediateObject", False) and not de_facerig(f) and visible(f):
            salida.append(f)
    for n in ademas:
        forma = malla_maya.forma_de(n) if n else None
        largo = (cmds.ls(forma, long=True) or [None])[0] if forma else None
        if largo and largo not in salida and not de_facerig(largo):
            salida.append(largo)
    return salida


class Candidatas(object):
    """Las mallas que pueden ser piezas, como las quiere ``deteccion``.

    ``info`` es ``{clave: (caja, vértices)}``: la clave es el transform (ruta larga) o, si un transform tiene varias
    formas que se ven, cada forma por separado. ``transformes`` y ``formas`` dicen el transform y la forma de cada
    clave; ``rayo`` y ``forma`` miran la forma de verdad. Las mallas de ``ademas`` entran aunque estén ocultas."""

    def __init__(self, seleccion=None, ademas=()):
        por_transform = {}
        for f in _formas_visibles(seleccion, ademas):
            t = cmds.listRelatives(f, parent=True, fullPath=True)[0]
            por_transform.setdefault(t, []).append(f)
        self.info, self.transformes, self.formas = {}, {}, {}
        self._fn = {}
        for t in sorted(por_transform):
            fs = por_transform[t]
            for clave, f in zip([t] if len(fs) == 1 else fs, fs):
                self.info[clave] = (malla_maya.caja(f), om.MFnMesh(malla_maya.dag(f)).numVertices)
                self.transformes[clave] = t
                self.formas[clave] = f

    def _malla(self, clave):
        if clave not in self._fn:
            fn = om.MFnMesh(malla_maya.dag(self.formas[clave]))
            self._fn[clave] = (fn, fn.autoUniformGridParams())  # rejilla para que los rayos vayan rápido
        return self._fn[clave]

    def rayo(self, clave, origen, direccion):
        """Distancia desde ``origen`` hasta donde el rayo en ``direccion`` choca con la malla, o None."""
        fn, rejilla = self._malla(clave)
        choque = fn.closestIntersection(om.MFloatPoint(*origen), om.MFloatVector(*direccion), om.MSpace.kWorld,
                                        1e12, False, accelParams=rejilla)
        if not choque or choque[0] is None or choque[2] < 0:
            return None
        p = choque[0]
        return ((p.x - origen[0]) ** 2 + (p.y - origen[1]) ** 2 + (p.z - origen[2]) ** 2) ** 0.5

    def forma(self, clave):
        """``(puntos, caras)`` de la malla en el mundo."""
        fn = self._malla(clave)[0]
        puntos = [(p.x, p.y, p.z) for p in fn.getPoints(om.MSpace.kWorld)]
        cuentas, ids = fn.getVertices()
        ids = list(ids)
        caras, k = [], 0
        for n in cuentas:
            caras.append(ids[k:k + n])
            k += n
        return puntos, caras

    def clave_de(self, transform):
        """La clave de un transform (ruta larga): él mismo o, si tiene varias formas que se ven, la que usa FaceRig
        (la primera, ``malla_maya.forma_de``)."""
        if transform in self.info:
            return transform
        claves = [c for c, t in self.transformes.items() if t == transform]
        if not claves:
            return None
        forma = cmds.ls(malla_maya.forma_de(transform), long=True)
        return forma[0] if forma and forma[0] in claves else sorted(claves)[0]

    def elegir(self, clave):
        """El transform de una clave reconocida. Si la pieza es una de varias formas del transform, la pone la primera,
        que es la que mira FaceRig (``malla_maya.forma_de``)."""
        t = self.transformes[clave]
        forma = self.formas[clave]
        if (cmds.ls(malla_maya.forma_de(t), long=True) or [None])[0] != forma:
            cmds.reorder(forma, front=True)
        return t


def reconocer(seleccion=None, cabeza=None):
    """Reconoce las piezas entre lo que se ve de lo seleccionado (o de toda la escena, si no hay selección o en ella
    no se ve ninguna malla): ``(piezas, partes, vistas)``, con ``{pieza: transform}``, ``{pieza: [transforms]}`` y,
    si se ha mirado solo lo seleccionado, los transforms seleccionados que se han mirado (si no, None). Rutas largas.

    Si todo lo seleccionado cabe dentro de ``cabeza`` (la que ya había, sin seleccionar y aunque esté oculta), se
    reconoce junto a ella: unos dientes o unos ojos nuevos se reconocen sin seleccionar también la cabeza (o
    escondiéndola para llegar a ellos)."""
    c = Candidatas(seleccion) if seleccion else None
    vistas = set(c.transformes.values()) if c and c.info else None
    if vistas is None:
        c = Candidatas()
    elif cabeza and cabeza not in vistas and malla_maya.es_malla(cabeza):
        dentro = deteccion._ampliada(malla_maya.caja(cabeza), 1.1)
        if all(deteccion._contiene(dentro, caja) for caja, _ in c.info.values()):
            c = Candidatas(seleccion, ademas=[cabeza])
    r = deteccion.reconocer(c.info, c.rayo, c.forma)
    piezas = {p: c.elegir(k) for p, k in sorted(r.piezas.items())}
    usados = set(piezas.values())
    partes = {}
    for p, claves in sorted(r.partes.items()):
        lista = [c.transformes[k] for k in claves if c.transformes[k] not in usados]
        usados.update(lista)
        if lista:
            partes[p] = lista
    return piezas, partes, vistas


def buscar_partes(piezas):
    """Las partes (``{pieza: [transforms]}``) de unas piezas ya elegidas (``{pieza: nombre}``), que cuentan aunque
    estén ocultas (las partes, no)."""
    c = Candidatas(ademas=[n for p, n in sorted(piezas.items()) if p in deteccion.PIEZAS and n])
    claves = {}
    for p, nombre in piezas.items():
        if p in deteccion.PIEZAS and nombre and malla_maya.es_malla(nombre):
            clave = c.clave_de(cmds.ls(malla_maya.transform_de(nombre), long=True)[0])
            if clave:
                claves[p] = clave
    usados = {c.transformes[k] for k in claves.values()}
    salida = {}
    for p, lista in sorted(deteccion.buscar_partes(c.info, claves, c.rayo, c.forma).items()):
        lista = [c.transformes[k] for k in lista if c.transformes[k] not in usados]
        usados.update(lista)
        if lista:
            salida[p] = lista
    return salida


def sigue(nombre, ocultas=False):
    """El transform (ruta larga) de una malla guardada como pieza si sigue en la escena, no es de FaceRig y se ve
    (con ``ocultas``, aunque no se vea); si no, None. Para conservar lo que ya había al volver a reconocer."""
    if not nombre or not malla_maya.es_malla(nombre):
        return None
    t = cmds.ls(malla_maya.transform_de(nombre), long=True)[0]
    if de_facerig(t) or not (ocultas or visible(malla_maya.forma_de(t))):
        return None
    return t


def cerca_de(cabeza, ampliar=1.2, excluir=()):
    """Las mallas que se ven (fuera de lo de FaceRig) cuya caja toca la de ``cabeza`` ampliada ``ampliar`` veces y
    que no son mucho mayores que ella (un suelo, un decorado): sus transforms, ruta larga, sin los de ``excluir``."""
    (x0, y0, z0), (x1, y1, z1) = malla_maya.caja(cabeza)
    c = ((x0 + x1) / 2.0, (y0 + y1) / 2.0, (z0 + z1) / 2.0)
    m = (ampliar * (x1 - x0) / 2.0, ampliar * (y1 - y0) / 2.0, ampliar * (z1 - z0) / 2.0)
    tope = 4.0 * max(x1 - x0, y1 - y0, z1 - z0)
    excluir = {cmds.ls(e, long=True)[0] for e in excluir if cmds.ls(e)}
    salida = []
    for clave, (caja, _) in sorted(Candidatas().info.items()):
        t = cmds.ls(clave, long=True)[0]
        if cmds.nodeType(t) == "mesh":
            t = malla_maya.transform_de(t)
        if t in excluir or t in salida:
            continue
        if max(caja[1][k] - caja[0][k] for k in range(3)) > tope:
            continue
        if all(caja[0][k] <= c[k] + m[k] and caja[1][k] >= c[k] - m[k] for k in range(3)):
            salida.append(t)
    return salida


# --- accesorios: lo que va pegado a la cabeza sin ser una pieza (pelo, cejas, pestañas, barba...) ---------------

_MUEVEN = ("translate", "rotate", "scale", "offsetParentMatrix") + tuple(
    a + e for a in ("translate", "rotate", "scale") for e in "XYZ")


def _cambia(curva):
    """¿Cambia de valor una curva de animación? Las fijas (las que trae un FBX) no mueven nada."""
    valores = cmds.keyframe(curva, query=True, valueChange=True) or []
    return len(valores) > 1 and max(valores) - min(valores) > 1e-6


def atada(nodo):
    """¿Ya mueve otra cosa a esta malla? Un deformador de otro rig en su historial (un skin, un wrap...; un blendShape
    no la cambia de sitio y lo de FaceRig no cuenta) o, en ella o en un grupo de encima, una restricción, una expresión
    o una animación que cambia (las curvas fijas de un FBX, no) en la posición, el giro, la escala o la matriz del
    padre, o un joint o un control (una curva) por encima: va con otro rig."""
    t = cmds.ls(malla_maya.transform_de(nodo), long=True)[0]
    forma = malla_maya.forma_de(t)
    for d in cmds.ls(cmds.listHistory(forma, pruneDagObjects=True) or [], type="geometryFilter") if forma else []:
        if cmds.nodeType(d) not in ("blendShape", "tweak") and not d.startswith("frn_") and \
                d not in (nombres.SKIN, nombres.BLENDSHAPE):
            return True
    actual = t
    while actual:
        if actual != t and (cmds.nodeType(actual) == "joint" or
                            cmds.listRelatives(actual, shapes=True, type="nurbsCurve")):
            return True
        for canal in _MUEVEN:
            if not cmds.attributeQuery(canal, node=actual, exists=True):
                continue
            for fuente in cmds.listConnections(actual + "." + canal, source=True, destination=False) or []:
                if not cmds.nodeType(fuente).startswith("animCurve") or _cambia(fuente):
                    return True
        padre = cmds.listRelatives(actual, parent=True, fullPath=True)
        actual = padre[0] if padre else None
    return False


def no_accesorios(datos):
    """Los transforms (ruta larga) que nunca son un accesorio: las piezas, sus partes y la unión al cuerpo."""
    nombres_ = [n for n in datos["mallas"].values() if n]
    nombres_ += [n for lista in (datos.get("partes") or {}).values() for n in lista]
    salida = set()
    for n in nombres_:
        if cmds.ls(n) and len(cmds.ls(n)) == 1:
            salida.add(cmds.ls(malla_maya.transform_de(n) if malla_maya.es_malla(n) else n, long=True)[0])
    return salida


def accesorios(cabeza, excluir=(), seleccion=None):
    """Las mallas que se ven y van pegadas a la cabeza sin ser piezas (``deteccion.accesorios``) en toda la escena o,
    con ``seleccion``, entre lo seleccionado: sus transforms (ruta larga), por orden. Sin las de ``excluir`` (las
    piezas, sus partes y la unión al cuerpo: ``no_accesorios``) ni las que ya mueve otra cosa (``atada``). Un transform
    con varias formas que se ven no cuenta."""
    if not cabeza or not malla_maya.es_malla(cabeza):
        return []
    caja = malla_maya.caja(cabeza)
    c = Candidatas(seleccion)
    mallas = {}
    for clave in sorted(c.info):
        t = c.transformes[clave]
        if clave != t or t in excluir or not deteccion.toca_cabeza(caja, c.info[clave][0]) or atada(t):
            continue
        mallas[t] = (c.info[clave][0], malla_maya.puntos(c.formas[clave]))
    return deteccion.accesorios(caja, mallas)
