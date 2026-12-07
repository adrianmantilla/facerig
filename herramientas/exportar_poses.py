"""Guarda cómo queda la cara en cada pose incluida, para mirarla fuera de Maya (herramienta de desarrollo).

    /Applications/Autodesk/maya2027/Maya.app/Contents/bin/mayapy -u herramientas/exportar_poses.py escena_facerig.mb [carpeta]

La escena tiene que tener el rig hecho. Escribe en la carpeta (por defecto «<escena>_poses»):

* ``topologia.json``: por pieza (cabeza, ojos, dientes, lengua) sus caras, y las caras de la cabeza
  que son interior de la boca o cuencas.
* ``<pose>.bin``: los puntos del mundo de todas las piezas, en ese orden, como float32 (x, y, z).

No guarda la escena.
"""

import array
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

PIEZAS = ("cabeza", "ojo_L", "ojo_R", "dientes_sup", "dientes_inf", "lengua")


def main():
    import maya.standalone
    maya.standalone.initialize(name="python")
    from maya import cmds
    escena = os.path.abspath(sys.argv[1])
    carpeta = os.path.abspath(sys.argv[2]) if len(sys.argv) > 2 else os.path.splitext(escena)[0] + "_poses"
    os.makedirs(carpeta, exist_ok=True)
    cmds.loadPlugin(os.path.join(RAIZ, "plug-ins", "facerig_plugin.py"))
    cmds.file(escena, open=True, force=True)

    from facerig import malla_maya, nombres, poses
    from facerig.ajustes import Ajustes
    from facerig.api import Controlador

    c = Controlador(Ajustes(os.path.join(tempfile.mkdtemp(), "prefs")))
    mallas = c.mallas()
    piezas = [p for p in PIEZAS if malla_maya.es_malla(mallas.get(p))]
    topo = {"piezas": [], "interior": {}}
    for p in piezas:
        m = malla_maya.leer(mallas[p], con_uv=False)
        topo["piezas"].append({"pieza": p, "n": len(m.puntos), "caras": m.caras})
        if p == "cabeza":
            topo["interior"] = {e: [i for i, x in enumerate(m.etiquetas) if x == e] for e in nombres.INTERIOR}
    with open(os.path.join(carpeta, "topologia.json"), "w") as f:
        json.dump(topo, f)
    lista = ["neutra"] + list(poses.INCLUIDAS)
    for n in lista:
        c.restablecer()
        if n != "neutra":
            c.aplicar_pose(n, 1.0)
        datos = array.array("f")
        for p in piezas:
            for q in malla_maya.puntos(mallas[p]):
                datos.extend(q)
        with open(os.path.join(carpeta, n + ".bin"), "wb") as f:
            datos.tofile(f)
        print("  pose", n)
    c.restablecer()
    print("Guardado en", carpeta)
    print("RESULTADO: OK")
    os._exit(0)


if __name__ == "__main__":
    main()
