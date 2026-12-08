"""Prueba del panel y de los espacios FaceRig / FaceRig Avanzado con la interfaz de Maya (herramienta de desarrollo).

Abre Maya con preferencias limpias y este script como orden de arranque (Mac):

    export FACERIG_ESCENA="$HOME/Documents/3d_MODELS/CARAPLUGIN/CABEZA_3D_DEMO_preparada.mb"
    export FACERIG_SALIDA="$HOME/Documents/3d_MODELS/CARAPLUGIN/pruebas_facerig"
    MAYA_APP_DIR="$(mktemp -d)" /Applications/Autodesk/maya2027/Maya.app/Contents/MacOS/Maya \\
        -command 'python("import runpy; runpy.run_path(\\"<carpeta>/herramientas/prueba_interfaz.py\\")")'

No carga el plugin con el Plug-in Manager (así no sale el aviso de seguridad): importa el
código y crea el menú. Recorre Normal (dos clics) y los seis pasos de Avanzado en sus espacios,
comprueba la disposición de los visores de cada paso y que al salir vuelve la de antes,
guarda capturas del panel y del visor en FACERIG_SALIDA, escribe «registro.txt» con
«RESULTADO: OK» o la lista de fallos y cierra Maya.
"""

import os
import sys
import traceback

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "scripts"))

SALIDA = os.environ.get("FACERIG_SALIDA") or os.path.join(os.path.expanduser("~"), "facerig_prueba_interfaz")
ESCENA = os.environ.get("FACERIG_ESCENA")
lineas = []
fallos = []


def log(texto):
    lineas.append(texto)
    print(texto)
    try:  # el registro se escribe sobre la marcha: si Maya se cuelga, queda hasta dónde llegó
        os.makedirs(SALIDA, exist_ok=True)
        with open(os.path.join(SALIDA, "registro.txt"), "a" if len(lineas) > 1 else "w", encoding="utf-8") as f:
            f.write(texto + "\n")
    except OSError:
        pass


def comprobar(condicion, texto):
    log(("  ok    " if condicion else "  FALLO ") + texto)
    if not condicion:
        fallos.append(texto)


def main():
    from maya import cmds
    from facerig.qt import QtWidgets

    os.makedirs(SALIDA, exist_ok=True)
    app = QtWidgets.QApplication.instance()

    def eventos():
        for _ in range(5):
            app.processEvents()

    def captura(widget, nombre):
        try:
            widget.grab().save(os.path.join(SALIDA, nombre + ".png"))
        except Exception as error:
            log("  (sin captura {}: {})".format(nombre, error))
        if hasattr(widget, "picker") and hasattr(widget, "ir_a"):   # el panel: que ningún paso pida barra
            sin_barra_horizontal(widget, nombre)

    def sin_barra_horizontal(panel, que):
        """Comprueba que ningún desplazable visible del panel necesita barra horizontal; si la necesita,
        anota los widgets que más ancho piden (para saber cuál ensancha el paso)."""
        barras = [a for a in panel.findChildren(QtWidgets.QScrollArea)
                  if a.isVisible() and a.horizontalScrollBar().maximum() > 0]
        comprobar(not barras, "{}: cabe de ancho, sin barra horizontal".format(que))
        for area in barras:
            log("    visible {} px, contenido pide {} px".format(area.viewport().width(),
                                                               area.widget().minimumSizeHint().width()))
            anchos = []
            for w in area.widget().findChildren(QtWidgets.QWidget):
                if w.isVisible():
                    texto = w.text() if hasattr(w, "text") and callable(w.text) else ""
                    anchos.append((w.minimumSizeHint().width(), w.minimumWidth(), type(w).__name__, w.objectName(),
                                   str(texto)[:30]))
            for fila in sorted(anchos, reverse=True)[:12]:
                log("      pide {} (mín. {}) {} {} {}".format(*fila))

    def foto_visor(nombre, camara=None, ancho=900, alto=900):
        """Captura del visor con playblast (el grab de Qt no ve el visor)."""
        try:
            from facerig import espacio_maya
            panel = espacio_maya._panel_persp()
            if camara:
                anterior = cmds.modelPanel(panel, query=True, camera=True)
                cmds.modelPanel(panel, edit=True, camera=camara)
            cmds.setFocus(panel)
            cmds.select(clear=True)  # sin la malla resaltada en la foto
            cmds.playblast(frame=[cmds.currentTime(query=True)], format="image", compression="png",
                           completeFilename=os.path.join(SALIDA, nombre + ".png"), viewer=False,
                           showOrnaments=False, widthHeight=(ancho, alto), percent=100, offScreen=True)
            if camara:
                cmds.modelPanel(panel, edit=True, camera=anterior)
            comprobar(not en_blanco(os.path.join(SALIDA, nombre + ".png")), "foto {} con imagen".format(nombre))
        except Exception as error:
            log("  (sin foto {}: {})".format(nombre, error))

    def en_blanco(ruta):
        """¿La imagen es de un solo color? (pasa si el visor se queda sin memoria gráfica)"""
        from facerig.qt import QtGui
        img = QtGui.QImage(ruta)
        if img.isNull():
            return True
        colores = set()
        for j in range(8):
            for i in range(8):
                colores.add(img.pixel(int((i + 0.5) * img.width() / 8), int((j + 0.5) * img.height() / 8)))
        return len(colores) <= 1

    try:
        log("Maya {} - {}".format(cmds.about(version=True), cmds.about(operatingSystem=True)))
        from facerig import espacio_maya, interfaz_maya, nombres
        interfaz_maya.iniciar()
        comprobar(cmds.menu(interfaz_maya.MENU, exists=True), "menú FaceRig")
        if ESCENA:
            cmds.file(ESCENA, open=True, force=True)
        log("Escena: {}".format(ESCENA or "(vacía)"))
        antes = espacio_maya._guardar()
        log("  visores antes: {} {}".format(antes["config"], antes["paneles"]))

        anterior = espacio_maya.espacio_actual()
        log("  espacio antes: {}".format(anterior))
        interfaz_maya.ajustes()["modo"] = "sencillo"
        p = interfaz_maya.mostrar()
        eventos()
        comprobar(p is not None and p.isVisible(), "el panel se abre")
        c = interfaz_maya.controlador()
        comprobar(espacio_maya.activo() and espacio_maya.espacio_actual() == "FaceRig",
                  "entra en el espacio «FaceRig» ({})".format(espacio_maya.espacio_actual()))
        log("  espacios de Maya: {}".format(espacio_maya._espacios()))
        comprobar(any("FaceRig" in e for e in espacio_maya._espacios()), "«FaceRig» queda en los espacios de Maya")
        comprobar(not cmds.workspaceControl(interfaz_maya.CONTROL, query=True, floating=True),
                  "el panel va encajado en la ventana de Maya")
        captura(p, "0_normal_cabeza")
        captura(interfaz_maya.ventana_maya(), "0_espacio_normal")

        # Normal: dos clics de la malla al rig
        cmds.select(clear=True)
        p._pregunta = lambda *a, **k: True
        p.boton_preparar.click()
        eventos()
        comprobar(c.hay_guias() and p.paginas_normal.currentIndex() == 1,
                  "Normal · «Preparar cabeza» reconoce, arregla y coloca guías ({})".format(p.mensaje.text()))
        ahora = espacio_maya._guardar()
        comprobar(ahora["config"] == "vertical2", "Normal · Guías pone frente y perspectiva")
        captura(p, "0_normal_guias")
        captura(interfaz_maya.ventana_maya(), "0_espacio_normal_guias")
        p.boton_construir_normal.click()
        eventos()
        comprobar(c.construido() and p.paginas_normal.currentIndex() == 2,
                  "Normal · «Construir rig» construye y comprueba ({})".format(p.mensaje.text()))
        captura(p, "0_normal_animar")
        captura(interfaz_maya.ventana_maya(), "0_espacio_normal_animar")
        p._elegir_normal(1)
        eventos()
        comprobar(not c.construido() and p.paginas_normal.currentIndex() == 1,
                  "Normal · volver a las guías desmonta el rig")

        # Avanzado: el otro espacio
        p.poner_modo("avanzado")
        eventos()
        comprobar(espacio_maya.espacio_actual() == "FaceRig Avanzado",
                  "Avanzado pasa al espacio «FaceRig Avanzado» ({})".format(espacio_maya.espacio_actual()))
        comprobar(cmds.workspaceControl(interfaz_maya.CONTROL_EXPRESIONES, exists=True),
                  "Avanzado trae el panel de expresiones")
        captura(interfaz_maya.ventana_maya(), "0_espacio_avanzado")

        # 1 · preparar
        p.ir_a(0)
        cmds.select(clear=True)
        p._detectar()
        dialogo = p.auditar()
        eventos()
        comprobar(dialogo.isVisible(), "la auditoría del modelo se abre en su ventana")
        captura(dialogo, "1_auditoria")
        dialogo.close()
        eventos()
        comprobar(p.campos_malla["cabeza"].text() != "", "reconoce la cabeza ({})".format(p.campos_malla["cabeza"].text()))
        captura(p, "1_preparar")

        # 2 · guías
        p.ir_a(1)
        n = p.hacer(c.colocar_guias)
        c.poner_modulos(c.modulos() + ["orejas", "retoque", "cartoon"])  # para ver también los extras
        p.refrescar()
        p.ir_a(1)
        eventos()
        comprobar(n and cmds.objExists(nombres.GRUPO_GUIAS), "coloca {} guías".format(n))
        ahora = espacio_maya._guardar()
        log("  visores en Guías: {} {}".format(ahora["config"], ahora["paneles"]))
        camaras = [cmds.modelPanel(x, query=True, camera=True) for x in ahora["paneles"] if x]
        comprobar(ahora["config"] == "vertical2", "Guías pone dos visores")
        comprobar(any(nombres.CAMARA_CARA in (cam or "") for cam in camaras), "uno con la cámara frontal ({})".format(camaras))
        captura(p, "2_guias")
        captura(interfaz_maya.ventana_maya(), "2_guias_maya")
        foto_visor("2_guias_frente", nombres.CAMARA_CARA)

        # 3 · construir
        p.ir_a(2)
        p._construir()
        eventos()
        comprobar(c.construido(), "construye desde el panel ({})".format(p.mensaje.text()))
        ahora = espacio_maya._guardar()
        comprobar(ahora["config"] == "single", "Construir deja un visor")
        captura(p, "3_construir")

        # 4 · formas
        p.ir_a(3)
        eventos()
        ahora = espacio_maya._guardar()
        log("  visores en Formas: {} {}".format(ahora["config"], ahora["paneles"]))
        comprobar(ahora["config"] == "vertical2" and cmds.objExists(espacio_maya.REFERENCIA),
                  "Formas pone la cabeza neutra al lado")
        arbol = p.arbol_formas
        item = None
        for i in range(arbol.topLevelItemCount()):
            zona = arbol.topLevelItem(i)
            if zona.childCount():
                item = zona.child(0)
                break
        arbol.setCurrentItem(item)
        p._esculpir()
        eventos()
        comprobar(c.en_edicion() is not None, "esculpir desde el panel ({})".format(c.en_edicion()))
        captura(p, "4_formas")
        p._terminar()

        # 5 · ajustar
        p.ir_a(4)
        eventos()
        comprobar(p.combo_influencia.count() >= 2, "lista de influencias ({})".format(p.combo_influencia.count()))
        captura(p, "5_ajustar")

        # 6 · probar
        p.ir_a(5)
        eventos()
        linea = cmds.workspaceControl("TimeSlider", query=True, visible=True) if cmds.workspaceControl(
            "TimeSlider", exists=True) else None
        comprobar(linea is not False, "Probar enseña la línea de tiempo ({})".format(linea))
        p.lista_poses.setCurrentRow(0)
        p._aplicar_pose(1.0)
        cmds.setKeyframe("L_comisura_CTRL", attribute="translateY")   # para ver el rombo de clave
        p.boton_simetria.setChecked(True)
        eventos()
        p.picker.olvidar_rangos()
        p.picker._encima = [h for h in p.picker.tiradores() if h.control == "L_comisura_CTRL"][0]
        p.picker.update()
        eventos()
        comprobar(p.picker._claves.get("L_comisura_CTRL") == "clave", "el panel marca la clave de la comisura")
        captura(p, "6_probar")
        p.picker._encima = None
        p.boton_simetria.setChecked(False)
        cmds.cutKey("L_comisura_CTRL", attribute="translateY", clear=True)
        v = p.abrir_expresiones()
        eventos()
        ctrl_grande = interfaz_maya.CONTROL_EXPRESIONES
        comprobar(cmds.workspaceControl(ctrl_grande, exists=True) and p.grande is v,
                  "el panel grande es un panel de Maya enlazado con Probar")
        v.boton_simetria.setChecked(True)
        eventos()
        comprobar(p.boton_simetria.isChecked() and v.picker.simetria and p.picker.simetria,
                  "la simetría del panel grande va a la par con Probar")
        from facerig import animacion_maya
        v.boton_clave.click()
        eventos()
        con_clave = cmds.keyframe("L_comisura_CTRL", query=True, keyframeCount=True) or 0
        comprobar(con_clave > 0, "Poner clave del panel grande pone claves ({})".format(v.mensaje.text()))
        cmds.cutKey(animacion_maya.controles_rig(), clear=True)
        v.boton_simetria.setChecked(False)
        eventos()
        captura(v, "6_panel_grande")
        cmds.workspaceControl(ctrl_grande, edit=True, dockToMainWindow=("right", False))
        eventos()
        comprobar(not cmds.workspaceControl(ctrl_grande, query=True, floating=True),
                  "el panel grande se encaja en la ventana de Maya")
        captura(interfaz_maya.ventana_maya(), "6_panel_grande_encajado")
        cmds.workspaceControl(ctrl_grande, edit=True, close=True)
        eventos()
        comprobar(interfaz_maya.grande() is None, "cerrar el panel grande lo quita")
        v = p.abrir_expresiones()
        eventos()
        comprobar(interfaz_maya.grande() is v and v.isVisible(), "el panel grande se vuelve a abrir")
        cmds.workspaceControl(ctrl_grande, edit=True, close=True)
        eventos()
        foto_visor("6_alegria_frente", nombres.CAMARA_CARA)
        c.restablecer()
        foto_visor("6_reposo_frente", nombres.CAMARA_CARA)
        cmds.setAttr("C_cabeza_CTRL.detalle", 0)
        foto_visor("6_reposo_sin_detalle", nombres.CAMARA_CARA)
        cmds.setAttr("C_cabeza_CTRL.detalle", 1)
        cmds.setAttr("C_mandibula_CTRL.translateY", -1)
        foto_visor("6_boca_abierta_frente", nombres.CAMARA_CARA)
        # de lado, en reposo y abierta, para ver la piel de debajo del mentón
        lado = cmds.camera(name="prueba_lado_cam", orthographic=True)[0]
        cmds.xform(lado, rotation=(0, 90, 0))
        espacio_maya._encuadrar_camara(lado, c.mallas().get("cabeza"), 0.9)
        foto_visor("6_boca_abierta_lado", lado)
        c.restablecer()
        foto_visor("6_reposo_lado", lado)
        cmds.delete(lado)
        if cmds.attributeQuery("pegajosos", node="C_boca_CTRL", exists=True):
            for apertura in (0.2, 0.32):
                cmds.setAttr("C_mandibula_CTRL.translateY", -apertura)
                for pegados in (0.0, 1.0):
                    cmds.setAttr("C_boca_CTRL.pegajosos", pegados)
                    foto_visor("6_labios_{}_{}".format("pegados" if pegados else "libres", int(apertura * 100)),
                               nombres.CAMARA_CARA)
            c.restablecer()
        cmds.setAttr("L_comisura_CTRL.translateY", 1)
        foto_visor("6_sonrisa_control_en_piel", nombres.CAMARA_CARA)
        c.restablecer()
        c.restablecer()
        c.aplicar_pose("sorpresa")
        foto_visor("6_sorpresa_frente", nombres.CAMARA_CARA)
        c.restablecer()
        cmds.setAttr("L_parpado_CTRL.parpadeo", 1)
        cmds.setAttr("R_parpado_CTRL.parpadeo", 1)
        foto_visor("6_parpadeo_frente", nombres.CAMARA_CARA)
        c.restablecer()
        # controles nuevos
        comprobar(p.filas_ojos["pupila"][0].isVisibleTo(p), "Probar enseña pupila y tamaño de ojo (cartoon)")
        for ctrl, canal, valor in (("C_boca_entera_CTRL", "rotateZ", 18), ("L_labio_sup_CTRL", "translateY", 1),
                                   ("C_labio_inf_CTRL", "translateZ", 1), ("R_labio_inf_CTRL", "translateY", -0.6)):
            cmds.setAttr("{}.{}".format(ctrl, canal), valor)
        foto_visor("7_boca_girada_labios", nombres.CAMARA_CARA)
        c.restablecer()
        for lado in "LR":
            cmds.setAttr(lado + "_parpado_inf_CTRL.translateY", 1)
            cmds.setAttr(lado + "_aleta_CTRL.translateX", 1 if lado == "L" else -1)
            cmds.setAttr(lado + "_cuello_CTRL.translateY", -1)
        cmds.setAttr("C_menton_CTRL.translateY", 1)
        foto_visor("7_entrecerrar_aletas_menton_cuello", nombres.CAMARA_CARA)
        c.restablecer()
        for lado in "LR":
            cmds.setAttr(lado + "_mirada_CTRL.tamano_ojo", 1.35)
            cmds.setAttr(lado + "_mirada_CTRL.pupila", 0.9)
        cmds.setAttr("C_estirar_CTRL.translateY", 0.6)
        foto_visor("7_cartoon_ojos_estirar", nombres.CAMARA_CARA)
        c.restablecer()
        cmds.setAttr("L_oreja_CTRL.rotateZ", 25)
        cmds.setAttr("L_oreja_punta_CTRL.rotateZ", 25)
        foto_visor("7_oreja_doblada", nombres.CAMARA_CARA)
        c.restablecer()
        for ctrl, valor in (("L_retoque_labio_sup_CTRL", 1), ("C_retoque_labio_inf_CTRL", -1),
                            ("L_retoque_ceja_ext_CTRL", 1), ("R_retoque_ceja_int_CTRL", -1)):
            cmds.setAttr(ctrl + ".translateY", valor)
        foto_visor("7_retoque", nombres.CAMARA_CARA)
        c.restablecer()

        # volver a entrar en Normal: el espacio ya guardado se elige sin montarlo otra vez
        p.poner_modo("sencillo")
        eventos()
        comprobar(espacio_maya.espacio_actual() == "FaceRig", "Normal vuelve al espacio «FaceRig» guardado")
        p.poner_modo("avanzado")
        eventos()

        # salir
        p._alternar_espacio()
        eventos()
        comprobar(espacio_maya.espacio_actual() == anterior,
                  "vuelve al espacio de antes ({})".format(espacio_maya.espacio_actual()))
        despues = espacio_maya._guardar()
        log("  visores después: {} {}".format(despues["config"], despues["paneles"]))
        comprobar(not espacio_maya.activo(), "sale del espacio de FaceRig")
        comprobar(despues["config"] == antes["config"] and despues["paneles"] == antes["paneles"],
                  "vuelven los visores de antes")
        comprobar(despues["camaras"] == antes["camaras"], "y sus cámaras")
        comprobar(not cmds.objExists(nombres.CAMARA_CARA), "quita la cámara frontal")

        interfaz_maya.anadir_a_estanteria()
        comprobar(True, "añadir al estante")

        # como haría el usuario: elegir «FaceRig Avanzado» en el menú de espacios de Maya, desde el suyo
        log("  espacios de Maya: {}".format(espacio_maya._espacios()))
        if "FaceRig Avanzado" in espacio_maya._espacios():
            log("  (eligiendo «FaceRig Avanzado» desde el menú de Maya...)")
            cmds.workspaceLayoutManager(setCurrent="FaceRig Avanzado")
            eventos()
            comprobar(interfaz_maya.panel() is not None, "elegir «FaceRig Avanzado» en Maya abre el panel")
            cmds.workspaceLayoutManager(setCurrent=anterior)
            eventos()
            comprobar(espacio_maya.espacio_actual() == anterior, "y se vuelve al de antes sin colgarse")
        interfaz_maya.detener()
        comprobar(not cmds.menu(interfaz_maya.MENU, exists=True), "detener quita el menú")
    except Exception:
        log(traceback.format_exc())
        fallos.append("excepción")

    log("")
    log("RESULTADO: OK" if not fallos else "RESULTADO: {} fallos\n - {}".format(len(fallos), "\n - ".join(fallos)))
    with open(os.path.join(SALIDA, "registro.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(lineas) + "\n")
    if os.environ.get("FACERIG_NO_CERRAR") != "1":
        cmds.quit(force=True)


def _lanzar():
    from maya import cmds
    cmds.evalDeferred(main, lowestPriority=True)


_lanzar()
