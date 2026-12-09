"""Guías en la escena: crearlas, colocarlas, espejo en vivo, pegarlas a la piel, leerlas."""

import math

import maya.api.OpenMaya as om
from maya import cmds

from facerig import comprobaciones, labios, malla_maya, nombres, plantillas
from facerig.errores import ErrorFaceRig

COLOR_GUIA = (1.0, 0.55, 0.15)
COLOR_ESPEJO = (0.55, 0.55, 0.55)
# guías que se dibujan en la piel de delante si su sitio queda tapado (el borde del párpado, por dentro)
A_LA_VISTA = ("parpado_sup", "parpado_inf")
TAPADA = 0.02       # en D: más detrás de la piel de delante que esto, la guía se dibuja en la piel
# rayos de lado para la oreja: paso y zona alrededor del ojo, en D
PASO_LATERAL = 0.02
PASO_LATERAL_MIN = 0.002    # en tamaños de la cabeza: el paso nunca es menor (con una D muy pequeña, por una boca mal)
LATERAL_ABAJO, LATERAL_ARRIBA = 1.3, 0.7
# rayos de frente alrededor del ojo para ver su abertura: n × n en ±1,5 radios
N_ABERTURA = 61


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
    if cabeza:
        a_la_vista(cabeza, pos, med["D"])
    if espejo:
        activar_espejo(True, con_lengua)
    if pegar and cabeza:
        pegar_a_piel(cabeza, True, con_lengua)
    return grupo


def a_la_vista(cabeza, pos, D):
    """Las guías de ``A_LA_VISTA`` cuyo sitio queda tapado por la piel de delante (el borde del párpado de arriba,
    por dentro del párpado) se dibujan en esa piel, para que se vean y se puedan elegir: la bola y el pivote (donde
    sale el manipulador) se adelantan hasta la piel que se ve de frente en su X, Y; la guía (su translate, lo que usa
    el rig) se queda en su sitio. Pegada a la piel, lo que se desliza por la piel es la bola, y la guía la sigue a la
    misma distancia por detrás. Devuelve ``{clave: adelanto}``."""
    salida = {}
    for base in A_LA_VISTA:
        clave = nombres.con_lado("L", base)
        p = pos.get(clave)
        if p is None or not cmds.objExists(nodo(clave)):
            continue
        piel = malla_maya.rayo_frontal(cabeza, p[0], p[1])
        if piel is None or piel[2] - p[2] <= TAPADA * D:
            continue
        dz = piel[2] - p[2]
        for c in (clave, nombres.espejo(clave)):
            g = nodo(c)
            if not cmds.objExists(g):
                continue
            for forma in cmds.listRelatives(g, shapes=True, fullPath=True) or []:
                cmds.move(0.0, 0.0, dz, forma + ".cv[*]", relative=True, objectSpace=True)
            cmds.xform(g, objectSpace=True, rotatePivot=(0.0, 0.0, dz), scalePivot=(0.0, 0.0, dz))
        salida[clave] = dz
    return salida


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

class _Rayos(object):
    """Rayos contra una malla en el mundo (con su rejilla de aceleración); ``sin``: caras que no cuentan."""

    def __init__(self, nombre, sin=()):
        self.fn = om.MFnMesh(malla_maya.dag(malla_maya.forma_de(nombre)))
        self.acc = self.fn.autoUniformGridParams()
        self.sin = set(sin)

    def cortes(self, origen, direccion):
        """Puntos ``(x, y, z)`` donde el rayo corta la malla, del más cercano al más lejano. (Se copian enseguida:
        los puntos de Maya apuntan a la lista de cortes, que se libera al salir.)"""
        h = self.fn.allIntersections(om.MFloatPoint(*origen), om.MFloatVector(*direccion), om.MSpace.kWorld, 1e9,
                                     False, accelParams=self.acc, sortHits=True)
        if not h:
            return []
        return [(p.x, p.y, p.z) for p, cara in zip(h[0], h[2]) if cara not in self.sin]


def rejilla_lateral(cabeza, y0, y1, z0, z1, paso):
    """Rayos desde +X hacia -X en una rejilla de Y, Z (``plantillas.buscar_oreja``): para cada fila y columna, las X
    de los cortes con la piel de fuera hacia dentro (sin lo que FaceRig añade por dentro)."""
    rayos = _Rayos(cabeza, malla_maya.caras_interiores(cabeza))
    (x0, _, _), (x1, _, _) = malla_maya.caja(cabeza)
    fuera = x1 + 0.1 * (x1 - x0)
    ys = [y0 + i * paso for i in range(int((y1 - y0) / paso) + 1)]
    zs = [z0 + j * paso for j in range(int((z1 - z0) / paso) + 1)]
    igual = 1e-4 * paso
    filas = []
    for y in ys:
        fila = []
        for z in zs:
            xs = []
            for p in rayos.cortes((fuera, y, z), (-1.0, 0.0, 0.0)):
                if not xs or xs[-1] - p[0] > igual:  # el mismo corte dos veces (el rayo pasa por una arista)
                    xs.append(p[0])
            fila.append(xs)
        filas.append(fila)
    return {"y": ys, "z": zs, "x": filas}


def rejilla_ojo(cabeza, ojo, centro, radio, n=N_ABERTURA):
    """Rayos de frente alrededor del ojo (``plantillas.abertura_ojo``): en una rejilla de n × n en ±1,5 radios, si
    el ojo se ve antes que la piel (sin lo que FaceRig añade por dentro) y la Z de la piel. Con el ojo derecho, la
    rejilla sale en espejo (como si fuera el izquierdo)."""
    piel = _Rayos(cabeza, malla_maya.caras_interiores(cabeza))
    globo = _Rayos(ojo)
    delante = max(malla_maya.caja(cabeza)[1][2], malla_maya.caja(ojo)[1][2]) + radio
    cx, cy, _ = centro
    xs = [cx - 1.5 * radio + 3.0 * radio * j / (n - 1) for j in range(n)]
    ys = [cy - 1.5 * radio + 3.0 * radio * i / (n - 1) for i in range(n)]
    visible, z_piel = [], []
    for y in ys:
        fv, fz = [], []
        for x in xs:
            g = globo.cortes((x, y, delante), (0.0, 0.0, -1.0))
            h = piel.cortes((x, y, delante), (0.0, 0.0, -1.0))
            zh = h[0][2] if h else None
            fv.append(bool(g) and (zh is None or g[0][2] > zh))
            fz.append(zh)
        visible.append(fv)
        z_piel.append(fz)
    if cx < 0:
        xs = [-x for x in reversed(xs)]
        visible = [list(reversed(f)) for f in visible]
        z_piel = [list(reversed(f)) for f in z_piel]
    return {"x": xs, "y": ys, "visible": visible, "z_piel": z_piel}


def perfiles_ceja(cabeza, ojo, radio, D, z_min, y_base=None):
    """La piel que se ve de frente en la columna de cada guía de la ceja izquierda, para ``plantillas.arco_ceja``:
    ``{nombre: [(y, z)]}`` con las Y de ``plantillas.PERFIL_CEJA`` (en D desde ``y_base``; sin ella, desde el centro
    del ojo ``ojo``, de radio ``radio``), de abajo arriba. Z None donde no se ve piel (sin lo que FaceRig añade por
    dentro) o queda por detrás de ``z_min``."""
    rayos = _Rayos(cabeza, malla_maya.caras_interiores(cabeza))
    delante = malla_maya.caja(cabeza)[1][2] + radio
    desde, hasta, paso = plantillas.PERFIL_CEJA
    n = int(round((hasta - desde) / paso)) + 1
    base = ojo[1] if y_base is None else y_base
    salida = {}
    for nombre, x in plantillas.x_cejas(ojo, radio):
        perfil = []
        for i in range(n):
            y = base + (desde + paso * i) * D
            cortes = rayos.cortes((x, y, delante), (0.0, 0.0, -1.0))
            z = cortes[0][2] if cortes else None
            perfil.append((y, z if z is not None and z >= z_min else None))
        salida[nombre] = perfil
    return salida


def lados_ojos(ojos):
    """``{lado: (malla, centro, radio)}`` de las mallas de los ojos (``[(malla, centro, radio)]``): con dos distintas,
    el izquierdo del personaje es el de más X (con la cabeza fuera de X = 0 pueden quedar las dos al mismo lado); con
    una, por el lado de X = 0 en que queda."""
    if len(ojos) == 2 and ojos[0][0] != ojos[1][0]:
        a, b = sorted(ojos, key=lambda o: -o[1][0])
        return {"L": a, "R": b}
    return {"L" if centro[0] >= 0 else "R": (m, centro, radio) for m, centro, radio in ojos}


def eje_cabeza(ojos, caja):
    """La X del eje de la propia cabeza: el punto medio de los dos ojos o, sin ellos, el centro de su caja."""
    if "L" in ojos and "R" in ojos:
        return (ojos["L"][0][0] + ojos["R"][0][0]) / 2.0
    return (caja[0][0] + caja[1][0]) / 2.0


def _mover_x(cosa, dx):
    """``cosa`` (puntos, listas y diccionarios de puntos) movida ``dx`` en X."""
    if isinstance(cosa, dict):
        return {k: _mover_x(v, dx) for k, v in cosa.items()}
    if isinstance(cosa, (list, tuple)):
        if len(cosa) == 3 and all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in cosa):
            return (cosa[0] + dx, cosa[1], cosa[2])
        return [_mover_x(v, dx) for v in cosa]
    return cosa


def reconocer_bordes(bucles, caja, ojos, puntos, y_dientes):
    """``comprobaciones.reconocer_bordes`` respecto al eje de la propia cabeza (``eje_cabeza``) si no está en X = 0
    (``comprobaciones.CENTRADA_X``): si no, con la cabeza movida, los bordes del centro (la boca, el cuello) y el lado
    de cada párpado salen respecto a X = 0 del mundo, y un párpado puede tomarse por la boca."""
    eje = eje_cabeza(ojos, caja)
    if abs(eje) < comprobaciones.CENTRADA_X * max(caja[1][0] - caja[0][0], 1e-6):
        return comprobaciones.reconocer_bordes(bucles, caja, ojos, puntos, y_dientes)
    bordes = comprobaciones.reconocer_bordes(_mover_x(bucles, -eje), _mover_x(caja, -eje), _mover_x(ojos, -eje),
                                             _mover_x(puntos, -eje) if puntos is not None else None, y_dientes)
    indices = bordes.pop("indices")
    bordes = _mover_x(bordes, eje)
    bordes["indices"] = indices
    return bordes


def rasgos(mallas):
    """Rasgos de la malla para ``plantillas.estimar``."""
    cabeza = mallas["cabeza"]
    c = malla_maya.caja(cabeza)
    ojos, mallas_ojo = {}, {}
    vistos = []
    for clave in ("ojo_L", "ojo_R"):
        m = mallas.get(clave)
        if m and cmds.objExists(m):
            vistos.append((m,) + tuple(malla_maya.centro_y_radio(m)))
    for lado, (m, centro, radio) in lados_ojos(vistos).items():
        ojos[lado] = (centro, radio)
        mallas_ojo[lado] = m
    puntos = malla_maya.puntos(cabeza)
    y_dientes = malla_maya.y_dientes(mallas, ojos)
    bucles = malla_maya.bucles_borde(cabeza)
    bordes = reconocer_bordes(bucles, c, ojos, puntos, y_dientes)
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
        salida["lengua_puntos"] = malla_maya.puntos(lengua)
    D = max(y_ojo - y_boca, 1e-3)
    menton = plantillas.buscar_menton(puntos, y_boca, D)
    if menton:
        salida["menton"] = menton
        # sin el cuello largo ni los hombros, que harían la cabeza más ancha de lo que es
        recortada = plantillas.caja_cabeza(puntos, menton[1] - 0.35 * D)
        if recortada:
            salida["caja"] = c = recortada
    # ojo izquierdo (o el derecho en espejo): su abertura vista de frente, para la plantilla y los párpados
    lado = "L" if "L" in ojos else ("R" if "R" in ojos else None)
    if lado:
        centro, r = ojos[lado]
        abertura = plantillas.abertura_ojo(rejilla_ojo(cabeza, mallas_ojo[lado], centro, r))
        if abertura:
            salida["abertura"] = abertura
            ojo_l = (abs(centro[0]), centro[1], centro[2])
            if "L" not in parpados or not plantillas.parpados_cuadran(parpados["L"], abertura, r):
                # el bucle elegido no es el borde que se ve (o no hay): el borde de la abertura
                salida["parpados"]["L"] = plantillas.parpados_de_abertura(abertura, ojo_l)
                salida["parpados_de_abertura"] = True
    # cejas: la piel que se ve de frente en la columna de cada guía de la ceja (plantillas.arco_ceja), desde el
    # párpado de arriba si queda por debajo del ojo (plantillas.base_perfil_ceja)
    (x0, y0, z0), (x1, y1, z1) = c
    ojo_l, r_l = plantillas.ojo_izquierdo(ojos, c)
    salida["perfiles_ceja"] = perfiles_ceja(cabeza, ojo_l, r_l, D, (z0 + z1) / 2.0,
                                            plantillas.base_perfil_ceja(ojo_l, salida["parpados"].get("L")))
    # orejas vistas de lado, detrás de los ojos (delante, párpados, nariz y labios también cortan dos veces); sin
    # mallas de ojos, detrás de donde los pone plantillas.estimar
    centro, r = (ojos.get("L") or ojos["R"]) if ojos else plantillas.ojo_de_caja(c)
    z_ojo = centro[2] - r
    # el paso va en D, pero con una D absurda (una boca mal reconocida) la rejilla no puede crecer sin fin
    paso = max(PASO_LATERAL * D, PASO_LATERAL_MIN * max(x1 - x0, y1 - y0, z1 - z0))
    lateral = rejilla_lateral(cabeza, y_ojo - LATERAL_ABAJO * D, y_ojo + LATERAL_ARRIBA * D,
                              (z0 + z1) / 2.0 - 0.5 * (z1 - z0), z_ojo, paso)
    oreja = plantillas.buscar_oreja(lateral, D, x_min=0.25 * (x1 - x0), z_max=z_ojo)
    if oreja:
        salida["oreja"] = oreja
    return salida, bordes


def estimar(mallas, plantilla, medidos=None):
    """Posiciones de todas las guías, con las de piel proyectadas sobre la cabeza desde delante. ``medidos``: lo que
    devuelve ``rasgos(mallas)``, si ya se ha medido (para no volver a lanzar los rayos)."""
    r, bordes = medidos or rasgos(mallas)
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


def sugerencia(medidos, pos):
    """La plantilla que parece la cabeza (``plantillas.sugerir_plantilla``) con los rasgos medidos y la D de las
    guías ``pos`` (con la boca ya colocada). None sin ojo o sin abertura."""
    r, _ = medidos
    ojos = r.get("ojos") or {}
    ojo = ojos.get("L") or ojos.get("R")
    abertura = r.get("abertura")
    if not ojo or not abertura:
        return None
    return plantillas.sugerir_plantilla(ojo[1], abertura["ancho"], plantillas.medidas(pos)["D"])


def distancia(a, b):
    return math.sqrt(sum((a[i] - b[i]) ** 2 for i in range(3)))
