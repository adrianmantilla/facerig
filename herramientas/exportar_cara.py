"""Guarda en JSON lo que FaceRig ve de una escena, para estudiarlo fuera de Maya (herramienta de desarrollo).

    /Applications/Autodesk/maya2027/Maya.app/Contents/bin/mayapy -u herramientas/exportar_cara.py escena.mb salida.json

Escribe: las piezas que reconoce FaceRig, cada malla visible (puntos del mundo en reposo y caras), las
etiquetas de lo que FaceRig añadió por dentro de la cabeza, las guías (si hay) y, con el rig hecho, el peso
de cada joint en cada vértice de la cabeza. No guarda la escena.
"""

import json
import os
import sys
import tempfile

try:
    sys.stdout.reconfigure(line_buffering=True)
except AttributeError:
    pass

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "scripts"))


def main():
    import maya.standalone
    maya.standalone.initialize(name="python")
    import maya.api.OpenMaya as om
    from maya import cmds
    escena, salida = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2])
    cmds.loadPlugin(os.path.join(RAIZ, "plug-ins", "facerig_plugin.py"))
    cmds.file(escena, open=True, force=True)

    from facerig import guias_maya, malla_maya, nombres, rig_maya
    from facerig.ajustes import Ajustes
    from facerig.api import Controlador

    c = Controlador(Ajustes(os.path.join(tempfile.mkdtemp(), "prefs")))
    datos = c.datos()
    if not datos["mallas"].get("cabeza") or not malla_maya.es_malla(datos["mallas"]["cabeza"]):
        print("Piezas:", c.detectar())
    mallas = c.mallas()
    if rig_maya.construido():
        c.restablecer()
    out = {"escena": escena, "piezas": {k: v for k, v in mallas.items() if v}, "mallas": {}, "datos": datos}
    for forma in cmds.ls(type="mesh", noIntermediate=True, long=True) or []:
        t = cmds.listRelatives(forma, parent=True, fullPath=True)[0]
        if not cmds.ls(t, visible=True) or nombres.ORIGINALES in t.split("|"):
            continue
        base = malla_maya.forma_original(t)
        fn = om.MFnMesh(malla_maya.dag(base))
        mat = om.MFnDagNode(malla_maya.dag(t)).getPath().inclusiveMatrix()
        pts = [p * mat for p in fn.getPoints(om.MSpace.kObject)]
        m = malla_maya.leer(t, con_uv=False)
        out["mallas"][t.split("|")[-1]] = {"puntos": [(p.x, p.y, p.z) for p in pts], "caras": m.caras,
                                          "etiquetas": m.etiquetas}
    try:
        out["guias"] = {k: list(v) for k, v in guias_maya.leer(True, True).items()} if guias_maya.existen() \
            else datos.get("guias", {})
    except Exception as e:  # noqa: BLE001 - herramienta de desarrollo
        out["guias"] = datos.get("guias", {})
        print("guías:", e)
    out["ojos"] = {k: [list(v[0]), v[1]] for k, v in c._ojos(mallas).items()}
    cabeza = mallas.get("cabeza")
    skin = (cmds.ls(cmds.listHistory(cabeza, pruneDagObjects=True) or [], type="skinCluster") or [None])[0] \
        if cabeza else None
    if skin:
        tabla = rig_maya.leer_pesos(skin, cabeza)
        out["pesos"] = {k: list(v) for k, v in tabla.items()}
    with open(salida, "w") as f:
        json.dump(out, f)
    print("Guardado:", salida, {k: len(v["puntos"]) for k, v in out["mallas"].items()},
          "guías", len(out["guias"]), "pesos", bool(skin))
    os._exit(0)


if __name__ == "__main__":
    main()
