"""Hace una escena de Maya con la cabeza neutra de ICT FaceKit, partida en las piezas que reconoce FaceRig.

    mayapy -u herramientas/ict/escena_ict.py <carpeta FaceXModel de ICT> <salida.mb>
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ict  # noqa: E402

import maya.standalone  # noqa: E402

maya.standalone.initialize()
import maya.api.OpenMaya as om  # noqa: E402
from maya import cmds  # noqa: E402


def malla(nombre, puntos, caras, rango_v, rango_f):
    a, b = rango_v
    fa, fb = rango_f
    sel = [c for c in caras[fa:fb + 1]]
    assert all(a <= v <= b for c in sel for v in c), nombre
    pts = om.MPointArray([om.MPoint(*puntos[i]) for i in range(a, b + 1)])
    cuentas = [len(c) for c in sel]
    conex = [v - a for c in sel for v in c]
    t = cmds.createNode("transform", name=nombre)
    sel_t = om.MSelectionList()
    sel_t.add(t)
    om.MFnMesh().create(pts, cuentas, conex, parent=sel_t.getDependNode(0))
    forma = cmds.listRelatives(t, shapes=True)[0]
    cmds.rename(forma, nombre + "Shape")
    cmds.sets(t, edit=True, forceElement="initialShadingGroup")
    return t


def main():
    carpeta, salida = sys.argv[1], sys.argv[2]
    cmds.file(new=True, force=True)
    puntos, caras = ict.neutra(carpeta)
    for nombre, (rv, rf) in ict.PARTES.items():
        malla(nombre, puntos, caras, rv, rf)
    cmds.file(rename=salida)
    cmds.file(save=True, type="mayaBinary")
    print("RESULTADO: OK", salida)


main()
