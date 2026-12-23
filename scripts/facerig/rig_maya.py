"""Construir y desmontar el rig facial en Maya.

Orden de deformación en la cabeza: blendShape (formas) y después skinCluster (joints).
Todos los nodos auxiliares se llaman ``frn_*`` para poder borrarlos al desmontar.
"""

import contextlib
import json
import math
import re

import maya.api.OpenMaya as om
import maya.api.OpenMayaAnim as oma
from maya import cmds

import array
import hashlib

import facerig
from facerig import accesorios as reglas_accesorios
from facerig import (autocomprobar as autocomprobar_, controles, deshacer_maya, deteccion, escena, formas, formas_maya,
                     guias_maya, i18n, malla_maya, nombres, pesos, pesos_pintados, plantillas, reparar, zonas)
from facerig.errores import ErrorFaceRig

PIEL = "facerig_piel_GRP"
SEGUIR = {"cabeza": "facerig_sigue_cabeza_GRP", "mandibula": "facerig_sigue_mandibula_GRP",
          "medio": "facerig_sigue_medio_GRP", "lengua": "facerig_sigue_lengua_GRP"}
LENGUA_GRP = "frn_lengua_GRP"


# --- utilidades ------------------------------------------------------------------------------------

# Maya 2027 cambia multDoubleLinear y addDoubleLinear por multDL y addDL (avisa si se usan los viejos).
_NUEVOS = {"multDoubleLinear": "multDL", "addDoubleLinear": "addDL"}
_tipos = {}


def _tipo(tipo):
    if tipo not in _tipos:
        nuevo = _NUEVOS.get(tipo)
        _tipos[tipo] = nuevo if nuevo and nuevo in (cmds.allNodeTypes() or []) else tipo
    return _tipos[tipo]


def _crear(tipo, nombre):
    return cmds.createNode(_tipo(tipo), name=nombre)


def _nodo(tipo, nombre):
    return _crear(tipo, "frn_" + nombre)


def _joint(nombre, posicion, padre, radio):
    j = cmds.createNode("joint", name=nombre, parent=padre)
    cmds.xform(j, worldSpace=True, translation=posicion)
    cmds.setAttr(j + ".radius", radio)
    return j


def _cadena_lengua(pos, padre, radio):
    """Los joints de la lengua con control, de la raíz hacia la punta (en ``controles.LENGUA_TRAMOS``), y uno más
    en la punta, sin control, al que apunta el último (así el último control dobla el último tramo, en vez de girar
    la punta sobre sí misma). Orientados a lo largo: Z hacia la punta, Y hacia arriba y X de lado (su control sube y
    baja la punta en X, la lleva de lado en Y y la gira sobre sí misma en Z, también con la lengua inclinada).
    Cuelgan de ``LENGUA_GRP``, dentro de ``padre`` (la mandíbula) y en un punto de la lengua
    (``controles.LENGUA_GIRA_EN``): al abrir la boca, la parte de atrás gira alrededor de él menos de lo que gira la
    mandíbula (``_lengua_al_abrir``). Devuelve los joints con control; el de la punta cuelga del último."""
    a, b = pos["C_lengua_raiz"], pos["C_lengua_punta"]

    def en(t):
        return tuple(a[k] + (b[k] - a[k]) * t for k in range(3))

    grupo = cmds.createNode("transform", name=LENGUA_GRP, parent=padre)
    cmds.xform(grupo, worldSpace=True, translation=en(controles.LENGUA_GIRA_EN))
    cadena = []
    for i, t in enumerate(controles.LENGUA_TRAMOS):
        cadena.append(_joint("C_lengua{:02d}_jnt".format(i + 1), en(t), cadena[-1] if cadena else grupo, radio))
    fin = _joint(cadena[-1].replace("_jnt", "Fin_jnt"), en(1.0), cadena[-1], radio * 0.7)
    if math.dist(a, b) > 1e-6:
        cmds.joint(cadena[0], edit=True, orientJoint="zyx", secondaryAxisOrient="yup", children=True,
                   zeroScaleOrient=True)
        cmds.setAttr(fin + ".jointOrient", 0.0, 0.0, 0.0)  # la punta, como el anterior
    return cadena


def _lengua_al_abrir(jm, lengua_j):
    """Al abrir la boca, la parte de atrás de la lengua gira solo ``controles.LENGUA_SIGUE`` de lo que gira la
    mandíbula: su grupo (``LENGUA_GRP``, en la mandíbula) vuelve a girar el resto, al revés, alrededor de
    ``controles.LENGUA_GIRA_EN``. Girando toda, la parte de atrás de la lengua subía hacia el paladar. Lo de delante
    de ese punto sigue a la mandíbula del todo: el joint que está en él deshace ese giro (en su orientación, por
    fuera de lo que gira su control) y su control también (un grupo entre su desfase y él), así que la punta se queda
    detrás de los dientes de abajo como en reposo y los controles siguen sobre sus joints."""
    vuelta = _nodo("multDoubleLinear", "lengua_abrir_mdl")
    cmds.connectAttr(jm + ".rotateX", vuelta + ".input1")
    cmds.setAttr(vuelta + ".input2", controles.LENGUA_SIGUE - 1.0)
    cmds.connectAttr(vuelta + ".output", LENGUA_GRP + ".rotateX")
    if controles.LENGUA_GIRA_EN not in controles.LENGUA_TRAMOS:
        return
    k = controles.LENGUA_TRAMOS.index(controles.LENGUA_GIRA_EN)
    # la cadena es recta en reposo: el joint tiene la orientación de su padre (jointOrient 0) y su X, de lado, es la
    # del grupo (o la contraria, si la lengua mira hacia atrás)
    x_joint = cmds.xform(lengua_j[k], q=True, worldSpace=True, matrix=True)[:3]
    x_grupo = cmds.xform(LENGUA_GRP, q=True, worldSpace=True, matrix=True)[:3]
    signo = 1.0 if sum(a * b for a, b in zip(x_joint, x_grupo)) >= 0.0 else -1.0
    deshace = _nodo("multDoubleLinear", "lengua_abrir_delante_mdl")
    cmds.connectAttr(jm + ".rotateX", deshace + ".input1")
    cmds.setAttr(deshace + ".input2", signo * (1.0 - controles.LENGUA_SIGUE))
    cmds.connectAttr(deshace + ".output", lengua_j[k] + ".jointOrientX")
    ctrl = "C_lengua{:02d}_CTRL".format(k + 1)
    if cmds.objExists(ctrl):
        padre = cmds.listRelatives(ctrl, parent=True)[0]
        g = cmds.createNode("transform", name=ctrl + "_ABRE", parent=padre)
        cmds.parent(ctrl, g, relative=True)
        cmds.connectAttr(deshace + ".output", g + ".rotateX")


def _etiquetar(j):
    """Lado y nombre del joint, para que el espejo de pesos empareje L con R."""
    corto = j.split("|")[-1]
    lado = {"L_": 1, "R_": 2}.get(corto[:2], 0)
    cmds.setAttr(j + ".side", lado)
    cmds.setAttr(j + ".type", 18)  # otro
    base = corto[2:] if corto[:2] in ("L_", "R_", "C_") else corto
    cmds.setAttr(j + ".otherType", base.replace("_jnt", ""), type="string")


def _color(nodo, rgb):
    for forma in cmds.listRelatives(nodo, shapes=True, fullPath=True) or []:
        cmds.setAttr(forma + ".overrideEnabled", 1)
        cmds.setAttr(forma + ".overrideRGBColors", 1)
        cmds.setAttr(forma + ".overrideColorRGB", *rgb)


def _una_curva(nombre, pts, grado, cerrada):
    if cerrada:
        c = cmds.circle(name=nombre, normal=(0, 0, 1), radius=1.0, sections=8, constructionHistory=False)[0]
        forma = cmds.listRelatives(c, shapes=True, fullPath=True)[0]
        for i, p in enumerate(pts):
            cmds.xform("{}.cv[{}]".format(forma, i), objectSpace=True, translation=p)
        return c
    return cmds.curve(name=nombre, degree=grado, point=pts)


def _curva(nombre, tipo, ancho, alto, flechas=(), grosor=None):
    """El control con todas sus curvas (forma, marcas y flechas) como formas de un mismo transform."""
    partes = controles.formas_control(tipo, ancho, alto, flechas)
    c = _una_curva(nombre, *partes[0])
    for pts, grado, cerrada in partes[1:]:
        extra = _una_curva(nombre + "_tmp", pts, grado, cerrada)
        forma = cmds.listRelatives(extra, shapes=True, fullPath=True)[0]
        cmds.parent(forma, c, shape=True, relative=True)
        cmds.delete(extra)
    for i, forma in enumerate(cmds.listRelatives(c, shapes=True, fullPath=True) or []):
        forma = cmds.rename(forma, "{}Shape{}".format(nombre, i + 1 if i else ""))
        _dibujo(forma, grosor)
    return c


def _dibujo(forma, grosor):
    """Línea más gruesa y siempre delante de la malla (si la versión de Maya lo tiene)."""
    if grosor and cmds.attributeQuery("lineWidth", node=forma, exists=True):
        cmds.setAttr(forma + ".lineWidth", grosor)
    if cmds.attributeQuery("alwaysDrawOnTop", node=forma, exists=True):
        cmds.setAttr(forma + ".alwaysDrawOnTop", 1)


def _interruptor_detalle(detalles, cabeza="C_cabeza_CTRL", atributo="detalle", nombre_bonito="Detalle"):
    """Atributo «detalle» (o «retoque») en el control de la cabeza: enseña u oculta esos controles finos."""
    if not detalles or not cmds.objExists(cabeza):
        return
    if not cmds.attributeQuery(atributo, node=cabeza, exists=True):
        cmds.addAttr(cabeza, longName=atributo, niceName=nombre_bonito, attributeType="bool", defaultValue=True)
        cmds.setAttr(cabeza + "." + atributo, channelBox=True)
    for c in detalles:
        for forma in cmds.listRelatives(c, shapes=True, fullPath=True) or []:
            cmds.connectAttr(cabeza + "." + atributo, forma + ".visibility", force=True)


def _bloquear(nodo, canales):
    for canal in canales:
        cmds.setAttr("{}.{}".format(nodo, canal), lock=True, keyable=False, channelBox=False)


def construido():
    return cmds.objExists(nombres.GRUPO)


# --- construcción ----------------------------------------------------------------------------------

def construir(datos, tamano_controles=1.0, respaldo=None):
    """Construye el rig con las guías actuales. ``datos`` es el proyecto de ``escena.leer()``."""
    if construido():
        raise ErrorFaceRig("error_ya_construido")
    mallas = datos["mallas"]
    cabeza = mallas.get("cabeza")
    if not malla_maya.es_malla(cabeza):
        raise ErrorFaceRig("error_sin_cabeza")
    if not malla_maya.congelada(cabeza):
        raise ErrorFaceRig("error_no_congelada", malla=cabeza)
    modulos = list(datos["modulos"])
    ojos_ok = all(malla_maya.es_malla(mallas.get(k)) for k in ("ojo_L", "ojo_R"))
    if "ojos" in modulos and not ojos_ok:
        modulos.remove("ojos")
    if "lengua" in modulos and not malla_maya.es_malla(mallas.get("lengua")):  # sin lengua, ni joints ni controles
        modulos.remove("lengua")
    con_lengua = "lengua" in modulos
    con_orejas = "orejas" in modulos
    pos = guias_maya.leer(con_lengua, con_orejas)
    med = plantillas.medidas(pos)
    med["hueco"] = datos.get("hueco", 0.0) if datos.get("boca") == "entreabierta" else 0.0
    med["y_arriba"] = malla_maya.caja(cabeza)[1][1]
    D = med["D"]
    retoque = controles.puntos_retoque(pos, modulos) if "retoque" in modulos else []

    cmds.undoInfo(openChunk=True, chunkName="facerig_construir")
    try:
        puntos = malla_maya.puntos(cabeza, om.MSpace.kObject)
        normales = malla_maya.normales(cabeza)
        grupo = cmds.createNode("transform", name=nombres.GRUPO)
        rig = cmds.createNode("transform", name=nombres.GRUPO_RIG, parent=grupo)
        ctrls = cmds.createNode("transform", name=nombres.GRUPO_CONTROLES, parent=grupo)

        # joints
        radio = 0.05 * D
        jc = _joint(pesos.CABEZA, pos["C_cuello"], rig, radio)
        piv = pos["L_mandibula"]
        jm = None
        if "mandibula" in modulos:
            jm = _joint(pesos.MANDIBULA, (0.0, piv[1], piv[2]), jc, radio)
            _joint("C_menton_jnt", pos["C_menton"], jm, radio * 0.6)
        ojos_j = {}
        if "ojos" in modulos:
            for lado in nombres.LADOS:
                e = pos[nombres.con_lado(lado, "ojo")]
                ojos_j[lado] = _joint(nombres.joint(lado, "ojo"), e, jc, radio)
                for cual in ("sup", "inf"):
                    j = _joint(pesos.parpado(lado, cual), e, jc, radio * 0.7)
                    _joint(j.replace("_jnt", "Fin_jnt"), pos[nombres.con_lado(lado, "parpado_" + cual)], j,
                           radio * 0.4)
        lengua_j = _cadena_lengua(pos, jm or jc, radio * 0.6) if con_lengua else []
        orejas_j = {}
        if con_orejas:
            for lado in nombres.LADOS:
                raiz, punta = pos[nombres.con_lado(lado, "oreja")], pos[nombres.con_lado(lado, "oreja_punta")]
                medio = tuple((raiz[k] + punta[k]) / 2.0 for k in range(3))
                j1 = _joint(pesos.oreja(lado, 1), raiz, jc, radio * 0.7)
                j2 = _joint(pesos.oreja(lado, 2), medio, j1, radio * 0.6)
                _joint(pesos.oreja(lado, 3), punta, j2, radio * 0.4)
                orejas_j[lado] = (j1, j2)
        retoque_j = {}
        for lado, sitio, p_, _, con in retoque:
            padre = {"cabeza": jc, "mandibula": jm or jc}.get(con)
            if padre is None:  # comisura: a medias entre la cabeza y la mandíbula
                padre = cmds.createNode("transform", name="frn_{}_retoque_{}_medio".format(lado, sitio), parent=rig)
                # en el sitio del joint: así gira a medias alrededor de él (en el origen giraría alrededor del
                # origen del mundo y el joint se iría de su sitio, más cuanto más lejos esté la cabeza)
                cmds.xform(padre, worldSpace=True, translation=p_)
                cmds.parentConstraint([jc] + ([jm] if jm else []), padre, maintainOffset=True,
                                      name="frn_{}_retoque_{}_pc".format(lado, sitio))
            retoque_j[(lado, sitio)] = _joint(controles.joint_retoque(lado, sitio), p_, padre, radio * 0.35)
        for j in cmds.listRelatives(rig, allDescendents=True, type="joint", fullPath=True) or []:
            _etiquetar(j)
        cmds.setAttr(rig + ".visibility", 0)

        # zonas por la piel y pesos (las formas los usan: de qué labio es cada vértice, qué va con la mandíbula)
        lados = zonas_cabeza(mallas, cabeza, puntos, pos, med)
        tabla = pesos.calcular(puntos, pos, con_parpados=bool(ojos_j), con_mandibula=bool(jm),
                               con_orejas=bool(orejas_j), retoque=retoque, lados=lados)
        if respaldo and respaldo.get("pesos"):  # lo que ya tenía (pintado) se queda, también para las formas
            tabla = _pesos_del_respaldo(respaldo, tabla, mallas, cabeza, puntos, pos, med)
        # lo que sigue de verdad a la mandíbula (con la capa de retoque, más que su peso: pesos.mandibula_efectiva)
        en_zonas = formas.Zonas(lados, tabla)

        # formas (antes que el skin)
        lista = formas.lista(modulos, cerrar_labios=med["hueco"] > 0)
        bs = formas_maya.crear(cabeza)
        estados = {}
        dientes = dientes_para_formas(mallas, cabeza, D)
        hechas = {}  # las formas tal como van al blendShape (los correctivos de combinación salen de ellas)
        mascara_comb = None
        for nombre in lista:
            pareja = formas.combinacion(nombre)
            if pareja and all(x in hechas for x in pareja):
                if mascara_comb is None:
                    mascara_comb = formas.mascara_combinacion(puntos, pos, med, en_zonas)
                indices, deltas = formas.solapar(hechas[pareja[0]], hechas[pareja[1]], mascara=mascara_comb)
            else:
                indices, deltas = formas.generar(nombre, puntos, pos, normales, med, dientes, en_zonas)
            if respaldo and nombre in respaldo.get("formas", {}):
                indices, deltas = respaldo["formas"][nombre]["i"], [tuple(d) for d in respaldo["formas"][nombre]["d"]]
                estados[nombre] = respaldo.get("estados", {}).get(nombre, "esculpida")
            else:
                estados[nombre] = "partida"
            hechas[nombre] = (indices, deltas)
            formas_maya.anadir(cabeza, nombre, indices, deltas, bs)
        if "cartoon" in modulos:  # la piel de alrededor del ojo crece con él (tamano_ojo; no se esculpe)
            for lado in ojos_j:
                indices, deltas = pesos.tamano_ojo(puntos, pos, lado)
                formas_maya.anadir(cabeza, _TAMANO_OJO.format(lado), indices, deltas, bs)
        if lados.mapa is not None:  # la rendija del ojo cerrado: vacías, las rellena la autocomprobación
            for lado in ojos_j:
                if lado in lados.mapa.ojos:
                    for cual in ("sup", "inf"):
                        formas_maya.anadir(cabeza, _RENDIJA.format(cual, lado), [], [], bs)
        for lado in ojos_j:  # el párpado sale por encima de la córnea al cerrarse (vacías si el ojo es una esfera)
            for cual, (indices, deltas) in _empujes_cornea(mallas, datos.get("partes") or {}, puntos, pos, tabla,
                                                           lado).items():
                formas_maya.anadir(cabeza, _CORNEA.format(cual, lado), indices, deltas, bs)
        pegajosos = controles.con_labios_pegajosos(modulos)
        if pegajosos:  # franjas de labios pegajosos (las mueve la mandíbula, no se esculpen)
            for banda in range(1, formas.N_PEGAR + 1):
                indices, deltas = formas.pegar_labios(puntos, pos, med, banda, zonas=en_zonas)
                formas_maya.anadir(cabeza, formas.nombre_pegar(banda), indices, deltas, bs)

        # skin de la cabeza
        influencias = [pesos.CABEZA]
        if jm:
            influencias.append(pesos.MANDIBULA)
        if ojos_j:
            for lado in nombres.LADOS:
                influencias.extend((pesos.parpado(lado, "sup"), pesos.parpado(lado, "inf")))
        if orejas_j:
            for lado in nombres.LADOS:
                influencias.extend((pesos.oreja(lado, 1), pesos.oreja(lado, 2)))
        influencias.extend(controles.joint_retoque(r[0], r[1]) for r in retoque)
        skin = cmds.skinCluster(influencias, malla_maya.transform_de(cabeza), name=nombres.SKIN, toSelectedBones=True,
                                maximumInfluences=4, normalizeWeights=1, bindMethod=0, obeyMaxInfluences=False)[0]
        poner_pesos(skin, cabeza, tabla)

        # skin del resto de mallas (y de sus partes: córnea, iris, encías... con el joint de su pieza)
        partes = datos.get("partes") or {}
        _skin_dientes(mallas, jc, jm, med)
        for parte in partes.get("dientes_sup", []):
            _skin_parte(parte, jc)
        for parte in partes.get("dientes_inf", []):
            _skin_parte(parte, jm or jc)
        for lado in nombres.LADOS:
            if lado in ojos_j:
                if "cartoon" in modulos:  # antes del skin del ojo
                    _formas_pupila(lado, mallas.get("ojo_" + lado), pos[nombres.con_lado(lado, "ojo")])
                _skin_fijo(mallas.get("ojo_" + lado), ojos_j[lado])
                for parte in partes.get("ojo_" + lado, []):
                    _skin_parte(parte, ojos_j[lado])
        lengua_m = mallas.get("lengua")
        if malla_maya.es_malla(lengua_m):
            if lengua_j:
                s = cmds.skinCluster(lengua_j, malla_maya.transform_de(lengua_m), toSelectedBones=True,
                                     name="frn_lengua_skin", maximumInfluences=2)[0]
                lp = malla_maya.puntos(lengua_m)
                fin = cmds.listRelatives(lengua_j[-1], children=True, type="joint") or []  # la punta, sin peso
                cad = pesos.pesos_cadena(lp, [cmds.xform(j, q=True, ws=True, t=True) for j in lengua_j],
                                         punta=cmds.xform(fin[0], q=True, ws=True, t=True) if fin else None)
                poner_pesos(s, lengua_m, {j: cad[i] for i, j in enumerate(lengua_j)})
            else:
                _skin_fijo(lengua_m, jm or jc)
        # accesorios (pelo, cejas, pestañas...): su skin, con los pesos de la piel más cercana, y las formas de la
        # cabeza (las de la rendija, vacías: se rehacen al comprobar)
        medidos = {Y_BOCA: med["y_boca"]}  # con las guías de ahora, las del rig
        unidos, buscados = _skin_accesorios(datos, cabeza, tabla, influencias, medidos)
        formas_accesorios(cabeza, unidos, medidos)

        # controles
        definidos = controles.definir(pos, med, modulos, cerrar_labios=med["hueco"] > 0)
        pin = _pin_piel(cabeza, ctrls) if "piel" in modulos else None
        creados = _crear_controles(definidos, ctrls, jc, jm, lengua_j, tamano_controles, pin)
        cmds.parentConstraint("C_cabeza_CTRL", rig, maintainOffset=True, name="frn_rig_pc")
        union = mallas.get("union")
        if union and cmds.objExists(union):
            cmds.parentConstraint(union, nombres.desfase("C_cabeza_CTRL"), maintainOffset=True, name="frn_union_pc")

        # conexiones
        if jm:
            _conectar_mandibula(jm, D)
        if ojos_j:
            for lado in nombres.LADOS:
                _conectar_ojo(lado, ojos_j[lado], jc, pos, _cierres_formas(lado, lados.mapa, pos, bs))
            accesorios_en_arco(unidos)  # las pestañas, como la piel de los párpados
        for i, j in enumerate(lengua_j):
            cmds.connectAttr("C_lengua{:02d}_CTRL.rotate".format(i + 1), j + ".rotate")
        if lengua_j and jm:
            _lengua_al_abrir(jm, lengua_j)
        for lado, (j1, j2) in orejas_j.items():
            cmds.connectAttr(nombres.control(lado, "oreja") + ".rotate", j1 + ".rotate")
            cmds.connectAttr(nombres.control(lado, "oreja_punta") + ".rotate", j2 + ".rotate")
        for (lado, sitio), j in retoque_j.items():
            _conectar_retoque(controles.nombre_retoque(lado, sitio), j, controles.UNIDAD_RETOQUE * D)
        _espacio_mirada(ctrls)
        if "cartoon" in modulos:
            for lado in ojos_j:
                _conectar_pupila_y_tamano(lado, ojos_j[lado])
            _estirar(mallas, jc, pos, med, partes, accesorios=unidos)
        suelta = formas.apertura_suelta(pos, med) if jm and cmds.objExists("C_mandibula_CTRL") else None
        if "cartoon" in modulos:
            _exageracion()
        conductores_ = controles.conductores(lista)
        reacciones_ = controles.reacciones(lista)
        for forma_ in [f for f in lista if f in conductores_ or f in reacciones_]:
            lista_c = [c for c in conductores_.get(forma_, []) if cmds.objExists(c[0])]
            lista_c += [r for r in (_reaccion(forma_, k, r) for k, r in enumerate(reacciones_.get(forma_, [])))
                        if r is not None]
            _conectar_forma(bs, forma_, lista_c, suelta if forma_ == "cerrar_labios" else None)
        for forma_ in lista:  # correctivos de combinación: el peso de una por el de la otra
            pareja = formas.combinacion(forma_)
            if pareja:
                _conectar_combinacion(bs, forma_, pareja)
        if pegajosos:
            _conectar_pegajosos(bs)
        _mapas_arrugas(bs, lista)
        _carne(cabeza, puntos, pos, med)

        _crear_conjuntos(definidos)
        guias_maya.mostrar(False)
        estado = escena.leer()
        estado.update({"construido": True, "formas": estados, "modulos": modulos, "version_rig": facerig.__version__})
        if buscados is not None:  # buscados ahora: quedan apuntados (y se ven en el panel)
            _guardar_accesorios(estado, buscados)
        escena.escribir(estado)
    finally:
        cmds.undoInfo(closeChunk=True)
    cmds.select(clear=True)
    return {"joints": len(cmds.listRelatives(rig, allDescendents=True, type="joint") or []),
            "formas": len(lista), "controles": len(creados)}


def _normalizar(tabla, n):
    for i in range(n):
        total = sum(v[i] for v in tabla.values())
        if total > 1e-9:
            for v in tabla.values():
                v[i] /= total


def pesos_iniciales(mallas, cabeza, puntos, pos, med, influencias):
    """Los pesos por regiones que calcula construir (``pesos.calcular``) sobre ``puntos`` (la cabeza en reposo, en el
    orden de la malla) con las guías ``pos`` y sus medidas ``med`` (con el hueco de la boca), para un skin con esas
    ``influencias``: los párpados, la mandíbula, las orejas y los retoques que el rig tiene."""
    influencias = set(influencias)
    retoque = [r for r in controles.puntos_retoque(pos) if controles.joint_retoque(r[0], r[1]) in influencias]
    lados = zonas_cabeza(mallas, cabeza, puntos, pos, med)
    return pesos.calcular(puntos, pos, con_parpados=pesos.parpado("L", "sup") in influencias,
                          con_mandibula=pesos.MANDIBULA in influencias, con_orejas=pesos.oreja("L", 1) in influencias,
                          retoque=retoque, lados=lados)


def _pesos_del_respaldo(respaldo, tabla, mallas, cabeza, puntos, pos, med):
    """Los pesos con los que se construye cuando se guardaron los de antes al quitar el rig (``respaldo_actual``):
    ``tabla`` son los iniciales con las guías de ahora (``pos``, ``med``). Si el rig de antes se hizo con otras guías
    (o con otra boca, u otras influencias: otros módulos), lo guardado va encima de los iniciales de ahora como lo que
    se apartaba de los iniciales con las guías de antes (``pesos_iniciales``, con esta versión;
    ``pesos_pintados.sobre_otras_guias``): mover una guía cambia sus pesos como al construir de cero, y lo pintado se
    queda. Con las mismas guías, boca e influencias (Volver a guías y Construir sin tocar nada), o sin saber las guías
    de antes, mandan los guardados tal cual, como siempre."""
    n = len(puntos)
    guardados = {inf: v for inf, v in respaldo["pesos"].items() if len(v) == n}
    viejas = respaldo.get("guias")
    hueco = respaldo.get("hueco", med["hueco"])
    if guardados and viejas:
        viejas = {k: tuple(v) for k, v in viejas.items()}
        iguales = (set(guardados) == set(tabla) and abs(hueco - med["hueco"]) <= 1e-9 * med["D"]
                   and pesos_pintados.mismas_guias(viejas, pos, list(pos), 1e-6 * med["D"]))
        if not iguales:
            try:
                viejos = pesos_iniciales(mallas, cabeza, puntos, viejas,
                                         dict(plantillas.medidas(viejas), hueco=hueco), guardados)
            except KeyError:  # le faltan guías: no se sabe qué era lo inicial
                viejos = None
            if viejos is not None and set(viejos) == set(guardados):
                return pesos_pintados.sobre_otras_guias(guardados, viejos, tabla)[0]
    for inf, valores in guardados.items():  # los que ya tenía (pintados) mandan, también para las formas
        if inf in tabla:
            tabla[inf] = valores
    _normalizar(tabla, n)
    return tabla


def _skin_y_malla(skin, malla):
    """``(MFnSkinCluster, ruta de la malla, sus vértices como componente, cuántos)``."""
    sel = om.MSelectionList()
    sel.add(skin)
    fn = oma.MFnSkinCluster(sel.getDependNode(0))
    d = malla_maya.dag(malla_maya.forma_de(malla))
    n = om.MFnMesh(d).numVertices
    comp = om.MFnSingleIndexedComponent()
    obj = comp.create(om.MFn.kMeshVertComponent)
    comp.addElements(list(range(n)))
    return fn, d, obj, n


def poner_pesos(skin, malla, tabla):
    """Escribe ``{influencia: [peso por vértice]}`` de golpe con MFnSkinCluster. Con el plugin de FaceRig cargado
    entra en la cola de deshacer (``deshacer_maya.hacer``): Ctrl+Z devuelve los pesos de antes."""
    fn, d, obj, n = _skin_y_malla(skin, malla)
    nombres_inf = [p.partialPathName() for p in fn.influenceObjects()]
    indices = om.MIntArray()
    for p in fn.influenceObjects():
        indices.append(fn.indexForInfluenceObject(p))
    valores = om.MDoubleArray()
    columnas = [tabla.get(nombre) for nombre in nombres_inf]
    for i in range(n):
        for col in columnas:
            valores.append(col[i] if col is not None else 0.0)
    if not deshacer_maya.se_graba():
        fn.setWeights(d, obj, indices, valores, False)
        return
    viejos = fn.getWeights(d, obj, indices)

    def escribir(lista):  # el skin y la malla por su nombre: Maya deshace y rehace en orden, con los de entonces
        f, dd, o, _ = _skin_y_malla(skin, malla)
        f.setWeights(dd, o, indices, lista, False)

    deshacer_maya.hacer(lambda: escribir(valores), lambda: escribir(viejos))


def leer_pesos(skin, malla):
    fn, d, obj, n = _skin_y_malla(skin, malla)
    valores, num = fn.getWeights(d, obj)
    nombres_inf = [p.partialPathName() for p in fn.influenceObjects()]
    return {nombre: [valores[i * num + k] for i in range(n)] for k, nombre in enumerate(nombres_inf)}


def firma_pesos(skin, malla):
    """Una firma de todos los pesos de ``skin`` en ``malla``: cambia si cambia alguno (para saber, sin guardarlos, si
    son los mismos que antes; ``api.Controlador._resincronizar``)."""
    fn, d, obj, _ = _skin_y_malla(skin, malla)
    valores, num = fn.getWeights(d, obj)
    return hash((num, tuple(valores)))


def ojos_de(mallas):
    """``{"L": (centro, radio), ...}`` de las mallas de los ojos que haya."""
    ojos = {}
    for clave in ("ojo_L", "ojo_R"):
        m = mallas.get(clave)
        if malla_maya.es_malla(m):
            centro, radio = malla_maya.centro_y_radio(m)
            ojos["L" if centro[0] >= 0 else "R"] = (centro, radio)
    return ojos


def zonas_cabeza(mallas, cabeza, puntos, pos, med):
    """``zonas.Lados`` de la cabeza (con su mapa por la piel) sobre ``puntos`` (los de reposo, en el orden
    de la malla). La boca es el borde a la altura de los dientes, como al revisar la cabeza. Si algo falla al
    medir, se queda con la línea de la boca sacada de las guías."""
    try:
        m = malla_maya.leer(cabeza, con_uv=False)
        m.puntos = [tuple(p) for p in puntos]
        ojos = ojos_de(mallas)
        mapa = zonas.Mapa(m, ojos, malla_maya.y_dientes(mallas, ojos, reposo=True))
    except Exception:  # noqa: BLE001 - sin mapa, los pesos siguen siendo los de siempre
        mapa = None
    return zonas.Lados(puntos, pos, med, mapa)


def mapa_cabeza(mallas, cabeza):
    """``zonas.Mapa`` de la cabeza en reposo (la malla de antes de las formas y el skin, en el mundo): con el
    rig puesto, los labios en reposo están juntos (cerrar_labios) y no se distinguiría cuál es el de arriba.
    La boca es el borde a la altura de los dientes en reposo, como al revisar la cabeza."""
    m = malla_maya.leer(cabeza, con_uv=False)
    m.puntos = [tuple(p) for p in malla_maya.puntos_base(cabeza, om.MSpace.kWorld)]
    ojos = ojos_de(mallas)
    return zonas.Mapa(m, ojos, malla_maya.y_dientes(mallas, ojos, reposo=True))


def _puntos_mundo(cabeza):
    fn = om.MFnMesh(malla_maya.dag(malla_maya.forma_de(cabeza)))
    return [(p.x, p.y, p.z) for p in fn.getPoints(om.MSpace.kWorld)]


def posar_y_leer(cabeza, valores):
    """Puntos de la cabeza (mundo) con esos valores en los controles; después los deja como estaban. Sin entrar en
    la cola de deshacer (``deshacer_maya.sin_grabar``): Ctrl+Z no enseña la cara a medias en las poses de medir."""
    antes = {}
    with deshacer_maya.sin_grabar():
        try:
            for attr, v in valores.items():
                if cmds.objExists(attr) and cmds.getAttr(attr, settable=True):
                    antes[attr] = cmds.getAttr(attr)
                    cmds.setAttr(attr, v)
            return _puntos_mundo(cabeza)
        finally:
            for attr, v in antes.items():
                cmds.setAttr(attr, v)


# nodos del párpado cuyo valor sale del recorrido (el ángulo entre las guías de los párpados)
_DEL_RECORRIDO = ("angulo_md.input2X", "angulo_md.input2Y", "manual_mdl.input2", "inf_0_mdl.input2",
                  "inf_1_mdl.input2", "apretar_3_mdl.input2", "apretar_4_mdl.input2", "exceso_pma.input1D[2]")


def recorrido_parpado(lado):
    nodo = "frn_{}_parpado_angulo_md".format(lado)
    return cmds.getAttr(nodo + ".input2X") if cmds.objExists(nodo) else None


# nodos del tope del cierre que cuentan el giro del párpado de abajo en grados del de arriba (las escenas de
# antes no tienen: los dos párpados giran lo mismo al cerrar)
_REPARTO = ("inf_reparto_mdl", "altura_reparto_mdl")


def con_reparto(lado):
    """Si el rig de ese ojo gira cada párpado por su cuenta al cerrar (``cambiar_reparto_parpado``)."""
    return all(cmds.objExists("frn_{}_parpado_{}".format(lado, n)) for n in _REPARTO)


def recorrido_inf_parpado(lado):
    """Lo que gira el párpado de abajo con el ojo cerrado solo con él (la altura del cierre a 1), o None."""
    nodo = "frn_{}_parpado_angulo_md".format(lado)
    return -cmds.getAttr(nodo + ".input2Y") if cmds.objExists(nodo) else None


def cambiar_reparto_parpado(lado, sup, inf):
    """Cada párpado gira por su cuenta al cerrar: ``sup`` grados el de arriba con el ojo cerrado solo con él
    (y lo que depende del recorrido, como ``cambiar_recorrido_parpado``) e ``inf`` el de abajo. El tope del
    cierre cuenta el de abajo en grados del de arriba (lo que cierra el ojo cada grado suyo) y le devuelve lo
    que sobra en grados suyos. Nada en un rig sin reparto (``con_reparto``)."""
    if not con_reparto(lado) or sup <= 0 or inf <= 0:
        return
    cambiar_recorrido_parpado(lado, sup)
    p = "frn_{}_parpado_".format(lado)
    cmds.setAttr(p + "angulo_md.input2Y", -inf)
    cmds.setAttr(p + "inf_reparto_mdl.input2", float(sup) / inf)
    cmds.setAttr(p + "altura_reparto_mdl.input2", float(inf) / sup)


def cambiar_recorrido_parpado(lado, nuevo):
    """Cambia el giro del párpado al cerrar (y lo que depende de él) a ``nuevo`` grados."""
    viejo = recorrido_parpado(lado)
    if not viejo:
        return
    k = nuevo / viejo
    for attr in _DEL_RECORRIDO:
        plug = "frn_{}_parpado_{}".format(lado, attr)
        if cmds.objExists(plug.split(".")[0]):
            cmds.setAttr(plug, cmds.getAttr(plug) * k)


def autocomprobar(cabeza, mapa, pos, med, corregir=True, vueltas=3):
    """Pone la cara en las poses de prueba (``autocomprobar.POSES``), mide y, con ``corregir``, corrige lo
    que puede y vuelve a medir; al final, también con ``corregir``, rehace lo que sale de los pesos con los de
    ahora (``formas_maya.rehacer_de_pesos``) y las formas de la rendija de los ojos cerrados
    (``_rellenar_rendijas``). Con ``corregir``, antes de nada, la piel que va en arco sale de los pesos de ahora
    (``arco_con_los_pesos``). Al final, siempre, vuelve a medir lo que cierran el ojo las formas para el tope del
    cierre (``_ajustar_cierres``). Devuelve ``(medidas, corregido)`` (ver ``autocomprobar``)."""
    corregido = {"a_cabeza": [], "a_mandibula": [], "parpados": {}}
    medidas = None
    if corregir:  # los pesos pueden estar pintados: la piel que va en arco, con los de ahora
        arco_con_los_pesos()
    rendijas = _rendijas() if corregir else []
    for nombre in rendijas:  # se miden sin ellas y se vuelven a hacer al final
        formas_maya.escribir(nombre, [], [])
    for vuelta in range(vueltas + 1):
        reposo = _puntos_mundo(cabeza)
        poses = {nombre: posar_y_leer(cabeza, valores) for nombre, valores in autocomprobar_.POSES}
        medidas = autocomprobar_.medir(reposo, poses, mapa, pos, med)
        c = autocomprobar_.correcciones(medidas)
        # cada párpado por su cuenta donde el rig lo deja; si no, el cierre a la altura de siempre: en las escenas
        # de antes y cuando un párpado solo no llega ni de lejos (``autocomprobar._repartir``), para que no se quede
        # sin corregir lo que sí se puede (``cambiar_recorrido_parpado`` cambia los dos giros en la misma proporción)
        c["reparto"] = {lado: f for lado, f in c["reparto"].items() if con_reparto(lado)}
        c["parpados"] = {lado: f for lado, f in c["parpados"].items() if lado not in c["reparto"]}
        if not corregir or vuelta == vueltas or not autocomprobar_.hay_que_corregir(c):
            break
        a_cabeza, a_mandibula = [], []  # solo los vértices que cambian de verdad
        if (c["a_cabeza"] or c["a_mandibula"]) and cmds.objExists(nombres.SKIN):
            tabla = leer_pesos(nombres.SKIN, cabeza)
            a_cabeza, a_mandibula = autocomprobar_.corregir_pesos(tabla, c["a_cabeza"], c["a_mandibula"])
            if a_cabeza or a_mandibula:
                poner_pesos(nombres.SKIN, cabeza, tabla)
        for lado, falta in c["parpados"].items():
            viejo = recorrido_parpado(lado)
            if viejo:
                cambiar_recorrido_parpado(lado, max(viejo + falta, 5.0))
        for lado, faltas in c["reparto"].items():
            altura = cmds.getAttr(nombres.control(lado, "parpado") + ".altura_cierre")  # la de la pose del parpadeo
            cambiar_reparto_parpado(lado, *autocomprobar_.recorridos_parpado(
                recorrido_parpado(lado), recorrido_inf_parpado(lado), *(faltas + (altura,))))
        corregido["a_cabeza"].extend(a_cabeza)
        corregido["a_mandibula"].extend(a_mandibula)
        for lado, falta in c["parpados"].items():
            corregido["parpados"][lado] = corregido["parpados"].get(lado, 0.0) + falta
        for lado, faltas in c["reparto"].items():
            corregido["parpados"][lado] = corregido["parpados"].get(lado, 0.0) + max(faltas, key=abs)
        if not (a_cabeza or a_mandibula or c["parpados"] or c["reparto"]):
            break  # no se ha podido cambiar nada: volver a medir daría lo mismo
    if corregir and cmds.objExists(nombres.SKIN):
        # lo que sale de los pesos (labios pegajosos, correctivos de la mandíbula) se rehace con los de ahora, que
        # han podido cambiar al corregir los labios (o al pintarlos); si cambia algo, se vuelve a medir
        if formas_maya.rehacer_de_pesos(cabeza, mapa, leer_pesos(nombres.SKIN, cabeza)):
            reposo = _puntos_mundo(cabeza)
            poses = {nombre: posar_y_leer(cabeza, valores) for nombre, valores in autocomprobar_.POSES}
            medidas = autocomprobar_.medir(reposo, poses, mapa, pos, med)
    if rendijas and mapa is not None:
        # cada forma con el ojo cerrado a la altura de siempre y solo con su párpado (si están esas poses)
        cerrados = poses["parpadeo"]
        if "parpadeo_sup" in poses and "parpadeo_inf" in poses:
            cerrados = {"sup": [poses["parpadeo"], poses["parpadeo_sup"]],
                        "inf": [poses["parpadeo"], poses["parpadeo_inf"]]}
        if _rellenar_rendijas(mapa, pos, cerrados, rendijas):
            for nombre, valores in autocomprobar_.POSES:
                if nombre.startswith("parpadeo"):
                    poses[nombre] = posar_y_leer(cabeza, valores)
            medidas = autocomprobar_.medir(reposo, poses, mapa, pos, med)
    # lo que cierran las formas, con el ojo cerrado como queda (el giro de los párpados y las formas de la rendija,
    # ya corregidos): el parpadeo solo no lo usa
    _ajustar_cierres(mapa, pos, cabeza)
    return medidas, corregido


_RENDIJA = "rendija_{}_{}"  # (párpado, lado)
_CORNEA = "cornea_{}_{}"  # (párpado, lado): el párpado por encima de la córnea al cerrarse (``_empujes_cornea``)
# lo que gira cada párpado con el ojo cerrado, en partes del recorrido (la altura del cierre por defecto, 0,3)
_GIRO_CERRADO = {"sup": 0.7, "inf": -0.3}


def _puntos_ojo(mallas, partes, centro):
    """Los puntos del ojo (con sus partes) más cercano a ``centro``, o []."""
    mejor = None
    for clave in ("ojo_L", "ojo_R"):
        m = mallas.get(clave)
        if not malla_maya.es_malla(m):
            continue
        c = malla_maya.centro_y_radio(m)[0]
        d = sum((c[k] - centro[k]) ** 2 for k in range(3))
        if mejor is None or d < mejor[0]:
            mejor = (d, clave, m)
    if mejor is None:
        return []
    pts = malla_maya.puntos(mejor[2])
    for parte in partes.get(mejor[1], []):
        if malla_maya.es_malla(parte):
            pts += malla_maya.puntos(parte)
    return pts


def _empujes_cornea(mallas, partes, puntos, pos, tabla, lado):
    """``{párpado: (índices, deltas)}`` de ``reparar.empuje_cornea`` con el ojo cerrado, o {} sin malla del ojo."""
    e = pos[nombres.con_lado(lado, "ojo")]
    perfil = reparar.perfil_ojo(_puntos_ojo(mallas, partes, e), e)
    if not perfil:
        return {}
    recorrido = max(_angulo(pos[nombres.con_lado(lado, "parpado_sup")], e)
                    - _angulo(pos[nombres.con_lado(lado, "parpado_inf")], e), 5.0)
    salida = {}
    for cual, parte in _GIRO_CERRADO.items():
        j = pesos.parpado(lado, cual)
        if j in tabla:
            salida[cual] = reparar.empuje_cornea(puntos, tabla[j], e, perfil, parte * recorrido)
    return salida


def _conectar_cornea(p, lado, md2):
    """El peso de ``_CORNEA``: lo que ha girado el párpado entre lo que gira con el ojo cerrado (``md2``: el nodo con
    el recorrido, que cambia la autocomprobación), de 0 a 1."""
    for cual, entrada in (("sup", "input2X"), ("inf", "input2Y")):
        forma = _CORNEA.format(cual, lado)
        if not (formas_maya.existe() and forma in formas_maya.alias()):
            continue
        tope = _crear("multDoubleLinear", p + "cornea_{}_mdl".format(cual))
        cmds.connectAttr(md2 + "." + entrada, tope + ".input1")
        cmds.setAttr(tope + ".input2", abs(_GIRO_CERRADO[cual]))
        div = cmds.createNode("multiplyDivide", name=p + "cornea_{}_md".format(cual))
        cmds.setAttr(div + ".operation", 2)
        cmds.connectAttr(pesos.parpado(lado, cual) + ".rotateX", div + ".input1X")
        cmds.connectAttr(tope + ".output", div + ".input2X")
        cl = cmds.createNode("clamp", name=p + "cornea_{}_clamp".format(cual))
        cmds.setAttr(cl + ".maxR", 1.0)
        cmds.connectAttr(div + ".outputX", cl + ".inputR")
        cmds.connectAttr(cl + ".outputR", formas_maya.peso(forma))


def _rendijas(bs=nombres.BLENDSHAPE):
    """Las formas de la rendija (``_RENDIJA``) que hay en el blendShape (las escenas de antes no tienen)."""
    if not cmds.objExists(bs):
        return []
    presentes = formas_maya.alias(bs)
    return [n for n in (_RENDIJA.format(cual, lado) for lado in nombres.LADOS for cual in ("sup", "inf"))
            if n in presentes]


def _rellenar_rendijas(mapa, pos, cerrado, rendijas):
    """Rellena las formas de la rendija con lo que queda abierto en ``cerrado`` (los puntos con los ojos
    cerrados, sin ellas, o ``{"sup": [puntos, ...], "inf": [puntos, ...]}``; ``autocomprobar.formas_rendija``).
    Devuelve si ha puesto alguna."""
    hecho = False
    for (lado, cual), (indices, deltas) in autocomprobar_.formas_rendija(cerrado, mapa, pos).items():
        nombre = _RENDIJA.format(cual, lado)
        if indices and nombre in rendijas:
            formas_maya.escribir(nombre, indices, deltas)
            hecho = True
    return hecho


@contextlib.contextmanager
def _cara_en_reposo():
    """La cara en reposo mientras dura (todos los canales de los controles a su valor por defecto); después, cada
    canal como estaba."""
    from facerig import animacion_maya
    lista = animacion_maya.todos_los_canales()
    antes = animacion_maya.leer(lista)
    animacion_maya.poner(animacion_maya.defectos(lista))
    try:
        yield
    finally:
        animacion_maya.poner(antes)


def rehacer_de_los_pesos(cabeza, mapa, pos):
    """Lo que sale de los pesos de la cabeza, otra vez con los de ahora y sin tocarlos (como al final de
    ``autocomprobar``, pero sin corregir nada, que desharía lo pintado): los accesorios (``refrescar_accesorios``), la
    piel que va en arco (``arco_con_los_pesos``), las formas que salen de los pesos (``formas_maya.rehacer_de_pesos``),
    las de la rendija del ojo cerrado (``_rellenar_rendijas``), con el ojo cerrado como queda con ellas, lo que el
    tope del cierre quita por las formas que mueven los párpados (``_ajustar_cierres``) y, con las formas ya
    rehechas, las de los accesorios (``formas_accesorios``). Con la cara en reposo;
    después vuelve a la pose en que estuviera. Para después de pintar o espejar los pesos. ``mapa``: el
    ``zonas.Mapa`` de la cabeza en reposo; ``pos``: las guías con las que se hizo el rig. Devuelve ``{"accesorios":
    [...], "arco": vértices en arco, "formas": [...], "rendijas": [...]}`` con lo que ha cambiado (las rendijas, las
    que se han rellenado)."""
    hecho = {"accesorios": [], "arco": 0, "formas": [], "rendijas": []}
    if not cmds.objExists(nombres.SKIN):
        return hecho
    cmds.undoInfo(openChunk=True, chunkName="facerig_rehacer_de_los_pesos")
    try:
        with _cara_en_reposo():
            tabla = leer_pesos(nombres.SKIN, cabeza)
            hecho["accesorios"] = refrescar_accesorios(cabeza, tabla, formas_=False)  # sus formas, al final
            hecho["arco"] = arco_con_los_pesos()  # también los accesorios, con sus pesos nuevos
            hecho["formas"] = formas_maya.rehacer_de_pesos(cabeza, mapa, tabla)
            rendijas = _rendijas()
            if rendijas and mapa is not None:
                for nombre in rendijas:  # se miden sin ellas
                    formas_maya.escribir(nombre, [], [])
                poses = {nombre: posar_y_leer(cabeza, valores) for nombre, valores in autocomprobar_.POSES
                         if nombre.startswith("parpadeo")}
                cerrados = poses["parpadeo"]  # como en autocomprobar: cada forma solo con su párpado si se puede
                if "parpadeo_sup" in poses and "parpadeo_inf" in poses:
                    cerrados = {"sup": [poses["parpadeo"], poses["parpadeo_sup"]],
                                "inf": [poses["parpadeo"], poses["parpadeo_inf"]]}
                if _rellenar_rendijas(mapa, pos, cerrados, rendijas):
                    hecho["rendijas"] = rendijas
            # el tope del cierre se mide con el ojo cerrado, que con otros pesos en los párpados ya no queda igual:
            # sin esto, bajar las cejas o apretar con el ojo cerrado volvería a cruzar los párpados o a abrir el ojo
            _ajustar_cierres(mapa, pos, cabeza)
            formas_accesorios(cabeza)  # con las formas de la cabeza ya rehechas (labios pegajosos, rendija)
    finally:
        cmds.undoInfo(closeChunk=True)
    return hecho


def dientes_para_formas(mallas, cabeza, D):
    """Los dientes vistos de frente (``formas.Dientes``) para que las formas de la boca no los atraviesen,
    o None si no hay dientes (``formas_maya.dientes``)."""
    return formas_maya.dientes(mallas, cabeza, D)


def _skin_fijo(malla, joint):
    if not malla or not malla_maya.es_malla(malla) or not joint:
        return None
    nombre = "frn_" + malla_maya.transform_de(malla).split("|")[-1] + "_skin"
    return cmds.skinCluster(joint, malla_maya.transform_de(malla), toSelectedBones=True, name=nombre,
                            maximumInfluences=1)[0]


def _skin_parte(malla, joint):
    """Una parte de una pieza (córnea, iris, encía...) va rígida con el joint de su pieza. Si ya lleva un skin de otro
    rig, no se puede unir otra vez: se queda como está y se avisa (sin que falle todo el rig por ella)."""
    forma = malla_maya.forma_de(malla)
    if forma and cmds.ls(cmds.listHistory(forma, pruneDagObjects=True) or [], type="skinCluster"):
        cmds.warning("FaceRig: " + i18n.t("aviso_parte_con_skin", malla=malla.split("|")[-1]))
        return None
    return _skin_fijo(malla, joint)


def _misma(a, b):
    """¿Son la misma malla dos nombres (aunque se escriban distinto)?"""
    la, lb = (cmds.ls(malla_maya.transform_de(n), long=True) if malla_maya.es_malla(n) else [] for n in (a, b))
    return bool(la) and la == lb


def _skin_dientes(mallas, jc, jm, med):
    """Los dientes de arriba van con la cabeza y los de abajo con la mandíbula. Si las dos arcadas son la misma
    malla, se reparten sus vértices: la de arriba con la cabeza y la de abajo con la mandíbula (por sus trozos,
    ``deteccion.reparto_arcadas``; si no se distinguen, por la altura de la boca)."""
    sup, inf = mallas.get("dientes_sup"), mallas.get("dientes_inf")
    if not (jm and _misma(sup, inf)):
        _skin_fijo(sup, jc)
        if not _misma(sup, inf):
            _skin_fijo(inf, jm or jc)
        return None
    m = malla_maya.leer(sup, om.MSpace.kWorld, con_uv=False)
    arriba = deteccion.reparto_arcadas(m.puntos, m.caras, med["y_boca"])
    nombre = "frn_" + malla_maya.transform_de(sup).split("|")[-1] + "_skin"
    skin = cmds.skinCluster([jc, jm], malla_maya.transform_de(sup), toSelectedBones=True, name=nombre,
                            maximumInfluences=1, obeyMaxInfluences=True)[0]
    n = len(m.puntos)
    poner_pesos(skin, sup, {jc: [1.0 if i in arriba else 0.0 for i in range(n)],
                            jm: [0.0 if i in arriba else 1.0 for i in range(n)]})
    return skin


# --- accesorios: lo que va pegado a la cabeza sin ser una pieza (pelo, cejas, pestañas, barba...) ---------------

MARCA_ACCESORIO = "facerig_accesorio"  # atributo del skin de un accesorio: el de una pieza o una parte no lo lleva


def influencias_accesorio(influencias):
    """De las influencias del skin de la cabeza, las que mueven un accesorio: la cabeza, la mandíbula y los párpados
    (ni las orejas ni los retoques)."""
    validas = [pesos.CABEZA, pesos.MANDIBULA] + [pesos.parpado(lado, cual) for lado in nombres.LADOS
                                                 for cual in ("sup", "inf")]
    return [i for i in validas if i in influencias]


def _cercanos(cabeza, puntos):
    """Por cada punto (del mundo), los tres vértices del triángulo más cercano de la cabeza en reposo (su forma de
    partida, sin las formas ni el skin) y sus baricéntricas, como los pide ``deteccion.pesos_accesorio``, y la
    distancia de cada punto a la piel (en el mundo): ``(cercanos, distancias)``."""
    d = malla_maya.dag(malla_maya.forma_original(cabeza))
    fn = om.MFnMesh(d)
    matriz = d.inclusiveMatrix()
    buscar = om.MMeshIntersector()
    buscar.create(d.node(), matriz)
    triangulos, salida, distancias = {}, [], []
    for p in puntos:
        punto = om.MPoint(*p)
        cerca = buscar.getClosestPoint(punto)
        clave = (cerca.face, cerca.triangle)
        if clave not in triangulos:
            triangulos[clave] = tuple(fn.getPolygonTriangleVertices(*clave))
        u, v = cerca.barycentricCoords  # el punto es u·v0 + v·v1 + (1 - u - v)·v2
        salida.append((triangulos[clave], (u, v, 1.0 - u - v)))
        # el punto de la piel viene en el espacio de la malla: con una escala en su transform (O2, de un FBX, ×100)
        # la distancia al punto del mundo no tendría sentido
        distancias.append((om.MPoint(cerca.point) * matriz).distanceTo(punto))
    return salida, distancias


def _caras(malla):
    """Las caras de una malla, cada una como lista de índices de vértice."""
    cuentas, ids = om.MFnMesh(malla_maya.dag(malla_maya.forma_de(malla))).getVertices()
    ids = list(ids)
    caras, k = [], 0
    for n in cuentas:
        caras.append(ids[k:k + n])
        k += n
    return caras


def _medir(t, cabeza, puntos, medidos=None):
    """``_cercanos`` de los ``puntos`` del accesorio ``t``, guardado en ``medidos`` (un dict, si se da): sus pesos y sus
    formas lo usan, y en un accesorio grande (el pelo) cuesta."""
    if medidos is not None and t in medidos:
        return medidos[t]
    medido = _cercanos(cabeza, puntos)
    if medidos is not None:
        medidos[t] = medido
    return medido


def _ojos_reposo(medidos=None):
    """Los ojos de los datos en reposo (su caja con los puntos de partida), para ``accesorios.delante_de_un_ojo``:
    ``[(centro, radio)]``. Con ``medidos`` (como en ``_medir``) se guardan: se preguntan por cada accesorio."""
    clave = ("ojos",)
    if medidos is not None and clave in medidos:
        return medidos[clave]
    salida = []
    mallas = escena.leer().get("mallas") or {}
    for pieza in ("ojo_L", "ojo_R"):
        n = mallas.get(pieza)
        if not n or not malla_maya.es_malla(n):
            continue
        puntos = malla_maya.puntos_base(n, om.MSpace.kWorld)
        if puntos:
            bajo = [min(p[k] for p in puntos) for k in range(3)]
            alto = [max(p[k] for p in puntos) for k in range(3)]
            salida.append((tuple((bajo[k] + alto[k]) / 2.0 for k in range(3)),
                           max(alto[k] - bajo[k] for k in range(3)) / 2.0))
    if medidos is not None:
        medidos[clave] = salida
    return salida


def _arcadas_reposo(medidos=None):
    """Las cajas en reposo (del mundo) de los dientes de los datos, para ``accesorios.en_la_boca``: ``{pieza: caja}``
    de ``dientes_sup`` y ``dientes_inf``, las que haya. Con ``medidos`` (como en ``_medir``) se guardan."""
    clave = ("arcadas",)
    if medidos is not None and clave in medidos:
        return medidos[clave]
    salida = {}
    mallas = escena.leer().get("mallas") or {}
    for pieza in ("dientes_sup", "dientes_inf"):
        n = mallas.get(pieza)
        if not n or not malla_maya.es_malla(n):
            continue
        puntos = malla_maya.puntos_base(n, om.MSpace.kWorld)
        if puntos:
            salida[pieza] = (tuple(min(p[k] for p in puntos) for k in range(3)),
                             tuple(max(p[k] for p in puntos) for k in range(3)))
    if medidos is not None:
        medidos[clave] = salida
    return salida


Y_BOCA = ("y_boca",)  # en ``medidos``: la altura de la línea de la boca con las guías de construir (``_y_boca``)


def _y_boca(medidos=None):
    """La altura de la línea de la boca, entre los labios (como ``plantillas.medidas``), para
    ``accesorios.en_la_boca``: la que ``construir`` deja en ``medidos`` o, con el rig hecho, la de las guías con las
    que se hizo (``formas_maya.guias_del_rig``); None sin ellas. Con ``medidos`` (como en ``_medir``) se guarda."""
    if medidos is not None and Y_BOCA in medidos:
        return medidos[Y_BOCA]
    pos = formas_maya.guias_del_rig(escena.leer(), ("C_labio_sup", "C_labio_inf"))
    y = (pos["C_labio_sup"][1] + pos["C_labio_inf"][1]) / 2.0 if pos else None
    if medidos is not None:
        medidos[Y_BOCA] = y
    return y


def _en_la_boca(t, puntos, medidos=None):
    """La arcada (``dientes_sup`` o ``dientes_inf``) con la que va el accesorio ``t`` si está dentro de la boca, entre
    los dientes (``accesorios.en_la_boca``: un diente suelto, con la más cercana; con la línea de la boca,
    ``_y_boca``, se ve si las arcadas se han reconocido bien), o None. ``puntos``: sus vértices en reposo (del mundo);
    ``medidos``, como en ``_medir``."""
    clave = ("boca", t)
    if medidos is not None and clave in medidos:
        return medidos[clave]
    boca = None
    if puntos:
        caja = (tuple(min(p[k] for p in puntos) for k in range(3)), tuple(max(p[k] for p in puntos) for k in range(3)))
        arcadas = _arcadas_reposo(medidos)
        if arcadas:
            boca = reglas_accesorios.en_la_boca(caja, arcadas, _y_boca(medidos))
    if medidos is not None:
        medidos[clave] = boca
    return boca


def _rigido(t, puntos, distancias, alto, caras, medidos=None):
    """¿Es rígido el accesorio ``t`` (``accesorios.rigido``: unas gafas, un sombrero, un cigarro)? ``puntos``: sus
    vértices en reposo (del mundo); ``distancias``: las de ellos a la piel; ``alto``: el de la cabeza; ``caras``: las
    suyas (``_caras``). Lo que está delante de un ojo (``accesorios.delante_de_un_ojo``: unas lentes, una montura) o
    entre los dientes (``_en_la_boca``: un diente suelto), también; lo que toca la piel por encima y por debajo de la
    línea de la boca (``accesorios.cruza_la_boca``, con ``_y_boca``: una barba gruesa), no. Con ``medidos`` (como en
    ``_medir``) se guarda: lo preguntan sus pesos y sus formas."""
    clave = ("rigido", t)
    if medidos is not None and clave in medidos:
        return medidos[clave]
    rigido = reglas_accesorios.rigido(t, distancias, alto, len(deteccion.trozos(caras)),
                                      reglas_accesorios.delante_de_un_ojo(puntos, caras, _ojos_reposo(medidos)),
                                      bool(_en_la_boca(t, puntos, medidos)),
                                      reglas_accesorios.cruza_la_boca([p[1] for p in puntos], distancias, alto,
                                                                      _y_boca(medidos)))
    if medidos is not None:
        medidos[clave] = rigido
    return rigido


def _pesos_accesorio(t, cabeza, tabla, influencias, puntos, alto, medidos=None):
    """Los pesos de un accesorio (el transform ``t``, con sus ``puntos`` del mundo en reposo) copiados de la piel de la
    cabeza más cercana a la raíz de cada trozo suyo (``tabla``, los de la cabeza; ``deteccion.pesos_accesorio``): los
    párpados, solo en lo pegado a la piel (las pestañas). Uno rígido (``_rigido``) va entero con un solo peso, el de
    la cabeza o el de la mandíbula que más pesa donde toca la piel (``accesorios.peso_rigido``): unas gafas no
    parpadean ni un cigarro se parte al abrir la boca; uno de entre los dientes (``_en_la_boca``), el de su arcada.
    ``alto``: ``(y0, y1)``, de dónde a dónde llega la cabeza en reposo; ``medidos``, lo ya medido (``_medir``)."""
    cercanos, distancias = _medir(t, cabeza, puntos, medidos)
    y0, y1 = alto
    validas = influencias_accesorio(influencias)
    caras = _caras(t)
    fijas = [i for i in validas if i in (pesos.CABEZA, pesos.MANDIBULA)]
    if _rigido(t, puntos, distancias, y1 - y0, caras, medidos):
        boca = _en_la_boca(t, puntos, medidos)
        if boca:  # un diente suelto, entero con su arcada: la de abajo, con la mandíbula (como en _skin_dientes)
            con = pesos.MANDIBULA if boca == "dientes_inf" and pesos.MANDIBULA in fijas else pesos.CABEZA
            return reglas_accesorios.peso_unico(len(puntos), con, pesos.CABEZA)
        return reglas_accesorios.peso_rigido(cercanos, tabla, fijas, distancias,
                                             deteccion.RAIZ_ACCESORIO * (y1 - y0), pesos.CABEZA)
    return deteccion.pesos_accesorio(cercanos, tabla, validas, pesos.CABEZA,
                                     caras=caras, distancias=distancias,
                                     banda=deteccion.RAIZ_ACCESORIO * (y1 - y0),
                                     suelto=deteccion.SUELTO_ACCESORIO * (y1 - y0), puntos=puntos,
                                     parpados=[i for i in validas if i not in fijas],
                                     pegado=reglas_accesorios.PEGADO_PARPADO * (y1 - y0))


def _skin_accesorio(malla, cabeza, tabla, influencias, medidos=None):
    """Un accesorio con su propio skin y los pesos de la piel de la cabeza más cercana a la raíz de cada trozo suyo
    (``tabla``, los de la cabeza; ``_pesos_accesorio``): el pelo va con la cabeza, las pestañas con su párpado y una
    barba con la mandíbula; unas gafas, enteras con la cabeza. El skin lleva la marca de los accesorios
    (``MARCA_ACCESORIO``: ``_accesorios_unidos`` lo reconoce aunque se renombren las piezas). Las formas de la cabeza
    le llegan aparte (``formas_accesorios``). Si ya lo mueve otra cosa (otro rig, una restricción...) o no se puede
    unir, se queda como está y se avisa. ``medidos``, como en ``_medir``. Devuelve el skin o None."""
    from facerig import deteccion_maya
    t = cmds.ls(malla_maya.transform_de(malla), long=True)[0]
    corto = t.split("|")[-1].split(":")[-1]
    if deteccion_maya.atada(t):
        cmds.warning("FaceRig: " + i18n.t("aviso_accesorio_atado", malla=corto))
        return None
    puntos = malla_maya.puntos(t)
    if not puntos:
        return None
    (_, y0, _), (_, y1, _) = malla_maya.caja(cabeza)
    pesos_a = _pesos_accesorio(t, cabeza, tabla, influencias, puntos, (y0, y1), medidos)
    try:  # a su forma: un transform con otra forma (una que no se ve) no la arrastra
        skin = cmds.skinCluster(list(pesos_a), malla_maya.forma_de(t), toSelectedBones=True,
                                name="frn_{}_skin".format(corto), maximumInfluences=4, normalizeWeights=1,
                                obeyMaxInfluences=False)[0]
    except RuntimeError as error:
        cmds.warning("FaceRig: " + i18n.t("aviso_accesorio_error", malla=corto, error=str(error).strip()))
        return None
    cmds.addAttr(skin, longName=MARCA_ACCESORIO, attributeType="bool", defaultValue=True)
    poner_pesos(skin, t, pesos_a)
    return skin


def _skin_accesorios(datos, cabeza, tabla, influencias, medidos=None):
    """El skin de cada accesorio (``_skin_accesorio``). Si aún no se han buscado (escenas de antes, piezas puestas a
    mano: ``datos["accesorios"]`` es None), se buscan ahora. Devuelve ``(unidos, buscados)``: los transforms que se han
    unido (para el squash) y los accesorios buscados ahora (None si ya estaban). ``medidos``, como en ``_medir``."""
    from facerig import deteccion_maya
    fuera = deteccion_maya.no_accesorios(datos)
    lista, buscados = datos.get("accesorios"), None
    if lista is None:
        lista = buscados = deteccion_maya.accesorios(cabeza, fuera)
    unidos = []
    for n in lista:
        if not malla_maya.es_malla(n):
            continue
        t = cmds.ls(malla_maya.transform_de(n), long=True)[0]
        if t not in fuera and t not in unidos and _skin_accesorio(t, cabeza, tabla, influencias, medidos):
            unidos.append(t)
    return unidos, buscados


def _guardar_accesorios(datos, nodos):
    """Apunta en ``datos`` los accesorios buscados al construir (``deteccion_maya.poner_accesorios``)."""
    from facerig import deteccion_maya
    deteccion_maya.poner_accesorios(datos, nodos)


def _accesorios_unidos(datos):
    """Las mallas (transform, ruta larga) con un skin de FaceRig que no son piezas ni partes: los accesorios unidos,
    aunque ya no estén en la lista (quitados a mano después de construir). Si algún skin lleva la marca de los
    accesorios (``MARCA_ACCESORIO``, desde que se pone al unirlos), solo cuentan los marcados: unos dientes
    renombrados después de construir nunca se toman por un accesorio. En un rig de antes, sin marcas, se miran las
    piezas y sus partes con sus nombres de hoy (``deteccion_maya.resolver``, sin tocar ``datos``), el nombre de su
    skin y las influencias: el skin de una pieza o de una parte se llama como ella al construir (``_skin_fijo``), y en
    una escena sin los UUID de las piezas unos dientes renombrados después solo se reconocen por él; un skin con
    alguna influencia que un accesorio no lleva (``influencias_accesorio``: el de un ojo, el de la lengua) tampoco es
    de un accesorio."""
    from facerig import deteccion_maya
    fuera = deteccion_maya.no_accesorios(deteccion_maya.resolver(json.loads(json.dumps(datos))))
    unidos = []
    skins = cmds.ls("frn_*", type="skinCluster")
    marcados = [s for s in skins if cmds.attributeQuery(MARCA_ACCESORIO, node=s, exists=True)]
    de_piezas = set()
    if not marcados:  # los nombres de los datos, los de construir (sin resolver)
        nombres_ = [n for n in (datos.get("mallas") or {}).values() if n]
        nombres_ += [n for lista in (datos.get("partes") or {}).values() for n in lista if n]
        de_piezas = {"frn_" + n.split("|")[-1] + "_skin" for n in nombres_}
    for skin in marcados or skins:
        influencias = cmds.skinCluster(skin, query=True, influence=True) or []
        if not marcados and (skin in de_piezas or len(influencias_accesorio(influencias)) < len(influencias)):
            continue
        for forma in cmds.skinCluster(skin, query=True, geometry=True) or []:
            t = cmds.ls(malla_maya.transform_de(forma), long=True)[0]
            if t not in fuera and t not in unidos:
                unidos.append(t)
    return unidos


def _skin_propio(malla):
    """El skin de FaceRig (``frn_*``) de una malla, o None."""
    forma = malla_maya.forma_de(malla)
    for skin in cmds.ls(cmds.listHistory(forma, pruneDagObjects=True) or [], type="skinCluster") if forma else []:
        if skin.startswith("frn_"):
            return skin
    return None


def _indice_influencia(skin, joint):
    """El índice de ``joint`` entre las influencias de ``skin`` (el de su ``matrix`` y su ``bindPreMatrix``), o None."""
    for plug in cmds.listConnections(joint + ".worldMatrix[0]", source=False, destination=True, plugs=True,
                                     type="skinCluster") or []:
        nodo, atributo = plug.split(".", 1)
        m = re.match(r"matrix\[(\d+)\]$", atributo)
        if nodo == skin and m:
            return int(m.group(1))
    return None


def _anadir_influencia(skin, joint, como=nombres.SKIN):
    """Añade ``joint`` a ``skin`` sin peso y unido en la postura en que lo está en ``como`` (el skin de la cabeza): así
    da igual en qué pose esté la cara al añadirlo."""
    cmds.skinCluster(skin, edit=True, addInfluence=joint, weight=0.0)
    origen, destino = _indice_influencia(como, joint), _indice_influencia(skin, joint)
    if origen is not None and destino is not None:
        matriz = cmds.getAttr("{}.bindPreMatrix[{}]".format(como, origen))
        cmds.setAttr("{}.bindPreMatrix[{}]".format(skin, destino), matriz, type="matrix")


def _mismos_pesos(a, b, tolerancia=1e-6):
    """¿Dos tablas ``{influencia: [peso por vértice]}`` dan lo mismo (lo que falta en una, a 0)?"""
    n = len(next(iter(a.values()), next(iter(b.values()), [])))
    cero = [0.0] * n
    return all(abs(x - y) <= tolerancia for inf in set(a) | set(b) for x, y in zip(a.get(inf, cero), b.get(inf, cero)))


def refrescar_accesorios(cabeza, tabla=None, formas_=True):
    """Los pesos de los accesorios unidos (``_accesorios_unidos``) otra vez con los de la piel de la cabeza de ahora
    (``tabla``; sin ella, los del skin): se copian al construir (``_skin_accesorio``) y, si después cambian los de la
    cabeza (pintar, espejo, restablecer, comprobar y corregir), el pelo o las pestañas seguirían con los de antes. Con
    los puntos en reposo de la cabeza y del accesorio (``malla_maya.puntos_base``), como al construir. Si un accesorio
    necesita una influencia que no tenía (pestañas que ahora pesan en el párpado de abajo), se le añade. Con
    ``formas_``, también sus formas, con las de la cabeza de ahora (``formas_accesorios``: las de la rendija se
    rellenan al comprobar). Devuelve los que han cambiado de pesos."""
    if not cmds.objExists(nombres.SKIN) or not malla_maya.es_malla(cabeza):
        return []
    tabla = tabla if tabla is not None else leer_pesos(nombres.SKIN, cabeza)
    alturas = [p[1] for p in malla_maya.puntos_base(cabeza, om.MSpace.kWorld)]
    cambiados, unidos, medidos = [], [], {}
    for t in _accesorios_unidos(escena.leer()):
        skin = _skin_propio(t)
        puntos = malla_maya.puntos_base(t, om.MSpace.kWorld) if skin else None
        if not puntos:
            continue
        unidos.append(t)
        nuevos = _pesos_accesorio(t, cabeza, tabla, list(tabla), puntos, (min(alturas), max(alturas)), medidos)
        actuales = leer_pesos(skin, t)
        if _mismos_pesos(nuevos, actuales):
            continue
        for inf in nuevos:
            if inf not in actuales:  # pesos_accesorio solo da las que pesan
                _anadir_influencia(skin, inf)
        poner_pesos(skin, t, nuevos)
        cambiados.append(t)
    if formas_:
        formas_accesorios(cabeza, unidos, medidos)
    return cambiados


FORMAS_ACCESORIO = "frn_{}_formas"  # el blendShape de un accesorio con las formas de la cabeza (``formas_accesorios``)


def _formas_propias(malla):
    """Los blendShapes de FaceRig (``frn_*``) que deforman la propia malla: los de las formas de la cabeza de un
    accesorio. En su historia también está lo que mueve sus pesos (el de la cabeza, ``facerig_formas``, y lo que lo
    mueve a él): esos no son suyos, aunque sean de FaceRig."""
    forma = malla_maya.forma_de(malla)
    if not forma:
        return []
    return [b for b in cmds.ls(cmds.listHistory(forma, pruneDagObjects=True) or [], type="blendShape")
            if b.startswith("frn_") and _deforma(b, malla)]


def _matriz_formas(cabeza, t):
    """Lo que lleva un delta de las formas de la cabeza (en su espacio) al espacio del accesorio ``t``: 3×3 por filas,
    con el delta a la izquierda como en Maya, o None si es el mismo (lo normal: las dos mallas congeladas)."""
    def mundo(n):
        return om.MMatrix(cmds.xform(malla_maya.transform_de(n), query=True, worldSpace=True, matrix=True))
    m = mundo(cabeza) * mundo(t).inverse()
    filas = [[m.getElement(i, j) for j in range(3)] for i in range(3)]
    if all(abs(filas[i][j] - (1.0 if i == j else 0.0)) <= 1e-9 for i in range(3) for j in range(3)):
        return None
    return filas


def _escala_mundo(n):
    """Lo que mide en el mundo una unidad del espacio de la malla ``n`` (1 en una malla congelada, como la cabeza
    después de Preparar)."""
    m = om.MMatrix(cmds.xform(malla_maya.transform_de(n), query=True, worldSpace=True, matrix=True))
    return abs(m.det3x3()) ** (1.0 / 3.0) or 1.0


def formas_accesorios(cabeza, unidos=None, medidos=None):
    """Las formas de la cabeza llevadas a los accesorios blandos (``accesorios.formas_accesorio``): cada uno, con su
    blendShape (``FORMAS_ACCESORIO``, delante de su skin) con las formas que lo mueven y sus pesos conectados a los de
    las de la cabeza (``facerig_formas``). Así las cejas suben con las cejas y el pelo junto al ojo crece con él, en
    las formas como en los joints; uno rígido (``_rigido``: unas gafas) no se dobla. Se rehacen enteras con las formas
    de la cabeza de ahora: al construir, al comprobar (con las de la rendija ya rellenas), al rehacer lo que sale de
    los pesos y al cambiar una forma (esculpir, espejo, restablecer, importar). ``unidos``: los accesorios (sin ellos,
    ``_accesorios_unidos``); ``medidos``, como en ``_medir``. Devuelve los que tienen formas.

    Es un solo paso de deshacer: rehacerlas deja uno por cada forma de cada accesorio (en N3, 92; con 300 tarjetas de
    pelo, más de 500), y una acción del panel (espejar una forma, terminar de esculpir) llenaría la cola de deshacer de
    Maya (50 pasos, por defecto) sin dejar volver a antes de ella."""
    if not cmds.objExists(nombres.BLENDSHAPE) or not malla_maya.es_malla(cabeza):
        return []
    lista = _accesorios_unidos(escena.leer()) if unidos is None else list(unidos)
    if not lista:
        return []
    cmds.undoInfo(openChunk=True, chunkName="facerig_formas_accesorios")
    try:
        medidos = {} if medidos is None else medidos  # los ojos y los dientes, una vez para todos
        formas_cabeza = {n: d for n, d in formas_maya.leer_todas().items() if d[0]}
        alturas = [p[1] for p in malla_maya.puntos_base(cabeza, om.MSpace.kWorld)]
        alto = max(alturas) - min(alturas)
        minimo = reglas_accesorios.FORMAS_MINIMO * alto / _escala_mundo(cabeza)  # en el espacio de la cabeza
        con_formas = []
        for t in lista:
            for viejo in _formas_propias(t):
                cmds.delete(viejo)
            puntos = malla_maya.puntos_base(t, om.MSpace.kWorld) if formas_cabeza else None
            if not puntos:
                continue
            cercanos, distancias = _medir(t, cabeza, puntos, medidos)
            caras = _caras(t)
            if _rigido(t, puntos, distancias, alto, caras, medidos):
                continue
            salen = reglas_accesorios.formas_accesorio(cercanos, distancias, formas_cabeza,
                                                       reglas_accesorios.FORMAS_CERCA * alto,
                                                       reglas_accesorios.FORMAS_LEJOS * alto,
                                                       _matriz_formas(cabeza, t), minimo, caras,
                                                       reglas_accesorios.FORMAS_EXACTO * alto)
            if not salen:
                continue
            corto = t.split("|")[-1].split(":")[-1]
            bs = formas_maya.crear_en(t, FORMAS_ACCESORIO.format(corto), salen)
            for nombre in sorted(salen):
                cmds.connectAttr(formas_maya.peso(nombre), formas_maya.peso(nombre, bs), force=True)
            con_formas.append(t)
        return con_formas
    finally:
        cmds.undoInfo(closeChunk=True)


def _pin_piel(cabeza, grupo):
    """proximityPin sobre la cabeza ya deformada, y el grupo donde cuelgan los controles pegados."""
    pin = _nodo("proximityPin", "piel_pin")
    original = malla_maya.forma_original(cabeza)
    cmds.connectAttr(original + ".outMesh", pin + ".originalGeometry")
    cmds.connectAttr(malla_maya.forma_de(cabeza) + ".worldMesh[0]", pin + ".deformedGeometry")
    g = cmds.createNode("transform", name=PIEL, parent=grupo)
    cmds.setAttr(g + ".inheritsTransform", 0)  # el pin ya da posiciones del mundo
    return {"nodo": pin, "grupo": g, "n": 0, "malla": om.MFnMesh(malla_maya.dag(original))}


def _pegar(nombre, posicion, pin):
    """Grupo que sigue al punto de la piel más cercano a ``posicion``. Solo la posición del punto:
    si siguiera el giro de la piel, los controles se torcerían y, como van algo separados de la
    cara, se moverían más que ella. Devuelve el grupo y el desfase del control respecto al punto."""
    i = pin["n"]
    pin["n"] += 1
    q, _ = pin["malla"].getClosestPoint(om.MPoint(*posicion), om.MSpace.kObject)  # cabeza congelada
    g = cmds.createNode("transform", name=nombre + "_PIEL", parent=pin["grupo"])
    m = [1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, q.x, q.y, q.z, 1.0]
    cmds.setAttr("{}.inputMatrix[{}]".format(pin["nodo"], i), m, type="matrix")
    solo = _nodo("pickMatrix", nombre + "_piel_pick")
    for canal in ("useRotate", "useScale", "useShear"):
        cmds.setAttr("{}.{}".format(solo, canal), 0)
    cmds.connectAttr("{}.outputMatrix[{}]".format(pin["nodo"], i), solo + ".inputMatrix")
    cmds.connectAttr(solo + ".outputMatrix", g + ".offsetParentMatrix")
    return g, (posicion[0] - q.x, posicion[1] - q.y, posicion[2] - q.z)


def _anular(c):
    """Mete el control en un grupo que deshace su propio movimiento: así no se mueve dos veces
    (por su canal y por la piel que mueve) y se queda donde va la piel."""
    padre = cmds.listRelatives(c, parent=True)[0]
    g = cmds.createNode("transform", name=c + "_ANULA", parent=padre)
    cmds.parent(c, g, relative=True)
    md = _nodo("multiplyDivide", c + "_anula_md")
    cmds.setAttr(md + ".input2", -1.0, -1.0, -1.0, type="double3")
    cmds.connectAttr(c + ".translate", md + ".input1")
    cmds.connectAttr(md + ".output", g + ".translate")


def _crear_controles(definidos, grupo, jc, jm, lengua_j, tamano, pin=None):
    creados = []
    seguir = {}

    def contenedor(sigue):
        if sigue is None:
            return grupo
        if sigue in seguir:
            return seguir[sigue]
        if sigue == "cabeza":
            g = cmds.createNode("transform", name=SEGUIR["cabeza"], parent="C_cabeza_CTRL")
        elif sigue == "mandibula":
            g = cmds.createNode("transform", name=SEGUIR["mandibula"], parent=grupo)
            cmds.parentConstraint(jm or jc, g, maintainOffset=True, name="frn_sigue_mandibula_pc")
        elif sigue == "medio":
            g = cmds.createNode("transform", name=SEGUIR["medio"], parent=grupo)
            objetivos = [jc] + ([jm] if jm else [])
            cmds.parentConstraint(objetivos, g, maintainOffset=True, name="frn_sigue_medio_pc")
        elif sigue == "mirada":
            g = "C_mirada_CTRL"
        elif sigue == "lengua":  # con el grupo de la lengua (en la mandíbula, gira menos al abrir)
            if lengua_j and cmds.objExists(LENGUA_GRP):
                g = cmds.createNode("transform", name=SEGUIR["lengua"], parent=grupo)
                cmds.parentConstraint(LENGUA_GRP, g, maintainOffset=True, name="frn_sigue_lengua_pc")
            else:
                g = contenedor("mandibula")
        else:
            raise ValueError(sigue)
        seguir[sigue] = g
        return g

    lengua_i = 0
    for d in definidos:
        nombre = d["nombre"]
        u = d["unidad"]
        posicion = d["posicion"]
        pegado = pin is not None and controles.en_piel(d)
        if pegado:
            padre, desfase = _pegar(nombre, posicion, pin)
        elif d.get("padre"):  # cadena (orejas): cuelga del control anterior
            padre = d["padre"]
        else:
            padre = contenedor(d["sigue"])
        orientado = None
        if d["zona"] == "lengua":  # en su joint y con sus ejes: el giro del control es el del joint
            orientado = cmds.xform(lengua_j[lengua_i], q=True, worldSpace=True, matrix=True)
            if lengua_i > 0:
                padre = "C_lengua{:02d}_CTRL".format(lengua_i)
            lengua_i += 1
        ofs = cmds.createNode("transform", name=nombres.desfase(nombre), parent=padre)
        if pegado:  # el grupo de la piel está en el punto de la piel; el control, algo separado
            cmds.setAttr(ofs + ".translate", desfase[0], desfase[1], desfase[2], type="double3")
            cmds.setAttr(ofs + ".scale", u, u, u, type="double3")
        elif orientado:
            cmds.xform(ofs, worldSpace=True, matrix=orientado)
            cmds.xform(ofs, worldSpace=True, scale=(u, u, u))
        else:
            cmds.xform(ofs, worldSpace=True, translation=posicion)
            cmds.xform(ofs, worldSpace=True, scale=(u, u, u))
        ancho, alto = d["tamano"]
        grosor = controles.GROSOR["detalle" if d.get("detalle") else "principal"]
        c = _curva(nombre, d["tipo"], ancho * tamano / u, alto * tamano / u, d.get("flechas", ()), grosor)
        c = cmds.parent(c, ofs, relative=True)[0]
        _color(c, controles.COLORES[d["lado"]])
        canales = d["canales"]
        libres = (d["zona"] in ("cabeza", "lengua", "orejas") and not canales) or nombre.endswith("mirada_CTRL")
        if not libres:
            _bloquear(c, ["rotate" + e for e in "XYZ" if "rotate" + e not in canales])
            _bloquear(c, ["translate" + e for e in "XYZ" if "translate" + e not in canales])
            for canal, (mn, mx) in canales.items():
                eje = canal[-1].lower()
                letra = "r" if canal.startswith("rotate") else "t"
                cmds.transformLimits(c, **{letra + eje: (mn, mx), "e" + letra + eje: (True, True)})
        elif d["zona"] in ("lengua", "orejas"):
            _bloquear(c, ["translate" + e for e in "XYZ"])
        elif nombre.endswith("mirada_CTRL"):
            _bloquear(c, ["rotate" + e for e in "XYZ"])
        _bloquear(c, ["scale" + e for e in "XYZ"] + ["visibility"])
        if pegado:
            _anular(c)
        for (a, mn, mx, defecto) in d["atributos"]:
            cmds.addAttr(c, longName=a, attributeType="double", minValue=mn, maxValue=mx, defaultValue=defecto,
                         keyable=True)
        creados.append(c)
    _interruptor_detalle([c for c, d in zip(creados, definidos) if d.get("detalle") and not d.get("retoque")])
    _interruptor_detalle([c for c, d in zip(creados, definidos) if d.get("retoque")], atributo="retoque",
                         nombre_bonito="Retoque")
    return creados


def _conectar_mandibula(jm, D):
    md = _nodo("multiplyDivide", "mandibula_md")
    cmds.connectAttr("C_mandibula_CTRL.translate", md + ".input1")
    # tx -> lateral (rotateY), ty -> abrir (rotateX: positivo baja el mentón), tz -> adelante
    cmds.setAttr(md + ".input2", controles.ANGULO_LATERAL, -controles.ANGULO_MANDIBULA,
                 controles.ADELANTE_MANDIBULA * D, type="double3")
    cmds.connectAttr(md + ".outputY", jm + ".rotateX")
    cmds.connectAttr(md + ".outputX", jm + ".rotateY")
    # al abrir (ty negativo) la mandíbula se adelanta un poco: el mentón baja en vez de irse al cuello
    avance = _nodo("multDoubleLinear", "mandibula_avance_mdl")
    cmds.connectAttr("C_mandibula_CTRL.translateY", avance + ".input1")
    cmds.setAttr(avance + ".input2", -controles.AVANCE_APERTURA * D)
    reposo = cmds.getAttr(jm + ".translateZ")
    suma = _nodo("addDoubleLinear", "mandibula_adelante_adl")
    cmds.setAttr(suma + ".input1", reposo)
    cmds.connectAttr(md + ".outputZ", suma + ".input2")
    total = _nodo("addDoubleLinear", "mandibula_total_adl")
    cmds.connectAttr(suma + ".output", total + ".input1")
    cmds.connectAttr(avance + ".output", total + ".input2")
    cmds.connectAttr(total + ".output", jm + ".translateZ")


def _angulo(p, centro):
    return math.degrees(math.atan2(p[1] - centro[1], p[2] - centro[2]))


def _conectar_ojo(lado, jo, jc, pos, cierres=None):
    """Giros de los párpados (y la mirada del ojo). ``cierres``: lo que cierra el ojo cada forma que mueve
    los párpados (``_cierres_formas``), para el tope del cierre."""
    ctrl = nombres.control(lado, "parpado")
    cmds.aimConstraint(nombres.control(lado, "mirada"), jo, aimVector=(0, 0, 1), upVector=(0, 1, 0),
                       worldUpType="objectrotation", worldUpVector=(0, 1, 0), worldUpObject=jc,
                       name="frn_{}_ojo_aim".format(lado))
    e = pos[nombres.con_lado(lado, "ojo")]
    a_sup = _angulo(pos[nombres.con_lado(lado, "parpado_sup")], e)
    a_inf = _angulo(pos[nombres.con_lado(lado, "parpado_inf")], e)
    recorrido = max(a_sup - a_inf, 5.0)
    p = "frn_{}_parpado_".format(lado)
    rev = cmds.createNode("reverse", name=p + "rev")
    cmds.connectAttr(ctrl + ".altura_cierre", rev + ".inputX")
    md1 = cmds.createNode("multiplyDivide", name=p + "cierre_md")
    cmds.connectAttr(ctrl + ".parpadeo", md1 + ".input1X")
    cmds.connectAttr(rev + ".outputX", md1 + ".input2X")
    cmds.connectAttr(ctrl + ".parpadeo", md1 + ".input1Y")
    cmds.connectAttr(ctrl + ".altura_cierre", md1 + ".input2Y")
    # la rendija que queda en algún tramo del ojo cerrado (``_rellenar_rendijas``): cada forma va con lo que
    # cierra su párpado, así que con el ojo cerrado suman una entera, donde sea que se junten
    for cual, salida in (("sup", "outputX"), ("inf", "outputY")):
        forma = _RENDIJA.format(cual, lado)
        if formas_maya.existe() and forma in formas_maya.alias():
            cmds.connectAttr(md1 + "." + salida, formas_maya.peso(forma))
    md2 = cmds.createNode("multiplyDivide", name=p + "angulo_md")
    cmds.connectAttr(md1 + ".outputX", md2 + ".input1X")
    cmds.connectAttr(md1 + ".outputY", md2 + ".input1Y")
    cmds.setAttr(md2 + ".input2X", recorrido)
    cmds.setAttr(md2 + ".input2Y", -recorrido)
    sigue = cmds.createNode("multiplyDivide", name=p + "sigue_md")
    arriba, abajo = _mirada_parpados(p, jo)
    cmds.connectAttr(arriba, sigue + ".input1X")
    cmds.connectAttr(ctrl + ".seguimiento", sigue + ".input2X")
    cmds.connectAttr(abajo, sigue + ".input1Y")
    cmds.connectAttr(ctrl + ".seguimiento", sigue + ".input2Y")
    # el de abajo sigue a la mirada a medias con el ojo abierto y del todo con el ojo cerrado: si no, al mirar
    # arriba con los ojos cerrados se abre una rendija (y al mirar abajo se cruzan)
    cuanto = _crear("multDoubleLinear", p + "sigue_inf_parpadeo_mdl")
    cmds.connectAttr(ctrl + ".parpadeo", cuanto + ".input1")
    cmds.setAttr(cuanto + ".input2", 0.5)
    mitad = _crear("addDoubleLinear", p + "sigue_inf_adl")
    cmds.connectAttr(cuanto + ".output", mitad + ".input1")
    cmds.setAttr(mitad + ".input2", 0.5)
    medio = _crear("multDoubleLinear", p + "sigue_inf_mdl")
    cmds.connectAttr(sigue + ".outputY", medio + ".input1")
    cmds.connectAttr(mitad + ".output", medio + ".input2")
    manual = _crear("multDoubleLinear", p + "manual_mdl")
    cmds.connectAttr(ctrl + ".translateY", manual + ".input1")
    cmds.setAttr(manual + ".input2", -0.25 * recorrido)
    sup = cmds.createNode("plusMinusAverage", name=p + "sup_pma")
    cmds.connectAttr(md2 + ".outputX", sup + ".input1D[0]")
    cmds.connectAttr(sigue + ".outputX", sup + ".input1D[1]")
    cmds.connectAttr(manual + ".output", sup + ".input1D[2]")
    inf = cmds.createNode("plusMinusAverage", name=p + "inf_pma")
    cmds.connectAttr(md2 + ".outputY", inf + ".input1D[0]")
    cmds.connectAttr(medio + ".output", inf + ".input1D[1]")
    # el párpado de abajo: su control (subir = entrecerrar) y la mejilla, que lo empuja al sonreír
    for k, (control, factor) in enumerate(((nombres.control(lado, "parpado_inf"), -0.3),
                                           (nombres.control(lado, "mejilla"), -0.12))):
        if cmds.objExists(control):
            m = _crear("multDoubleLinear", p + "inf_{}_mdl".format(k))
            entrada = control + ".translateY"
            if k == 1:  # la sonrisa también lo empuja (como reacción: controles.SONRISA_PARPADO)
                entrada = _sonrisa_al_parpado(p, lado, entrada)
            cmds.connectAttr(entrada, m + ".input1")
            cmds.setAttr(m + ".input2", factor * recorrido)
            cmds.connectAttr(m + ".output", "{}.input1D[{}]".format(inf, k + 2))
    # apretar el ojo: los dos párpados se cierran a medias (con el parpadeo ya cerrado no suma más)
    if cmds.attributeQuery("apretar", node=ctrl, exists=True):
        abierto = cmds.createNode("reverse", name=p + "abierto_rev")
        cmds.connectAttr(ctrl + ".parpadeo", abierto + ".inputX")
        apretar = _crear("multDoubleLinear", p + "apretar_mdl")
        cmds.connectAttr(ctrl + ".apretar", apretar + ".input1")
        cmds.connectAttr(abierto + ".outputX", apretar + ".input2")
        for nodo, indice, factor in ((sup, 3, 0.4), (inf, 4, -0.35)):
            m = _crear("multDoubleLinear", p + "apretar_{}_mdl".format(indice))
            cmds.connectAttr(apretar + ".output", m + ".input1")
            cmds.setAttr(m + ".input2", factor * recorrido)
            cmds.connectAttr(m + ".output", "{}.input1D[{}]".format(nodo, indice))
    _tope_cierre(p, ctrl, rev, sup, inf, recorrido, lado, cierres)
    _conectar_cornea(p, lado, md2)
    _parpados_en_arco(lado)


def _mirada_parpados(p, jo, cabeza="C_cabeza_CTRL"):
    """Lo que siguen a la mirada el párpado de arriba y el de abajo, antes de ``seguimiento`` (en grados): el giro
    del ojo hacia arriba o abajo por la curva de ``controles.mirada_curva`` (se satura), y al mirar de lado los dos
    se cierran algo (``controles.MIRADA_LADO`` por grado, por el dial «auto_mirada»: el de arriba baja y el de abajo
    sube). Devuelve los dos plugs."""
    rv = _crear("remapValue", p + "mirada_rv")
    cmds.connectAttr(jo + ".rotateX", rv + ".inputValue")
    tope_x, tope_y = controles.MIRADA_ENTRADA, controles.MIRADA_TOPE
    cmds.setAttr(rv + ".inputMin", -tope_x)
    cmds.setAttr(rv + ".inputMax", tope_x)
    cmds.setAttr(rv + ".outputMin", -tope_y)
    cmds.setAttr(rv + ".outputMax", tope_y)
    puntos = [(-x, -y) for x, y in reversed(controles.MIRADA_CURVA[1:])] + list(controles.MIRADA_CURVA)
    for j, (x, y) in enumerate(puntos):
        cmds.setAttr("{}.value[{}].value_Position".format(rv, j), (x + tope_x) / (2.0 * tope_x))
        cmds.setAttr("{}.value[{}].value_FloatValue".format(rv, j), (y + tope_y) / (2.0 * tope_y))
        cmds.setAttr("{}.value[{}].value_Interp".format(rv, j), 1)  # en línea
    vertical = rv + ".outValue"
    if not cmds.objExists(cabeza):
        return vertical, vertical
    _multiplicador_cabeza("auto_mirada", cabeza)
    cuadrado = _crear("multDoubleLinear", p + "lado_cuadrado_mdl")  # |giro de lado| = raíz de su cuadrado
    cmds.connectAttr(jo + ".rotateY", cuadrado + ".input1")
    cmds.connectAttr(jo + ".rotateY", cuadrado + ".input2")
    raiz = cmds.createNode("multiplyDivide", name=p + "lado_md")
    cmds.setAttr(raiz + ".operation", 3)  # potencia
    cmds.connectAttr(cuadrado + ".output", raiz + ".input1X")
    cmds.setAttr(raiz + ".input2X", 0.5)
    lado = _crear("multDoubleLinear", p + "lado_mdl")
    cmds.connectAttr(raiz + ".outputX", lado + ".input1")
    cmds.setAttr(lado + ".input2", controles.MIRADA_LADO)
    dial = _crear("multDoubleLinear", p + "lado_auto_mdl")
    cmds.connectAttr(lado + ".output", dial + ".input1")
    cmds.connectAttr(cabeza + ".auto_mirada", dial + ".input2")
    arriba = cmds.createNode("plusMinusAverage", name=p + "mirada_sup_pma")
    cmds.connectAttr(vertical, arriba + ".input1D[0]")
    cmds.connectAttr(dial + ".output", arriba + ".input1D[1]")
    abajo = cmds.createNode("plusMinusAverage", name=p + "mirada_inf_pma")
    cmds.setAttr(abajo + ".operation", 2)  # resta: el de abajo sube
    cmds.connectAttr(vertical, abajo + ".input1D[0]")
    cmds.connectAttr(dial + ".output", abajo + ".input1D[1]")
    return arriba + ".output1D", abajo + ".output1D"


def _sonrisa_al_parpado(p, lado, mejilla, cabeza="C_cabeza_CTRL"):
    """Lo que sube el párpado de abajo, en unidades del control de la mejilla: el control (``mejilla``) más la
    sonrisa de la comisura por la curva cóncava de ``controles.REACCIONES`` (``SONRISA_PARPADO``), por los diales
    «auto_mejillas» y «reactividad». Sin comisura (o sin control de la cabeza), solo el control."""
    comisura = nombres.control(lado, "comisura")
    if not cmds.objExists(comisura) or not cmds.objExists(cabeza):
        return mejilla
    cl = cmds.createNode("clamp", name=p + "sonrisa_clamp")
    cmds.setAttr(cl + ".maxR", 1.0)
    cmds.connectAttr(comisura + ".translateY", cl + ".inputR")
    salida = _curva_reaccion(cl + ".outputR", "concava", p + "sonrisa")
    for atributo in ("auto_mejillas", "reactividad"):
        _multiplicador_cabeza(atributo, cabeza)
        por = _crear("multDoubleLinear", "{}sonrisa_{}_mdl".format(p, atributo))
        cmds.connectAttr(salida, por + ".input1")
        cmds.connectAttr("{}.{}".format(cabeza, atributo), por + ".input2")
        salida = por + ".output"
    factor = _crear("multDoubleLinear", p + "sonrisa_mdl")
    cmds.connectAttr(salida, factor + ".input1")
    cmds.setAttr(factor + ".input2", controles.SONRISA_PARPADO)
    suma = cmds.createNode("plusMinusAverage", name=p + "mejilla_sonrisa_pma")
    cmds.connectAttr(mejilla, suma + ".input1D[0]")
    cmds.connectAttr(factor + ".output", suma + ".input1D[1]")
    return suma + ".output1D"


_EN_ARCO = "parpados_en_arco"  # atributo del nodo de datos: el rig ya llevaba los párpados en arco


def _con_pesos_de_antes(n):
    """¿Los pesos de los párpados (de cualquiera de los dos ojos) vienen de un rig de antes (``leer_respaldo``, de
    esta misma malla de ``n`` vértices: ``construir`` los pone en lugar de los calculados)?"""
    return pesos.parpados_de_antes((leer_respaldo() or {}).get("pesos") or {}, n)


def _parpados_en_arco(lado, skin=nombres.SKIN):
    """Los párpados giran la piel alrededor del centro del ojo. Con el skin lineal, la piel que va a medias con un
    párpado y con la cabeza se mueve por la cuerda del giro, más cerca del centro: junto al borde se mete en el ojo
    al cerrarlo (el de abajo, cuando cierra él solo todo el ojo, gira unos 70°; a medias, la cuerda acerca la piel
    hasta un 18 %). Esa piel va con dual quaternion: el skin en «weight blended», con ``blendWeights`` 1 donde
    pesan los párpados de ese lado (``pesos.mezcla_parpados``), gira por el arco, a la misma distancia del centro.
    Donde no pesan, los dos dan lo mismo: el resto de la cara sigue lineal.

    Con los pesos de un rig de antes que no iba en arco (pintados o no, no se distingue), todo sigue lineal: lo
    pintado se pintó viéndolo así (en O5, en arco, el parpadeo dobla más el párpado). El nodo de datos guarda si
    el rig va en arco (``_EN_ARCO``) para que al reconstruirlo siga igual. Devuelve cuántos vértices van en arco."""
    geometria = cmds.ls(cmds.skinCluster(skin, query=True, geometry=True) or [], long=True) \
        if cmds.objExists(skin) else []
    if not geometria:
        return 0
    tabla = leer_pesos(skin, geometria[0])
    nodo = nombres.DATOS
    antes = cmds.objExists(nodo) and cmds.attributeQuery(_EN_ARCO, node=nodo, exists=True) and \
        cmds.getAttr(nodo + "." + _EN_ARCO)
    en_arco = bool(antes) or not _con_pesos_de_antes(len(next(iter(tabla.values()), [])))
    if cmds.objExists(nodo):
        if not cmds.attributeQuery(_EN_ARCO, node=nodo, exists=True):
            cmds.addAttr(nodo, longName=_EN_ARCO, attributeType="bool")
        cmds.setAttr(nodo + "." + _EN_ARCO, en_arco)
    if not en_arco:
        return 0
    mezcla = pesos.mezcla_parpados(tabla, lado)
    indices = [i for i, b in enumerate(mezcla) if b > 0.0]
    if not indices:
        return 0
    _poner_mezcla(skin, geometria[0], indices, [mezcla[i] for i in indices])
    cmds.setAttr(skin + ".skinningMethod", 2)
    return len(indices)


def _arco_activo():
    """¿El rig lleva los párpados en arco (``_EN_ARCO`` en el nodo de datos, ``_parpados_en_arco``)?"""
    nodo = nombres.DATOS
    return bool(cmds.objExists(nodo) and cmds.attributeQuery(_EN_ARCO, node=nodo, exists=True)
                and cmds.getAttr(nodo + "." + _EN_ARCO))


def leer_mezcla(skin, malla):
    """Los ``blendWeights`` de ``skin`` en cada vértice de ``malla`` (0 lineal, 1 dual quaternion)."""
    sel = om.MSelectionList()
    sel.add(skin)
    fn = oma.MFnSkinCluster(sel.getDependNode(0))
    d = malla_maya.dag(malla_maya.forma_de(malla))
    comp = om.MFnSingleIndexedComponent()
    obj = comp.create(om.MFn.kMeshVertComponent)
    comp.addElements(list(range(om.MFnMesh(d).numVertices)))
    return list(fn.getBlendWeights(d, obj))


def _poner_mezcla(skin, malla, indices, valores):
    """Escribe los ``blendWeights`` de ``skin`` en los vértices ``indices`` de ``malla`` con MFnSkinCluster. Como
    ``poner_pesos``, con el plugin de FaceRig cargado entra en la cola de deshacer (``deshacer_maya.hacer``): Ctrl+Z
    devuelve los de antes, y Rehacer, estos. Sin eso, deshacer Pesos iniciales o Espejo después de pintar los
    párpados dejaba la piel en arco de los pesos deshechos."""
    def skin_y_vertices():  # por su nombre, como en poner_pesos: Maya deshace y rehace en orden
        sel = om.MSelectionList()
        sel.add(skin)
        comp = om.MFnSingleIndexedComponent()
        obj = comp.create(om.MFn.kMeshVertComponent)
        comp.addElements(list(indices))
        return oma.MFnSkinCluster(sel.getDependNode(0)), malla_maya.dag(malla_maya.forma_de(malla)), obj

    fn, d, obj = skin_y_vertices()
    nuevos = om.MDoubleArray(valores)
    if not deshacer_maya.se_graba():
        fn.setBlendWeights(d, obj, nuevos)
        return
    viejos = fn.getBlendWeights(d, obj)

    def escribir(lista):
        f, dd, o = skin_y_vertices()
        f.setBlendWeights(dd, o, lista)

    deshacer_maya.hacer(lambda: escribir(nuevos), lambda: escribir(viejos))


def _mezcla_en_skin(skin, malla):
    """Pone en todos los vértices de ``malla`` los ``blendWeights`` de ``skin`` que salen de sus pesos de ahora
    (``pesos.mezcla_ojos``: arco donde pesa algún párpado, lineal en el resto) y, si alguno va en arco, el skin en
    «weight blended». Devuelve cuántos van en arco."""
    mezcla = pesos.mezcla_ojos(leer_pesos(skin, malla))
    if not mezcla or (not any(mezcla) and cmds.getAttr(skin + ".skinningMethod") != 2):
        return 0  # sin párpados entre sus influencias, o todo lineal y ya lo estaba
    _poner_mezcla(skin, malla, range(len(mezcla)), mezcla)
    if any(mezcla):
        cmds.setAttr(skin + ".skinningMethod", 2)
    return sum(1 for b in mezcla if b > 0.0)


def accesorios_en_arco(unidos=None):
    """Los accesorios que se mueven con los párpados (unas pestañas) giran como la piel de la que copian los pesos: si
    la cabeza va en arco (``_parpados_en_arco``), su skin también, donde pesan los párpados; si no, con el párpado
    cerrando el ojo, irían por la cuerda y se meterían en la piel que va por el arco. ``unidos``: sus transforms (sin
    ellos, ``_accesorios_unidos``). Devuelve cuántos vértices van en arco."""
    if not _arco_activo():
        return 0
    if unidos is None:
        unidos = _accesorios_unidos(escena.leer())
    n = 0
    for t in unidos:
        forma = malla_maya.forma_de(t)
        for skin in cmds.ls(cmds.listHistory(forma, pruneDagObjects=True) or [], type="skinCluster") if forma else []:
            if skin.startswith("frn_") and skin != nombres.SKIN:
                n += _mezcla_en_skin(skin, t)
    return n


def arco_con_los_pesos(activar=False):
    """Qué piel va en arco sale de los pesos de los párpados (``_parpados_en_arco``): cuando cambian (espejo,
    restablecer, comprobar después de pintar) se vuelve a sacar con los de ahora, en la cabeza y en los accesorios;
    si no, la piel que gana peso de párpado iría por la cuerda entre vecinos que van por el arco (una abolladura al
    parpadear). Un rig de antes que iba lineal sigue así, salvo con ``activar``: sus pesos vuelven a ser los
    calculados, que son para el arco (``api.restablecer_pesos``; lineales, el parpadeo de O2 doblaba más). Devuelve
    cuántos vértices de la cabeza van en arco."""
    if not cmds.objExists(nombres.SKIN):
        return 0
    nodo = nombres.DATOS
    if activar and cmds.objExists(nodo):
        if not cmds.attributeQuery(_EN_ARCO, node=nodo, exists=True):
            cmds.addAttr(nodo, longName=_EN_ARCO, attributeType="bool")
        cmds.setAttr(nodo + "." + _EN_ARCO, True)
    geometria = cmds.ls(cmds.skinCluster(nombres.SKIN, query=True, geometry=True) or [], long=True)
    if not _arco_activo() or not geometria:
        return 0
    n = _mezcla_en_skin(nombres.SKIN, geometria[0])
    accesorios_en_arco()
    return n


def _tope_cierre(p, ctrl, rev, sup, inf, recorrido, lado, cierres=None):
    """Los párpados no se cruzan y el ojo cerrado no se abre: lo que el de arriba y el de abajo se cierran entre los
    dos (``sup`` - ``inf``, el de abajo en grados del de arriba: ``cambiar_reparto_parpado``), más lo que cierran el
    ojo las formas que mueven los párpados (``cierres``: grados a peso 1 de cada una, por su peso en el blendShape;
    negativos, lo que lo abren), con el ojo cerrado es justo el recorrido.

    Lo que cierra (o abre) el ojo todo lo que no es el parpadeo, contado como quedaría con el ojo cerrado
    (``_resto_cierre``: las formas, el párpado de abajo subido por su control o por la mejilla, el de arriba bajado o
    subido a mano y la mirada), se lo quitan los párpados por el parpadeo, repartido como la altura del cierre: el
    ojo va a velocidad constante de como lo dejan los controles a cerrado y los párpados se juntan justo con el
    parpadeo a 1 (antes, con entrecerrar o el párpado de abajo subido, se juntaban al 55-75% del parpadeo y se paraban
    de golpe; con el de arriba subido a mano, no llegaban a juntarse). Con el ojo cerrado, con lo que lo cierra quedan
    donde quedaban con el tope solo; con lo que lo abre (el de arriba subido a mano, el de abajo bajado) se juntan
    también repartido como la altura del cierre, así que uno pasa de donde se cierra al parpadear solo: con el de
    abajo bajado del todo, el de arriba baja de más un 70% (a la altura 0,3) de lo que se bajó aquel y junto al
    lagrimal se dan la vuelta 2-3 caras más en N3, O2 y O4 (con la altura a 0 o a 1, más). Lo que aún sobre (con el
    ojo abierto, al subir el de abajo y bajar el de arriba a la vez, o apretar a medio parpadeo) se les quita a los
    dos repartido igual, así que no se cruzan nunca; ese tope no hace nada mientras no se tocan."""
    exceso = cmds.createNode("plusMinusAverage", name=p + "exceso_pma")
    cmds.setAttr(exceso + ".operation", 2)  # resta
    cmds.connectAttr(sup + ".output1D", exceso + ".input1D[0]")
    # el de abajo, en grados del de arriba (``cambiar_reparto_parpado``; hasta que la autocomprobación lo mida,
    # los dos cierran lo mismo por grado)
    inf_reparto = _crear("multDoubleLinear", p + "inf_reparto_mdl")
    cmds.connectAttr(inf + ".output1D", inf_reparto + ".input1")
    cmds.setAttr(inf_reparto + ".input2", 1.0)
    cmds.connectAttr(inf_reparto + ".output", exceso + ".input1D[1]")
    cmds.setAttr(exceso + ".input1D[2]", recorrido)
    # lo que cierran las formas entre todas, con el signo cambiado (se resta: cuenta como cierre de más)
    de_formas = cmds.createNode("plusMinusAverage", name=p + "cierre_formas_pma")
    for k, (forma, grados) in enumerate(sorted((cierres or {}).items())):
        m = _crear("multDoubleLinear", p + _CIERRE_FORMA.format(forma))
        cmds.connectAttr(formas_maya.peso(forma), m + ".input1")
        cmds.setAttr(m + ".input2", -grados)
        cmds.connectAttr(m + ".output", "{}.input1D[{}]".format(de_formas, k))
    cmds.connectAttr(de_formas + ".output1D", exceso + ".input1D[3]")
    # lo que se quitan los párpados por el parpadeo (negativo: lo que se añaden)
    resto = _resto_cierre(p, de_formas, inf_reparto)
    quitar = _crear("multDoubleLinear", p + "resto_parpadeo_mdl")
    cmds.connectAttr(resto + ".output1D", quitar + ".input1")
    cmds.connectAttr(ctrl + ".parpadeo", quitar + ".input2")
    sin_resto = cmds.createNode("plusMinusAverage", name=p + "exceso_resto_pma")
    cmds.setAttr(sin_resto + ".operation", 2)
    cmds.connectAttr(exceso + ".output1D", sin_resto + ".input1D[0]")
    cmds.connectAttr(quitar + ".output", sin_resto + ".input1D[1]")
    tope = cmds.createNode("clamp", name=p + "exceso_clamp")
    cmds.setAttr(tope + ".maxR", 1e4)
    cmds.connectAttr(sin_resto + ".output1D", tope + ".inputR")
    # lo que se les quita en total
    neto = cmds.createNode("plusMinusAverage", name=p + "exceso_neto_pma")
    cmds.connectAttr(tope + ".outputR", neto + ".input1D[0]")
    cmds.connectAttr(quitar + ".output", neto + ".input1D[1]")
    reparto = cmds.createNode("multiplyDivide", name=p + "exceso_md")
    cmds.connectAttr(neto + ".output1D", reparto + ".input1X")
    cmds.connectAttr(rev + ".outputX", reparto + ".input2X")
    cmds.connectAttr(neto + ".output1D", reparto + ".input1Y")
    altura = _crear("multDoubleLinear", p + "altura_reparto_mdl")  # y lo que se le quita, en grados suyos
    cmds.connectAttr(ctrl + ".altura_cierre", altura + ".input1")
    cmds.setAttr(altura + ".input2", 1.0)
    cmds.connectAttr(altura + ".output", reparto + ".input2Y")
    sup_t = cmds.createNode("plusMinusAverage", name=p + "sup_tope_pma")
    cmds.setAttr(sup_t + ".operation", 2)
    cmds.connectAttr(sup + ".output1D", sup_t + ".input1D[0]")
    cmds.connectAttr(reparto + ".outputX", sup_t + ".input1D[1]")
    inf_t = cmds.createNode("plusMinusAverage", name=p + "inf_tope_pma")
    cmds.connectAttr(inf + ".output1D", inf_t + ".input1D[0]")
    cmds.connectAttr(reparto + ".outputY", inf_t + ".input1D[1]")
    cmds.connectAttr(sup_t + ".output1D", pesos.parpado(lado, "sup") + ".rotateX")
    cmds.connectAttr(inf_t + ".output1D", pesos.parpado(lado, "inf") + ".rotateX")


def _resto_cierre(p, de_formas, inf_reparto):
    """El nodo con lo que cerrarían el ojo, con el ojo cerrado, los controles que no son el parpadeo (en grados del
    párpado de arriba; negativo, lo que lo abren): lo que gira el de arriba la mirada y su control
    (``sigue_md.outputX``, ``manual_mdl``), menos lo que gira el de abajo la mirada (del todo con el ojo cerrado),
    su control y la mejilla (``sigue_md.outputY``, ``inf_0_mdl``, ``inf_1_mdl``) en grados del de arriba (por lo
    mismo que ``inf_reparto``, conectado: ``cambiar_reparto_parpado`` lo cambia), más lo que cierran las formas
    (``de_formas``, con el signo cambiado). Apretar no: con el ojo cerrado no gira los párpados."""
    resto_sup = cmds.createNode("plusMinusAverage", name=p + "resto_sup_pma")
    resto_inf = cmds.createNode("plusMinusAverage", name=p + "resto_inf_pma")
    for nodo, entradas in ((resto_sup, ("sigue_md.outputX", "manual_mdl.output")),
                           (resto_inf, ("sigue_md.outputY", "inf_0_mdl.output", "inf_1_mdl.output"))):
        k = 0
        for entrada in entradas:
            if cmds.objExists(p + entrada.split(".")[0]):
                cmds.connectAttr(p + entrada, "{}.input1D[{}]".format(nodo, k))
                k += 1
    en_grados = _crear("multDoubleLinear", p + "resto_inf_mdl")
    cmds.connectAttr(resto_inf + ".output1D", en_grados + ".input1")
    cmds.connectAttr(inf_reparto + ".input2", en_grados + ".input2")
    resto = cmds.createNode("plusMinusAverage", name=p + "resto_pma")
    cmds.setAttr(resto + ".operation", 2)  # resta
    cmds.connectAttr(resto_sup + ".output1D", resto + ".input1D[0]")
    cmds.connectAttr(en_grados + ".output", resto + ".input1D[1]")
    cmds.connectAttr(de_formas + ".output1D", resto + ".input1D[2]")
    return resto


# nodo del tope del cierre con lo que cierra el ojo una forma (detrás de "frn_<lado>_parpado_")
_CIERRE_FORMA = "cierre_{}_mdl"
# lo que cierra una forma con el ojo cerrado por debajo de lo cual no se mira tramo a tramo (en grados)
_CIERRE_MINIMO = 0.25
# formas cuyo control (``controles.conductores``) también sube el párpado de abajo (``_conectar_ojo``): nunca van
# solas, y con el párpado de abajo subido los dos se juntan más arriba (el tope quita lo que sobra repartido como
# la altura del cierre). Se miden con el ojo cerrado y su control puesto, con la forma y sin ella: medida sola,
# el tope le quitaba de más y entrecerrar con su control y el ojo cerrado dejaba una rendija de 1,7° en N3 y de
# 1,3° en N2 (así, 1,1 y 1,0°; medida en reposo, 0,9 y 0,4° pero cruzando más en el medio)
_CIERRE_CON_CONTROL = {"entrecerrar": "parpado_inf", "mejilla_arriba": "mejilla"}


def _cierres_formas(lado, mapa, pos, bs=nombres.BLENDSHAPE):
    """``{forma: grados}``: lo que cierra el ojo de ese lado cada forma de ``autocomprobar.FORMAS_CIERRE``
    que haya en el blendShape, tal como esté (también esculpida). ``mapa``: ``zonas.Mapa`` de la cabeza en
    reposo; sin él o sin el borde de ese ojo, nada."""
    if mapa is None or lado not in mapa.ojos or not cmds.objExists(bs):
        return {}
    presentes = formas_maya.alias(bs)
    centro, radio = pos[nombres.con_lado(lado, "ojo")], pesos.radio_parpado(pos, lado)
    salida = {}
    for base in autocomprobar_.FORMAS_CIERRE:
        forma = "{}_{}".format(base, lado)
        if forma in presentes:
            indices, deltas = formas_maya.leer(forma, bs)
            grados = autocomprobar_.cierre_forma(mapa.puntos, indices, deltas, mapa, lado, centro, radio)
            if grados is not None:
                salida[forma] = grados
    return salida


def _ajustar_cierres(mapa, pos, cabeza=None):
    """Vuelve a medir lo que cierran el ojo las formas (por si se han esculpido después de construir) y lo
    pone en el tope del cierre. Con ``cabeza`` (el rig ya hecho), con el ojo cerrado (``_cierres_cerrado``)."""
    for lado in nombres.LADOS:
        cierres = _cierres_formas(lado, mapa, pos)
        if cabeza is not None and cierres:
            cierres.update(_cierres_cerrado(cabeza, lado, mapa, pos, cierres))
        for forma, grados in cierres.items():
            nodo = "frn_{}_parpado_{}".format(lado, _CIERRE_FORMA.format(forma))
            if cmds.objExists(nodo):
                cmds.setAttr(nodo + ".input2", -grados)


def _cierres_cerrado(cabeza, lado, mapa, pos, formas_):
    """``{forma: grados}``: lo que el tope del cierre tiene que quitar al parpadeo por cada una de ``formas_`` a peso
    1, medido con el ojo de ese lado cerrado (parpadeo 1, a la altura del cierre de siempre): lo que cierra en el
    medio, sin dejar rendija en otro tramo (``autocomprobar.cierre_tope``). En reposo (``_cierres_formas``) no es
    lo mismo: la piel que mueve una forma no es la misma que se junta con el ojo cerrado (ojo_apretar en O4: 7°
    medidos en reposo y 5,2 con el ojo cerrado) y, con un tramo que se cierra menos que el medio, el tope deja ahí
    una rendija. Las de ``_CIERRE_CON_CONTROL``, con su control puesto (``_contexto_cierre``). Las que no se pueden
    medir así no salen."""
    p = "frn_{}_parpado_".format(lado)
    ctrl = nombres.control(lado, "parpado")
    if not cmds.objExists(ctrl) or not cmds.attributeQuery("parpadeo", node=ctrl, exists=True):
        return {}
    nodos = {f: p + _CIERRE_FORMA.format(f) for f in formas_}
    nodos = {f: n for f, n in nodos.items() if cmds.objExists(n)}
    centro, radio = pos[nombres.con_lado(lado, "ojo")], pesos.radio_parpado(pos, lado)
    cerrado = {ctrl + ".parpadeo": 1.0}

    def medir(contexto=None):
        puntos = posar_y_leer(cabeza, dict(cerrado, **(contexto or {})))
        return (autocomprobar_.medir_parpado(puntos, mapa, lado, centro, radio),
                autocomprobar_._faltas(puntos, mapa, lado, centro, radio, solo_medio=False))

    antes = {n: cmds.getAttr(n + ".input2") for n in nodos.values()}
    salida = {}
    try:
        for n in nodos.values():
            cmds.setAttr(n + ".input2", 0.0)
        base, perfil = medir()
        if base is None:
            return {}
        for forma, nodo in nodos.items():
            attr = formas_maya.peso(forma)
            entrada = cmds.listConnections(attr, source=True, destination=False, plugs=True) or []
            valor = cmds.getAttr(attr)
            contexto = _contexto_cierre(forma, lado)
            try:
                if entrada:
                    cmds.disconnectAttr(entrada[0], attr)
                sin, perfil_sin = base, perfil
                if contexto:  # sin la forma, con lo que hace su control a los párpados
                    cmds.setAttr(attr, 0.0)
                    sin, perfil_sin = medir(contexto)
                    if sin is None:
                        continue
                cmds.setAttr(attr, 1.0)
                con, perfil_con = medir(contexto)
                if con is None:
                    continue
                grados = sin - con
                if abs(grados) >= _CIERRE_MINIMO:  # lo que hace el tope en cada tramo: con él quitándole eso
                    cmds.setAttr(nodo + ".input2", -grados)
                    _, perfil_tope = medir(contexto)
                    cmds.setAttr(nodo + ".input2", 0.0)
                    grados = autocomprobar_.cierre_tope(perfil_sin, perfil_con, perfil_tope, grados)
                salida[forma] = grados
            finally:
                if entrada:
                    cmds.connectAttr(entrada[0], attr, force=True)
                else:
                    cmds.setAttr(attr, valor)
    finally:
        for n, v in antes.items():
            cmds.setAttr(n + ".input2", v)
    return salida


def _contexto_cierre(forma, lado):
    """``{control.translateY: 1.0}`` del control de ``forma`` (``"<base>_<lado>"``) si también sube el párpado de
    abajo (``_CIERRE_CON_CONTROL``) y está en la escena; si no, ``{}``."""
    base = forma[:-len(lado) - 1] if forma.endswith("_" + lado) else forma
    nombre = _CIERRE_CON_CONTROL.get(base)
    if not nombre:
        return {}
    control = nombres.control(lado, nombre)
    if not cmds.objExists(control) or not cmds.getAttr(control + ".translateY", settable=True):
        return {}
    return {control + ".translateY": 1.0}


def _conectar_retoque(ctrl, joint, unidad):
    """El joint de retoque se mueve lo que su control (en unidades del control) desde su sitio."""
    if not cmds.objExists(ctrl):
        return
    base = cmds.getAttr(joint + ".translate")[0]
    corto = ctrl.replace("_CTRL", "")
    md = _nodo("multiplyDivide", corto + "_md")
    cmds.connectAttr(ctrl + ".translate", md + ".input1")
    cmds.setAttr(md + ".input2", unidad, unidad, unidad, type="double3")
    suma = _nodo("plusMinusAverage", corto + "_pma")
    cmds.setAttr(suma + ".input3D[0]", base[0], base[1], base[2], type="double3")
    cmds.connectAttr(md + ".output", suma + ".input3D[1]")
    cmds.connectAttr(suma + ".output3D", joint + ".translate")


def _espacio_mirada(grupo, ctrl="C_mirada_CTRL"):
    """«Sigue a la cabeza» de la mirada: a 1 va con la cabeza; a 0 se queda fija en el mundo (los ojos
    siguen mirando al mismo sitio aunque la cabeza gire)."""
    if not cmds.objExists(ctrl) or not cmds.attributeQuery("sigue_cabeza", node=ctrl, exists=True):
        return
    ofs = nombres.desfase(ctrl)
    cabeza = cmds.listRelatives(ofs, parent=True, fullPath=True)[0]
    espacio = cmds.createNode("transform", name="C_mirada_ESPACIO", parent=grupo)
    mundo = cmds.createNode("transform", name="C_mirada_MUNDO", parent=grupo)
    pc = cmds.parentConstraint(cabeza, mundo, espacio, maintainOffset=True, name="frn_mirada_espacio_pc")[0]
    pesos_pc = cmds.parentConstraint(pc, query=True, weightAliasList=True)
    cmds.connectAttr(ctrl + ".sigue_cabeza", "{}.{}".format(pc, pesos_pc[0]))
    rev = _nodo("reverse", "mirada_espacio_rev")
    cmds.connectAttr(ctrl + ".sigue_cabeza", rev + ".inputX")
    cmds.connectAttr(rev + ".outputX", "{}.{}".format(pc, pesos_pc[1]))
    cmds.parent(ofs, espacio)


# forma de la cabeza con la piel de alrededor del ojo al doble de tamaño (plantilla cartoon)
_TAMANO_OJO = "tamano_ojo_{}"


def _formas_pupila(lado, ojo, centro_mundo):
    """Pupila más grande y más pequeña en la malla del ojo (blendShape propio, antes de su skin).
    Se calcula en el espacio del objeto, alrededor del centro del ojo (la guía, donde gira): el ojo mira
    a +Z. No vale el centro de la caja: la córnea abultada lo adelanta y la pupila saldría torcida."""
    if not ojo or not malla_maya.es_malla(ojo):
        return None
    transform = malla_maya.transform_de(ojo)
    bs = cmds.blendShape(transform, name="frn_{}_ojo_formas".format(lado), frontOfChain=True)[0]
    puntos = malla_maya.puntos(ojo, om.MSpace.kObject)
    inversa = om.MMatrix(cmds.xform(transform, query=True, worldSpace=True, matrix=True)).inverse()
    c = om.MPoint(*centro_mundo) * inversa
    centro = (c.x, c.y, c.z)
    for nombre, cantidad in (("pupila_grande", 0.6), ("pupila_pequena", -0.45)):
        indices, deltas = formas.pupila(puntos, centro, cantidad)
        formas_maya.anadir(ojo, nombre, indices, deltas, bs)
    return bs


def _conectar_pupila_y_tamano(lado, jo):
    """«pupila» (-1..1) y «tamano_ojo» del control de la mirada de ese lado (plantilla cartoon)."""
    ctrl = nombres.control(lado, "mirada")
    if not cmds.objExists(ctrl):
        return
    bs = "frn_{}_ojo_formas".format(lado)
    if cmds.attributeQuery("pupila", node=ctrl, exists=True) and cmds.objExists(bs):
        cl = _nodo("clamp", "{}_pupila_clamp".format(lado))
        cmds.setAttr(cl + ".maxR", 1.0)
        cmds.setAttr(cl + ".maxG", 1.0)
        cmds.connectAttr(ctrl + ".pupila", cl + ".inputR")
        neg = _nodo("multDoubleLinear", "{}_pupila_neg_mdl".format(lado))
        cmds.connectAttr(ctrl + ".pupila", neg + ".input1")
        cmds.setAttr(neg + ".input2", -1.0)
        cmds.connectAttr(neg + ".output", cl + ".inputG")
        cmds.connectAttr(cl + ".outputR", formas_maya.peso("pupila_grande", bs))
        cmds.connectAttr(cl + ".outputG", formas_maya.peso("pupila_pequena", bs))
    if cmds.attributeQuery("tamano_ojo", node=ctrl, exists=True):
        # el ojo crece alrededor de su centro y la piel de alrededor le sigue con su forma (peso tamano_ojo - 1,
        # pesos.tamano_ojo), sin doblarse; los párpados no crecen: siguen girando sobre el ojo ya grande
        for e in "XYZ":
            cmds.connectAttr(ctrl + ".tamano_ojo", "{}.scale{}".format(jo, e))
        forma = _TAMANO_OJO.format(lado)
        if formas_maya.existe() and forma in formas_maya.alias():
            menos = _nodo("addDoubleLinear", "{}_tamano_ojo_adl".format(lado))
            cmds.connectAttr(ctrl + ".tamano_ojo", menos + ".input1")
            cmds.setAttr(menos + ".input2", -1.0)
            cmds.connectAttr(menos + ".output", formas_maya.peso(forma))
            _rendija_con_tamano(lado, ctrl)
        else:  # sin la forma (no debería pasar): los párpados crecen con el ojo, como antes
            for j in (pesos.parpado(lado, "sup"), pesos.parpado(lado, "inf")):
                for e in "XYZ":
                    cmds.connectAttr(ctrl + ".tamano_ojo", "{}.scale{}".format(j, e))


def _rendija_con_tamano(lado, ctrl):
    """Las formas de la rendija de ese ojo (``_RENDIJA``) crecen con él: se hacen con el ojo a tamaño 1 y, con
    la piel del párpado ``tamano_ojo`` veces más lejos del centro (la forma del tamaño; los párpados no crecen),
    tienen que mover otro tanto para girar lo mismo. Si no, con el ojo grande vuelve la rendija y con el ojo
    pequeño los párpados se pasan. Su peso (lo que cierra su párpado, ``_conectar_ojo``) por ``tamano_ojo``."""
    p = "frn_{}_parpado_".format(lado)
    cierre = p + "cierre_md"
    if not cmds.objExists(cierre):
        return
    presentes = formas_maya.alias()
    por_tamano = None
    for cual, eje in (("sup", "X"), ("inf", "Y")):
        forma = _RENDIJA.format(cual, lado)
        if forma not in presentes:
            continue
        if por_tamano is None:
            por_tamano = cmds.createNode("multiplyDivide", name=p + "rendija_tamano_md")
        cmds.connectAttr(cierre + ".output" + eje, por_tamano + ".input1" + eje)
        cmds.connectAttr(ctrl + ".tamano_ojo", por_tamano + ".input2" + eje)
        cmds.connectAttr(por_tamano + ".output" + eje, formas_maya.peso(forma), force=True)


def _estirar(mallas, jc, pos, med, partes=None, ctrl="C_estirar_CTRL", accesorios=()):
    """Estirar y aplastar la cabeza entera (cara, ojos, dientes, lengua, sus partes y los accesorios) con un squash
    después del skin. Lo que queda por debajo de su base (el cuello, el pelo largo) no se mueve: el squash empieza
    suave en la base (``startSmoothness``) para que no se doble ahí."""
    if not cmds.objExists(ctrl):
        return None
    piezas = []
    nombres_ = [mallas.get(k) for k in ("cabeza", "ojo_L", "ojo_R", "dientes_sup", "dientes_inf", "lengua")]
    nombres_ += [p for lista in (partes or {}).values() for p in lista]
    nombres_ += list(accesorios)
    for n in nombres_:
        if n and malla_maya.es_malla(n):
            t = cmds.ls(malla_maya.transform_de(n), long=True)[0]
            if t not in piezas:  # dientes de arriba y de abajo en una malla: una vez
                piezas.append(t)
    deformador, mango = cmds.nonLinear(piezas, type="squash", name="frn_estirar")
    D = med["D"]
    base = pos["C_menton"][1] - 0.25 * D
    alto = max(med["y_arriba"] - base, D)
    cmds.xform(mango, worldSpace=True, translation=(0.0, base, pos["L_ojo"][2] - 0.6 * D))
    cmds.xform(mango, worldSpace=True, scale=(alto, alto, alto))
    cmds.setAttr(deformador + ".lowBound", 0.0)
    cmds.setAttr(deformador + ".highBound", 1.0)
    # con 0 (lo de Maya) el ensanche empieza de golpe en la base y la piel y el pelo que la cruzan se doblan en ella
    # (la pendiente salta ~4,7 en un perfil vertical; con 1, ~0,05)
    cmds.setAttr(deformador + ".startSmoothness", 1.0)
    cmds.parent(mango, jc)
    md = _nodo("multDoubleLinear", "estirar_mdl")
    cmds.connectAttr(ctrl + ".translateY", md + ".input1")
    cmds.setAttr(md + ".input2", 0.5)
    cmds.connectAttr(md + ".output", deformador + ".factor")
    return deformador


# Labios pegajosos: cada franja se despega en una ventana de apertura centrada en k·despegar (k = 1 en el centro,
# 0,3 en las comisuras: ``franja_despegue``) que mide DESPEGUE_ANCHO·k·despegar y nunca menos de DESPEGUE_MINIMO
# (unos 5 pasos de 24). Con [0,6·k, k]·despegar casi todo el peso caía en uno o dos pasos (la franja 3, de 0,24 a
# 0,03 en uno: el labio de arriba saltaba 0,016-0,023 D) y con «despegar» al mínimo todas se soltaban antes de 0,1
# de apertura; con un mínimo de 0,12, la franja de las comisuras aún caía casi entera en un paso.
DESPEGUE_ANCHO = 1.0
DESPEGUE_MINIMO = 0.2
# ...y que acaba, como muy tarde, con la mandíbula abierta del todo (translateY = -1): centrada, con «despegar» por
# encima de 2/3 la ventana del centro se salía del rango y, abierta del todo, la boca seguía pegada (con «despegar» a
# 1, la franja del centro a 1 y «Cerrar labios» a 0,5: el labio de arriba bajaba en V hasta media boca; en v3, que
# acababa en despegar, abierta del todo siempre estaba suelta)
DESPEGUE_FIN = 1.0
# «Cerrar labios» sigue puesto mientras el centro siga pegado (``_cerrar_labios_pegado``), con la ventana del centro
# pero de este ancho como poco: se soltaba con la franja del centro y, con «despegar» al mínimo, de golpe
DESPEGUE_CERRAR_MINIMO = 0.3


def franja_despegue(banda, n=None):
    """El k de la franja ``banda`` (1 el centro, ``N_PEGAR`` las comisuras): se despega hacia k·despegar."""
    n = formas.N_PEGAR if n is None else n
    return 1.0 - 0.7 * (banda - 1) / float(max(n - 1, 1))


def ventana_despegue(k, despegar, minimo=DESPEGUE_MINIMO):
    """``(desde, hasta)``: la apertura en que se despega una franja de k (``franja_despegue``), centrada en
    k·despegar, de DESPEGUE_ANCHO·k·despegar de ancho y nunca menos de ``minimo``, y que acaba como muy tarde en
    DESPEGUE_FIN, abierta del todo (lo que hace la red de ``_ventana_despegue``)."""
    centro = k * despegar
    media = max(0.5 * DESPEGUE_ANCHO * k * despegar, 0.5 * minimo)
    return centro - media, min(centro + media, DESPEGUE_FIN)


def _ventana_despegue(ctrl, apertura, prefijo, k, minimo):
    """Red de ``ventana_despegue``: un remapValue suave de 1 (pegado) a 0 (suelto) con la apertura; devuelve su
    salida. La media ventana es un clamp (con el mínimo) de despegar·k·DESPEGUE_ANCHO/2, y el final, otro (hasta
    DESPEGUE_FIN)."""
    centro = _nodo("multDoubleLinear", prefijo + "centro_mdl")
    cmds.connectAttr(ctrl + ".despegar", centro + ".input1")
    cmds.setAttr(centro + ".input2", k)
    media = _nodo("multDoubleLinear", prefijo + "media_mdl")
    cmds.connectAttr(ctrl + ".despegar", media + ".input1")
    cmds.setAttr(media + ".input2", 0.5 * DESPEGUE_ANCHO * k)
    tope = _nodo("clamp", prefijo + "media_clamp")
    cmds.setAttr(tope + ".minR", 0.5 * minimo)
    cmds.setAttr(tope + ".maxR", 10.0)
    cmds.connectAttr(media + ".output", tope + ".inputR")
    desde = _nodo("plusMinusAverage", prefijo + "desde_pma")
    cmds.setAttr(desde + ".operation", 2)  # resta
    cmds.connectAttr(centro + ".output", desde + ".input1D[0]")
    cmds.connectAttr(tope + ".outputR", desde + ".input1D[1]")
    hasta = _nodo("plusMinusAverage", prefijo + "hasta_pma")
    cmds.connectAttr(centro + ".output", hasta + ".input1D[0]")
    cmds.connectAttr(tope + ".outputR", hasta + ".input1D[1]")
    fin = _nodo("clamp", prefijo + "hasta_clamp")  # otro clamp: con el de la media habría un ciclo entre nodos
    cmds.setAttr(fin + ".maxR", DESPEGUE_FIN)
    cmds.connectAttr(hasta + ".output1D", fin + ".inputR")
    rv = _nodo("remapValue", prefijo + "despegue_rv")
    cmds.connectAttr(apertura, rv + ".inputValue")
    cmds.connectAttr(desde + ".output1D", rv + ".inputMin")
    cmds.connectAttr(fin + ".outputR", rv + ".inputMax")
    cmds.setAttr(rv + ".outputMin", 1.0)
    cmds.setAttr(rv + ".outputMax", 0.0)
    for j in (0, 1):
        cmds.setAttr("{}.value[{}].value_Interp".format(rv, j), 2)  # suave
    return rv + ".outValue"


def _conectar_pegajosos(bs, ctrl="C_boca_CTRL"):
    """Peso de cada franja = pegajosos · apertura / APERTURA_PEGAR · (1 - despegue de la franja).

    Las comisuras se despegan antes (hacia «despegar» · 0,3) y el centro el último (hacia «despegar»), cada una a lo
    largo de su ventana (``ventana_despegue``): a medias en k·despegar.
    """
    neg = _nodo("multDoubleLinear", "pegar_apertura_mdl")
    cmds.connectAttr("C_mandibula_CTRL.translateY", neg + ".input1")
    cmds.setAttr(neg + ".input2", -1.0)
    cl = _nodo("clamp", "pegar_apertura_clamp")
    cmds.setAttr(cl + ".maxR", 10.0)
    cmds.connectAttr(neg + ".output", cl + ".inputR")
    apertura = cl + ".outputR"
    ratio = _nodo("multDoubleLinear", "pegar_ratio_mdl")
    cmds.connectAttr(apertura, ratio + ".input1")
    cmds.setAttr(ratio + ".input2", 1.0 / formas.APERTURA_PEGAR)
    fuerza = _nodo("multDoubleLinear", "pegar_fuerza_mdl")
    cmds.connectAttr(ratio + ".output", fuerza + ".input1")
    cmds.connectAttr(ctrl + ".pegajosos", fuerza + ".input2")
    centro = None
    for banda in range(1, formas.N_PEGAR + 1):
        p = "pegar{}_".format(banda)
        pegado = _ventana_despegue(ctrl, apertura, p, franja_despegue(banda), DESPEGUE_MINIMO)
        if banda == 1:  # la del centro (k = 1)
            centro = pegado
        peso = _nodo("multDoubleLinear", p + "peso_mdl")
        cmds.connectAttr(fuerza + ".output", peso + ".input1")
        cmds.connectAttr(pegado, peso + ".input2")
        cmds.connectAttr(peso + ".output", formas_maya.peso(formas.nombre_pegar(banda), bs))
    _cerrar_labios_pegado(ctrl, apertura)
    _sonrisa_abierta_pegada(bs, ctrl, centro)


def _sonrisa_abierta_pegada(bs, ctrl, centro):
    """Con los labios pegajosos, el correctivo de la sonrisa con la boca abierta (``sonrisa_abierta_corr`` de cada
    lado) solo hace lo que deja suelto el centro: peso · (1 - pegajosos · lo que sigue pegada la franja del centro,
    ``centro``). El correctivo baja el centro del labio de abajo (lo que la sonrisa lo sube con los labios juntos) y
    las franjas solo cierran lo que abre la mandíbula, así que con la sonrisa, los labios pegajosos y la boca apenas
    abierta el centro se abría donde los labios siguen pegados (con las dos sonrisas y la mandíbula a -0,2, 0,011 D en
    CHICO_REALISTA; en v3, cerrado). Despegado el centro, el correctivo vuelve entero; sin labios pegajosos (0, lo de
    siempre), no cambia nada."""
    corregidas = [f for f in (nombres.forma("sonrisa_abierta_corr", lado) for lado in nombres.LADOS)
                  if cmds.objExists("frn_{}_abierta_peso_mdl".format(f))]
    if centro is None or not corregidas:
        return
    pegado = _nodo("multDoubleLinear", "sonrisa_pegada_mdl")
    cmds.connectAttr(ctrl + ".pegajosos", pegado + ".input1")
    cmds.connectAttr(centro, pegado + ".input2")
    suelto = _nodo("reverse", "sonrisa_pegada_rev")
    cmds.connectAttr(pegado + ".output", suelto + ".inputX")
    for f in corregidas:
        peso = _nodo("multDoubleLinear", f + "_pegada_mdl")
        cmds.connectAttr("frn_{}_abierta_peso_mdl.output".format(f), peso + ".input1")
        cmds.connectAttr(suelto + ".outputX", peso + ".input2")
        cmds.connectAttr(peso + ".output", formas_maya.peso(f, bs), force=True)


def _cerrar_labios_pegado(ctrl, apertura):
    """Con los labios pegajosos, «Cerrar labios» no se suelta al abrir mientras el centro siga pegado:
    peso = suelta + (1 - suelta) · pegajosos · (lo que sigue pegado el centro). Si no, al abrir un poco
    volvería el hueco del modelo y los labios se separarían aunque estén pegados. Lo que sigue pegado el centro, con
    su propia ventana (la de la franja del centro, de DESPEGUE_CERRAR_MINIMO de ancho como poco): con la de la
    franja, y «despegar» al mínimo, «Cerrar labios» caía casi del todo en un paso."""
    suelta, mdl = "frn_cerrar_labios_suelta_rv", "frn_cerrar_labios_suelta_mdl"
    if not all(cmds.objExists(n) for n in (suelta, mdl)):
        return
    centro = _ventana_despegue(ctrl, apertura, "cerrar_labios_pegado_", 1.0, DESPEGUE_CERRAR_MINIMO)
    pegado = _nodo("multDoubleLinear", "cerrar_labios_pegado_mdl")
    cmds.connectAttr(ctrl + ".pegajosos", pegado + ".input1")
    cmds.connectAttr(centro, pegado + ".input2")
    resto = _nodo("reverse", "cerrar_labios_suelta_rev")
    cmds.connectAttr(suelta + ".outValue", resto + ".inputX")
    extra = _nodo("multDoubleLinear", "cerrar_labios_pegado_extra_mdl")
    cmds.connectAttr(resto + ".outputX", extra + ".input1")
    cmds.connectAttr(pegado + ".output", extra + ".input2")
    suma = _nodo("plusMinusAverage", "cerrar_labios_suelta_pma")
    cmds.connectAttr(suelta + ".outValue", suma + ".input1D[0]")
    cmds.connectAttr(extra + ".output", suma + ".input1D[1]")
    cmds.connectAttr(suma + ".output1D", mdl + ".input2", force=True)


NOMBRES_MULTIPLICADOR = {"reactividad": "Reactividad", "arrugas": "Arrugas", "auto_mejillas": "Auto mejillas",
                         "auto_mirada": "Auto mirada", "auto_boca": "Auto boca"}


def _curva_reaccion(entrada, curva, prefijo):
    """Red de ``controles.curva_reaccion`` sobre el plug ``entrada`` (ya recortado a 0..1); devuelve su salida."""
    if curva == "concava":
        cuadrado = _crear("multDoubleLinear", prefijo + "_cuadrado_mdl")
        cmds.connectAttr(entrada, cuadrado + ".input1")
        cmds.connectAttr(entrada, cuadrado + ".input2")
        return cuadrado + ".output"
    if curva == "suave":  # 3x² - 2x³ = x²·(3 - 2x)
        cuadrado = _crear("multDoubleLinear", prefijo + "_cuadrado_mdl")
        cmds.connectAttr(entrada, cuadrado + ".input1")
        cmds.connectAttr(entrada, cuadrado + ".input2")
        tres = _crear("multDoubleLinear", prefijo + "_menos2x_mdl")
        cmds.connectAttr(entrada, tres + ".input1")
        cmds.setAttr(tres + ".input2", -2.0)
        mas = _crear("addDoubleLinear", prefijo + "_3menos2x_adl")
        cmds.connectAttr(tres + ".output", mas + ".input1")
        cmds.setAttr(mas + ".input2", 3.0)
        suave = _crear("multDoubleLinear", prefijo + "_suave_mdl")
        cmds.connectAttr(cuadrado + ".output", suave + ".input1")
        cmds.connectAttr(mas + ".output", suave + ".input2")
        return suave + ".output"
    return entrada


def _reaccion(forma_, k, r, cabeza="C_cabeza_CTRL"):
    """Red de una reacción (``controles.Reaccion``, con su lado) de la forma: su canal por la escala, recortado a
    0..1, por su curva, por su dial y por «reactividad» del control de la cabeza. Devuelve el conductor
    ``(nodo, atributo, factor)`` que entra en la suma de la forma, o None si la fuente no está en el rig."""
    if not cmds.objExists(r.fuente) or not cmds.attributeQuery(r.canal, node=r.fuente, exists=True):
        return None
    prefijo = "frn_{}_reac{}".format(forma_, k)
    escala = _crear("multDoubleLinear", prefijo + "_escala_mdl")
    cmds.connectAttr("{}.{}".format(r.fuente, r.canal), escala + ".input1")
    cmds.setAttr(escala + ".input2", r.escala)
    cl = _crear("clamp", prefijo + "_clamp")
    cmds.setAttr(cl + ".maxR", 1.0)
    cmds.connectAttr(escala + ".output", cl + ".inputR")
    salida = _curva_reaccion(cl + ".outputR", r.curva, prefijo)
    for atributo in (r.dial, "reactividad"):
        _multiplicador_cabeza(atributo, cabeza)
        por = _crear("multDoubleLinear", "{}_{}_mdl".format(prefijo, atributo))
        cmds.connectAttr(salida, por + ".input1")
        cmds.connectAttr("{}.{}".format(cabeza, atributo), por + ".input2")
        salida = por + ".output"
    nodo, atributo = salida.split(".", 1)
    return (nodo, atributo, r.factor)


def _multiplicador_cabeza(atributo, cabeza="C_cabeza_CTRL"):
    """El atributo (``formas.MULTIPLICADORES``) en el control de la cabeza, de 0 a 2 y 1 de partida; se ve en el
    Channel Box pero no se anima con la cara (no es «keyable»: las pistas y las poses no lo tocan)."""
    if not cmds.attributeQuery(atributo, node=cabeza, exists=True):
        cmds.addAttr(cabeza, longName=atributo, niceName=NOMBRES_MULTIPLICADOR.get(atributo, atributo),
                     attributeType="double", minValue=0.0, maxValue=2.0, defaultValue=1.0)
        cmds.setAttr(cabeza + "." + atributo, channelBox=True)


def _conectar_forma(bs, forma_, conductores, suelta=None):
    """Peso de la forma = suma de sus conductores, como ``controles.peso_forma``: de 0 a 1 con un conductor;
    con varios, pasa de 1 sin esquina hasta 1 + SATURACION. Las que se aflojan al abrir la boca (los correctivos
    de la mandíbula atrás y de lado), por ``controles.factor_al_abrir``; las que solo hacen algo con la mandíbula
    cerrada más allá del reposo, por ``controles.factor_al_cerrar``; y las que solo con la boca abierta (el
    correctivo de la sonrisa), por ``controles.factor_solo_al_abrir``. Con ``suelta`` (apertura de la
    mandíbula, en unidades del control), la forma se apaga al abrir la boca hasta esa apertura, y nunca en menos de
    ``formas.SUELTA_MINIMA``, con la curva de ``formas.curva_suelta``: así «Cerrar labios» junta los labios en reposo
    y los deja como están modelados con la boca abierta, sin tirón del labio de arriba aunque el hueco del modelo sea
    pequeño, y con la boca apenas abierta suelta como antes."""
    if not conductores:
        return
    pma = _nodo("plusMinusAverage", forma_ + "_suma")
    for k, (ctrl, canal, factor) in enumerate(conductores):
        mdl = _nodo("multDoubleLinear", "{}_{}_mdl".format(forma_, k))
        cmds.connectAttr("{}.{}".format(ctrl, canal), mdl + ".input1")
        cmds.setAttr(mdl + ".input2", factor)
        cmds.connectAttr(mdl + ".output", "{}.input1D[{}]".format(pma, k))
    cl = _nodo("clamp", forma_ + "_clamp")
    cmds.setAttr(cl + ".maxR", 1.0)
    cmds.connectAttr(pma + ".output1D", cl + ".inputR")
    peso = cl + ".outputR"
    if len(conductores) > 1:  # lo recortado a 1, más u - u²/(4k) con u = lo que pasa de 1 (recortado a 0..2k)
        k = controles.SATURACION
        pasa = _nodo("addDoubleLinear", forma_ + "_pasa_adl")
        cmds.connectAttr(pma + ".output1D", pasa + ".input1")
        cmds.setAttr(pasa + ".input2", -1.0)
        cmds.connectAttr(pasa + ".output", cl + ".inputG")
        cmds.setAttr(cl + ".maxG", 2.0 * k)
        cuadrado = _nodo("multDoubleLinear", forma_ + "_pasa_cuadrado_mdl")
        cmds.connectAttr(cl + ".outputG", cuadrado + ".input1")
        cmds.connectAttr(cl + ".outputG", cuadrado + ".input2")
        resta = _nodo("multDoubleLinear", forma_ + "_pasa_resta_mdl")
        cmds.connectAttr(cuadrado + ".output", resta + ".input1")
        cmds.setAttr(resta + ".input2", -1.0 / (4.0 * k))
        total = _nodo("plusMinusAverage", forma_ + "_peso_pma")
        cmds.connectAttr(cl + ".outputR", total + ".input1D[0]")
        cmds.connectAttr(cl + ".outputG", total + ".input1D[1]")
        cmds.connectAttr(resta + ".output", total + ".input1D[2]")
        peso = total + ".output1D"
    afloja = controles.aflojar_al_abrir(forma_)
    if afloja is not None and cmds.objExists("C_mandibula_CTRL"):  # × de 1 cerrada a ``afloja`` abierta, en línea
        abre = _nodo("multDoubleLinear", forma_ + "_abrir_mdl")
        cmds.connectAttr("C_mandibula_CTRL.translateY", abre + ".input1")
        cmds.setAttr(abre + ".input2", -1.0)
        rv = _nodo("remapValue", forma_ + "_abrir_rv")
        cmds.connectAttr(abre + ".output", rv + ".inputValue")
        cmds.setAttr(rv + ".inputMin", 0.0)
        cmds.setAttr(rv + ".inputMax", 1.0)
        cmds.setAttr(rv + ".outputMin", 1.0)
        cmds.setAttr(rv + ".outputMax", float(afloja))
        for j in (0, 1):
            cmds.setAttr("{}.value[{}].value_Interp".format(rv, j), 1)  # en línea
        aflojado = _nodo("multDoubleLinear", forma_ + "_abrir_peso_mdl")
        cmds.connectAttr(peso, aflojado + ".input1")
        cmds.connectAttr(rv + ".outValue", aflojado + ".input2")
        peso = aflojado + ".output"
    if forma_ in controles.SOLO_AL_CERRAR and cmds.objExists("C_mandibula_CTRL"):  # × de 0 en reposo a 1 cerrada
        rv = _nodo("remapValue", forma_ + "_cerrar_rv")
        cmds.connectAttr("C_mandibula_CTRL.translateY", rv + ".inputValue")
        cmds.setAttr(rv + ".inputMin", 0.0)
        cmds.setAttr(rv + ".inputMax", controles.CIERRE_MANDIBULA)
        cmds.setAttr(rv + ".outputMin", 0.0)
        cmds.setAttr(rv + ".outputMax", 1.0)
        for j in (0, 1):
            cmds.setAttr("{}.value[{}].value_Interp".format(rv, j), 1)  # en línea
        cerrada = _nodo("multDoubleLinear", forma_ + "_cerrar_peso_mdl")
        cmds.connectAttr(peso, cerrada + ".input1")
        cmds.connectAttr(rv + ".outValue", cerrada + ".input2")
        peso = cerrada + ".output"
    if controles.solo_al_abrir(forma_):  # × de 0 cerrada a 1 abierta del todo, en línea (sin mandíbula, nada)
        if not cmds.objExists("C_mandibula_CTRL"):
            return
        abre = _nodo("multDoubleLinear", forma_ + "_abierta_mdl")
        cmds.connectAttr("C_mandibula_CTRL.translateY", abre + ".input1")
        cmds.setAttr(abre + ".input2", -1.0)
        cl_abre = _nodo("clamp", forma_ + "_abierta_clamp")
        cmds.setAttr(cl_abre + ".maxR", 1.0)
        cmds.connectAttr(abre + ".output", cl_abre + ".inputR")
        abierta = _nodo("multDoubleLinear", forma_ + "_abierta_peso_mdl")
        cmds.connectAttr(peso, abierta + ".input1")
        cmds.connectAttr(cl_abre + ".outputR", abierta + ".input2")
        peso = abierta + ".output"
    atributo = formas.multiplicador(forma_)
    if atributo is not None:  # reacción y arrugas: × el atributo del control de la cabeza
        _multiplicador_cabeza(atributo)
        por = _nodo("multDoubleLinear", forma_ + "_" + atributo + "_mdl")
        cmds.connectAttr(peso, por + ".input1")
        cmds.connectAttr("C_cabeza_CTRL." + atributo, por + ".input2")
        peso = por + ".output"
    if controles.exagerable(forma_) and cmds.objExists(_CABEZA) and \
            cmds.attributeQuery(EXAGERACION, node=_CABEZA, exists=True):  # cartoon: × la exageración
        por = _nodo("multDoubleLinear", forma_ + "_exagerar_mdl")
        cmds.connectAttr(peso, por + ".input1")
        cmds.connectAttr("{}.{}".format(_CABEZA, EXAGERACION), por + ".input2")
        peso = por + ".output"
    if not suelta:
        cmds.connectAttr(peso, formas_maya.peso(forma_, bs))
        return
    neg = _nodo("multDoubleLinear", forma_ + "_apertura_mdl")
    cmds.connectAttr("C_mandibula_CTRL.translateY", neg + ".input1")
    cmds.setAttr(neg + ".input2", -1.0)
    ancho, curva = formas.curva_suelta(suelta)
    rv = _nodo("remapValue", forma_ + "_suelta_rv")
    cmds.connectAttr(neg + ".output", rv + ".inputValue")
    cmds.setAttr(rv + ".inputMin", 0.0)
    cmds.setAttr(rv + ".inputMax", ancho)
    cmds.setAttr(rv + ".outputMin", 0.0)
    cmds.setAttr(rv + ".outputMax", 1.0)
    for j, (t, queda, interp) in enumerate(curva):  # la curva ya es lo que queda puesto, de 1 a 0
        cmds.setAttr("{}.value[{}].value_Position".format(rv, j), t)
        cmds.setAttr("{}.value[{}].value_FloatValue".format(rv, j), queda)
        cmds.setAttr("{}.value[{}].value_Interp".format(rv, j), interp)
    mdl = _nodo("multDoubleLinear", forma_ + "_suelta_mdl")
    cmds.connectAttr(peso, mdl + ".input1")
    cmds.connectAttr(rv + ".outValue", mdl + ".input2")
    cmds.connectAttr(mdl + ".output", formas_maya.peso(forma_, bs))


_CABEZA = "C_cabeza_CTRL"
# cartoon: las formas de expresión se multiplican por esto (de 0,5 a 2; 1 de partida): «exagerar» todo el gesto, más
# allá del tope de los controles, sin tocar los correctivos ni la mandíbula
EXAGERACION = "exageracion"


def _exageracion(cabeza=_CABEZA):
    if cmds.objExists(cabeza) and not cmds.attributeQuery(EXAGERACION, node=cabeza, exists=True):
        cmds.addAttr(cabeza, longName=EXAGERACION, niceName="Exageración", attributeType="double", minValue=0.5,
                     maxValue=2.0, defaultValue=1.0)
        cmds.setAttr(cabeza + "." + EXAGERACION, channelBox=True)


def _conectar_combinacion(bs, forma_, pareja):
    """El peso del correctivo de combinación ``forma_``: el de una forma de la pareja por el de la otra."""
    alias = formas_maya.alias(bs)
    if forma_ not in alias or not all(x in alias for x in pareja):
        return
    mdl = _nodo("multDoubleLinear", forma_ + "_comb_mdl")
    cmds.connectAttr(formas_maya.peso(pareja[0], bs), mdl + ".input1")
    cmds.connectAttr(formas_maya.peso(pareja[1], bs), mdl + ".input2")
    cmds.connectAttr(mdl + ".output", formas_maya.peso(forma_, bs))


# Mapas de arrugas para el render: un nodo con un atributo por zona (de 0 a 1, lo que está puesta la forma de arrugas
# de esa zona, ya con el dial «arrugas»), para mezclar en el material mapas de normales o de color arrugados
# (como hacen MetaHuman o los juegos: una máscara por zona y un peso animado). Se conecta a mano en el material.
MAPAS_ARRUGAS = "frn_mapas_arrugas"
ZONAS_ARRUGAS = (("frente", "arrugas_frente"), ("entrecejo", "arrugas_entrecejo"), ("patas_gallo", "patas_gallo"),
                 ("nariz", "arrugas_nariz"), ("surco", "surco_nasogeniano"), ("menton", "arrugas_menton"))


def _mapas_arrugas(bs, lista):
    hay = [(zona, f) for zona, base in ZONAS_ARRUGAS for f in (base, base + "_L", base + "_R") if f in lista]
    if not hay:
        return None
    nodo = cmds.createNode("network", name=MAPAS_ARRUGAS)
    for zona, f in hay:
        atributo = zona + (f[-2:] if f[-2:] in ("_L", "_R") else "")
        cmds.addAttr(nodo, longName=atributo, attributeType="double", minValue=0.0, maxValue=2.0)
        lim = _nodo("clamp", "mapa_{}_clamp".format(atributo))
        cmds.setAttr(lim + ".maxR", 1.0)
        cmds.connectAttr(formas_maya.peso(f, bs), lim + ".inputR")
        cmds.connectAttr(lim + ".outputR", "{}.{}".format(nodo, atributo))
    return nodo


# Carne: dos deformadores detrás del skin de la cabeza, apagados de partida (diales del control de la cabeza, de 0 a
# 1): «carne_suave», un deltaMush que suaviza los pellizcos del skin (mandíbula, cuello, mejillas) sin tocar los
# bordes de labios, párpados y nariz; y «carne_inercia», un jiggle que da inercia a mofletes y papada al mover rápido
# la cabeza o la mandíbula (va con el fotograma anterior: para verlo bien, Cached Playback o un cache antes de render).
CARNE = (("carne_suave", "Carne suave", "frn_carne_deltaMush"), ("carne_inercia", "Carne con inercia",
                                                                  "frn_carne_jiggle"))
CARNE_MUSH = (10, 0.5, 0.4)          # iteraciones, paso e inwardConstraint del deltaMush
CARNE_JIGGLE = (0.3, 0.5)            # stiffness y damping del jiggle


def _carne(cabeza, puntos, pos, med, ctrl=_CABEZA):
    if not cmds.objExists(ctrl):
        return
    suave, inercia = pesos.pesos_carne(puntos, pos, med)
    transform = malla_maya.transform_de(cabeza)
    for (atributo, bonito, nombre), valores in zip(CARNE, (suave, inercia)):
        if not any(v > 0.0 for v in valores):
            continue
        if atributo == "carne_suave":
            nodo = cmds.deltaMush(transform, name=nombre, smoothingIterations=CARNE_MUSH[0],
                                  smoothingStep=CARNE_MUSH[1])[0]
            if cmds.attributeQuery("inwardConstraint", node=nodo, exists=True):
                cmds.setAttr(nodo + ".inwardConstraint", CARNE_MUSH[2])
        else:
            nodo = cmds.deformer(transform, type="jiggle", name=nombre)[0]
            cmds.setAttr(nodo + ".stiffness", CARNE_JIGGLE[0])
            cmds.setAttr(nodo + ".damping", CARNE_JIGGLE[1])
            cmds.connectAttr("time1.outTime", nodo + ".currentTime", force=True)
        cmds.setAttr("{}.weightList[0].weights[0:{}]".format(nodo, len(valores) - 1), *valores, size=len(valores))
        if not cmds.attributeQuery(atributo, node=ctrl, exists=True):
            cmds.addAttr(ctrl, longName=atributo, niceName=bonito, attributeType="double", minValue=0.0,
                         maxValue=1.0, defaultValue=0.0)
            cmds.setAttr(ctrl + "." + atributo, channelBox=True)
        cmds.connectAttr("{}.{}".format(ctrl, atributo), nodo + ".envelope")


def _crear_conjuntos(definidos):
    todos = []
    for zona in controles.ZONAS:
        miembros = [d["nombre"] for d in definidos if d["zona"] == zona and cmds.objExists(d["nombre"])]
        if miembros:
            cmds.sets(miembros, name=nombres.conjunto(zona))
            todos.extend(miembros)
    if todos:
        cmds.sets(todos, name=nombres.conjunto("todos"))


# --- desmontar y reconstruir -----------------------------------------------------------------------

def _deformadores():
    """Los deformadores de FaceRig que haya en la escena, estén en la malla que estén: el skin y el blendShape de la
    cabeza (por su nombre, también con un número detrás si Maya tuvo que cambiárselo) y los ``frn_*`` (los skins de
    las demás piezas, de sus partes y de los accesorios, las formas de las pupilas, el squash...)."""
    propios = re.compile(r"({}|{})\d*$".format(re.escape(nombres.SKIN), re.escape(nombres.BLENDSHAPE)))
    salida = [n for n in cmds.ls(nombres.SKIN + "*", nombres.BLENDSHAPE + "*", type="geometryFilter") or []
              if propios.match(n)]
    return salida + [n for n in cmds.ls("frn_*", type="geometryFilter") or [] if n not in salida]


def _deformadas(deformadores):
    """Las mallas (forma, ruta larga) que deforman esos deformadores."""
    salida = []
    for nodo in deformadores:
        for forma in cmds.ls(cmds.deformer(nodo, query=True, geometry=True) or [], long=True):
            if forma not in salida:
                salida.append(forma)
    return salida


def _deforma(nodo, malla):
    """¿Deforma ``nodo`` (el skin o el blendShape de la cabeza) a esa malla?"""
    forma = malla_maya.forma_de(malla) if malla else None
    return bool(forma) and cmds.objExists(nodo) and cmds.ls(forma, long=True)[0] in _deformadas([nodo])


def restos():
    """Deformadores de FaceRig sin el rig (``_deformadores``): restos de un rig que no se quitó entero (escenas de
    antes en las que se quitó o se cambió la cabeza con el rig hecho, un rig a medias...). Con ellos, el rig nuevo no
    se puede construir (Maya no deja poner dos veces las mismas formas). [] con el rig hecho."""
    return [] if construido() else _deformadores()


def _de_partida_y_propia(nombre):
    """¿Es una forma de la lista de construir que FaceRig no rehace sola (ni ``formas_maya.automatica`` ni de las que
    salen de los pesos, ``formas_maya.de_los_pesos``)? Las que se pueden guardar como las hizo un rig de otra
    versión."""
    if formas_maya.automatica(nombre) or formas_maya.de_los_pesos([nombre]):
        return False
    try:
        formas.buscar(nombre)
    except KeyError:
        return False
    return True


def respaldo_actual(datos, formas_de_antes=False):
    """Pesos pintados y formas esculpidas, para volver a ponerlos tras reconstruir. Solo los del skin y el blendShape
    que deforman la cabeza de ahora: si es otra malla (cambiada con el rig hecho), no son suyos. Con los pesos van las
    guías y el hueco de la boca con los que se hizo el rig: al construir con otras guías, lo pintado va encima de los
    pesos de las guías nuevas (``_pesos_del_respaldo``). Y los pesos pintados de los accesorios
    (``_accesorios_pintados``). Con ``formas_de_antes`` (un rig de otra versión, ``version``, que se quiere seguir
    viendo igual), también las formas de partida que FaceRig no rehace solo (``_de_partida_y_propia``), marcadas
    «anterior»: vuelven como estaban."""
    salida = {"pesos": None, "formas": {}, "estados": dict(datos.get("formas", {})),
              "guias": datos.get("guias") or None,
              "hueco": datos.get("hueco", 0.0) if datos.get("boca") == "entreabierta" else 0.0,
              "version": datos.get("version_rig"), "accesorios": []}
    cabeza = datos["mallas"].get("cabeza")
    if _deforma(nombres.SKIN, cabeza):
        salida["pesos"] = leer_pesos(nombres.SKIN, cabeza)
        salida["accesorios"] = _accesorios_pintados(datos, cabeza, salida["pesos"])
    if _deforma(nombres.BLENDSHAPE, cabeza):
        for n, (i, d) in formas_maya.leer_todas().items():
            estado = salida["estados"].get(n, "partida")
            if estado == "partida" and formas_de_antes and _de_partida_y_propia(n):
                estado = salida["estados"][n] = "anterior"
            if estado != "partida":
                salida["formas"][n] = {"i": list(i), "d": [list(x) for x in d]}
    return salida


def _id_accesorio(t):
    """Con qué se apunta un accesorio en los datos: su UUID (o su ruta, si no lo tiene)."""
    return (cmds.ls(t, uuid=True) or [t])[0]


def firma_accesorio(skin, malla):
    """La firma de los pesos de ``skin`` en ``malla`` (un accesorio): sus influencias y sus pesos, redondeados a 1e-6.
    La misma de una sesión a otra (se guarda en la escena: ``firmas_accesorios``)."""
    fn, d, obj, _ = _skin_y_malla(skin, malla)
    valores, _ = fn.getWeights(d, obj)
    firma = hashlib.sha1("|".join(p.partialPathName() for p in fn.influenceObjects()).encode("utf-8"))
    firma.update(array.array("q", [int(round(v * 1e6)) for v in valores]).tobytes())
    return firma.hexdigest()


def firmas_accesorios(datos):
    """``{UUID del accesorio: firma de sus pesos}`` (``firma_accesorio``) de los accesorios unidos
    (``_accesorios_unidos``): para apuntar los pesos que FaceRig acaba de copiarles de la piel
    (``api.Controlador._apuntar_accesorios``)."""
    salida = {}
    for t in _accesorios_unidos(datos):
        skin = _skin_propio(t)
        if skin:
            salida[_id_accesorio(t)] = firma_accesorio(skin, t)
    return salida


def _accesorios_pintados(datos, cabeza, tabla):
    """Los accesorios unidos (``_accesorios_unidos``) cuyos pesos no son los que copian de la piel de la cabeza
    (``tabla``, como ``refrescar_accesorios``): pintados a mano. ``[{"uuid", "largo", "n", "pesos"}]``, para devolverlos
    al construir otra vez (``poner_accesorios_pintados``). Uno que sigue con los pesos que FaceRig le copió la última
    vez (su firma, ``datos["firmas_accesorios"]``) no está pintado, aunque no sean la copia de los de ahora: la cabeza
    se pintó después sin pasar por FaceRig (el pincel desde el menú de Maya) y al construir los copia otra vez."""
    salida = []
    try:
        alturas = [p[1] for p in malla_maya.puntos_base(cabeza, om.MSpace.kWorld)]
        unidos = _accesorios_unidos(datos)
    except Exception:  # noqa: BLE001 - sin ellos se queda como antes: los accesorios copian de la piel al construir
        return salida
    firmas = datos.get("firmas_accesorios") or {}
    for t in unidos:
        skin = _skin_propio(t)
        puntos = malla_maya.puntos_base(t, om.MSpace.kWorld) if skin else None
        if not puntos:
            continue
        firma = firmas.get(_id_accesorio(t))
        if firma and firma == firma_accesorio(skin, t):
            continue  # los que copió FaceRig, sin tocar
        actuales = leer_pesos(skin, t)
        copiados = _pesos_accesorio(t, cabeza, tabla, list(tabla), puntos, (min(alturas), max(alturas)))
        if not _mismos_pesos(copiados, actuales):
            salida.append({"uuid": (cmds.ls(t, uuid=True) or [""])[0], "largo": t, "n": len(puntos),
                           "pesos": {inf: list(v) for inf, v in actuales.items() if any(x > 0.0 for x in v)}})
    return salida


def poner_accesorios_pintados(respaldo):
    """Devuelve a cada accesorio pintado a mano (``_accesorios_pintados``) sus pesos, si sigue unido y tiene los mismos
    vértices (se busca por su UUID y, si no, por su ruta), y lo que va en arco con ellos. Para después de construir y
    comprobar (la comprobación los copia otra vez de la piel). Devuelve los que ha puesto."""
    puestos = []
    for a in (respaldo or {}).get("accesorios") or []:
        t = (cmds.ls(a.get("uuid") or "", long=True) or []) if a.get("uuid") else []
        t = t[0] if t else (a.get("largo") if a.get("largo") and cmds.objExists(a["largo"]) else None)
        skin = _skin_propio(t) if t else None
        if not skin or len(malla_maya.puntos(t)) != a.get("n"):
            continue
        tiene = set(cmds.skinCluster(skin, query=True, influence=True) or [])
        for inf in a["pesos"]:
            if inf not in tiene:
                if not cmds.objExists(inf):
                    break
                _anadir_influencia(skin, inf)
        else:
            poner_pesos(skin, t, a["pesos"])
            puestos.append(t)
    if puestos:
        accesorios_en_arco()
    return puestos


def guardar_respaldo(respaldo):
    """Lo guarda en el nodo de datos de la escena (sobrevive a cerrar y abrir)."""
    escena.cambiar()  # crea el nodo si falta
    nodo = nombres.DATOS
    if not cmds.attributeQuery("respaldo", node=nodo, exists=True):
        cmds.addAttr(nodo, longName="respaldo", dataType="string")
    cmds.setAttr(nodo + ".respaldo", json.dumps(respaldo), type="string")


def leer_respaldo():
    nodo = nombres.DATOS
    if not cmds.objExists(nodo) or not cmds.attributeQuery("respaldo", node=nodo, exists=True):
        return None
    try:
        return json.loads(cmds.getAttr(nodo + ".respaldo") or "null")
    except ValueError:
        return None


def desmontar(conservar=True, formas_de_antes=False):
    """Quita el rig y deja las mallas como estaban antes de construirlo. Quita todos los deformadores de FaceRig, estén
    en la malla que estén (``_deformadores``: también si la cabeza de los datos ya no es la del rig), y en cada malla
    que deformaban, los restos que dejan al quitarlos (la forma de partida...: ``malla_maya.quitar_restos_de_deformar``),
    para que no quede historial. Con ``conservar`` guarda pesos y formas (``respaldo_actual``; con ``formas_de_antes``,
    también las de partida de un rig de otra versión)."""
    datos = escena.leer()
    respaldo = respaldo_actual(datos, formas_de_antes) if conservar and construido() else None
    cmds.undoInfo(openChunk=True, chunkName="facerig_desmontar")
    try:
        formas_maya.terminar()
        deformadores = _deformadores()
        deformadas = _deformadas(deformadores)
        for nodo in deformadores:
            if cmds.objExists(nodo):  # el squash se lleva su mango, que también es frn_*
                cmds.delete(nodo)
        for nodo in [nombres.GRUPO] + cmds.ls("facerig_*_SET") + cmds.ls("frn_*"):
            if cmds.objExists(nodo):
                cmds.delete(nodo)
        for forma in deformadas:
            if cmds.objExists(forma):
                malla_maya.quitar_restos_de_deformar(forma)
        guias_maya.mostrar(True)
        datos["construido"] = False
        datos["version_rig"] = None
        datos["firmas_accesorios"] = {}
        escena.escribir(datos)
        if respaldo is not None:
            guardar_respaldo(respaldo)
    finally:
        cmds.undoInfo(closeChunk=True)
    return respaldo


def reconstruir(tamano_controles=1.0):
    """Desmonta conservando pesos y formas, y vuelve a construir con las guías actuales."""
    respaldo = desmontar(conservar=True)
    return construir(escena.leer(), tamano_controles, respaldo=respaldo)
