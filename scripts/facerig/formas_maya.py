"""Blendshapes en Maya: crear formas, leer y escribir sus deltas, esculpir, espejo, exportar, y rehacer las que
salen de los pesos cuando cambian."""

import json
import math
import re

from maya import cmds
from maya.api import OpenMaya as om

from facerig import escena, espejo, formas, malla_maya, nombres, plantillas, zonas
from facerig.errores import ErrorFaceRig

ITEM = 6000  # peso 1.0 de un target

# Formas que FaceRig rehace solo, que no son del usuario (no se esculpen ni se guardan con «Exportar formas»): las
# franjas de los labios pegajosos (``formas.nombre_pegar``), las que cierran la rendija del ojo cerrado y la piel que
# crece con el ojo (cartoon). Se llaman como las pone ``rig_maya.construir``.
AUTOMATICAS = re.compile(r"(pegar_labios_\d+|rendija_(sup|inf)_[LR]|cornea_(sup|inf)_[LR]|tamano_ojo_[LR])$")
# lo que se puede separar una forma rehecha de la que había sin contar como cambio (el blendShape guarda los
# deltas de construir con la precisión de los puntos de la malla)
IGUAL = 1e-5


def existe():
    return cmds.objExists(nombres.BLENDSHAPE)


def crear(cabeza):
    """BlendShape vacío delante de la cadena (antes del skin)."""
    if existe():
        return nombres.BLENDSHAPE
    return cmds.blendShape(malla_maya.transform_de(cabeza), name=nombres.BLENDSHAPE, frontOfChain=True)[0]


def alias(bs=nombres.BLENDSHAPE):
    """``{nombre: índice}`` de los targets."""
    datos = cmds.aliasAttr(bs, query=True) or []
    salida = {}
    for i in range(0, len(datos), 2):
        m = re.match(r"weight\[(\d+)\]", datos[i + 1])
        if m:
            salida[datos[i]] = int(m.group(1))
    return salida


def indice(nombre, bs=nombres.BLENDSHAPE):
    try:
        return alias(bs)[nombre]
    except KeyError:
        raise ErrorFaceRig("error_no_forma", forma=nombre)


def anadir(cabeza, nombre, indices, deltas, bs=nombres.BLENDSHAPE):
    """Añade un target ``nombre`` con esos deltas (en espacio del objeto). Devuelve su índice."""
    usados = alias(bs).values()
    i = (max(usados) + 1) if usados else 0
    transform = malla_maya.transform_de(cabeza)
    tmp = cmds.duplicate(transform, name="frn_tmp_forma")[0]
    for hijo in cmds.listRelatives(tmp, shapes=True, fullPath=True) or []:
        if cmds.getAttr(hijo + ".intermediateObject"):
            cmds.delete(hijo)
    for hijo in cmds.listRelatives(tmp, children=True, fullPath=True, type="transform") or []:
        cmds.delete(hijo)
    if indices:
        base = malla_maya.puntos(tmp, malla_maya.om.MSpace.kObject)
        for k, d in zip(indices, deltas):
            p = base[k]
            base[k] = (p[0] + d[0], p[1] + d[1], p[2] + d[2])
        malla_maya.escribir_puntos(tmp, base, malla_maya.om.MSpace.kObject)
    cmds.blendShape(bs, edit=True, target=(transform, i, tmp, 1.0))
    cmds.delete(tmp)
    plug = "{}.weight[{}]".format(bs, i)
    for viejo, j in alias(bs).items():
        if j == i and viejo != nombre:
            cmds.aliasAttr("{}.{}".format(bs, viejo), remove=True)
    cmds.aliasAttr(nombre, plug)
    return i


def crear_en(malla, nombre, formas_):
    """Un blendShape ``nombre`` delante de la cadena de ``malla`` (antes de su skin) con ``formas_`` (``{forma:
    (indices, deltas)}``, los deltas en el espacio del objeto) y los pesos a 0. Sin mallas de destino: los deltas van
    directos a cada target, como los escribe ``escribir``. Para llevar las formas de la cabeza a un accesorio
    (``rig_maya.formas_accesorios``). Devuelve el blendShape."""
    bs = cmds.blendShape(malla_maya.forma_de(malla), name=nombre, frontOfChain=True)[0]
    for i, forma in enumerate(sorted(formas_)):
        plug = "{}.weight[{}]".format(bs, i)
        cmds.setAttr(plug, 0.0)
        cmds.aliasAttr(forma, plug)
        indices, deltas = formas_[forma]
        escribir(forma, indices, deltas, bs)
    return bs


def _atributos(bs, i):
    base = "{}.inputTarget[0].inputTargetGroup[{}].inputTargetItem[{}]".format(bs, i, ITEM)
    return base + ".inputPointsTarget", base + ".inputComponentsTarget"


def _expandir(componentes):
    salida = []
    for c in componentes or []:
        m = re.match(r"vtx\[(\d+)(?::(\d+))?\]", c)
        if not m:
            continue
        a = int(m.group(1))
        b = int(m.group(2)) if m.group(2) else a
        salida.extend(range(a, b + 1))
    return salida


def leer(nombre, bs=nombres.BLENDSHAPE):
    """``(indices, deltas)`` de un target."""
    pts_attr, comp_attr = _atributos(bs, indice(nombre, bs))
    pts = cmds.getAttr(pts_attr) or []
    indices = _expandir(cmds.getAttr(comp_attr))
    deltas = [tuple(p[:3]) for p in pts]
    n = min(len(indices), len(deltas))
    return indices[:n], deltas[:n]


def escribir(nombre, indices, deltas, bs=nombres.BLENDSHAPE):
    pts_attr, comp_attr = _atributos(bs, indice(nombre, bs))
    if not indices:
        cmds.setAttr(pts_attr, 0, type="pointArray")
        cmds.setAttr(comp_attr, 0, type="componentList")
        return
    cmds.setAttr(pts_attr, len(deltas), *[(d[0], d[1], d[2], 1.0) for d in deltas], type="pointArray")
    cmds.setAttr(comp_attr, len(indices), *["vtx[{}]".format(i) for i in indices], type="componentList")


def peso(nombre, bs=nombres.BLENDSHAPE):
    return "{}.{}".format(bs, nombre)


def esculpir(nombre, bs=nombres.BLENDSHAPE):
    """Pone la forma en modo edición (se esculpe con las herramientas de Maya)."""
    i = indice(nombre, bs)
    cmds.sculptTarget(bs, edit=True, target=i)
    return i


def terminar(bs=nombres.BLENDSHAPE):
    if existe():
        cmds.sculptTarget(bs, edit=True, target=-1)


def en_edicion(bs=nombres.BLENDSHAPE):
    """Nombre del target que se está esculpiendo, o None."""
    if not existe():
        return None
    try:
        i = cmds.getAttr(bs + ".inputTarget[0].sculptTargetIndex")
    except (RuntimeError, ValueError):
        return None
    if i is None or i < 0:
        return None
    for nombre, j in alias(bs).items():
        if j == i:
            return nombre
    return None


def espejar(origen, cabeza, parejas=None, bs=nombres.BLENDSHAPE):
    """Copia ``sonrisa_L`` en ``sonrisa_R`` (o al revés). Devuelve el nombre del destino."""
    destino = nombres.espejo(origen)
    if destino == origen:
        raise ErrorFaceRig("error_forma_centro", forma=origen)
    pts = malla_maya.puntos_base(cabeza)
    if parejas is None:
        parejas, _ = espejo.mapa(pts)
    indices, deltas = leer(origen, bs)
    hacia = nombres.lado_de(destino)
    i2, d2 = espejo.espejar_forma(indices, deltas, parejas, pts, hacia=hacia)
    escribir(destino, i2, d2, bs)
    return destino


def simetrizar(nombre, cabeza, desde="L", bs=nombres.BLENDSHAPE):
    pts = malla_maya.puntos_base(cabeza)
    parejas, _ = espejo.mapa(pts)
    indices, deltas = leer(nombre, bs)
    i2, d2 = espejo.simetrizar(indices, deltas, parejas, pts, desde=desde)
    escribir(nombre, i2, d2, bs)


def leer_todas(bs=nombres.BLENDSHAPE):
    return {n: leer(n, bs) for n in alias(bs)}


def automatica(nombre):
    """La forma la rehace FaceRig solo (``AUTOMATICAS``): no es trabajo del usuario."""
    return AUTOMATICAS.match(nombre) is not None


def exportar(ruta, n_vertices, bs=nombres.BLENDSHAPE):
    """Guarda en ``ruta`` las formas del usuario (sin las que FaceRig rehace solo: ``automatica``). Devuelve
    cuántas."""
    datos = {"facerig_formas": 1, "vertices": n_vertices, "formas": {}}
    for n, (indices, deltas) in leer_todas(bs).items():
        if automatica(n):  # se rehacen solas al construir (y con la autocomprobación)
            continue
        datos["formas"][n] = {"i": indices, "d": [[round(c, 6) for c in d] for d in deltas]}
    with open(ruta, "w", encoding="utf-8") as f:
        json.dump(datos, f)
    return len(datos["formas"])


def importar(ruta, n_vertices, bs=nombres.BLENDSHAPE):
    """Carga en los targets del mismo nombre las formas de un archivo exportado. Devuelve los nombres cargados. Las
    que FaceRig rehace solo (``automatica``; los archivos de antes pueden traerlas) no se cargan: no son del
    usuario y se quedan como las hizo el rig."""
    try:
        with open(ruta, encoding="utf-8") as f:
            datos = json.load(f)
    except (OSError, ValueError):
        raise ErrorFaceRig("error_archivo", ruta=ruta)
    if datos.get("vertices") != n_vertices:
        raise ErrorFaceRig("error_topologia", esperado=n_vertices, archivo=datos.get("vertices"))
    existentes = alias(bs)
    cargadas = []
    for n, f in datos.get("formas", {}).items():
        if n in existentes and not automatica(n):
            escribir(n, f["i"], [tuple(d) for d in f["d"]], bs)
            cargadas.append(n)
    return cargadas


# --- lo que sale de los pesos ----------------------------------------------------------------------

def de_los_pesos(presentes, estados=None):
    """De las formas ``presentes`` (nombres de targets), las que salen de los pesos de la cabeza (de lo que sigue a
    la mandíbula: ``formas.Zonas.mandibula``) y hay que rehacer cuando cambian: las de los labios pegajosos y los
    correctivos de la mandíbula (``formas.sale_de_los_pesos``: el cierre de más, los de la mandíbula atrás y de lado,
    y lo que solo mueve lo que no va con la mandíbula, como la garganta de ``boca_abierta_corr``) que siguen como los
    hizo FaceRig. ``estados``: ``{nombre: estado}`` de la escena; lo esculpido, importado o copiado en espejo se
    respeta."""
    estados = estados or {}
    salida = []
    for n in presentes:
        if n.startswith("pegar_labios_") and automatica(n):
            salida.append(n)
            continue
        try:
            forma, _ = formas.buscar(n)
        except KeyError:
            continue
        if estados.get(n, "partida") != "partida":
            continue
        if formas.sale_de_los_pesos(forma):
            salida.append(n)
    return salida


def guias_del_rig(datos, claves=None):
    """Las guías con las que se hizo el rig (``datos["guias"]``, guardadas al construir) como ``{clave: (x, y,
    z)}``, o None si falta alguna de ``claves`` (por defecto las de la plantilla, sin lengua ni orejas). Con el rig
    hecho son las que valen: las de la escena van pegadas a la piel deformada y se mueven con ella."""
    guardadas = datos.get("guias") or {}
    claves = list(claves) if claves is not None else plantillas.todas(False, False)
    if any(k not in guardadas for k in claves):
        return None
    return {k: tuple(v) for k, v in guardadas.items()}


def medidas_del_rig(datos, pos):
    """``plantillas.medidas`` de ``pos`` como al construir: con el hueco entre los labios si la boca está
    entreabierta (``cerrar_labios`` y los labios pegajosos lo usan)."""
    med = plantillas.medidas(pos)
    med["hueco"] = datos.get("hueco", 0.0) if datos.get("boca") == "entreabierta" else 0.0
    return med


def dientes(mallas, cabeza, D):
    """Los dientes vistos de frente (``formas.Dientes``) para que las formas de la boca no los atraviesen, o None si
    no hay dientes. Usa los dientes en reposo aunque el rig esté en una pose."""
    puntos = []
    for clave in ("dientes_sup", "dientes_inf"):
        if mallas.get(clave) and malla_maya.es_malla(mallas[clave]):
            puntos.extend(malla_maya.puntos_base(mallas[clave], om.MSpace.kWorld))
    if not puntos:
        return None
    return formas.Dientes(puntos, D, malla_maya.vertices_interiores(cabeza))


def _iguales(a, b, tolerancia=IGUAL):
    """Dos formas ``(indices, deltas)`` mueven lo mismo (a menos de ``tolerancia`` en cada vértice)."""
    da, db = dict(zip(*a)), dict(zip(*b))
    cero = (0.0, 0.0, 0.0)
    return all(math.dist(da.get(i, cero), db.get(i, cero)) <= tolerancia for i in set(da) | set(db))


def rehacer_de_pesos(cabeza, mapa, tabla, datos=None, bs=nombres.BLENDSHAPE):
    """Vuelve a hacer, como al construir, las formas que salen de los pesos (``de_los_pesos``) con los de ``tabla``
    (``{influencia: [peso por vértice]}``, los del skin ahora), las guías con las que se hizo el rig y ``mapa`` (el
    ``zonas.Mapa`` de la cabeza en reposo, o None) y los dientes de sus mallas (``dientes``: los correctivos de la
    mandíbula atrás y de lado los usan). ``datos``: los de la escena (si no, se leen con los nombres de hoy de las
    piezas, ``deteccion_maya.resolver``: unos dientes renombrados después de construir siguen siendo los dientes; sin
    ellos los correctivos de la mandíbula saldrían otros). Escribe solo las que cambian y devuelve sus nombres. Sin las
    guías del rig no rehace nada (con otras saldrían otras formas)."""
    if not existe():
        return []
    if datos is None:
        from facerig import deteccion_maya
        datos = deteccion_maya.resolver(escena.leer())
    hacer = de_los_pesos(alias(bs), datos.get("formas"))
    pos = guias_del_rig(datos)
    if not hacer or pos is None:
        return []
    med = medidas_del_rig(datos, pos)
    puntos = malla_maya.puntos_base(cabeza)
    normales = malla_maya.normales_base(cabeza)
    en_zonas = formas.Zonas(zonas.Lados(puntos, pos, med, mapa), tabla)
    # los de construir: sin ellos, los correctivos de la mandíbula atrás y de lado suponen unos (y saldrían otros)
    con_dientes = dientes(datos.get("mallas") or {}, cabeza, med["D"])
    cambiadas = []
    for n in hacer:
        if n.startswith("pegar_labios_"):
            nueva = formas.pegar_labios(puntos, pos, med, int(n.rsplit("_", 1)[1]), zonas=en_zonas)
        else:  # correctivos de la mandíbula
            nueva = formas.generar(n, puntos, pos, normales, med, con_dientes, en_zonas)
        if not _iguales(nueva, leer(n, bs)):
            escribir(n, nueva[0], nueva[1], bs)
            cambiadas.append(n)
    return cambiadas
