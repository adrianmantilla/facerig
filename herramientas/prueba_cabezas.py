"""Prueba FaceRig de punta a punta en varias cabezas y las compara (herramienta de desarrollo).

    /Applications/Autodesk/maya2027/Maya.app/Contents/bin/mayapy -u herramientas/prueba_cabezas.py \\
        carpeta_salida cabeza1.mb [cabeza2.fbx ...]

Para cada cabeza (no toca el archivo de entrada; un .fbx se importa en una escena nueva):

1. Preparar: Revisar y todos los arreglos que se puedan (con guías ya puestas, solo los que no mueven la cara).
2. Guías: las que ya tenga la escena; si no tiene, las automáticas. Si los labios estaban unidos y no se
   encontró el pliegue, se separan por las guías (y, si las guías eran automáticas, se vuelven a colocar).
3. Construir sin la autocomprobación, medir; después autocomprobar y corregir, y medir otra vez.
4. Medidas propias: labios juntos en reposo, sin cruzarse con la boca a medias, caras dadas la vuelta con la
   boca abierta.

Guarda en la carpeta de salida ``<nombre>_preparada.mb`` (antes de construir), ``<nombre>_facerig.mb``,
``<nombre>.json`` (lo de ``exportar_cara``, para verlo fuera de Maya) e ``informe.json`` con las medidas de todas,
y escribe una tabla al final.
"""

import json
import math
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
sys.path.insert(0, os.path.join(RAIZ, "herramientas"))


def _abrir(cmds, ruta):
    if ruta.lower().endswith(".fbx"):
        cmds.file(new=True, force=True)
        if not cmds.pluginInfo("fbxmaya", query=True, loaded=True):
            cmds.loadPlugin("fbxmaya")
        cmds.file(ruta, i=True, type="FBX", ignoreVersion=True, force=True)
    else:
        cmds.file(ruta, open=True, force=True)


def _normal(pts, cara):
    """Normal (sin normalizar) de una cara por Newell."""
    nx = ny = nz = 0.0
    for k, a in enumerate(cara):
        p, q = pts[a], pts[cara[(k + 1) % len(cara)]]
        nx += (p[1] - q[1]) * (p[2] + q[2])
        ny += (p[2] - q[2]) * (p[0] + q[0])
        nz += (p[0] - q[0]) * (p[1] + q[1])
    return nx, ny, nz


def caras_al_reves(caras, antes, despues):
    n = 0
    for c in caras:
        a, b = _normal(antes, c), _normal(despues, c)
        la, lb = math.sqrt(sum(x * x for x in a)), math.sqrt(sum(x * x for x in b))
        if la > 1e-12 and lb > 1e-12 and sum(x * y for x, y in zip(a, b)) / (la * lb) < 0.0:
            n += 1
    return n


def labios(mapa, reposo, medio, D):
    """(separación máxima de los labios en reposo, de alto y en D; pares de labios cruzados con la boca a
    medias)."""
    if not mapa.boca:
        return None, None
    arriba, abajo, _ = mapa.boca
    cx = mapa.media_boca() or 1.0
    separados, cruzados = 0.0, 0
    for v in arriba:
        x = mapa.puntos[v][0]
        if abs(x) > 0.8 * cx:
            continue
        w = min(abajo, key=lambda u: abs(mapa.puntos[u][0] - x))
        separados = max(separados, (reposo[v][1] - reposo[w][1]) / D)  # de alto: uno puede ir más adelante
        if medio[v][1] < medio[w][1] - 1e-4:
            cruzados += 1
    return separados, cruzados


def ojos_(c, mapa, pos):
    """Lo que hace falta para entender un párpado que no cierra: ojo, guías, ángulos y arcos del borde."""
    from facerig import rig_maya
    salida = {}
    for lado, (centro, radio) in sorted(c._ojos(c.mallas()).items()):
        e = pos[lado + "_ojo"]

        def ang(p):
            return round(math.degrees(math.atan2(p[1] - e[1], p[2] - e[2])), 1)

        o = {"malla": [[round(v, 2) for v in centro], round(radio, 2)], "guia_ojo": [round(v, 2) for v in e],
             "sup": [round(v, 2) for v in pos[lado + "_parpado_sup"]], "inf": [round(v, 2) for v in pos[lado + "_parpado_inf"]],
             "a_sup": ang(pos[lado + "_parpado_sup"]), "a_inf": ang(pos[lado + "_parpado_inf"]),
             "recorrido": rig_maya.recorrido_parpado(lado)}
        if lado in mapa.ojos:
            arriba, abajo, esquinas = mapa.ojos[lado]
            for nombre, arco in (("arco_sup", arriba), ("arco_inf", abajo)):
                angs = sorted(ang(mapa.puntos[v]) for v in arco)
                zs = [mapa.puntos[v][2] for v in arco]
                o[nombre] = {"n": len(arco), "angulo": [angs[0], angs[len(angs) // 2], angs[-1]],
                             "z": [round(min(zs), 2), round(max(zs), 2)]}
            o["esquinas"] = [[round(v, 2) for v in mapa.puntos[k]] for k in esquinas]
        salida[lado] = o
    return salida


def _resumen(medidas):
    boca = medidas.get("boca") or {}
    return {"baja_sup": round(100 * boca["baja_sup"], 2) if boca else None,
            "sigue_inf": round(100 * boca["sigue_inf"], 1) if boca else None,
            "sup_malos": len(boca.get("sup_malos", [])), "inf_flojos": len(boca.get("inf_flojos", [])),
            "parpados": {k: round(v, 1) for k, v in medidas.get("parpados", {}).items()}}


def probar(cmds, ruta, salida):
    from facerig import (api, autocomprobar, comprobaciones, escena, guias_maya, malla_maya, plantillas,
                         rig_maya)
    from facerig.ajustes import Ajustes
    from facerig.errores import ErrorFaceRig

    import exportar_cara

    nombre = os.path.splitext(os.path.basename(ruta))[0].replace(" ", "_")
    info = {"escena": ruta, "nombre": nombre}
    _abrir(cmds, ruta)
    c = api.Controlador(Ajustes(os.path.join(tempfile.mkdtemp(), "prefs")))
    if c.construido():
        c.volver_a_guias()
        info["rig_previo"] = True
    cmds.select(clear=True)
    piezas = c.detectar()
    print("  piezas:", piezas)
    cabeza = piezas["cabeza"]
    info["vertices_antes"] = cmds.polyEvaluate(cabeza, vertex=True)
    suyas = guias_maya.existen()
    info["guias"] = "suyas" if suyas else "automaticas"

    # 1 · Preparar
    hechos, saltados, sin_labios = [], [], False
    for que in comprobaciones.ORDEN_ARREGLOS:
        if que == "boca" and sin_labios:
            continue
        if que not in comprobaciones.pendientes(c.revisar()):
            continue
        try:
            c.arreglar(que)
            hechos.append(que)
            if que == "simetria" and "agujeros" in comprobaciones.pendientes(c.revisar()):
                c.arreglar("agujeros")  # como Arreglar todo
                hechos.append("agujeros")
        except ErrorFaceRig as error:
            if error.clave == "error_sin_labios":
                sin_labios = True
            saltados.append("{} ({})".format(que, error.clave))
    print("  arreglos:", hechos, "saltados:", saltados)

    # 2 · Guías
    if not guias_maya.existen():
        c.colocar_guias(c.datos().get("plantilla") or "realista")
    if sin_labios:
        c.arreglar("labios")
        hechos.append("labios (por las guías)")
        if "boca" in comprobaciones.pendientes(c.revisar()):
            c.arreglar("boca")
            hechos.append("boca")
        if not suyas:  # con los labios ya separados, las guías de la boca salen mejor
            guias_maya.borrar()
            c.colocar_guias(c.datos().get("plantilla") or "realista")
    cabeza = c.mallas()["cabeza"]
    info["arreglos"], info["saltados"] = hechos, saltados
    info["vertices"] = cmds.polyEvaluate(cabeza, vertex=True)
    revision = c.revisar()
    quedan = comprobaciones.pendientes(revision)
    info["quedan"] = quedan
    info["avisos"] = [[r.clave, r.estado, r.valores] for r in revision if r.estado != comprobaciones.BIEN]
    print("  quedan:", quedan or "nada")

    base = os.path.join(salida, nombre)
    cmds.file(rename=base + "_preparada.mb")  # lista para construir (sirve para prueba_maya.py)
    cmds.file(save=True, type="mayaBinary")

    # 3 · Construir y autocomprobar
    c._comprobar_al_construir = lambda: None  # primero, sin corregir: para ver qué corrige
    c.construir()
    c.restablecer()
    datos = c.datos()
    pos = guias_maya.leer(False)
    med = plantillas.medidas(pos)
    D = med["D"]
    mapa = rig_maya.mapa_cabeza(datos["mallas"], cabeza)
    info["boca_medida"] = bool(mapa.boca)
    info["ojos_medidos"] = sorted(mapa.ojos)
    antes, _ = rig_maya.autocomprobar(cabeza, mapa, pos, med, corregir=False)
    info["antes"] = _resumen(antes)
    resultados = c.comprobar_rig(corregir=True)
    despues = escena.leer().get("comprobacion")
    info["comprobacion"] = despues
    final, _ = rig_maya.autocomprobar(cabeza, mapa, pos, med, corregir=False)
    info["despues"] = _resumen(final)
    info["resultados"] = [r.clave + ":" + r.estado for r in resultados]

    info["ojos"] = ojos_(c, mapa, pos)

    # 4 · Medidas propias
    reposo = rig_maya.posar_y_leer(cabeza, {})
    medio = rig_maya.posar_y_leer(cabeza, {"C_mandibula_CTRL.translateY": -0.5})
    abierta = rig_maya.posar_y_leer(cabeza, {"C_mandibula_CTRL.translateY": -1.0})
    sep, cruzados = labios(mapa, reposo, medio, D)
    info["labios_separados_reposo"] = None if sep is None else round(100 * sep, 2)
    info["labios_cruzados_medio"] = cruzados
    if mapa.boca and cmds.objExists("C_boca_CTRL") and cmds.attributeQuery("pegajosos", node="C_boca_CTRL",
                                                                              exists=True):
        v = min(mapa.boca[0], key=lambda k: abs(mapa.puntos[k][0]))
        w = min(mapa.boca[1], key=lambda k: abs(mapa.puntos[k][0]))
        huecos = []
        for pegados in (0.0, 1.0):
            q = rig_maya.posar_y_leer(cabeza, {"C_boca_CTRL.pegajosos": pegados, "C_mandibula_CTRL.translateY": -0.2})
            huecos.append(round(100 * (q[v][1] - q[w][1]) / D, 2))
        info["hueco_centro_02_libres_pegados"] = huecos
    m = malla_maya.leer(cabeza, con_uv=False)
    caras = [c_ for f, c_ in enumerate(m.caras) if m.piel(f)]  # el saco de la boca se dobla a propósito
    info["caras_al_reves_abierta"] = caras_al_reves(caras, reposo, abierta)
    donde = []  # distancia al borde de los labios (en D) de las caras que se dan la vuelta
    for c_ in caras:
        if caras_al_reves([c_], reposo, abierta):
            d = mapa.borde_boca(c_[0]) if mapa.boca else None
            donde.append(None if d is None or d == float("inf") else round(d / D, 2))
    info["caras_al_reves_borde_D"] = sorted(donde, key=lambda v: (v is None, v))[:30]
    medio_boca = autocomprobar.medir_boca(reposo, medio, mapa, pos, med)
    info["baja_sup_medio"] = round(100 * medio_boca["baja_sup"], 2) if medio_boca else None

    cmds.file(rename=base + "_facerig.mb")
    cmds.file(save=True, type="mayaBinary")
    exportar_cara.exportar(base + ".json", c)
    info["guardada"] = base + "_facerig.mb"
    return info


def tabla(informes):
    filas = [("", "baja sup %D", "sigue inf %", "parpados (grados)", "labios reposo %D", "cruzados", "caras al reves",
              "a 0,2 libres/pegados %D")]
    for i in informes:
        if "error" in i:
            filas.append((i["nombre"], "ERROR", i["error"][:60], "", "", "", "", ""))
            continue
        for momento in ("antes", "despues"):
            m = i[momento]
            filas.append(("{} {}".format(i["nombre"][:24], momento), str(m["baja_sup"]), str(m["sigue_inf"]),
                          " ".join("{}={}".format(k, v) for k, v in sorted(m["parpados"].items())),
                          str(i["labios_separados_reposo"]) if momento == "despues" else "",
                          str(i["labios_cruzados_medio"]) if momento == "despues" else "",
                          str(i["caras_al_reves_abierta"]) if momento == "despues" else "",
                          "/".join(str(h) for h in i.get("hueco_centro_02_libres_pegados", []))
                          if momento == "despues" else ""))
    anchos = [max(len(f[k]) for f in filas) for k in range(len(filas[0]))]
    return "\n".join("  ".join(f[k].ljust(anchos[k]) for k in range(len(f))) for f in filas)


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        os._exit(2)
    salida = os.path.abspath(sys.argv[1])
    rutas = [os.path.abspath(r) for r in sys.argv[2:]]
    os.makedirs(salida, exist_ok=True)
    import maya.standalone
    maya.standalone.initialize(name="python")
    from maya import cmds
    print("Maya", cmds.about(version=True), "-", cmds.about(operatingSystem=True))
    cmds.loadPlugin(os.path.join(RAIZ, "plug-ins", "facerig_plugin.py"))
    informes = []
    for ruta in rutas:
        print("\n==", ruta)
        try:
            informes.append(probar(cmds, ruta, salida))
        except Exception as error:  # noqa: BLE001 - que una cabeza no pare las demás
            traceback.print_exc()
            informes.append({"escena": ruta, "nombre": os.path.basename(ruta), "error": repr(error)})
        print(json.dumps(informes[-1], ensure_ascii=False, indent=1))
    with open(os.path.join(salida, "informe.json"), "w") as f:
        json.dump(informes, f, ensure_ascii=False, indent=1)
    print("\n" + tabla(informes))
    print("\nRESULTADO:", "OK" if not any("error" in i for i in informes) else "CON ERRORES")
    os._exit(0)


if __name__ == "__main__":
    main()
