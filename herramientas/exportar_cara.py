"""Guarda en JSON lo que FaceRig ve de una escena, para estudiarlo fuera de Maya (herramienta de desarrollo).

    /Applications/Autodesk/maya2027/Maya.app/Contents/bin/mayapy -u herramientas/exportar_cara.py escena.mb salida.json

Escribe: las piezas que reconoce FaceRig, cada malla visible (puntos del mundo en reposo y caras), las
etiquetas de lo que FaceRig añadió por dentro de la cabeza, las guías (si hay) y, con el rig hecho, el peso
de cada joint en cada vértice de la cabeza, los atributos del control de la boca, los pesos de las formas en
reposo y la cabeza deformada en unas poses de prueba (boca abierta a medias y del todo, parpadeo). No guarda
la escena.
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
    from maya import cmds
    escena, salida = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2])
    cmds.loadPlugin(os.path.join(RAIZ, "plug-ins", "facerig_plugin.py"))
    cmds.file(escena, open=True, force=True)
    exportar(salida)
    os._exit(0)


def exportar(salida, controlador=None):
    """Escribe el JSON de la escena abierta (ver arriba). Deja los controles como estaban de fábrica."""
    import maya.api.OpenMaya as om
    from maya import cmds

    from facerig import guias_maya, malla_maya, nombres, rig_maya
    from facerig.ajustes import Ajustes
    from facerig.api import Controlador

    c = controlador or Controlador(Ajustes(os.path.join(tempfile.mkdtemp(), "prefs")))
    escena = cmds.file(query=True, sceneName=True)
    datos = c.datos()
    if not datos["mallas"].get("cabeza") or not malla_maya.es_malla(datos["mallas"]["cabeza"]):
        print("Piezas:", c.detectar())
    mallas = c.mallas()
    suyos = {}
    if rig_maya.construido():
        if cmds.objExists("C_boca_CTRL"):  # como los dejó quien hizo el rig, antes de restablecer
            for a in cmds.listAttr("C_boca_CTRL", userDefined=True, keyable=True) or []:
                suyos["C_boca_CTRL." + a] = cmds.getAttr("C_boca_CTRL." + a)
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
        out.update(_poses(cmds, om, malla_maya, cabeza, suyos))
    with open(salida, "w") as f:
        json.dump(out, f)
    print("Guardado:", salida, {k: len(v["puntos"]) for k, v in out["mallas"].items()},
          "guías", len(out["guias"]), "pesos", bool(skin))
    return salida


POSES = (
    ("abrir_medio", {"C_mandibula_CTRL.translateY": -0.5}),
    ("abrir", {"C_mandibula_CTRL.translateY": -1.0}),
    ("parpadeo", {"L_parpado_CTRL.parpadeo": 1.0, "R_parpado_CTRL.parpadeo": 1.0}),
)


def _poses(cmds, om, malla_maya, cabeza, suyos):
    """Atributos de la boca, formas activas en reposo y la cabeza deformada (mundo) en cada pose: con los
    valores de fábrica y, si quien hizo el rig cambió los de la boca (``suyos``), también con los suyos."""
    salida = {"atributos": {}, "atributos_suyos": suyos, "formas_reposo": {}, "poses": {}}
    if cmds.objExists("C_boca_CTRL"):
        for a in cmds.listAttr("C_boca_CTRL", userDefined=True, keyable=True) or []:
            salida["atributos"]["C_boca_CTRL." + a] = cmds.getAttr("C_boca_CTRL." + a)
    for bs in cmds.ls(cmds.listHistory(cabeza, pruneDagObjects=True) or [], type="blendShape"):
        for alias in cmds.aliasAttr(bs, query=True)[::2] if cmds.aliasAttr(bs, query=True) else []:
            v = cmds.getAttr(bs + "." + alias)
            if abs(v) > 1e-6:
                salida["formas_reposo"][alias] = v
    fn = om.MFnMesh(malla_maya.dag(malla_maya.forma_de(cabeza)))

    def leer():
        return [(p.x, p.y, p.z) for p in fn.getPoints(om.MSpace.kWorld)]

    def posar(nombre, valores):
        antes = {}
        for attr, v in valores.items():
            if cmds.objExists(attr) and not cmds.getAttr(attr, lock=True):
                antes[attr] = cmds.getAttr(attr)
                cmds.setAttr(attr, v)
        salida["poses"][nombre] = leer()
        for attr, v in antes.items():
            cmds.setAttr(attr, v)

    posar("reposo", {})
    for nombre, valores in POSES:
        posar(nombre, valores)
    distintos = {a: v for a, v in suyos.items() if abs(v - salida["atributos"].get(a, v)) > 1e-6}
    if distintos:
        posar("reposo_suyos", distintos)
        for nombre, valores in POSES:
            posar(nombre + "_suyos", dict(distintos, **valores))
    return salida


if __name__ == "__main__":
    main()
