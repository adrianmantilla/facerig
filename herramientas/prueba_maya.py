"""Prueba de FaceRig dentro de Maya, sin interfaz (herramienta de desarrollo).

Desde la terminal, con el mayapy de cada versión:

    /Applications/Autodesk/maya2027/Maya.app/Contents/bin/mayapy herramientas/prueba_maya.py [escena.mb]
    "C:\\Program Files\\Autodesk\\Maya2027\\bin\\mayapy.exe" herramientas\\prueba_maya.py [escena.mb]

Con una escena, usa sus mallas (cabeza, ojos, dientes, lengua) y guarda al lado una copia
con el rig hecho («<escena>_facerig.mb») para mirarla en Maya. Sin escena, crea una cabeza
sencilla de prueba. No toca tus preferencias: los ajustes van a una carpeta temporal.

Recorre los seis pasos: reconocer piezas, revisar, colocar guías, construir, mover cada
control y ver que la malla se mueve, formas (espejo, simetrizar, restablecer, exportar e
importar, esculpir), pesos (espejo y restablecer), poses, claves, animación de rango,
volver a guías, reconstruir conservando pesos y borrar. El panel necesita la interfaz:
pruébalo abriendo Maya normalmente. Termina con «RESULTADO: OK» o con la lista de fallos.
"""

import os
import shutil
import sys
import tempfile
import traceback

try:  # que las líneas salgan aunque la salida vaya a un archivo (el script termina con os._exit)
    sys.stdout.reconfigure(line_buffering=True)
except AttributeError:
    pass

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "scripts"))

fallos = []


def comprobar(condicion, texto):
    print(("  ok    " if condicion else "  FALLO ") + texto)
    if not condicion:
        fallos.append(texto)


def seccion(texto):
    print("\n--- " + texto)


def cabeza_de_prueba(cmds):
    """Cabeza sencilla: esfera aplastada con dos ojos (boca cerrada). Con tantos vértices como una cabeza de
    verdad (unos 7.500): con menos, los controles pequeños (aleta, retoque) no tienen piel que mover."""
    cabeza = cmds.polySphere(name="cabeza_geo", radius=1, subdivisionsAxis=96, subdivisionsHeight=80)[0]
    cmds.xform(cabeza, scale=(8, 11, 9), translation=(0, 11, 0))
    cmds.makeIdentity(cabeza, apply=True, translate=True, rotate=True, scale=True)
    cmds.delete(cabeza, constructionHistory=True)
    for lado, x in (("L", 2.8), ("R", -2.8)):
        ojo = cmds.polySphere(name="{}_ojo_geo".format(lado), radius=1.2, subdivisionsAxis=20,
                              subdivisionsHeight=20)[0]
        cmds.xform(ojo, translation=(x, 13.5, 6.3))
        cmds.makeIdentity(ojo, apply=True, translate=True)
        cmds.delete(ojo, constructionHistory=True)
    return cabeza


def normales_caras(malla):
    """Normal de cada cara de ``malla`` en el mundo."""
    from maya.api import OpenMaya as om
    from facerig import malla_maya
    fn = om.MFnMesh(malla_maya.dag(malla_maya.forma_de(malla)))
    return [fn.getPolygonNormal(i, om.MSpace.kWorld) for i in range(fn.numPolygons)]


def mueve(cmds, malla, accion, deshacer, tol=1e-3):
    """Distancia máxima que se mueven los vértices de ``malla`` con ``accion``."""
    from facerig import malla_maya
    antes = malla_maya.puntos(malla)
    accion()
    despues = malla_maya.puntos(malla)
    deshacer()
    return max(sum((a[k] - b[k]) ** 2 for k in range(3)) ** 0.5 for a, b in zip(antes, despues))


def punto_de_la_piel(malla, p):
    """El punto de la piel de ``malla`` (como esté ahora) más cerca de ``p`` (en el mundo), como ``[(vértice, peso)]``
    de su triángulo: el que sigue un control pegado a la piel (``rig_maya._pegar``), que no tiene por qué caer en un
    vértice; el vértice más cercano se puede mover bastante más o menos que él (la ceja de O2: 0,48 cm frente a
    0,28)."""
    from maya.api import OpenMaya as om
    from facerig import malla_maya
    fn = om.MFnMesh(malla_maya.dag(malla_maya.forma_de(malla)))
    q, cara = fn.getClosestPoint(om.MPoint(*p), om.MSpace.kWorld)
    pts = fn.getPoints(om.MSpace.kWorld)
    mejor = None
    for k in range(len(fn.getPolygonVertices(cara)) - 2):
        tri = fn.getPolygonTriangleVertices(cara, k)
        a, b, c = (pts[v] for v in tri)
        v0, v1, v2 = b - a, c - a, q - a
        d00, d01, d11, d20, d21 = v0 * v0, v0 * v1, v1 * v1, v2 * v0, v2 * v1
        den = (d00 * d11 - d01 * d01) or 1e-12
        u, w = (d11 * d20 - d01 * d21) / den, (d00 * d21 - d01 * d20) / den
        pesos_ = (1.0 - u - w, u, w)
        if mejor is None or -min(pesos_) < mejor[0]:  # el triángulo en el que cae
            mejor = (-min(pesos_), list(zip(tri, pesos_)))
    return mejor[1]


def main():
    import maya.standalone
    maya.standalone.initialize(name="python")
    from maya import cmds

    print("Maya", cmds.about(version=True), "-", cmds.about(operatingSystem=True))
    cmds.loadPlugin(os.path.join(RAIZ, "plug-ins", "facerig_plugin.py"))
    comprobar(cmds.pluginInfo("facerig_plugin", query=True, loaded=True), "el plugin se carga")
    from facerig import interfaz_maya
    interfaz_maya.iniciar()
    for nombre in interfaz_maya.COMANDOS:
        comprobar(cmds.runTimeCommand(nombre, exists=True), "existe la orden " + nombre)

    from facerig import (animacion_maya, controles, formas_maya, guias_maya, malla_maya, nombres, pesos, plantillas,
                         poses, rig_maya)
    from facerig.ajustes import Ajustes
    from facerig.api import Controlador
    from facerig.errores import ErrorFaceRig

    escena = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else None
    temporal = tempfile.mkdtemp()
    try:
        if escena:
            cmds.file(escena, open=True, force=True)
            print("Escena:", escena)
        else:
            cmds.file(new=True, force=True)
            cabeza_de_prueba(cmds)
            print("Escena: cabeza de prueba")
        c = Controlador(Ajustes(os.path.join(temporal, "prefs")))
        cmds.select(clear=True)  # reconocer piezas busca en toda la escena

        seccion("1 · Preparar")
        piezas = c.detectar()
        print("  piezas:", piezas)
        comprobar("cabeza" in piezas and "ojo_L" in piezas and "ojo_R" in piezas, "reconoce cabeza y ojos")
        cabeza = piezas.get("cabeza")
        resultados = c.revisar()
        for r in resultados:
            print("    {:7} {} {}".format(r.estado, r.clave, r.valores))
        comprobar(not [r for r in resultados if r.estado == "error"], "la cabeza no tiene errores que bloqueen")
        datos = c.datos()
        print("  boca:", datos["boca"], "hueco:", round(datos["hueco"], 3))

        seccion("2 · Guías")
        n = c.colocar_guias("realista")
        comprobar(n == len(plantillas.todas()), "coloca {} guías".format(n))
        ruta_guias = os.path.join(temporal, "guias.json")
        c.exportar_guias(ruta_guias)
        comprobar(c.importar_guias(ruta_guias) == n, "exportar e importar guías")
        g = c.guardar_guias_en_escena()
        comprobar(abs(g["L_ojo"][0] + g["R_ojo"][0]) < 1e-3, "las guías R van en espejo")

        seccion("3 · Construir")
        r = c.construir()
        print("  ", r)
        comprobar(r["joints"] >= 8 and r["formas"] >= 20 and r["controles"] >= 20, "construye joints, formas y controles")
        for nodo in (nombres.GRUPO, nombres.SKIN, nombres.BLENDSHAPE, pesos.MANDIBULA, "L_ojo_jnt",
                     "C_mandibula_CTRL", "L_comisura_CTRL", "C_mirada_CTRL", "facerig_boca_SET"):
            comprobar(cmds.objExists(nodo), "existe " + nodo)
        historia = cmds.listHistory(cabeza, pruneDagObjects=True) or []
        orden = [h for h in historia if h in (nombres.SKIN, nombres.BLENDSHAPE)]
        comprobar(orden == [nombres.SKIN, nombres.BLENDSHAPE], "el skin va después del blendShape ({})".format(orden))
        try:
            c.construir()
            comprobar(False, "construir dos veces avisa")
        except ErrorFaceRig as error:
            comprobar(error.clave == "error_ya_construido", "construir dos veces avisa")

        seccion("Aspecto de los controles")
        formas_com = cmds.listRelatives("L_comisura_CTRL", shapes=True, fullPath=True, type="nurbsCurve") or []
        # en X la comisura solo va hacia fuera (controles.COMISURA_TX): hacia dentro no lleva flecha
        comprobar(len(formas_com) == 5, "la comisura lleva su círculo, 3 flechas (fuera, arriba y abajo) y la marca "
                  "de adelante/atrás ({} curvas)".format(len(formas_com)))
        if cmds.attributeQuery("lineWidth", node=formas_com[0], exists=True):
            grueso = cmds.getAttr(formas_com[0] + ".lineWidth")
            fino = cmds.getAttr((cmds.listRelatives("C_labio_sup_CTRL", shapes=True, fullPath=True) or [""])[0]
                                + ".lineWidth")
            comprobar(abs(grueso - 2.5) < 1e-3 and abs(fino - 1.5) < 1e-3,
                      "grosor de línea: principales {:.1f}, detalle {:.1f}".format(grueso, fino))
        if cmds.attributeQuery("alwaysDrawOnTop", node=formas_com[0], exists=True):
            comprobar(all(cmds.getAttr(f + ".alwaysDrawOnTop") for f in formas_com), "se dibujan siempre delante")
        else:
            print("   info: esta versión de Maya no tiene alwaysDrawOnTop")
        comprobar(cmds.attributeQuery("detalle", node="C_cabeza_CTRL", exists=True), "interruptor Detalle en la cabeza")
        fina = cmds.listRelatives("L_ceja_int_CTRL", shapes=True, fullPath=True)[0]
        cmds.setAttr("C_cabeza_CTRL.detalle", 0)
        oculto = not cmds.getAttr(fina + ".visibility") and cmds.getAttr(formas_com[0] + ".visibility")
        cmds.setAttr("C_cabeza_CTRL.detalle", 1)
        comprobar(oculto and cmds.getAttr(fina + ".visibility"), "Detalle oculta y enseña solo los controles finos")
        def ancho_curvas(ctrl):
            xs = [cmds.xform("{}.cv[{}]".format(f, i), query=True, objectSpace=True, translation=True)[0]
                  for f in cmds.listRelatives(ctrl, shapes=True, fullPath=True) or []
                  for i in range(cmds.getAttr(f + ".spans") + cmds.getAttr(f + ".degree"))]
            return max(xs) - min(xs)
        base = float(c.ajustes["tamano_controles"]) or 1.0
        a0 = ancho_curvas("L_comisura_CTRL")
        c.tamano_controles(base * 1.5)
        a1 = ancho_curvas("L_comisura_CTRL")
        c.tamano_controles(base)
        a2 = ancho_curvas("L_comisura_CTRL")
        comprobar(abs(a1 / a0 - 1.5) < 0.02 and abs(a2 - a0) < 1e-4,
                  "el tamaño de los controles escala también las flechas "
                  "(ancho {:.3f} → {:.3f} → {:.3f}, tamaño base {:.2f})".format(a0, a1, a2, base))

        seccion("Controles mueven la cara")
        reposo = lambda: animacion_maya.restablecer()  # noqa: E731
        d = mueve(cmds, cabeza, lambda: cmds.setAttr("C_mandibula_CTRL.translateY", -1), reposo)
        comprobar(d > 0.3, "abrir la mandíbula mueve la cabeza ({:.2f} cm)".format(d))
        pts = malla_maya.puntos(cabeza)

        def cercano(clave):
            q = g[clave]
            return min(range(len(pts)), key=lambda k: sum((pts[k][e] - q[e]) ** 2 for e in range(3)))

        i_menton, i_sup, i_inf = cercano("C_menton"), cercano("C_labio_sup"), cercano("C_labio_inf")
        n_reposo = normales_caras(cabeza)
        cmds.setAttr("C_mandibula_CTRL.translateY", -1)
        abierta = malla_maya.puntos(cabeza)
        n_abierta = normales_caras(cabeza)
        reposo()
        vueltas = sum(1 for a, b in zip(n_reposo, n_abierta) if a * b < 0.0)
        texto = "con la boca abierta la piel no se dobla ({} de {} caras dadas la vuelta)".format(
            vueltas, len(n_reposo))
        if escena:
            comprobar(vueltas <= 0.005 * len(n_reposo), texto)
        else:  # la esfera no tiene mentón ni cuello de verdad: solo se informa
            print("  info  " + texto)
        baja = pts[i_menton][1] - abierta[i_menton][1]
        comprobar(baja > 0.5, "abrir la mandíbula baja el mentón ({:.2f} cm)".format(baja))
        hueco = (pts[i_sup][1] - pts[i_inf][1], abierta[i_sup][1] - abierta[i_inf][1])
        comprobar(hueco[1] > hueco[0] + 0.5, "y separa los labios ({:.2f} → {:.2f} cm)".format(*hueco))
        cmds.setAttr("C_mandibula_CTRL.translateX", 1)
        lado = malla_maya.puntos(cabeza)[i_menton][0] - pts[i_menton][0]
        reposo()
        comprobar(lado > 0.2, "mandíbula lateral a la izquierda del personaje (+X {:.2f} cm)".format(lado))
        dientes = c.mallas().get("dientes_inf")
        if dientes:
            d = mueve(cmds, dientes, lambda: cmds.setAttr("C_mandibula_CTRL.translateY", -1), reposo)
            comprobar(d > 0.3, "y los dientes de abajo ({:.2f} cm)".format(d))
        # la mirada está a 2,5 D delante de los ojos: moverla D la gira unos 20°, sea cual sea la escala
        D_cara = plantillas.medidas(guias_maya.leer())["D"]
        cmds.setAttr("C_mirada_CTRL.translateX", D_cara)
        giro = abs(cmds.getAttr("L_ojo_jnt.rotateY"))
        comprobar(giro > 10, "la mirada gira los ojos ({:.1f}°)".format(giro))
        cmds.setAttr("C_mirada_CTRL.translateX", 0)
        cmds.setAttr("L_parpado_CTRL.parpadeo", 1)
        comprobar(cmds.getAttr(pesos.parpado("L", "sup") + ".rotateX") > 5, "el parpadeo baja el párpado")
        cmds.setAttr("L_parpado_CTRL.parpadeo", 0)
        d = mueve(cmds, cabeza, lambda: cmds.setAttr("L_parpado_CTRL.parpadeo", 1), reposo)
        comprobar(d > 0.05, "el parpadeo mueve la piel ({:.2f} cm)".format(d))
        for ctrl, canal, valor, forma in (("L_comisura_CTRL", "translateY", 1, "sonrisa_L"),
                                          ("L_ceja_CTRL", "translateY", 1, "ceja_med_subir_L"),
                                          ("C_boca_CTRL", "fruncir_O", 1, "fruncir_O"),
                                          ("L_mejilla_CTRL", "translateZ", 1, "hinchar_L")):
            if not cmds.objExists(ctrl):
                continue
            cmds.setAttr("{}.{}".format(ctrl, canal), valor)
            peso = cmds.getAttr(formas_maya.peso(forma))
            comprobar(abs(peso - 1.0) < 1e-3, "{}.{} pone {} al 100 %".format(ctrl, canal, forma))
            reposo()
            d = mueve(cmds, cabeza, lambda: cmds.setAttr("{}.{}".format(ctrl, canal), valor), reposo)
            comprobar(d > 0.05, "y mueve la piel ({:.2f} cm)".format(d))

        seccion("Controles sobre la piel")
        comprobar(cmds.objExists("frn_piel_pin") and cmds.objExists("L_comisura_CTRL_ANULA"),
                  "pin de piel y grupos que anulan el doble movimiento")
        for ctrl, canal, valor in (("L_comisura_CTRL", "translateY", 1), ("C_mandibula_CTRL", "translateY", -1),
                                   ("L_ceja_CTRL", "translateY", 1)):
            if not cmds.objExists(ctrl):
                continue
            reposo()
            p0 = cmds.xform(ctrl, query=True, worldSpace=True, translation=True)
            pts0 = malla_maya.puntos(cabeza)
            donde = punto_de_la_piel(cabeza, p0)
            cmds.setAttr("{}.{}".format(ctrl, canal), valor)
            p1 = cmds.xform(ctrl, query=True, worldSpace=True, translation=True)
            pts1 = malla_maya.puntos(cabeza)
            reposo()
            piel = [sum(w * (pts1[k][e] - pts0[k][e]) for k, w in donde) for e in range(3)]
            mov = [p1[e] - p0[e] for e in range(3)]
            dif = sum((mov[e] - piel[e]) ** 2 for e in range(3)) ** 0.5
            largo = sum(x * x for x in piel) ** 0.5
            comprobar(dif <= 0.35 * largo + 0.05,
                      "{} va con la piel (piel {:.2f} cm, control {:.2f} cm, diferencia {:.2f})".format(
                          ctrl, largo, sum(x * x for x in mov) ** 0.5, dif))

        if cmds.attributeQuery("pegajosos", node="C_boca_CTRL", exists=True):
            seccion("Labios pegajosos")

            def hueco_labios(apertura, pegados):
                reposo()
                cmds.setAttr("C_boca_CTRL.pegajosos", pegados)
                cmds.setAttr("C_mandibula_CTRL.translateY", -apertura)
                q = malla_maya.puntos(cabeza)
                reposo()
                return q[i_sup][1] - q[i_inf][1]

            h0 = hueco_labios(0.0, 0.0)
            libre, pegado = hueco_labios(0.2, 0.0), hueco_labios(0.2, 1.0)
            comprobar(pegado - h0 < 0.5 * (libre - h0),
                      "con la boca poco abierta se quedan pegados ({:.2f} → libres {:.2f}, pegados {:.2f} cm)".format(
                          h0, libre, pegado))
            libre, pegado = hueco_labios(1.0, 0.0), hueco_labios(1.0, 1.0)
            comprobar(abs(libre - pegado) < 0.1,
                      "abierta del todo se despegan ({:.2f} y {:.2f} cm)".format(libre, pegado))

        seccion("4 · Formas")
        lista = c.formas()
        comprobar(len(lista) == r["formas"], "lista de formas ({})".format(len(lista)))
        destino = c.espejar_forma("sonrisa_L")
        i_l, _ = formas_maya.leer("sonrisa_L")
        i_r, _ = formas_maya.leer(destino)
        # con topología simétrica salen casi los mismos vértices; si no, el espejo va por cercanía y la
        # densidad de cada lado manda
        simetrica = malla_maya.datos(c.mallas()["cabeza"]).get("simetria", 1.0) >= 0.9
        margen = max(3, len(i_l) // 20) if simetrica else max(3, len(i_l) // 4)
        comprobar(destino == "sonrisa_R" and abs(len(i_l) - len(i_r)) <= margen,
                  "espejo de sonrisa ({} y {} vértices)".format(len(i_l), len(i_r)))
        c.simetrizar_forma("fruncir_O")
        c.restablecer_forma("sonrisa_R")
        comprobar(dict(c.datos()["formas"])["sonrisa_R"] == "partida", "restablecer forma")
        ruta_formas = os.path.join(temporal, "formas.json")
        n_exp = c.exportar_formas(ruta_formas)
        comprobar(len(c.importar_formas(ruta_formas)) == n_exp, "exportar e importar {} formas".format(n_exp))
        try:
            c.esculpir("tristeza_L")
            comprobar(c.en_edicion() == "tristeza_L", "esculpir abre la forma")
            comprobar(abs(cmds.getAttr(formas_maya.peso("tristeza_L")) - 1.0) < 1e-3, "y la pone al 100 %")
            c.terminar()
            comprobar(c.en_edicion() is None, "terminar la cierra")
            comprobar(cmds.listConnections(formas_maya.peso("tristeza_L"), source=True, destination=False),
                      "y la devuelve a su control")
        except Exception as error:
            comprobar(False, "esculpir y terminar ({})".format(error))

        seccion("5 · Ajustar")
        # como si se pintara el párpado en un vértice junto al ojo que no lo seguía: el espejo lo pasa al otro lado y
        # la piel que va en arco sale de los pesos de ahora (si no, ese vértice iría por la cuerda entre vecinos que
        # van por el arco: una abolladura al parpadear)
        tabla = rig_maya.leer_pesos(nombres.SKIN, cabeza)
        sup = pesos.parpado("L", "sup")
        en_parpado = [any(tabla.get(pesos.parpado(l, p), [0.0] * len(tabla[sup]))[i] > 0.0
                          for l in "LR" for p in ("sup", "inf")) for i in range(len(tabla[sup]))]
        ojo = malla_maya.centro_y_radio(piezas["ojo_L"])[0]
        puntos = malla_maya.puntos(cabeza)
        pintado = min((i for i, p in enumerate(puntos) if not en_parpado[i] and p[0] > 0.5),
                      key=lambda i: sum((puntos[i][k] - ojo[k]) ** 2 for k in range(3)))
        cmds.skinPercent(nombres.SKIN, "{}.vtx[{}]".format(cabeza, pintado), transformValue=[(sup, 0.4)])
        c.espejar_pesos("L")
        comprobar(True, "espejo de pesos")
        tabla = rig_maya.leer_pesos(nombres.SKIN, cabeza)
        mezcla = rig_maya.leer_mezcla(nombres.SKIN, cabeza)
        if rig_maya._arco_activo():
            comprobar(cmds.getAttr(nombres.SKIN + ".skinningMethod") == 2 and mezcla[pintado] == 1.0
                      and mezcla == pesos.mezcla_ojos(tabla),
                      "los párpados van en arco donde pesan después del espejo ({} vértices)".format(int(sum(mezcla))))
        else:  # los pesos de los párpados vienen de un rig de antes (O5): sigue lineal hasta «Pesos iniciales»
            comprobar(not any(mezcla), "los párpados de un rig de antes siguen lineales después del espejo")
        c.restablecer_pesos()
        tabla = rig_maya.leer_pesos(nombres.SKIN, cabeza)
        sumas = [sum(v[i] for v in tabla.values()) for i in range(len(tabla[pesos.CABEZA]))]
        comprobar(all(abs(s - 1) < 1e-3 for s in sumas), "los pesos suman 1")
        comprobar(rig_maya.leer_mezcla(nombres.SKIN, cabeza) == pesos.mezcla_ojos(tabla),
                  "y van en arco donde pesan los párpados después de restablecerlos")
        c.tamano_controles(1.5)
        c.tamano_controles(1.0)
        comprobar(True, "tamaño de controles")

        seccion("6 · Probar")
        n_pose = c.aplicar_pose("alegria", 1.0)
        comprobar(cmds.getAttr("L_comisura_CTRL.translateY") > 0.5, "pose alegría ({} canales)".format(n_pose))
        c.espejar_pose()
        comprobar(abs(cmds.getAttr("L_comisura_CTRL.translateY") - cmds.getAttr("R_comisura_CTRL.translateY")) < 1e-6,
                  "espejar una pose simétrica no cambia nada")
        cmds.setAttr("L_comisura_CTRL.translateY", 0.9)
        cmds.setAttr("R_comisura_CTRL.translateY", 0.0)
        c.espejar_pose()
        comprobar(abs(cmds.getAttr("R_comisura_CTRL.translateY") - 0.9) < 1e-6, "espejar pasa la pose al otro lado")
        c.restablecer()
        c.aplicar_pose("guino", 1.0)
        guino = (cmds.getAttr("L_parpado_CTRL.parpadeo"), cmds.getAttr("R_parpado_CTRL.parpadeo"))
        c.espejar_pose()
        otro = (cmds.getAttr("L_parpado_CTRL.parpadeo"), cmds.getAttr("R_parpado_CTRL.parpadeo"))
        comprobar(guino == (1.0, 0.0) and otro == (0.0, 1.0), "pose asimétrica (guiño) y su espejo")
        for nombre in poses.INCLUIDAS:
            c.restablecer()
            c.aplicar_pose(nombre, 1.0)
        c.restablecer()
        comprobar(True, "se aplican las {} poses incluidas".format(len(poses.INCLUIDAS)))
        c.empezar_pose("sorpresa", ["cejas"])
        c.mover_pose(0.5)
        c.terminar_pose()
        comprobar(cmds.getAttr("L_ceja_CTRL.translateY") > 0.3, "deslizador de pose solo en cejas")
        c.guardar_pose("mi_pose")
        comprobar("mi_pose" in c.poses(), "guardar pose propia")
        c.restablecer()
        comprobar(cmds.getAttr("L_ceja_CTRL.translateY") == 0, "restablecer la cara")
        n_claves = c.poner_clave(["boca"])
        comprobar(n_claves > 5 and cmds.keyframe("L_comisura_CTRL", query=True, keyframeCount=True) > 0,
                  "clave por zona ({} canales)".format(n_claves))
        inicio, fin = c.animacion_rango()
        comprobar(fin > inicio and cmds.keyframe("C_mandibula_CTRL", query=True, keyframeCount=True) > 3,
                  "animación de rango ({}-{})".format(inicio, fin))
        c.quitar_animacion()
        comprobar(not cmds.keyframe("C_mandibula_CTRL", query=True, keyframeCount=True), "quitar animación")
        comprobar(len(c.seleccionar(["ojos"])) >= 4, "seleccionar zona")

        if escena:
            copia = os.path.splitext(escena)[0] + "_facerig.mb"
            cmds.file(rename=copia)
            cmds.file(save=True, type="mayaBinary")
            print("  guardada la escena con el rig en", copia)

        seccion("Reconstruir conservando el trabajo")
        tabla = rig_maya.leer_pesos(nombres.SKIN, cabeza)
        # un vértice de la barbilla que va entero con la mandíbula, lejos de los labios: lo pintado en el labio de
        # abajo lo devuelve a la mandíbula «Comprobar y corregir» al construir (se quedaría atrás al abrir la boca)
        del_rig = c._guias_del_rig(c.datos(), False)
        D = plantillas.medidas(del_rig)["D"]
        reposo()
        pts = malla_maya.puntos(cabeza)

        def lejos(k, guia):
            return sum((pts[k][e] - del_rig[guia][e]) ** 2 for e in range(3)) ** 0.5

        barbilla = [k for k in range(len(pts)) if tabla[pesos.MANDIBULA][k] > 0.99 and lejos(k, "C_labio_inf") > 0.3 * D]
        i = min(barbilla, key=lambda k: lejos(k, "C_menton")) if barbilla else \
            max(range(len(pts)), key=lambda k: tabla[pesos.MANDIBULA][k])
        print("  pintado: vértice {} (a {:.2f} D del labio de abajo)".format(i, lejos(i, "C_labio_inf") / D))
        for inf in tabla:
            tabla[inf][i] = 1.0 if inf == pesos.CABEZA else 0.0
        rig_maya.poner_pesos(nombres.SKIN, cabeza, tabla)
        c.esculpir("tristeza_R")
        c.terminar()
        _, d_antes = formas_maya.leer("tristeza_R")
        c.volver_a_guias()
        comprobar(not cmds.objExists(nombres.GRUPO) and not cmds.objExists(nombres.SKIN), "volver a guías quita el rig")
        comprobar(cmds.getAttr(nombres.GRUPO_GUIAS + ".visibility") == 1, "y enseña las guías")
        cmds.move(0, 0.2, 0, "L_ceja_med_guia", relative=True)
        c.construir()
        tabla2 = rig_maya.leer_pesos(nombres.SKIN, cabeza)
        comprobar(abs(tabla2[pesos.CABEZA][i] - 1.0) < 1e-3, "los pesos pintados se conservan")
        _, d_despues = formas_maya.leer("tristeza_R")
        comprobar(len(d_antes) == len(d_despues), "las formas esculpidas se conservan")
        comprobar(c.datos()["formas"].get("tristeza_R") == "esculpida", "y su estado")
        r2 = c.reconstruir()
        comprobar(r2["controles"] == r["controles"], "reconstruir")

        seccion("Controles nuevos: orejas, retoque y cartoon")
        c.volver_a_guias()
        ya = set(c.modulos())  # N2 y O5 ya llevan orejas y retoque
        c.poner_modulos(c.modulos() + [m for m in ("orejas", "retoque", "cartoon") if m not in ya])
        comprobar(cmds.objExists("L_oreja_guia") and cmds.objExists("L_oreja_punta_guia"), "guías de las orejas")
        print("  oreja:", [round(v, 2) for v in cmds.xform("L_oreja_guia", q=True, ws=True, t=True)],
              [round(v, 2) for v in cmds.xform("L_oreja_punta_guia", q=True, ws=True, t=True)])
        r3 = c.construir()
        print("  ", r3)
        del_rig = c._guias_del_rig(c.datos(), False)  # las de la escena se mueven con la piel
        extra = ((4 if "orejas" not in ya else 0)  # orejas, retoque y estirar, si no los tenía
                 + (len(controles.puntos_retoque(del_rig)) if "retoque" not in ya else 0)
                 + (1 if "cartoon" not in ya else 0))
        comprobar(r3["controles"] == r["controles"] + extra,
                  "construye con los extras ({} → {} controles, {} nuevos)".format(r["controles"], r3["controles"], extra))
        for nodo in ("L_oreja01_jnt", "R_oreja03_jnt", "L_oreja_CTRL", "L_oreja_punta_CTRL", "C_estirar_CTRL",
                     "frn_estirar", "L_retoque_labio_sup_jnt", "C_retoque_labio_inf_CTRL", "R_retoque_ceja_ext_CTRL",
                     "L_parpado_inf_CTRL", "C_boca_entera_CTRL", "L_aleta_CTRL", "C_menton_CTRL", "R_cuello_CTRL",
                     "L_labio_sup_CTRL", "C_mirada_ESPACIO"):
            comprobar(cmds.objExists(nodo), "existe " + nodo)
        comprobar(cmds.listRelatives("L_oreja_punta_CTRL_OFS", parent=True)[0] == "L_oreja_CTRL",
                  "la punta de la oreja cuelga de la base")
        sumas = [sum(v[i] for v in rig_maya.leer_pesos(nombres.SKIN, cabeza).values())
                 for i in range(len(malla_maya.puntos(cabeza)))]
        comprobar(all(abs(s_ - 1) < 1e-3 for s_ in sumas), "los pesos suman 1 con orejas y retoque")

        for ctrl, canal, valor, forma in (("L_parpado_inf_CTRL", "translateY", 1, "entrecerrar_L"),
                                          ("L_labio_sup_CTRL", "translateY", 1, "labio_sup_tramo_arriba_L"),
                                          ("R_labio_inf_CTRL", "translateY", -1, "labio_inf_tramo_abajo_R"),
                                          ("C_labio_inf_CTRL", "translateZ", 1, "labio_inf_fuera"),
                                          ("C_labio_sup_CTRL", "translateZ", -1, "labio_sup_dentro"),
                                          ("C_boca_entera_CTRL", "translateX", 1, "boca_lado_L"),
                                          ("C_boca_entera_CTRL", "translateY", -1, "boca_abajo"),
                                          ("C_boca_entera_CTRL", "rotateZ", 30, "boca_girar_L"),
                                          ("R_aleta_CTRL", "translateX", -1, "aleta_abrir_R"),
                                          ("C_menton_CTRL", "translateY", 1, "menton_arriba"),
                                          ("L_cuello_CTRL", "translateY", -1, "cuello_tension_L"),
                                          ("L_parpado_CTRL", "apretar", 1, "ojo_apretar_L"),
                                          ("L_ceja_CTRL", "rotateZ", 30, "ceja_ext_subir_L"),
                                          ("L_ceja_CTRL", "rotateZ", 30, "ceja_int_bajar_L"),
                                          ("R_ceja_int_CTRL", "translateY", -1, "ceja_int_bajar_R"),
                                          ("L_comisura_CTRL", "translateZ", -1, "comisura_dentro_L"),
                                          ("R_comisura_CTRL", "translateZ", 1, "comisura_fuera_R"),
                                          ("C_boca_CTRL", "labios_apretar", 1, "labios_apretar")):
            if not cmds.objExists(ctrl):
                comprobar(False, "falta " + ctrl)
                continue
            cmds.setAttr("{}.{}".format(ctrl, canal), valor)
            peso = cmds.getAttr(formas_maya.peso(forma))
            reposo()
            d = mueve(cmds, cabeza, lambda: cmds.setAttr("{}.{}".format(ctrl, canal), valor), reposo)
            comprobar(abs(peso - 1.0) < 1e-3 and d > 0.02,
                      "{}.{} = {} pone {} al 100 % y mueve la piel ({:.2f} cm)".format(ctrl, canal, valor, forma, d))
        cmds.setAttr("L_parpado_inf_CTRL.translateY", 1)
        giro = cmds.getAttr(pesos.parpado("L", "inf") + ".rotateX")
        reposo()
        comprobar(giro < -1, "el párpado inferior sube con su control (rotateX {:.1f})".format(giro))
        cmds.setAttr("L_parpado_CTRL.apretar", 1)
        giros = (cmds.getAttr(pesos.parpado("L", "sup") + ".rotateX"), cmds.getAttr(pesos.parpado("L", "inf") + ".rotateX"))
        reposo()
        comprobar(giros[0] > 2 and giros[1] < -1,
                  "apretar cierra los párpados a medias ({:.1f}, {:.1f})".format(*giros))
        # con el ojo cerrado, apretar no lo abre ni cruza los párpados (el tope del cierre le quita al parpadeo lo
        # que cierran sus formas): entre los filos, en el medio y en todo el ojo; sin borde del ojo, el giro del
        # párpado de arriba no crece
        from facerig import autocomprobar as autocomprobar_
        mapa = rig_maya.mapa_cabeza(c.datos()["mallas"], cabeza)
        guias = guias_maya.leer()
        centro, radio = guias["L_ojo"], pesos.radio_parpado(guias, "L")

        def cerrado(apretar):
            valores = {"L_parpado_CTRL.parpadeo": 1.0, "L_parpado_CTRL.apretar": apretar}
            puntos = rig_maya.posar_y_leer(cabeza, valores)
            for attr, v in valores.items():
                cmds.setAttr(attr, v)
            giro = cmds.getAttr(pesos.parpado("L", "sup") + ".rotateX")
            reposo()
            rendija = autocomprobar_.perfil_rendija(puntos, mapa, "L", centro, radio)
            return (giro, autocomprobar_.medir_parpado(puntos, mapa, "L", centro, radio),
                    max(rendija[1]) if rendija else None)

        solo, con = cerrado(0.0), cerrado(1.0)
        if solo[1] is None or con[1] is None:
            comprobar(con[0] <= solo[0] + 1e-3,
                      "apretar no suma con el ojo cerrado (giro {:.1f} → {:.1f})".format(solo[0], con[0]))
        else:
            comprobar(abs(con[1] - solo[1]) <= autocomprobar_.GRADOS_PARPADO
                      and con[2] <= max(solo[2], autocomprobar_.GRADOS_RENDIJA) + 0.5,
                      "apretar con el ojo cerrado ni lo abre ni cruza los párpados (en el medio {:.1f}° → {:.1f}°, "
                      "rendija {:.1f}° → {:.1f}°)".format(solo[1], con[1], solo[2], con[2]))

        def donde(nodo):
            return cmds.xform(nodo, q=True, ws=True, t=True)

        antes = donde("C_mirada_CTRL")
        cmds.setAttr("C_cabeza_CTRL.rotateY", 30)
        sigue = donde("C_mirada_CTRL")
        cmds.setAttr("C_mirada_CTRL.sigue_cabeza", 0)
        fija = donde("C_mirada_CTRL")
        reposo()
        comprobar(abs(sigue[0] - antes[0]) > 1.0 and max(abs(fija[k] - antes[k]) for k in range(3)) < 1e-3,
                  "la mirada sigue a la cabeza a 1 y se queda fija en el mundo a 0")

        cmds.setAttr("L_oreja_CTRL.rotateZ", 30)
        comprobar(abs(cmds.getAttr("L_oreja01_jnt.rotateZ") - 30) < 1e-3, "el control de la oreja gira su joint")
        reposo()
        for ctrl in ("L_oreja_CTRL", "L_oreja_punta_CTRL"):
            d = mueve(cmds, cabeza, lambda: cmds.setAttr(ctrl + ".rotateZ", 30), reposo)
            comprobar(d > 0.01, "{} mueve la oreja ({:.2f} cm)".format(ctrl, d))

        unidad = controles.UNIDAD_RETOQUE * plantillas.medidas(c._guias_del_rig(c.datos(), False))["D"]
        j0 = cmds.getAttr("L_retoque_labio_sup_jnt.translateY")
        cmds.setAttr("L_retoque_labio_sup_CTRL.translateY", 1)
        j1 = cmds.getAttr("L_retoque_labio_sup_jnt.translateY")
        reposo()
        comprobar(abs(j1 - j0 - unidad) < 1e-3 * max(1.0, unidad),
                  "el retoque mueve su joint ({:.3f} cm)".format(j1 - j0))
        for ctrl in ("L_retoque_labio_sup_CTRL", "C_retoque_labio_inf_CTRL", "R_retoque_ceja_med_CTRL"):
            d = mueve(cmds, cabeza, lambda: cmds.setAttr(ctrl + ".translateY", 1), reposo)
            comprobar(d > 0.3 * unidad, "{} mueve la piel ({:.2f} cm)".format(ctrl, d))
        forma_r = cmds.listRelatives("L_retoque_ceja_int_CTRL", shapes=True)[0]
        forma_d = cmds.listRelatives("C_labio_sup_CTRL", shapes=True)[0]
        cmds.setAttr("C_cabeza_CTRL.retoque", 0)
        comprobar(not cmds.getAttr(forma_r + ".visibility") and cmds.getAttr(forma_d + ".visibility"),
                  "«Retoque» oculta solo la capa de retoque")
        cmds.setAttr("C_cabeza_CTRL.retoque", 1)

        ojo = c.mallas().get("ojo_L")
        cmds.setAttr("L_mirada_CTRL.pupila", 1)
        comprobar(abs(cmds.getAttr("frn_L_ojo_formas.pupila_grande") - 1) < 1e-3, "pupila grande al 100 %")
        reposo()
        d = mueve(cmds, ojo, lambda: cmds.setAttr("L_mirada_CTRL.pupila", 1), reposo)
        comprobar(d > 0.01, "la pupila mueve el ojo ({:.3f} cm)".format(d))
        d = mueve(cmds, ojo, lambda: cmds.setAttr("L_mirada_CTRL.pupila", -1), reposo)
        comprobar(d > 0.01, "y la encoge ({:.3f} cm)".format(d))
        # medidas con los vértices: exactWorldBoundingBox no encoge con un squash (se queda con la caja de antes)
        def ancho_x(malla):
            xs = [q[0] for q in malla_maya.puntos(malla)]
            return max(xs) - min(xs)

        def alto_y(malla):
            return max(q[1] for q in malla_maya.puntos(malla))

        caja0 = ancho_x(ojo)
        cmds.setAttr("L_mirada_CTRL.tamano_ojo", 1.5)
        caja1 = ancho_x(ojo)
        reposo()
        comprobar(abs(caja1 / caja0 - 1.5) < 0.05, "tamaño del ojo ×1,5")
        alto0 = alto_y(cabeza)
        cmds.setAttr("C_estirar_CTRL.translateY", 1)
        alto1 = alto_y(cabeza)
        cmds.setAttr("C_estirar_CTRL.translateY", -1)
        alto2 = alto_y(cabeza)
        reposo()
        comprobar(alto1 > alto0 + 0.5 and alto2 < alto0 - 0.5,
                  "estirar y aplastar la cabeza ({:.1f} → {:.1f} / {:.1f} cm)".format(alto0, alto1, alto2))
        valores = {"C_boca_entera_CTRL.rotateZ": 12.0, "L_oreja_CTRL.rotateY": 10.0}
        e = poses.espejar(valores)
        comprobar(e == {"C_boca_entera_CTRL.rotateZ": -12.0, "R_oreja_CTRL.rotateY": -10.0}, "espejo de giros")
        comprobar(len(c.seleccionar(["orejas"])) == 4, "seleccionar la zona Orejas")
        n_claves = c.poner_clave(["orejas"])
        comprobar(n_claves >= 12, "clave en las orejas ({} canales)".format(n_claves))
        c.quitar_animacion()

        seccion("Guardar y abrir")
        ruta = os.path.join(temporal, "escena.mb")
        cmds.file(rename=ruta)
        cmds.file(save=True, type="mayaBinary")
        cmds.file(ruta, open=True, force=True)
        comprobar(c.construido() and c.datos()["construido"], "el proyecto se recuerda en la escena")

        seccion("Borrar")
        c.borrar_todo()
        restos = cmds.ls("frn_*") + cmds.ls("facerig_*")
        comprobar(not restos, "borrar no deja nodos de FaceRig ({})".format(restos[:5]))
        comprobar(not cmds.ls(cmds.listHistory(cabeza) or [], type=("skinCluster", "blendShape")),
                  "la cabeza queda sin deformadores")
        print("  vértices de la cabeza:", len(malla_maya.puntos(cabeza)))
    except Exception:
        traceback.print_exc()
        fallos.append("excepción")
    finally:
        shutil.rmtree(temporal, ignore_errors=True)

    print()
    print("RESULTADO: OK" if not fallos else "RESULTADO: {} fallos\n - {}".format(len(fallos), "\n - ".join(fallos)))
    try:
        maya.standalone.uninitialize()
    except Exception:
        pass
    os._exit(0 if not fallos else 1)


if __name__ == "__main__":
    main()
