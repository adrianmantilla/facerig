"""Quita el error «Mesh has non-manifold UVs. Clean up the mesh before using unfold.» de Unfold.

Ese error sale cuando una misma UV la usan varios vértices, o varios trozos de malla que solo se tocan en
un punto, o cuando una cara está doblada sobre otra (un vértice con solo dos caras: Unfold triangula y le
salen aristas con tres caras). Esta herramienta da a cada uno sus propias UV, en el mismo sitio: el mapa de
UV no se mueve, la malla no cambia y solo se abren esas costuras diminutas. Es lo mismo que el arreglo «UV»
del paso Preparar, pero para cualquier malla de la escena, también con el rig hecho. (El arreglo
«Agujeros» de Preparar, además, quita de la malla los vértices con solo dos caras.)

Desde la terminal (no toca la escena de entrada; guarda una copia):

    /Applications/Autodesk/maya2027/Maya.app/Contents/bin/mayapy -u herramientas/arreglar_uv.py escena.mb [salida.mb]

Sin salida, guarda «<escena>_uvok.mb» al lado. Dentro de Maya (Script Editor, pestaña Python), sobre las
mallas seleccionadas, o sobre todas si no hay nada seleccionado:

    import runpy; runpy.run_path("/ruta/a/facerig/herramientas/arreglar_uv.py", run_name="__main__")
"""

import os
import sys

try:
    sys.stdout.reconfigure(line_buffering=True)
except AttributeError:
    pass

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if os.path.join(RAIZ, "scripts") not in sys.path:
    sys.path.insert(0, os.path.join(RAIZ, "scripts"))


def mallas_de_la_escena():
    """Transforms de las mallas visibles (sin las de FaceRig guardadas en originales_facerig_GRP)."""
    from maya import cmds

    from facerig import nombres
    salida = []
    for forma in cmds.ls(type="mesh", noIntermediate=True, long=True) or []:
        t = cmds.listRelatives(forma, parent=True, fullPath=True)[0]
        if nombres.ORIGINALES in t.split("|") or t in salida:
            continue
        salida.append(t)
    return salida


def mallas_elegidas():
    from maya import cmds

    from facerig import malla_maya
    elegidas = []
    for n in cmds.ls(selection=True, long=True, objectsOnly=True) or []:
        if malla_maya.es_malla(n):
            t = malla_maya.transform_de(n)
            if t not in elegidas:
                elegidas.append(t)
    return elegidas or mallas_de_la_escena()


def maya_dice(t):
    """Lo que cuenta Maya: (UV non-manifold, aristas de UV non-manifold)."""
    from maya import cmds
    uvs = cmds.polyInfo(t, nonManifoldUVs=True) or []
    aristas = cmds.polyInfo(t, nonManifoldUVEdges=True) or []
    return len(uvs), len(aristas)


def probar_unfold(t):
    """Lanza Unfold sobre una copia de la malla. Devuelve None si va bien, o el error."""
    from maya import cmds
    try:
        cmds.loadPlugin("Unfold3D", quiet=True)
    except RuntimeError:
        return "sin el plugin Unfold3D"
    copia = cmds.duplicate(t, name="facerig_prueba_unfold")[0]
    try:
        cmds.delete(copia, constructionHistory=True)
        cmds.u3dUnfold(copia + ".map[*]", iterations=1, pack=0, borderintersection=0, triangleflip=0)
        return None
    except RuntimeError as e:
        return str(e).strip() or "falla"
    finally:
        if cmds.objExists(copia):
            cmds.delete(copia)


def arreglar(mallas=None, probar=True):
    """Separa las UV compartidas de cada malla. Devuelve {malla: (antes, nuevas, después)}."""
    from maya import cmds

    from facerig import i18n, malla_maya, reparar
    from facerig.errores import ErrorFaceRig
    mallas = mallas if mallas is not None else mallas_elegidas()
    informe, fallos = {}, []
    for t in mallas:
        m = malla_maya.leer(t)
        if not m.con_uv:
            print("  {}: sin UV".format(t))
            continue
        antes = reparar.uv_no_manifold(m)
        solapas = len(reparar.vertices_solapa(m))
        maya_antes = maya_dice(t)
        unfold_antes = probar_unfold(t) if probar and antes else None
        nuevas = reparar.separar_uv(m)
        if nuevas:
            try:
                malla_maya.escribir_uv(t, m)
            except ErrorFaceRig as e:
                print("  {}: {}".format(t.split("|")[-1], i18n.t(e.clave, **e.valores)))
                fallos.append(t)
                continue
        despues = reparar.uv_no_manifold(malla_maya.leer(t))
        maya_despues = maya_dice(t)
        unfold = probar_unfold(t) if probar else None
        print("  {}: {} UV malas (Maya: {} UV, {} aristas){} -> {} UV nuevas -> {} (Maya: {} UV, {} aristas); "
              "Unfold: {}".format(t.split("|")[-1], antes, maya_antes[0], maya_antes[1],
                                  "; Unfold antes: " + unfold_antes if unfold_antes else "",
                                  nuevas, despues, maya_despues[0], maya_despues[1], unfold or "bien"))
        if solapas:
            print("    ({} vértices con solo dos caras: Preparar → Arreglar «Agujeros» los quita de la malla)"
                  .format(solapas))
        informe[t] = (antes, nuevas, despues)
        if despues or maya_despues[0] or unfold:
            fallos.append(t)
    cmds.select(mallas or [], replace=True)
    return informe, fallos


def main():
    if len(sys.argv) < 2:
        return arreglar()
    import maya.standalone
    maya.standalone.initialize(name="python")
    from maya import cmds
    entrada = os.path.abspath(sys.argv[1])
    salida = os.path.abspath(sys.argv[2]) if len(sys.argv) > 2 else \
        os.path.splitext(entrada)[0] + "_uvok" + os.path.splitext(entrada)[1]
    if salida == entrada:
        raise RuntimeError("La salida no puede ser la escena de entrada.")
    print("Maya", cmds.about(version=True), "-", cmds.about(operatingSystem=True))
    cmds.file(entrada, open=True, force=True)
    print("Escena:", entrada)
    _, fallos = arreglar(mallas_de_la_escena())
    cmds.file(rename=salida)
    cmds.file(save=True, type="mayaBinary" if salida.lower().endswith(".mb") else "mayaAscii")
    print("Guardada:", salida)
    print("RESULTADO:", "OK" if not fallos else "FALLO en " + ", ".join(fallos))
    os._exit(0)


if __name__ == "__main__":
    if "maya.standalone" in sys.modules or len(sys.argv) < 2 or not sys.argv[1].lower().endswith((".mb", ".ma")):
        arreglar()
    else:
        main()
