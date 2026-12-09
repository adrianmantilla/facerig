"""Reconocer las piezas en Maya: qué mallas se ven, cómo son por dentro (rayos, puntos y caras, para ``deteccion``)
y cómo se guardan para volver a encontrarlas aunque cambien de nombre o de grupo (UUID y ruta larga).
"""

import math

import maya.api.OpenMaya as om
from maya import cmds

from facerig import accesorios as reglas_accesorios
from facerig import deteccion, espacio_maya, i18n, malla_maya, nombres

# lo de FaceRig nunca es una pieza: el rig, las copias de antes de los arreglos y las referencias
EXCLUIDOS = (nombres.GRUPO, nombres.ORIGINALES, nombres.GRUPO_REFERENCIA, espacio_maya.REFERENCIA)


def _atributo(nodo, atributo, defecto):
    try:
        valor = cmds.getAttr(nodo + "." + atributo)
    except (RuntimeError, ValueError):
        return defecto
    return defecto if valor is None else valor


def _se_ve_solo(nodo):
    """¿Se ve el nodo, sin mirar los de encima? (``visible``)."""
    if not _atributo(nodo, "visibility", True) or not _atributo(nodo, "lodVisibility", True) or \
            _atributo(nodo, "template", False):
        return False
    return not (_atributo(nodo, "overrideEnabled", False) and (not _atributo(nodo, "overrideVisibility", True) or
                                                                _atributo(nodo, "overrideDisplayType", 0) == 1))


def _se_ve(largo, vistos):
    """¿Se ven el nodo de la ruta larga ``largo`` y todos los de encima en esa ruta? ``vistos`` guarda lo que ya se
    ha mirado de cada nodo: los grupos de encima se miran una vez aunque lleven dentro muchas mallas."""
    actual = largo
    while actual:
        if actual not in vistos:
            vistos[actual] = _se_ve_solo(actual)
        if not vistos[actual]:
            return False
        actual = actual.rsplit("|", 1)[0]  # el de encima en esta ruta («» al llegar arriba del todo)
    return True


def visible(nodo):
    """¿Se ve en el visor? Mira el nodo y todos los de encima: ``visibility``, ``lodVisibility``, plantilla
    (``template``) y el override de visualización (oculto o en plantilla), que es también por donde lo esconde su
    capa de visualización. Una forma intermedia no se ve nunca."""
    largos = cmds.ls(nodo, long=True) or []
    if len(largos) != 1:
        return False
    if cmds.nodeType(largos[0]) == "mesh" and _atributo(largos[0], "intermediateObject", False):
        return False
    return _se_ve(largos[0], {})


def de_facerig(nodo):
    """¿Es de FaceRig? Está en uno de sus grupos (o es su referencia) o es una copia de respaldo."""
    largo = (cmds.ls(nodo, long=True) or [nodo])[0]
    return any(p.split(":")[-1] in EXCLUIDOS for p in largo.split("|") if p) or malla_maya.es_respaldo(largo)


def _respaldos():
    """Los nodos (ruta larga) marcados como copia de respaldo (``malla_maya.RESPALDO_DE``), para mirar muchas mallas
    de una vez sin preguntar a cada una (``de_facerig``)."""
    marcados = [p.rsplit(".", 1)[0] for p in cmds.ls("*." + malla_maya.RESPALDO_DE, recursive=True) or []]
    return set(cmds.ls(marcados, long=True) or []) if marcados else set()


def _forma_de_facerig(forma, respaldos):
    """``de_facerig`` de una forma de malla (ruta larga) con los respaldos ya buscados (``_respaldos``)."""
    return any(p.split(":")[-1] in EXCLUIDOS for p in forma.split("|") if p) or \
        forma.rsplit("|", 1)[0] in respaldos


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
    vistos, respaldos = {}, _respaldos()  # una escena grande (un personaje con ropa) tiene miles de mallas
    for f in sorted(set(formas)):
        if not _atributo(f, "intermediateObject", False) and not _forma_de_facerig(f, respaldos) and \
                _se_ve(f, vistos):
            salida.append(f)
    for n in ademas:
        forma = malla_maya.forma_de(n) if n else None
        largo = (cmds.ls(forma, long=True) or [None])[0] if forma else None
        if largo and largo not in salida and not de_facerig(largo):
            salida.append(largo)
    return salida


def _vertices(forma):
    """Los vértices de una forma de malla; 0 si no tiene geometría: un nodo de malla vacío (``createNode mesh``) no
    lo abre ni OpenMaya."""
    try:
        return om.MFnMesh(malla_maya.dag(forma)).numVertices
    except (ValueError, RuntimeError):
        return 0


def vacia(nombre):
    """¿Es una malla sin geometría (``_vertices``)? No puede ser una pieza."""
    forma = malla_maya.forma_de(nombre)
    return bool(forma) and not _vertices(forma)


class Candidatas(object):
    """Las mallas que pueden ser piezas, como las quiere ``deteccion``.

    ``info`` es ``{clave: (caja, vértices)}``: la clave es el transform (ruta larga) o, si un transform tiene varias
    formas que se ven, cada forma por separado. ``transformes`` y ``formas`` dicen el transform y la forma de cada
    clave; ``rayo`` y ``forma`` miran la forma de verdad. Las mallas de ``ademas`` entran aunque estén ocultas. Las
    formas sin vértices (``_vertices``) no son nada: quedan en ``vacias`` (ruta larga), para avisar de ellas."""

    def __init__(self, seleccion=None, ademas=()):
        por_transform = {}
        self.vacias = []
        for f in _formas_visibles(seleccion, ademas):
            n = _vertices(f)
            if not n:
                self.vacias.append(f)
                continue
            t = cmds.listRelatives(f, parent=True, fullPath=True)[0]
            por_transform.setdefault(t, []).append((f, n))
        self.info, self.transformes, self.formas = {}, {}, {}
        self._fn = {}
        for t in sorted(por_transform):
            fs = por_transform[t]
            for clave, (f, n) in zip([t] if len(fs) == 1 else [f for f, _ in fs], fs):
                self.info[clave] = (malla_maya.caja(f), n)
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


def reconocer(seleccion=None, cabeza=None):
    """Reconoce las piezas entre lo que se ve de lo seleccionado (o de toda la escena, si no hay selección o en ella
    no se ve ninguna malla). Solo mira la escena: lo que haya que cambiar en ella para usar lo reconocido lo hace
    ``elegir``.

    Devuelve ``(piezas, partes, vistas, vacias)``: ``{pieza: forma}`` y ``{pieza: [formas]}`` con la forma de malla
    reconocida (ruta larga); si se ha mirado solo lo seleccionado, los transforms seleccionados que se han mirado (si
    no, None), y las formas sin geometría que no se han podido mirar (``Candidatas.vacias``).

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
    piezas = {p: c.formas[k] for p, k in r.piezas.items()}
    partes = {p: [c.formas[k] for k in claves] for p, claves in r.partes.items()}
    return piezas, partes, vistas, c.vacias


def elegir(piezas, partes):
    """Los transforms (ruta larga) de lo reconocido por formas (``reconocer``): ``(piezas, partes, separadas)``.

    Cada pieza tiene que ser la única malla de su transform: un skin no se puede hacer en un nodo con dos (construir
    falla a medias) y los arreglos miran la primera. Si un transform lleva varias piezas (las dos arcadas como dos
    formas del mismo nodo), una se queda en él (``_la_que_queda``); las demás formas de malla del nodo (otras piezas,
    partes o mallas de más, como una copia del ojo ×4) pasan a un transform propio (``una_malla``, con copia antes).
    Si al nodo lo mueve otra cosa, no se separa nada (``una_malla``) y las otras piezas se quedan sin malla.
    Con los dos ojos en una sola malla (las dos piezas, ella), se parte en dos (``partir_ojos``); si no se puede, los
    ojos se quedan sin malla (y sin partes). Una parte de los dos ojos a la vez (las córneas de los dos en otra malla:
    ``deteccion._partes_ojos``) también se parte, y cada ojo se queda con su mitad; si no se puede, con ninguna.

    ``separadas`` es ``[(qué, transform de antes, transform nuevo o None si no se ha podido)]``, con qué: la pieza,
    None (una malla que no es ninguna), «ojos» (la malla de los dos ojos, partida) o «partes_ojos» (una parte de los
    dos, partida). Las partes van al transform en el que quedan; las que siguen en el transform de una pieza o de otra
    parte no cuentan: van con él."""
    padres = {}

    def transform(forma):
        if forma not in padres:
            padres[forma] = cmds.listRelatives(forma, parent=True, fullPath=True)[0]
        return padres[forma]

    por_transform = {}
    for p in deteccion.PIEZAS:
        forma = piezas.get(p)
        if forma and forma not in por_transform.setdefault(transform(forma), []):
            por_transform[transform(forma)].append(forma)
    nuevos, antes = {}, {}
    for t, formas in sorted(por_transform.items()):
        primera = (cmds.ls(malla_maya.forma_de(t), long=True) or [None])[0]
        for forma, nuevo in una_malla(_la_que_queda(t, formas, primera)).items():
            nuevos[forma], antes[forma] = nuevo, t
    salida = {p: nuevos[forma] if forma in nuevos else transform(forma) for p, forma in sorted(piezas.items())}
    separadas = [(p, antes[forma], nuevos[forma]) for p, forma in sorted(piezas.items()) if forma in nuevos]
    separadas += [(None, antes[f], nuevos[f]) for f in sorted(nuevos) if f not in set(piezas.values())]
    quitar = set()
    if salida.get("ojo_L") and salida.get("ojo_L") == salida.get("ojo_R"):
        juntos = salida["ojo_L"]
        ojos = partir_ojos(juntos)
        separadas.append(("ojos", juntos, ojos[1] if ojos else None))
        salida["ojo_L"], salida["ojo_R"] = ojos or (None, None)
        if not ojos:
            quitar = {"ojo_L", "ojo_R"}
    usados = {v for v in salida.values() if v}
    # una parte de los dos ojos (las córneas de los dos en una malla, con los ojos en otra): se parte como los ojos
    # (en el nodo de una pieza, porque no se ha podido separar, no va con ningún ojo: de eso ya se avisa)
    mitades = {}
    for forma in [] if quitar else partes.get("ojo_L", []):
        t = nuevos.get(forma) or transform(forma)
        if forma not in partes.get("ojo_R", []) or t in usados:
            continue
        # se parte la malla del nodo: tiene que ser ella (separada de una pieza, sola en su nodo nuevo)
        suya = bool(nuevos.get(forma)) or (cmds.ls(malla_maya.forma_de(t), long=True) or [None])[0] == forma
        mitades[forma] = partir_ojos(t) if suya else None
        separadas.append(("partes_ojos", t, mitades[forma][1] if mitades[forma] else None))
    salida_partes = {}
    for p, formas in sorted(partes.items()):
        if p in quitar:
            continue
        lista = []
        for forma in formas:
            if forma in mitades:  # la mitad de su lado (si no se ha podido partir, no va con ningún ojo)
                t = mitades[forma] and mitades[forma][0 if p == "ojo_L" else 1]
            else:
                t = nuevos.get(forma) or transform(forma)
            if t and t not in usados:
                lista.append(t)
                usados.add(t)
        if lista:
            salida_partes[p] = lista
    return salida, salida_partes, separadas


def una_malla(forma):
    """Deja ``forma`` (ruta larga) como la única malla de su transform, la que mira FaceRig (``malla_maya.forma_de``):
    las demás formas de malla que no son intermedias (se vean o no) pasan cada una a un transform propio
    (``separar``, que antes guarda una copia). Devuelve ``{forma separada: transform nuevo}``, con None en las que
    no se han podido separar (al transform lo mueve otra cosa: ``separar``), para avisar."""
    t = cmds.listRelatives(forma, parent=True, fullPath=True)[0]
    otras = [f for f in cmds.listRelatives(t, shapes=True, type="mesh", noIntermediate=True, fullPath=True) or []
             if f != forma]
    return {f: separar(f) for f in sorted(otras)}


def partir_ojos(nodo):
    """Parte en dos la malla ``nodo`` (transform, ruta larga) que lleva los dos ojos juntos, por donde dice
    ``deteccion.ojos_juntos``: ``nodo`` se queda con el ojo izquierdo (el de +x) y una copia suya en el mismo grupo,
    «<nombre>_R», con el derecho; las dos, con sus materiales y en sus capas, y sin historial. Antes se guarda una copia
    de ``nodo`` tal como estaba (``malla_maya.respaldo``). Devuelve ``(izquierdo, derecho)`` (ruta larga) o None, sin
    tocar nada, si no se puede partir sin perder algo: si a ``nodo`` lo mueve otra cosa (``_movido``: la copia no lo
    seguiría), si su malla lleva deformadores (un skin, un blendShape...) o si ya no se parte así."""
    t = cmds.ls(nodo, long=True)[0]
    forma = malla_maya.forma_de(t)
    if not forma or _movido(t) or cmds.ls(cmds.listHistory(forma, pruneDagObjects=True) or [],
                                          type="geometryFilter"):
        return None
    m = malla_maya.leer_mundo(t)
    mitades = deteccion.ojos_juntos(m.puntos, m.caras)
    if not mitades:
        return None
    malla_maya.respaldo(t)
    corto = t.split("|")[-1].split(":")[-1]
    copia = cmds.ls(cmds.duplicate(t, name=corto + "_R")[0], long=True)[0]
    uuid = cmds.ls(copia, uuid=True)[0]
    for hijo in cmds.listRelatives(copia, children=True, type="transform", fullPath=True) or []:
        cmds.delete(hijo)  # lo que cuelga del nodo (otra malla, un grupo) ya está en el de antes
    for nodo_, caras in ((t, mitades[1]), (copia, mitades[0])):
        cmds.delete(malla_maya.caras_componentes(nodo_, caras))
        cmds.delete(nodo_, constructionHistory=True)
    return t, cmds.ls(uuid, long=True)[0]


def _sin_shape(forma):
    """El nombre de un transform para la forma ``forma``: el suyo sin «Shape» (DENTADURA_INFShape: DENTADURA_INF), o
    con «_malla» si no lo lleva. Sin grupos ni espacio de nombres."""
    corto = forma.split("|")[-1].split(":")[-1]
    i = corto.rfind("Shape")
    return corto[:i] + corto[i + 5:] if i > 0 else corto + "_malla"


def _la_que_queda(transform, formas, primera):
    """De las ``formas`` de ``transform`` que son piezas, la que se queda en él: la que se llama como él
    (DENTADURA_SUP: DENTADURA_SUPShape), para que ningún nodo se quede con el nombre de otra pieza; si ninguna, la que
    ya era su primera forma (``primera``), y si tampoco, la primera de la lista."""
    corto = transform.split("|")[-1].split(":")[-1]
    for forma in formas:
        if _sin_shape(forma) == corto:
            return forma
    return primera if primera in formas else formas[0]


def _sin_nombres_repetidos(copia):
    """Las formas de la copia de respaldo ``copia`` que se llaman como otro nodo pasan a llamarse como ella: al
    duplicar un nodo de varias formas, solo la primera toma el nombre de la copia, y con dos nodos con el mismo nombre
    corto (DENTADURA_INFShape, la de la copia y la que pasa a su propio nodo) no se pueden seleccionar por su nombre."""
    corto = copia.split("|")[-1]
    for f in cmds.listRelatives(copia, shapes=True, fullPath=True) or []:
        if len(cmds.ls(f.split("|")[-1]) or []) > 1:
            cmds.rename(f, corto + "Shape#")


def separable(nodo):
    """¿Se pueden pasar formas de ``nodo`` a nodos propios (``separar``)? No si lo mueve otra cosa (``_movido``: una
    restricción, una expresión o una animación): el nodo nuevo no se llevaría lo que lo mueve."""
    return not _movido(cmds.ls(nodo, long=True)[0])


def separar(forma):
    """Pasa ``forma`` (una de las formas de malla de un transform que lleva varias) a un transform propio, en el mismo
    grupo, en el mismo sitio y en las mismas capas, y lo devuelve (ruta larga). La forma es el mismo nodo: se queda con
    su material, su historial y sus deformadores. Antes se guarda una copia del transform tal como estaba
    (``malla_maya.respaldo``, con sus formas con nombres propios: ``_sin_nombres_repetidos``). El transform nuevo se
    llama como la forma sin «Shape» (DENTADURA_INFShape: DENTADURA_INF).

    Si al transform lo mueve otra cosa (``_movido``: una restricción, una expresión o una animación), no se toca nada
    y devuelve None: el transform nuevo no se llevaría lo que lo mueve y la forma se quedaría quieta."""
    forma = cmds.ls(forma, long=True)[0]
    t = cmds.listRelatives(forma, parent=True, fullPath=True)[0]
    if _movido(t):
        return None
    _sin_nombres_repetidos(malla_maya.respaldo(t))
    nombre = _sin_shape(forma)
    padre = cmds.listRelatives(t, parent=True, fullPath=True)
    opciones = {"parent": padre[0]} if padre else {}
    nuevo = cmds.ls(cmds.createNode("transform", name=nombre, skipSelect=True, **opciones), long=True)[0]
    uuid = cmds.ls(nuevo, uuid=True)[0]
    cmds.setAttr(nuevo + ".inheritsTransform", cmds.getAttr(t + ".inheritsTransform"))
    cmds.xform(nuevo, worldSpace=True, matrix=cmds.xform(t, query=True, worldSpace=True, matrix=True))
    cmds.xform(nuevo, worldSpace=True, pivots=cmds.xform(t, query=True, worldSpace=True, rotatePivot=True))
    for capa in cmds.listConnections(t + ".drawOverride", source=True, destination=False, type="displayLayer") or []:
        cmds.editDisplayLayerMembers(capa, nuevo, noRecurse=True)
    cmds.parent(forma, nuevo, shape=True, relative=True)
    return cmds.ls(uuid, long=True)[0]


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


def _movido(nodo):
    """¿Mueve a ``nodo`` otra cosa por la posición, el giro, la escala o la matriz del padre (``_MUEVEN``): una
    restricción, una expresión o una animación que cambia (las curvas fijas de un FBX, no)? Una sola pregunta a Maya
    por nodo: sus conexiones de entrada, cada una con el atributo al que llega."""
    conexiones = cmds.listConnections(nodo, source=True, destination=False, connections=True, plugs=True) or []
    for destino, fuente in zip(conexiones[0::2], conexiones[1::2]):
        if destino.split(".", 1)[-1] in _MUEVEN:
            origen = fuente.split(".", 1)[0]
            if not cmds.nodeType(origen).startswith("animCurve") or _cambia(origen):
                return True
    return False


def _con_otro_rig(nodo, vistos):
    """¿Va con otro rig el grupo ``nodo`` (de encima de una malla)? Es un joint o un control (una curva), lo mueve otra
    cosa (``_movido``) o le pasa a uno de los de encima. ``vistos`` guarda lo ya mirado de cada nodo: los grupos de
    encima se miran una vez aunque lleven dentro muchas mallas."""
    if nodo not in vistos:
        padre = cmds.listRelatives(nodo, parent=True, fullPath=True)
        vistos[nodo] = cmds.nodeType(nodo) == "joint" or \
            bool(cmds.listRelatives(nodo, shapes=True, type="nurbsCurve")) or _movido(nodo) or \
            bool(padre and _con_otro_rig(padre[0], vistos))
    return vistos[nodo]


def atada(nodo, vistos=None):
    """¿Ya mueve otra cosa a esta malla? Un deformador de otro rig en su historial (un skin, un wrap...; un blendShape
    no la cambia de sitio y lo de FaceRig no cuenta) o, en ella o en un grupo de encima, una restricción, una expresión
    o una animación que cambia (las curvas fijas de un FBX, no) en la posición, el giro, la escala o la matriz del
    padre, o un joint o un control (una curva) por encima: va con otro rig. Para mirar muchas mallas, ``vistos`` (un
    dict) guarda lo ya mirado de los grupos de encima (``_con_otro_rig``)."""
    t = cmds.ls(malla_maya.transform_de(nodo), long=True)[0]
    forma = malla_maya.forma_de(t)
    for d in cmds.ls(cmds.listHistory(forma, pruneDagObjects=True) or [], type="geometryFilter") if forma else []:
        if cmds.nodeType(d) not in ("blendShape", "tweak") and not d.startswith("frn_") and \
                d not in (nombres.SKIN, nombres.BLENDSHAPE):
            return True
    if _movido(t):
        return True
    padre = cmds.listRelatives(t, parent=True, fullPath=True)
    return bool(padre) and _con_otro_rig(padre[0], {} if vistos is None else vistos)


def no_accesorios(datos):
    """Los transforms (ruta larga) que nunca son un accesorio: las piezas, sus partes y la unión al cuerpo."""
    nombres_ = [n for n in datos["mallas"].values() if n]
    nombres_ += [n for lista in (datos.get("partes") or {}).values() for n in lista]
    salida = set()
    for n in nombres_:
        if cmds.ls(n) and len(cmds.ls(n)) == 1:
            salida.add(cmds.ls(malla_maya.transform_de(n) if malla_maya.es_malla(n) else n, long=True)[0])
    return salida


def _piel(cabeza):
    """Lo que pregunta ``_toca_la_piel`` a la piel de la cabeza (en el mundo): el punto más cercano y los rayos."""
    d = malla_maya.dag(malla_maya.forma_de(cabeza))
    matriz = d.inclusiveMatrix()
    buscar = om.MMeshIntersector()
    buscar.create(d.node(), matriz)
    fn = om.MFnMesh(d)
    return buscar, matriz, fn, fn.autoUniformGridParams()


def _toca_la_piel(piel, puntos, caras, tope):
    """¿Toca la piel de la cabeza (``_piel``) una malla de ``puntos`` (del mundo) y ``caras``? Algún vértice a menos
    de ``tope`` de ella o alguna arista que la atraviesa: un cigarro entre los labios o el ala de un sombrero que corta
    la frente pueden tener todos sus vértices lejos de la piel. Solo se tiran rayos por las aristas que pueden llegar a
    ella (un extremo a menos de su largo)."""
    buscar, matriz, fn, rejilla = piel
    distancias = []
    for p in puntos:
        punto = om.MPoint(*p)
        d = (om.MPoint(buscar.getClosestPoint(punto).point) * matriz).distanceTo(punto)  # viene en el de la malla
        if d <= tope:
            return True
        distancias.append(d)
    vistas = set()
    for cara in caras:
        for k, a in enumerate(cara):
            b = cara[(k + 1) % len(cara)]
            arista = (a, b) if a < b else (b, a)
            if a == b or arista in vistas:
                continue
            vistas.add(arista)
            pa, pb = puntos[a], puntos[b]
            v = (pb[0] - pa[0], pb[1] - pa[1], pb[2] - pa[2])
            largo = math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])
            if largo <= 1e-12 or min(distancias[a], distancias[b]) > largo:
                continue
            choque = fn.anyIntersection(om.MFloatPoint(*pa), om.MFloatVector(v[0] / largo, v[1] / largo, v[2] / largo),
                                        om.MSpace.kWorld, largo, False, accelParams=rejilla)
            if choque and choque[0] is not None and choque[2] >= 0:
                return True
    return False


def accesorios(cabeza, excluir=(), seleccion=None, avisos=None):
    """Las mallas que se ven y van pegadas a la cabeza sin ser piezas (``deteccion.accesorios``) en toda la escena o,
    con ``seleccion``, entre lo seleccionado: sus transforms (ruta larga), por orden. Sin las de ``excluir`` (las
    piezas, sus partes y la unión al cuerpo: ``no_accesorios``) ni las que ya mueve otra cosa (``atada``). Un transform
    con varias formas que se ven no cuenta.

    Lo que se sale de la caja de la cabeza también es un accesorio si toca su piel (``_toca_la_piel``) y no es mucho
    mayor que ella ni cuelga por debajo (``accesorios.puede_seguir``): un sombrero de ala ancha, un cigarro que sale
    de la boca. Con ``avisos`` (una lista), se le añaden los textos de lo que toca la piel pero no la seguirá (un
    cuerpo, ropa) y de los accesorios que son un trozo suelto diminuto (``accesorios.diminuto``: puede ser un resto
    del modelo)."""
    if not cabeza or not malla_maya.es_malla(cabeza):
        return []
    caja = malla_maya.caja(cabeza)
    alto = caja[1][1] - caja[0][1]
    c = Candidatas(seleccion)
    mallas, claves, vistos = {}, {}, {}
    for clave in sorted(c.info):
        t = c.transformes[clave]
        if clave != t or t in excluir or not deteccion.toca_cabeza(caja, c.info[clave][0]) or atada(t, vistos):
            continue
        mallas[t] = (c.info[clave][0], malla_maya.puntos(c.formas[clave]))
        claves[t] = clave
    salida = deteccion.accesorios(caja, mallas)
    piel = None
    for t in sorted(set(mallas) - set(salida)):
        if piel is None:
            piel = _piel(cabeza)
        caja_t, puntos = mallas[t]
        if not _toca_la_piel(piel, puntos, c.forma(claves[t])[1], reglas_accesorios.TOCA_PIEL * alto):
            continue
        if reglas_accesorios.puede_seguir(caja, caja_t, puntos):
            salida.append(t)
        elif avisos is not None:
            avisos.append(i18n.t("aviso_accesorio_no_sigue", malla=t.split("|")[-1]))
    if avisos is not None:
        diminutos = [t for t in sorted(salida) if reglas_accesorios.diminuto(mallas[t][1], alto)]
        tope = reglas_accesorios.DIMINUTOS_UNO_A_UNO
        if len(diminutos) > tope:  # muchos (pestañas sueltas, pecas...): un aviso para todos
            cortos = [t.split("|")[-1] for t in diminutos]
            avisos.append(i18n.t("aviso_accesorios_diminutos", n=len(cortos),
                                 mallas=", ".join(cortos[:tope]) + ", ..."))
        else:
            for t in diminutos:
                avisos.append(i18n.t("aviso_accesorio_diminuto", malla=t.split("|")[-1], n=len(mallas[t][1])))
    return sorted(salida)
