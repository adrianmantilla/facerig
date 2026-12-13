"""Prueba del editor de pistas en Maya, sin interfaz: vista previa, borrar, la curva del usuario, crear la animación
en una capa, guardar en la escena y el sonido.

    mayapy herramientas/prueba_pistas.py <escena_con_rig.mb> [audio.wav]

No guarda la escena. Termina con «RESULTADO: OK» o con la lista de fallos.
"""

import os
import struct
import sys
import tempfile
import wave

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.environ.get("FACERIG_CLON", RAIZ), "scripts"))

fallos = []


def comprobar(cond, texto):
    print(("  ok  " if cond else "  MAL ") + texto)
    if not cond:
        fallos.append(texto)


def wav_de_prueba(segundos=2.0):
    ruta = os.path.join(tempfile.mkdtemp(), "voz.wav")
    with wave.open(ruta, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(8000)
        import math
        w.writeframes(b"".join(struct.pack("<h", int(8000 * math.sin(i / 10.0))) for i in range(int(8000 * segundos))))
    return ruta


def main():
    import maya.standalone
    maya.standalone.initialize(name="python")
    from maya import cmds
    from facerig import pistas, pistas_maya, poses

    cmds.file(sys.argv[1], open=True, force=True)
    cmds.currentUnit(time="film")
    lista, defectos, limites = pistas_maya.canales()
    comprobar(len(lista) > 20, "canales del rig: {}".format(len(lista)))
    comprobar(limites.get("L_comisura_CTRL.translateY") == (-1.0, 1.0),
              "límites de la comisura: {}".format(limites.get("L_comisura_CTRL.translateY")))

    # una curva del usuario en un canal que la línea va a mover
    cmds.setKeyframe("C_mandibula_CTRL", attribute="translateY", time=1, value=-0.2)
    cmds.setKeyframe("C_mandibula_CTRL", attribute="translateY", time=50, value=-0.4)
    del_usuario = cmds.listConnections("C_mandibula_CTRL.translateY", source=True, destination=False)[0]

    linea = pistas.nueva(24)
    cara, parp, audio = (p["id"] for p in linea["pistas"])
    bib = poses.INCLUIDAS
    a = pistas.anadir_expresion(linea, cara, "alegria", bib["alegria"], 10, 30)
    boca = pistas.anadir_pista(linea, "expresion", "boca")["id"]
    pistas.anadir_expresion(linea, boca, "sorpresa", bib["sorpresa"], 30, 30)
    pistas.anadir_parpadeo(linea, parp, 20)

    puestos = pistas_maya.vista_previa(linea)
    comprobar("L_comisura_CTRL.translateY" in puestos, "la vista previa mueve la comisura")
    comprobar("C_mandibula_CTRL.translateY" in puestos, "y la mandíbula (que tenía curva del usuario)")
    for t in (5, 15, 25, 35, 45, 58):
        cmds.currentTime(t)
        esperado = pistas.evaluar(linea, t, lista, defectos, limites)
        peor = max(abs(cmds.getAttr(k) - esperado[k]) for k in puestos)
        comprobar(peor < 1e-4, "fotograma {}: el visor da lo que calcula la línea (dif. {:.2g})".format(t, peor))
    comprobar(not cmds.listConnections(del_usuario + ".output", destination=True),
              "la curva del usuario queda aparte mientras se ve la vista previa")

    # borrar un bloque lo quita de la animación
    pistas.borrar(linea, a["id"])
    pistas_maya.vista_previa(linea)
    cmds.currentTime(15)
    comprobar(abs(cmds.getAttr("L_comisura_CTRL.translateY") - defectos["L_comisura_CTRL.translateY"]) < 1e-6,
              "al borrar la alegría, la comisura vuelve al reposo")
    pistas.borrar(linea, [b["id"] for p in linea["pistas"] for b in p["bloques"]])
    pistas_maya.vista_previa(linea)
    comprobar(not pistas_maya.hay_vista_previa(), "sin bloques no queda vista previa")
    comprobar(cmds.listConnections("C_mandibula_CTRL.translateY", source=True, destination=False) == [del_usuario],
              "la curva del usuario vuelve a su canal")

    # guardar en la escena
    pistas.anadir_expresion(linea, cara, "enfado", bib["enfado"], 0, 24)
    pistas_maya.guardar(linea)
    otra = pistas_maya.leer()
    comprobar(otra["pistas"][0]["bloques"][0]["pose"] == "enfado", "la línea se guarda en la escena")

    # retocar con los tiradores: mover un control en el visor cambia la pose del bloque
    from facerig.editor_pistas import FondoMaya
    fondo = FondoMaya(None)
    bloque_id = linea["pistas"][0]["bloques"][0]["id"]
    pistas_maya.vista_previa(linea)
    cmds.currentTime(12)
    comprobar(fondo.retoques(linea, bloque_id, 12) == {}, "sin tocar nada no hay retoques")
    cmds.setAttr("L_ceja_CTRL.translateY", 0.55)
    movidos = fondo.retoques(linea, bloque_id, 12)
    comprobar(list(movidos) == ["L_ceja_CTRL.translateY"], "ve el control movido: {}".format(movidos))
    pistas.retocar(linea, bloque_id, 12, movidos, fondo.defectos())
    pistas_maya.vista_previa(linea)
    cmds.currentTime(13)
    cmds.currentTime(12)
    comprobar(abs(cmds.getAttr("L_ceja_CTRL.translateY") - 0.55) < 1e-4,
              "y la vista previa lo mantiene: {:.4f}".format(cmds.getAttr("L_ceja_CTRL.translateY")))
    comprobar(fondo.retoques(linea, bloque_id, 12) == {}, "después ya no hay nada pendiente")

    # vida, lip sync y acentos sobre el rig de verdad
    from facerig import voz
    escala = pistas_maya.escala_mirada()
    comprobar(escala > 0.1, "escala de la mirada: {:.3f}".format(escala))
    linea["escala_mirada"] = escala
    vida = pistas.anadir_pista(linea, "vida")["id"]
    pistas.vida_automatica(linea, vida, 0, 96)
    ruta_voz = wav_de_prueba(1.0)
    an = voz.analizar(*voz.leer(ruta_voz), 24)
    pistas.poner_visemas(linea, [{"t": 30, "vis": "A", "intensidad": 1.0, "antes": 3, "despues": 3},
                                 {"t": 36, "vis": "O", "intensidad": 1.0, "antes": 3, "despues": 3}])
    pistas.poner_acentos(linea, voz.acentos(an) or [{"t": 40, "intensidad": 1.0}])
    puestos = pistas_maya.vista_previa(linea)
    comprobar("C_boca_CTRL.vis_A" in puestos and "C_cabeza_CTRL.rotateX" in puestos
              and "C_mirada_CTRL.translateX" in puestos, "vida, bocas y acentos llegan al visor")
    cmds.currentTime(30)
    comprobar(cmds.getAttr("C_boca_CTRL.vis_A") > 0.9, "la A abre en su pico: {:.2f}".format(
        cmds.getAttr("C_boca_CTRL.vis_A")))
    for p in [p for p in linea["pistas"] if p["tipo"] == "vida" or p["nombre"] in ("Lip sync", "Acentos")]:
        pistas.quitar_pista(linea, p["id"])
    pistas_maya.vista_previa(linea)

    # crear la animación en una capa
    pistas_maya.vista_previa(linea)
    capa = pistas_maya.crear_animacion(linea)
    comprobar(capa is not None and cmds.objectType(capa) == "animLayer", "crea la capa {}".format(capa))
    comprobar(not pistas_maya.hay_vista_previa(), "y quita la vista previa")
    cmds.currentTime(12)
    esperado = pistas.evaluar(linea, 12, lista, defectos, limites)
    peor = max(abs(cmds.getAttr(k) - esperado[k]) for k in ("L_ceja_CTRL.translateY", "C_nariz_CTRL.translateY"))
    comprobar(peor < 2e-3, "la capa da lo mismo que la vista previa (dif. {:.2g})".format(peor))
    # la capa sigue a la línea: mover y borrar bloques la rehace
    comprobar(pistas_maya.capa_al_dia(capa), "la capa recién creada está al día")
    cmds.animLayer(capa, edit=True, weight=0.7)
    for p_ in linea["pistas"]:
        for b_ in list(p_["bloques"]):
            pistas.mover(linea, b_["id"], b_["inicio"] + 30)
    import time
    antes = time.time()
    comprobar(pistas_maya.actualizar_animacion(linea, capa) == capa, "se rehace con el mismo nombre ({:.2f} s)".format(
        time.time() - antes))
    comprobar(abs(cmds.animLayer(capa, query=True, weight=True) - 0.7) < 1e-6, "y guarda su peso")
    cmds.animLayer(capa, edit=True, weight=1.0)
    cmds.currentTime(42)
    esperado = pistas.evaluar(linea, 42, lista, defectos, limites)
    peor = max(abs(cmds.getAttr(k) - esperado[k]) for k in ("L_ceja_CTRL.translateY", "C_nariz_CTRL.translateY"))
    comprobar(peor < 2e-3, "la capa rehecha da lo movido (dif. {:.2g})".format(peor))
    curva = cmds.animLayer(capa, query=True, animCurves=True)[0]
    cmds.keyframe(curva, edit=True, index=(0, 0), valueChange=0.3)
    comprobar(not pistas_maya.capa_al_dia(capa), "una clave tocada a mano se nota")
    comprobar(pistas_maya.actualizar_animacion(linea, capa) is False, "y no se pisa sin forzar")
    comprobar(pistas_maya.actualizar_animacion(linea, capa, forzar=True) == capa, "forzando, sí")
    vacia = pistas.nueva(linea["fps"])
    comprobar(pistas_maya.actualizar_animacion(vacia, capa) is None and not cmds.objExists(capa),
              "con la línea vacía, la capa se va")
    comprobar(abs(cmds.getAttr("L_ceja_CTRL.translateY")) < 1e-6, "y los canales vuelven al reposo")

    # sonido
    ruta = sys.argv[2] if len(sys.argv) > 2 else wav_de_prueba()
    dura = pistas_maya.duracion_audio(ruta, 24)
    comprobar(abs(dura - 48) < 0.5 or len(sys.argv) > 2, "dura {:.1f} fotogramas".format(dura))
    pistas.anadir_audio(linea, audio, ruta, 12, dura)
    nodos = pistas_maya.poner_audio(linea)
    comprobar(len(nodos) == 1 and cmds.getAttr(nodos[0] + ".offset") == 12, "un nodo de sonido en su sitio")
    comprobar(len(pistas_maya.picos(ruta, 100)) > 50, "forma de onda")
    pistas.borrar(linea, linea["pistas"][-1]["bloques"][0]["id"])
    comprobar(not pistas_maya.poner_audio(linea) and not cmds.ls(pistas_maya.PREFIJO_AUDIO + "*"),
              "al borrar el sonido se quita su nodo")

    prueba_cambio_de_escena(sys.argv[1])

    print("RESULTADO: " + ("OK" if not fallos else "FALLOS: " + "; ".join(fallos)))
    maya.standalone.uninitialize()
    os._exit(0 if not fallos else 1)


def prueba_cambio_de_escena(ruta):
    """El editor se entera de que se abre otra escena, y los canales del rig guardados se vuelven a leer."""
    from facerig.editor_pistas import FondoMaya
    fondo = FondoMaya(None)
    fondo._datos()
    avisos = []
    dejar = fondo.vigilar_escena(lambda: avisos.append(1))
    cmds.file(new=True, force=True)
    comprobar(fondo._datos()[0] == [], "en una escena sin rig no quedan canales del rig de antes")
    cmds.file(ruta, open=True, force=True)
    comprobar(len(avisos) >= 2, "avisa al empezar una escena nueva y al abrir otra ({})".format(len(avisos)))
    comprobar("L_ceja_CTRL.translateY" in fondo._datos()[0], "y vuelve a leer los canales")
    dejar()
    n = len(avisos)
    cmds.file(new=True, force=True)
    comprobar(len(avisos) == n, "al cerrar el editor deja de vigilar")


if __name__ == "__main__":
    main()
