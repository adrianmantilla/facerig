"""Revisa una escena para FaceRig sin cambiarla (herramienta de desarrollo).

    /Applications/Autodesk/maya2027/Maya.app/Contents/bin/mayapy -u herramientas/revisar_escena.py escena.mb [salida]

Escribe en la carpeta de salida (por defecto, junto a la escena, «<escena>_revision»):

* ``informe.txt``: unidades y eje, cada malla (vértices, caras, triángulos/quads/n-gons, caja, transformaciones,
  historial, normales bloqueadas, aristas duras, simetría en X, bordes, no-manifold, materiales y texturas),
  las piezas que reconoce FaceRig, las comprobaciones del paso Preparar y las guías que colocaría.
* ``mallas.obj``: todas las mallas visibles en coordenadas del mundo, para mirarlas fuera de Maya.

No guarda la escena ni la toca.
"""

import json
import os
import sys
import tempfile
import traceback

try:
    sys.stdout.reconfigure(line_buffering=True)
except AttributeError:
    pass

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "scripts"))

lineas = []


def log(texto=""):
    print(texto)
    lineas.append(str(texto))


def _simetria(pts, tam):
    """Fracción de vértices que tienen pareja en espejo (x → -x) a menos de 1/1000 del tamaño."""
    tol = max(tam * 1e-3, 1e-5)
    celdas = {}
    for i, p in enumerate(pts):
        celdas.setdefault((round(p[0] / tol), round(p[1] / tol), round(p[2] / tol)), []).append(i)
    con = 0
    for p in pts:
        k = (round(-p[0] / tol), round(p[1] / tol), round(p[2] / tol))
        encontrado = False
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for dz in (-1, 0, 1):
                    for j in celdas.get((k[0] + dx, k[1] + dy, k[2] + dz), ()):
                        q = pts[j]
                        if abs(q[0] + p[0]) <= tol and abs(q[1] - p[1]) <= tol and abs(q[2] - p[2]) <= tol:
                            encontrado = True
                            break
                    if encontrado:
                        break
                if encontrado:
                    break
        con += encontrado
    return con / float(max(len(pts), 1))


def _visible(cmds, nodo):
    actual = nodo
    while actual:
        if cmds.attributeQuery("visibility", node=actual, exists=True) and not cmds.getAttr(actual + ".visibility"):
            return False
        padres = cmds.listRelatives(actual, parent=True, fullPath=True)
        actual = padres[0] if padres else None
    return True


def main():
    import maya.standalone
    maya.standalone.initialize(name="python")
    from maya import cmds
    from maya.api import OpenMaya as om

    escena = os.path.abspath(sys.argv[1])
    salida = os.path.abspath(sys.argv[2]) if len(sys.argv) > 2 else os.path.splitext(escena)[0] + "_revision"
    os.makedirs(salida, exist_ok=True)
    cmds.file(escena, open=True, force=True)

    log("Escena: " + escena)
    log("Maya {} · unidades {} · eje arriba {}".format(cmds.about(version=True), cmds.currentUnit(query=True, linear=True),
                                                     cmds.upAxis(query=True, axis=True)))
    refs = cmds.file(query=True, reference=True) or []
    log("Referencias: {}".format(refs or "ninguna"))
    for tipo in ("joint", "skinCluster", "blendShape", "nonLinear", "lattice", "ffd", "cluster", "wrap", "deltaMush",
                 "camera", "nurbsCurve", "pfxHair", "hairSystem", "xgmPalette"):
        nodos = cmds.ls(type=tipo) or []
        if tipo == "camera":
            nodos = [n for n in nodos if not cmds.camera(cmds.listRelatives(n, parent=True)[0], query=True,
                                                         startupCamera=True)]
        if nodos:
            log("  {}: {} {}".format(tipo, len(nodos), nodos[:8]))
    log("Nodos de FaceRig: {}".format((cmds.ls("frn_*") + cmds.ls("facerig_*"))[:10] or "ninguno"))

    obj = ["# mallas de {}".format(os.path.basename(escena))]
    base = 1
    indice = {}
    log()
    log("=== Mallas ===")
    for forma in sorted(cmds.ls(type="mesh", long=True, noIntermediate=True) or []):
        transform = cmds.listRelatives(forma, parent=True, fullPath=True)[0]
        try:
            dag = om.MSelectionList().add(forma).getDagPath(0)
            fn = om.MFnMesh(dag)
            pts = [(p.x, p.y, p.z) for p in fn.getPoints(om.MSpace.kWorld)]
            conteo, conexiones = fn.getVertices()
            tris = sum(1 for c in conteo if c == 3)
            quads = sum(1 for c in conteo if c == 4)
            ngons = sum(1 for c in conteo if c > 4)
            bb = cmds.exactWorldBoundingBox(transform)
            tam = max(bb[3] - bb[0], bb[4] - bb[1], bb[5] - bb[2])
            visible = _visible(cmds, transform)
            log()
            log("{}{}".format(transform, "" if visible else "  (OCULTA)"))
            log("  vértices {} · caras {} (tri {}, quad {}, n-gon {}) · UV {}".format(
                len(pts), len(conteo), tris, quads, ngons, fn.numUVs()))
            log("  caja min ({:.3f}, {:.3f}, {:.3f}) max ({:.3f}, {:.3f}, {:.3f}) · tamaño ({:.3f}, {:.3f}, {:.3f})".format(
                bb[0], bb[1], bb[2], bb[3], bb[4], bb[5], bb[3] - bb[0], bb[4] - bb[1], bb[5] - bb[2]))
            t = cmds.getAttr(transform + ".translate")[0]
            r = cmds.getAttr(transform + ".rotate")[0]
            s = cmds.getAttr(transform + ".scale")[0]
            piv = cmds.xform(transform, query=True, worldSpace=True, rotatePivot=True)
            log("  t {} r {} s {} · pivote {}".format(tuple(round(v, 3) for v in t), tuple(round(v, 3) for v in r),
                                                     tuple(round(v, 3) for v in s), tuple(round(v, 3) for v in piv)))
            historia = [h for h in cmds.listHistory(forma, pruneDagObjects=True) or [] if h != forma]
            log("  historial: {}".format([(h, cmds.nodeType(h)) for h in historia[:8]] or "ninguno"))
            bloqueadas = 0
            try:
                n_normales = len(fn.getNormals())
                bloqueadas = sum(1 for i in range(n_normales) if fn.isNormalLocked(i))
            except Exception:
                n_normales = -1
            duras = 0
            it = om.MItMeshEdge(dag)
            while not it.isDone():
                if not it.isSmooth:
                    duras += 1
                it.next()
            log("  normales bloqueadas {} de {} · aristas duras {}".format(bloqueadas, n_normales, duras))
            log("  simetría en X: {:.1%} de los vértices con pareja".format(_simetria(pts, tam)))
            try:
                from facerig import malla_maya
                bucles = malla_maya.bucles_borde(transform)
                log("  bordes abiertos: {} bucles {}".format(len(bucles), sorted((len(b) for b in bucles), reverse=True)[:12]))
            except Exception as error:
                log("  bordes abiertos: no se pudieron leer ({})".format(error))
            nm = cmds.polyInfo(transform, nonManifoldVertices=True) or []
            nme = cmds.polyInfo(transform, nonManifoldEdges=True) or []
            lam = cmds.polyInfo(transform, laminaFaces=True) or []
            log("  no-manifold: {} vértices, {} aristas · caras lámina {}".format(len(nm), len(nme), len(lam)))
            grupos = cmds.listConnections(forma, type="shadingEngine") or []
            for g in sorted(set(grupos)):
                mats = cmds.listConnections(g + ".surfaceShader") or []
                texturas = []
                for m in mats:
                    for f in cmds.listHistory(m) or []:
                        if cmds.nodeType(f) == "file":
                            ruta = cmds.getAttr(f + ".fileTextureName")
                            texturas.append((ruta, os.path.exists(ruta)))
                log("  material {} {} texturas {}".format(g, mats, texturas))
            if visible:
                corto = transform.split("|")[-1]
                obj.append("o {}".format(corto))
                obj.extend("v {:.6f} {:.6f} {:.6f}".format(*p) for p in pts)
                k = 0
                for c in conteo:
                    obj.append("f " + " ".join(str(base + conexiones[k + j]) for j in range(c)))
                    k += c
                indice[corto] = [base, base + len(pts) - 1]
                base += len(pts)
        except Exception:
            log(traceback.format_exc())

    with open(os.path.join(salida, "mallas.obj"), "w") as f:
        f.write("\n".join(obj) + "\n")
    with open(os.path.join(salida, "mallas.json"), "w") as f:
        json.dump(indice, f, indent=1)

    log()
    log("=== FaceRig ===")
    try:
        from facerig import guias_maya, malla_maya, plantillas
        from facerig.ajustes import Ajustes
        from facerig.api import Controlador
        c = Controlador(Ajustes(os.path.join(tempfile.mkdtemp(), "prefs")))
        cmds.select(clear=True)
        piezas = c.detectar()
        log("Piezas reconocidas: {}".format(piezas))
        for r in c.revisar():
            log("  {:7} {} {}".format(r.estado, r.clave, r.valores))
        datos = c.datos()
        log("Boca: {} · hueco {:.3f}".format(datos["boca"], datos.get("hueco", 0.0)))
        mallas = datos["mallas"]
        for clave in ("ojo_L", "ojo_R"):
            if mallas.get(clave):
                centro, radio = malla_maya.centro_y_radio(mallas[clave])
                log("  {}: centro {} radio {:.3f}".format(clave, tuple(round(v, 3) for v in centro), radio))
        rasgos, bordes = guias_maya.rasgos(mallas)
        log("Rasgos: boca {} · ojos {} · oreja {} · nariz {}".format(
            rasgos.get("boca"), {k: (tuple(round(x, 2) for x in v[0]), round(v[1], 2)) for k, v in rasgos.get("ojos", {}).items()},
            rasgos.get("oreja"), rasgos.get("nariz")))
        log("Párpados reconocidos: {}".format(sorted((bordes or {}).get("parpados", {}))))
        for plantilla in ("realista", "cartoon"):
            pos, _ = guias_maya.estimar(mallas, plantilla)
            log("Guías ({}):".format(plantilla))
            for clave in plantillas.todas():
                if clave in pos and not clave.startswith("R_"):
                    log("  {:16} {}".format(clave, tuple(round(v, 3) for v in pos[clave])))
            med = plantillas.medidas(pos)
            log("  medidas: {}".format({k: round(v, 3) for k, v in med.items() if isinstance(v, float)}))
    except Exception:
        log(traceback.format_exc())

    with open(os.path.join(salida, "informe.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(lineas) + "\n")
    print("\nInforme en", salida)
    os._exit(0)


if __name__ == "__main__":
    main()
