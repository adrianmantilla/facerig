"""Prueba de los pasos de un animador con el editor de pistas DE VERDAD (la ventana, el controlador de FaceRig y el
rig de la escena) sobre copias de escenas reales. Mide que la MALLA se mueve, no solo que los datos existen.

    mayapy -u herramientas/prueba_flujos.py escena1.mb [escena2.mb ...]

Las escenas se copian a una carpeta temporal: las originales no se tocan. Cada escena tiene que llevar un rig de
FaceRig. Escribe «ok …» o «MAL …» por cada comprobación y al final «RESULTADO: OK» o «RESULTADO: FALLOS: …».

Lo que no cubre (necesita un Maya con ventana): cambiar de espacio de trabajo, reproducir con Cached Playback de
verdad, arrastrar con el ratón real. Por eso hay también pruebas de sabotaje (tests/test_sabotaje.py).
"""

import math
import os
import shutil
import sys
import tempfile
import time
import traceback

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(AQUI, "..", "scripts"))

from PySide6 import QtWidgets  # noqa: E402  (la aplicación de Qt antes que Maya)

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

import maya.standalone  # noqa: E402

maya.standalone.initialize()
from maya import cmds  # noqa: E402

fallos = []
MUEVE = 0.02   # unidades: por debajo, la malla «no se ha movido»


def comprobar(cond, texto):
    print(("  ok  " if cond else "  MAL ") + texto)
    if not cond:
        fallos.append(texto)
    return cond


def esperar(segundos=0.5):
    fin = time.time() + segundos
    while time.time() < fin:
        APP.processEvents()
        time.sleep(0.02)


def malla():
    """La malla de la cabeza: la que deforma el skin de FaceRig."""
    from facerig import nombres
    formas = cmds.skinCluster(nombres.SKIN, query=True, geometry=True) or []
    return cmds.listRelatives(formas[0], parent=True, fullPath=True)[0] if formas else None


def puntos(f):
    cmds.currentTime(f)
    return cmds.xform(malla() + ".vtx[*]", query=True, worldSpace=True, translation=True)


def distancia(a, b):
    return max(abs(x - y) for x, y in zip(a, b))


def reposo():
    """La malla sin animación (con la vista previa quitada y los controles en reposo)."""
    from facerig import animacion_maya, pistas_maya
    pistas_maya.quitar_vista_previa()
    animacion_maya.restablecer()
    return cmds.xform(malla() + ".vtx[*]", query=True, worldSpace=True, translation=True)


def curvas():
    from facerig import pistas_maya
    return len(pistas_maya.curvas_previa())


def nuevo_editor():
    from facerig import interfaz_maya
    from facerig.editor_pistas import EditorPistas, FondoMaya
    e = EditorPistas(FondoMaya(interfaz_maya.controlador()))
    e.resize(1100, 400)
    e.show()
    e.confirmar = lambda *a: True
    e.pedir_texto = lambda *a, **k: "prueba"
    esperar()
    return e


def un_paso(nombre, funcion):
    """Un paso que no puede romper la prueba entera: si lanza, cuenta como fallo y sigue."""
    try:
        funcion()
    except Exception:
        traceback.print_exc()
        comprobar(False, nombre + ": ha lanzado una excepción")


def probar_cabeza(e, ruta, carpeta, ultima):
    from facerig import pistas, pistas_maya
    print("\n== " + os.path.basename(ruta))
    cmds.file(ruta, open=True, force=True)
    esperar()
    guardada = pistas_maya.leer()
    comprobar(pistas.a_texto(e.linea) == pistas.a_texto(dict(guardada, escala_mirada=e.linea.get("escala_mirada"))),
              "al abrir la escena con el editor abierto, el editor carga su línea")
    comprobar(malla() is not None, "la escena tiene la cabeza con el rig de FaceRig")
    en_reposo = reposo()
    e._aplicar()

    def borrar_todo():
        e.borrar_todo()
        esperar()
        comprobar(curvas() == 0 and not pistas_maya.capas(), "Borrar todo quita las claves de la escena")
        comprobar(all(distancia(puntos(f), en_reposo) < 1e-4 for f in (0, 12, 40)),
                  "y la cara queda en reposo")

    def expresiones():
        e.soltar_pose("alegria", 10, None)
        esperar()
        comprobar(curvas() > 0, "soltar una expresión pone claves")
        d = distancia(puntos(20), en_reposo)
        comprobar(d > MUEVE, "y la malla se mueve dentro del bloque ({:.3f})".format(d))
        comprobar(distancia(puntos(60), en_reposo) < 1e-4, "y fuera del bloque, no")
        e.parpadeo_automatico()
        esperar()
        bloques = [b for p in e.linea["pistas"] if p["tipo"] == "parpadeo" for b in p["bloques"]]
        if comprobar(bool(bloques), "parpadeo automático pone parpadeos"):
            b = bloques[0]
            cmds.currentTime(b["inicio"] + b["duracion"] / 2.0)
            comprobar(cmds.getAttr("L_parpado_CTRL.parpadeo") > 0.5, "y el párpado se cierra")
        e.vida_automatica()
        esperar()
        comprobar(any(abs(cmds.getAttr("C_cabeza_CTRL.rotateY", time=f)) > 0.3 for f in range(0, 60, 3)),
                  "la vida mueve la cabeza")
        # se quitan la vida y los parpadeos para que lo que sigue mida solo la expresión
        e.cambiar(lambda l: [pistas.quitar_pista(l, p["id"]) for p in list(l["pistas"]) if p["tipo"] == "vida"])
        e.cambiar(lambda l: pistas.borrar(l, [x["id"] for p in l["pistas"] if p["tipo"] == "parpadeo"
                                              for x in p["bloques"]]))
        esperar()
        comprobar(distancia(puntos(60), en_reposo) < 1e-4, "quitarlos devuelve la cara al reposo")

    def mover():
        b = e.linea["pistas"][0]["bloques"][0]
        e.cambiar(lambda l: pistas.mover(l, b["id"], 100))
        esperar()
        comprobar(distancia(puntos(110), en_reposo) > MUEVE, "mover un bloque: la malla se mueve donde está ahora")
        comprobar(distancia(puntos(20), en_reposo) < 1e-4, "y donde estaba, la cara ya está en reposo")
        e.deshacer()
        esperar()
        comprobar(distancia(puntos(20), en_reposo) > MUEVE, "deshacer lo devuelve")

    def guardar_y_abrir():
        copia = os.path.join(carpeta, "guardada_" + os.path.basename(ruta).replace(".mb", ".ma"))
        antes = pistas.a_texto(e.linea)
        cmds.file(rename=copia)
        cmds.file(save=True, type="mayaAscii", force=True)
        cmds.file(new=True, force=True)
        esperar()
        comprobar(not any(p["bloques"] for p in e.linea["pistas"]), "escena nueva: el editor se vacía")
        cmds.file(copia, open=True, force=True)
        esperar()
        quitar = {"escala_mirada"}
        a = {k: v for k, v in pistas.de_texto(antes).items() if k not in quitar}
        b = {k: v for k, v in pistas.de_texto(pistas.a_texto(e.linea)).items() if k not in quitar}
        comprobar(a == b, "guardar y volver a abrir: el editor tiene la misma línea")
        comprobar(distancia(puntos(20), reposo_de_nuevo()) > MUEVE, "y la cara se sigue moviendo")

    def reposo_de_nuevo():
        r = reposo()
        e._aplicar()
        return r

    def crear_animacion():
        capa = e.crear_animacion()
        esperar()
        comprobar(capa is not None and cmds.objExists(capa), "Crear animación hace la capa")
        b = e.linea["pistas"][0]["bloques"][0]
        e.cambiar(lambda l: pistas.mover(l, b["id"], 120))
        esperar()
        comprobar(distancia(puntos(130), en_reposo) > MUEVE, "con capa, mover un bloque mueve la animación de la capa")
        e.quitar_capa()
        esperar()
        comprobar(not pistas_maya.capas() and curvas() > 0, "Quitar animación vuelve a la vista previa")
        comprobar(distancia(puntos(130), en_reposo) > MUEVE, "y la cara se sigue moviendo")

    def mejoras():
        e.cambiar(lambda l: pistas.borrar(l, [b["id"] for p in l["pistas"] for b in p["bloques"]]))
        a = e.soltar_pose("alegria", 200, None)
        b = e.soltar_pose("enfado", 226, None)
        esperar()
        d = distancia(puntos(225), en_reposo)
        comprobar(d > MUEVE, "dos expresiones seguidas: en el hueco no vuelve a reposo ({:.3f})".format(d))
        c = e.soltar_pose("alegria", 224, None)
        comprobar(c["inicio"] == 224 and pistas.fin(c) <= 226 + 1e-6 or c["inicio"] >= 250,
                  "soltar en un hueco corto no pisa al de al lado")
        e.vista.elegir(a["id"])
        e.copiar()
        e.tiempo = 300
        nuevos = e.pegar()
        esperar()
        comprobar(len(nuevos) == 1 and distancia(puntos(310), en_reposo) > MUEVE, "copiar y pegar anima la cara")
        e.vista.elegir(a["id"])
        antes = (cmds.playbackOptions(query=True, minTime=True), cmds.playbackOptions(query=True, maxTime=True))
        tramo = e.bucle()
        comprobar(tramo is not None and cmds.playbackOptions(query=True, loop=True) == "continuous"
                  and cmds.playbackOptions(query=True, minTime=True) == math.floor(tramo[0]), "bucle en la selección")
        e.bucle()
        comprobar((cmds.playbackOptions(query=True, minTime=True), cmds.playbackOptions(query=True, maxTime=True))
                  == antes, "quitar el bucle deja el rango como estaba")

    def captura():
        import json
        e.cambiar(lambda l: pistas.borrar(l, [b["id"] for p in l["pistas"] for b in p["bloques"]]))
        datos = {"version": 1, "video": "falso.mov", "fps": 30, "ancho": 10, "alto": 10,
                 "fotogramas": [{"formas": {"jawOpen": 0.0 if i < 15 else 0.9, "mouthSmileLeft": 0.0 if i < 15
                                            else 0.8}, "cabeza": [0.0, 15.0 if 30 <= i < 45 else 0.0, 0.0]}
                                for i in range(60)]}
        ruta_json = os.path.join(carpeta, "captura_falsa.json")
        with open(ruta_json, "w") as f:
            json.dump(datos, f)
        b = e.poner_captura(ruta_json, 400, "falso.mov")
        esperar()
        comprobar(b["duracion"] > 40, "la captura pone su bloque ({:.0f} f)".format(b["duracion"]))
        comprobar(distancia(puntos(402), en_reposo) < 1e-3, "al principio de la captura, la cara en reposo")
        d = distancia(puntos(430), en_reposo)
        comprobar(d > MUEVE, "y luego la captura mueve la malla ({:.3f})".format(d))
        comprobar(abs(cmds.getAttr("C_cabeza_CTRL.rotateY", time=430)) > 5, "y gira la cabeza")
        e.cambiar(lambda l: pistas.poner(l, b["id"], zonas={"cabeza": 0.0}))
        esperar()
        comprobar(abs(cmds.getAttr("C_cabeza_CTRL.rotateY", time=430)) < 1e-3, "la intensidad de la zona cabeza a 0")
        capa = e.crear_animacion()
        esperar()
        comprobar(capa is not None and distancia(puntos(430), en_reposo) > MUEVE, "Crear animación con la captura")
        e.quitar_capa()
        esperar()

    def a_mano():
        e.cambiar(lambda l: pistas.borrar(l, [b["id"] for p in l["pistas"] for b in p["bloques"]]))
        e.soltar_pose("alegria", 500, None)
        esperar()
        canal = "L_comisura_CTRL.translateY"
        cmds.currentTime(512)
        e.tiempo = 512.0
        antes = cmds.getAttr(canal)
        cmds.setAttr(canal, antes - 0.5)   # como arrastrar el control en el visor
        e._mirar_tiempo()
        esperar()
        cmds.currentTime(530)
        cmds.currentTime(512)
        comprobar(abs(cmds.getAttr(canal) - (antes - 0.5)) < 0.01,
                  "mover un control a mano se queda al cambiar de fotograma ({:.2f} → {:.2f})".format(
                      antes, cmds.getAttr(canal)))
        comprobar(any(p["nombre"] == "A mano" and p["bloques"] for p in e.linea["pistas"]),
                  "y queda en la pista «A mano»")
        e.ver_controles.setChecked(False)
        comprobar(not cmds.getAttr("facerig_controles_GRP.visibility"), "la casilla oculta los controles")
        e.ver_controles.setChecked(True)
        comprobar(cmds.getAttr("facerig_controles_GRP.visibility"), "y los vuelve a enseñar")

    def cache():
        try:
            cmds.evaluationManager(mode="parallel")
            cmds.evaluator(name="cache", enable=True)
        except RuntimeError as error:
            comprobar(False, "no se pudo activar Cached Playback: {}".format(error))
            return
        b = e.linea["pistas"][0]["bloques"][0]
        e.cambiar(lambda l: pistas.mover(l, b["id"], 30))
        esperar()
        comprobar(distancia(puntos(40), en_reposo) > MUEVE, "con Cached Playback: un cambio llega a la malla")
        cmds.evaluator(name="cache", enable=False)

    def sabotaje():
        from facerig.qt import destruir
        for nombre in ("menu_linea", "retocar", "boton_crear", "boton_quitar", "boton_borrar_todo", "aviso"):
            destruir(getattr(e, nombre, None))
        e.soltar_pose("enfado", 150, None)
        esperar()
        comprobar(distancia(puntos(160), en_reposo) > MUEVE, "con partes de la ventana borradas, la cara se anima")

    un_paso("Borrar todo", borrar_todo)
    un_paso("expresiones", expresiones)
    un_paso("mover", mover)
    un_paso("guardar y abrir", guardar_y_abrir)
    un_paso("crear animación", crear_animacion)
    un_paso("Cached Playback", cache)
    un_paso("mejoras", mejoras)
    un_paso("captura de vídeo", captura)
    un_paso("mover a mano", a_mano)
    if ultima:  # el sabotaje rompe la ventana: al final, para no ensuciar las otras cabezas
        un_paso("sabotaje", sabotaje)


def main():
    escenas = sys.argv[1:]
    if not escenas:
        print("uso: mayapy -u prueba_flujos.py escena1.mb [escena2.mb ...]")
        os._exit(2)
    carpeta = tempfile.mkdtemp(prefix="facerig_flujos_")
    copias = []
    for ruta in escenas:
        if not os.path.exists(ruta):
            comprobar(False, "no existe " + ruta)
            continue
        copia = os.path.join(carpeta, os.path.basename(ruta))
        shutil.copy2(ruta, copia)
        copias.append(copia)
    cmds.file(new=True, force=True)
    e = nuevo_editor()   # abierto ANTES de abrir las escenas, como en Maya
    for i, ruta in enumerate(copias):
        try:
            probar_cabeza(e, ruta, carpeta, ultima=(i == len(copias) - 1))
        except Exception:
            traceback.print_exc()
            comprobar(False, os.path.basename(ruta) + ": la prueba se ha roto")
    shutil.rmtree(carpeta, ignore_errors=True)
    print("RESULTADO: " + ("OK" if not fallos else "FALLOS: " + "; ".join(fallos)))
    sys.stdout.flush()
    os._exit(0 if not fallos else 1)


if __name__ == "__main__":
    main()
