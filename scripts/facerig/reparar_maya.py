"""Arreglos de «Preparar» que cambian la malla de la cabeza o mueven los ojos (parte de Maya).

La geometría se calcula en ``reparar`` (sin Maya); aquí se lee la malla, se vuelve a escribir y se
mueven las piezas. Antes de cambiar una malla se guarda una copia oculta en ``nombres.ORIGINALES``.
"""

from maya import cmds

from facerig import deteccion_maya, i18n, labios as labios_, malla_maya, reparar
from facerig.errores import ErrorFaceRig

# altura a la que «Arreglar» deja una cabeza de escala rara (cm)
ALTURA = 30.0


def _base(cabeza):
    """Sin historial y con las transformaciones congeladas (los puntos del objeto = los del mundo)."""
    t = malla_maya.transform_de(cabeza)
    if malla_maya.tiene_historial(t):
        cmds.delete(t, constructionHistory=True)
    if not malla_maya.congelada(t):
        malla_maya.soltar_animacion(t)
        cmds.makeIdentity(t, apply=True, translate=True, rotate=True, scale=True, normal=0)
    return t


def agujeros(cabeza, ojos=None, y_dientes=None):
    """Quita las caras sobrantes, tapa los agujeros pequeños, separa los vértices pellizcados y quita las
    arrugas y las solapas. Devuelve (quitadas, tapados, separados, arrugas, solapas)."""
    t = _base(cabeza)
    m = malla_maya.leer(t)
    hecho = reparar.arreglar_agujeros(m, ojos, y_dientes=y_dientes)
    if any(hecho):
        malla_maya.escribir(t, m)
    return hecho


def simetria(cabeza, lado=1.0):
    """Conserva la mitad del lado ``lado`` (1 = izquierda del personaje, +X) y la refleja."""
    t = _base(cabeza)
    malla_maya.escribir(t, reparar.simetrizar(malla_maya.leer(t), lado))


def normales(cabeza, desplegar=True):
    """Desbloquea y suaviza las normales; si hay arrugas (caras dobladas, que se quedan duras) y
    ``desplegar``, las quita."""
    malla_maya.suavizar_normales(cabeza)
    if not desplegar:
        return
    t = _base(cabeza)
    m = malla_maya.leer(t)
    if reparar.pliegues(m):
        reparar.desplegar(m)
        malla_maya.escribir(t, m)


_CANALES = [a + e for a in ("translate", "rotate", "scale") for e in ("", "X", "Y", "Z")]


def _movida(t):
    """¿Mueve algo que no es una curva de animación (una restricción, una expresión...) la posición, el giro o la
    escala de ``t``? Eso no se puede congelar (``malla_maya.soltar_animacion`` da error)."""
    for canal in _CANALES:
        for fuente in cmds.listConnections(t + "." + canal, source=True, destination=False) or []:
            if not cmds.nodeType(fuente).startswith("animCurve"):
                return True
    return False


def _con_skin(t):
    forma = malla_maya.forma_de(t)
    return bool(forma and cmds.ls(cmds.listHistory(forma, pruneDagObjects=True) or [], type="skinCluster"))


def escala(piezas, altura=ALTURA):
    """Escala desde el origen las piezas (la primera, la cabeza) para que la cabeza mida ``altura``, y con ellas
    lo que se ve pegado a la cabeza sin ser una pieza (pestañas, cejas, pelo, córneas, restos...), para que no se
    quede atrás: de eso se guarda antes una copia (``malla_maya.respaldo``) y se avisa de qué es. Lo pegado que
    mueve otra cosa (una restricción, un skin...) no se toca, y se avisa. Cada malla se escala una vez, aunque sea
    dos piezas o cuelgue de otra que se escala. Si una pieza está conectada, da error antes de tocar nada.
    Devuelve el factor."""
    (_, y0, _), (_, y1, _) = malla_maya.caja(piezas[0])
    f = altura / max(y1 - y0, 1e-6)
    propias = []
    for p in piezas:
        if malla_maya.es_malla(p):
            largo = cmds.ls(malla_maya.transform_de(p), long=True)[0]
            if largo not in propias:
                propias.append(largo)
    extras, atadas = [], []
    for e in deteccion_maya.cerca_de(piezas[0], 1.2, excluir=propias):
        (atadas if _movida(e) or _con_skin(e) else extras).append(e)
    todas = propias + extras
    escalar = [t for t in todas if not any(t.startswith(otra + "|") for otra in todas)]  # si no, va con la de encima
    for t in escalar:  # antes de tocar nada: que no se quede la cabeza escalada y lo demás no
        if t in propias and _movida(t):
            raise ErrorFaceRig("error_pieza_conectada", nombre=t.split("|")[-1])
    for e in extras:
        malla_maya.respaldo(e)
    for t in escalar:
        malla_maya.soltar_animacion(t)
        cmds.scale(f, f, f, t, pivot=(0, 0, 0), relative=True)
        cmds.makeIdentity(t, apply=True, translate=True, rotate=True, scale=True, normal=0)
        cmds.xform(t, worldSpace=True, pivots=(0, 0, 0))
    if extras:
        cmds.warning("FaceRig: " + i18n.t("aviso_escala_extras", n=len(extras),
                                          mallas=", ".join(e.split("|")[-1] for e in extras)))
    if atadas:
        cmds.warning("FaceRig: " + i18n.t("aviso_escala_atadas", n=len(atadas),
                                          mallas=", ".join(e.split("|")[-1] for e in atadas)))
    return f


def centrar(piezas, transformacion):
    """Lleva las piezas (la primera, la cabeza) con la transformación rígida ``transformacion`` (``(R, t)`` del mundo,
    ``p' = R·p + t``: ``reparar.transformacion_centrar``), que deja la cabeza centrada en X = 0 y recta sin cambiar su
    forma, y con ellas lo que se ve pegado a la cabeza sin ser una pieza (como ``escala``: de eso se guarda antes una
    copia y se avisa; lo que mueve otra cosa no se toca, y se avisa). Todo queda congelado y con el pivote en el
    origen. Si una pieza está conectada, o si junto a la cabeza hay algo mucho más grande que ella que no se mueve
    con ella (``reparar.grandes_junto_a``: un cuerpo aparte se quedaría atrás) y la cabeza se mueve tanto que se
    notaría (``reparar.SEPARACION_MAXIMA``), da error antes de tocar nada."""
    R, t = transformacion
    # la transformación en el convenio de Maya (filas: p' = p · A)
    A = [R[0][0], R[1][0], R[2][0], 0.0, R[0][1], R[1][1], R[2][1], 0.0, R[0][2], R[1][2], R[2][2], 0.0,
         t[0], t[1], t[2], 1.0]
    propias = []
    for p in piezas:
        if malla_maya.es_malla(p):
            largo = cmds.ls(malla_maya.transform_de(p), long=True)[0]
            if largo not in propias:
                propias.append(largo)
    extras, atadas = [], []
    for e in deteccion_maya.cerca_de(piezas[0], reparar.JUNTO_A_LA_CABEZA, excluir=propias):
        (atadas if _movida(e) or _con_skin(e) else extras).append(e)
    todas = propias + extras
    mover = [n for n in todas if not any(n.startswith(otra + "|") for otra in todas)]  # si no, va con la de encima
    for n in mover:  # antes de tocar nada: que no se quede la cabeza movida y lo demás no
        if n in propias and _movida(n):
            raise ErrorFaceRig("error_pieza_conectada", nombre=n.split("|")[-1])
    # un cuerpo aparte (o un decorado) junto a la cabeza no se mueve con ella: se quedaría atrás, separado
    cajas = {}
    for clave, (caja, _) in deteccion_maya.Candidatas().info.items():
        n = cmds.ls(clave, long=True)[0]
        n = cmds.ls(malla_maya.transform_de(n), long=True)[0] if cmds.nodeType(n) == "mesh" else n
        if n not in propias and not any(n.startswith(p + "|") for p in propias):  # lo de dentro va con ella
            cajas[n] = caja
    caja_cabeza = malla_maya.caja(piezas[0])
    grandes = reparar.grandes_junto_a(caja_cabeza, cajas)
    if grandes and reparar.lo_que_se_mueve(caja_cabeza, transformacion) >= \
            reparar.SEPARACION_MAXIMA * (caja_cabeza[1][0] - caja_cabeza[0][0]):  # si se mueve tan poco, no se nota
        raise ErrorFaceRig("error_centrar_grandes", mallas=", ".join(g.split("|")[-1] for g in grandes))
    for e in extras:
        malla_maya.respaldo(e)
    for n in mover:
        malla_maya.soltar_animacion(n)
        M = cmds.xform(n, query=True, worldSpace=True, matrix=True)
        cmds.xform(n, worldSpace=True, matrix=[sum(M[4 * i + k] * A[4 * k + j] for k in range(4))
                                               for i in range(4) for j in range(4)])
        cmds.makeIdentity(n, apply=True, translate=True, rotate=True, scale=True, normal=0)
        cmds.xform(n, worldSpace=True, pivots=(0, 0, 0))
    if extras:
        cmds.warning("FaceRig: " + i18n.t("aviso_centrar_extras", n=len(extras),
                                          mallas=", ".join(e.split("|")[-1] for e in extras)))
    if atadas:
        cmds.warning("FaceRig: " + i18n.t("aviso_centrar_atadas", n=len(atadas),
                                          mallas=", ".join(e.split("|")[-1] for e in atadas)))


def _con_el_ojo(nombre, partes=()):
    """Los transforms (ruta larga) que se mueven con el ojo ``nombre``: el suyo y los de sus ``partes`` (córneas,
    iris...), sin los que cuelgan de otro de ellos (van con él)."""
    todas = []
    for n in [nombre] + list(partes):
        largo = cmds.ls(malla_maya.transform_de(n), long=True)[0]
        if largo not in todas:
            todas.append(largo)
    return [t for t in todas if not any(t.startswith(otra + "|") for otra in todas)]


def _mover_ojo(nombre, antes, despues, partes=()):
    """Lleva el ojo ``nombre`` de ``antes`` a ``despues`` (``(centro, radio)``): escalado desde su centro y movido, y
    sus ``partes`` con él, igual (si no, el iris o la córnea se quedarían fuera del ojo). De cada una se guarda antes
    una copia (``malla_maya.respaldo``). El ojo queda con el pivote en su centro; las partes, con el suyo donde iba."""
    (c0, r0), (c1, r1) = antes, despues
    f = r1 / max(r0, 1e-9)
    ojo = cmds.ls(malla_maya.transform_de(nombre), long=True)[0]
    for t in _con_el_ojo(nombre, partes):
        malla_maya.respaldo(t)
        p = c0 if t == ojo else cmds.xform(t, query=True, worldSpace=True, rotatePivot=True)
        malla_maya.soltar_animacion(t)
        cmds.xform(t, worldSpace=True, pivots=c0)
        if abs(f - 1.0) > 1e-6:
            cmds.scale(f, f, f, t, pivot=c0, relative=True)
        cmds.move(c1[0] - c0[0], c1[1] - c0[1], c1[2] - c0[2], t, relative=True, worldSpace=True)
        cmds.makeIdentity(t, apply=True, translate=True, rotate=True, scale=True, normal=0)
        cmds.xform(t, worldSpace=True, pivots=[c1[k] + f * (p[k] - c0[k]) for k in range(3)])


def ojos(cabeza, mallas_ojos, partes=None):
    """Ojos en espejo, sin atravesar los párpados, y el párpado cerrado por dentro hasta el ojo.

    ``mallas_ojos`` es ``{lado: malla}`` y ``partes``, ``{lado: [mallas]}``: las partes de cada ojo (córneas, iris...),
    que se mueven con él. Si algo de eso está conectado (una restricción...), da error antes de mover nada. Devuelve
    ``{lado: (centro, radio)}`` de los ojos ya movidos.
    """
    partes = partes or {}
    for lado, nombre in sorted(mallas_ojos.items()):  # antes de tocar nada: que no se quede un ojo movido y otro no
        for t in _con_el_ojo(nombre, partes.get(lado, ())):
            if _movida(t):
                raise ErrorFaceRig("error_pieza_conectada", nombre=t.split("|")[-1])
    t = _base(cabeza)
    actuales = {lado: malla_maya.centro_y_radio(n) for lado, n in mallas_ojos.items()}
    m = malla_maya.leer(t)
    viejas = [i for i, e in enumerate(m.etiquetas) if e == reparar.CUENCA]
    if viejas:  # se rehacen con los ojos en su sitio nuevo
        m.quitar_caras(viejas)
    nuevos = reparar.ajuste_ojos(malla_maya.puntos_piel(m), actuales)
    for lado, nombre in mallas_ojos.items():
        _mover_ojo(nombre, actuales[lado], nuevos[lado], partes.get(lado, ()))
    _, ciclos, indices = reparar.reconocer(m, nuevos)
    hechas = 0
    for lado, (c, r) in sorted(nuevos.items()):
        if lado in indices:
            # el ojo de verdad (con sus partes, ya movido): por los lados el borde se pega a la esclera, no a la córnea
            pts = malla_maya.puntos(mallas_ojos[lado])
            for parte in partes.get(lado, ()):
                if malla_maya.es_malla(parte):
                    pts += malla_maya.puntos(parte)
            reparar.pegar_parpado(m, ciclos[indices[lado]], c, r, perfil=reparar.perfil_ojo(pts, c))
            reparar.cuenca(m, ciclos[indices[lado]], c, r)
            hechas += 1
    if hechas or viejas:
        malla_maya.escribir(t, m)
    return nuevos


def abrir_ojos(cabeza, ojos):
    """Quita la piel que tapa los ojos (``reparar.abrir_ojos``). ``ojos``: ``{lado: (centro, radio)}``.
    Devuelve ``{lado: caras quitadas}``."""
    t = _base(cabeza)
    m = malla_maya.leer(t)
    hechas = reparar.abrir_ojos(m, ojos or {})
    if hechas:
        malla_maya.escribir(t, m)
    return hechas


def interior(cabeza, ojos=None, y_dientes=None, guardado=None):
    """Las caras de dentro que han perdido su conjunto (al duplicar o exportar la cabeza): las que se guardaron
    en la escena si la malla es la misma (``guardado``, lo que devolvió la vez anterior) o, si no, las que se
    reconocen por su forma (``reparar.reconocer_interior``). Solo cambia los conjuntos, no la malla.

    Devuelve lo que hay que guardar en la escena: la firma de la malla (vértices y caras), con qué se buscó y las
    caras de cada etiqueta (en rangos)."""
    m = malla_maya.leer_mundo(cabeza)
    firma = [len(m.puntos), len(m.caras)]
    guardado = guardado or {}
    antes = list(m.etiquetas)
    misma = guardado.get("firma") == firma
    buscar = False
    for etiqueta in (reparar.BOCA, reparar.CUENCA):
        if etiqueta in m.etiquetas:
            continue
        caras = reparar.de_rangos(guardado.get(etiqueta)) if misma else []
        if caras and max(caras) < len(m.caras):
            for f in caras:
                m.etiquetas[f] = etiqueta
        elif not misma or guardado.get("y_dientes") != y_dientes or guardado.get("ojos") != len(ojos or {}):
            buscar = True  # no se ha buscado aún con lo que hay ahora (o la malla ha cambiado)
    if buscar:
        y_boca = y_dientes if y_dientes is not None else labios_.boca_abierta(m, ojos)
        reparar.reconocer_interior(m, ojos, y_boca)
    if m.etiquetas != antes:
        malla_maya.escribir_etiquetas(cabeza, m)
    salida = {"firma": firma, "y_dientes": y_dientes, "ojos": len(ojos or {})}
    for etiqueta in (reparar.BOCA, reparar.CUENCA):
        salida[etiqueta] = reparar.rangos(i for i, e in enumerate(m.etiquetas) if e == etiqueta)
    return salida


def labios(cabeza, pos=None, ojos=None, y_dientes=None):
    """Separa los labios unidos por la línea de la boca: la de las guías ``pos`` (las de los labios y las
    comisuras; con dientes, solo si caen entre los labios y a su altura), o la que se ve en la malla cerca del hueco
    entre los incisivos (``y_dientes``). Antes mira si la boca ya tiene interior (un saco o una cavidad que ha
    perdido su conjunto): entonces la boca ya tiene su borde. Devuelve cuántos vértices cortó; 0 si la boca ya
    tenía su borde."""
    t = _base(cabeza)
    m = malla_maya.leer(t)
    y_boca = y_dientes if y_dientes is not None else labios_.boca_abierta(m, ojos)
    if reparar.reconocer_interior(m, ojos, y_boca):
        malla_maya.escribir_etiquetas(t, m)
    _, _, indices = reparar.reconocer(m, ojos, y_dientes)
    if "boca" in indices:
        return 0
    hecho = labios_.separar_labios(m, pos, ojos, y_dientes)
    if not hecho:
        raise ErrorFaceRig("error_sin_labios")
    malla_maya.escribir(t, m)
    return hecho


def boca(cabeza, interiores=(), ojos=None, y_dientes=None):
    """Interior de la boca cosido al borde de los labios. ``interiores``: dientes y lengua (si hay);
    ``y_dientes``: el hueco entre los incisivos, para coser al mismo borde que reconoce la auditoría."""
    t = _base(cabeza)
    m = malla_maya.leer(t)
    viejas = [i for i, e in enumerate(m.etiquetas) if e == reparar.BOCA]
    if viejas:
        m.quitar_caras(viejas)
    rasgos, ciclos, indices = reparar.reconocer(m, ojos, y_dientes)
    if "boca" not in indices:
        raise ErrorFaceRig("error_sin_boca")
    labios = rasgos["boca"]
    y_boca = (labios["arriba"][1] + labios["abajo"][1]) / 2.0
    if ojos:
        y_ojo = sum(c[1] for c, _ in ojos.values()) / len(ojos)
    else:
        (_, y0, _), (_, y1, _) = m.caja()
        y_ojo = y_boca + 0.21 * (y1 - y0)
    dentro = None
    for pieza in interiores:
        if not malla_maya.es_malla(pieza):
            continue
        a, b = malla_maya.caja(pieza)
        dentro = (a, b) if dentro is None else (tuple(map(min, dentro[0], a)), tuple(map(max, dentro[1], b)))
    reparar.saco_boca(m, ciclos[indices["boca"]], max(y_ojo - y_boca, 1e-3), dentro)
    malla_maya.escribir(t, m)


def uv(cabeza):
    """Separa las UV compartidas por varios vértices o abanicos (sin mover ninguna). Devuelve cuántas."""
    m = malla_maya.leer(cabeza)
    nuevas = reparar.separar_uv(m)
    if nuevas:
        malla_maya.escribir_uv(cabeza, m)
    return nuevas
