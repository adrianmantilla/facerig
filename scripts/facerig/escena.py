"""Datos de FaceRig guardados en la escena (nodo ``facerig_datos``), para retomar el trabajo al reabrir."""

import json

from maya import cmds

from facerig import nombres

DEFECTO = {
    "version": 1,
    "mallas": {"cabeza": "", "ojo_L": "", "ojo_R": "", "dientes_sup": "", "dientes_inf": "", "lengua": "",
               "union": ""},
    "ids": {},                  # nombre de pieza o de parte -> [UUID, ruta larga] (para encontrarla si se renombra)
    "partes": {},               # pieza -> [mallas que van con ella: córnea, iris, encías...]
    "a_mano": [],               # piezas asignadas a mano (``Reconocer piezas`` las respeta)
    # mallas pegadas a la cabeza que no son piezas (pelo, cejas, pestañas...): el rig las une a la piel más cercana.
    # None (escenas de antes, piezas puestas a mano): aún no se han buscado y se buscan al construir. Con
    # «accesorios» en a_mano se han tocado a mano y ``Reconocer piezas`` los deja como están
    "accesorios": None,
    "plantilla": "realista",
    # la eligió el usuario; si no («Automático»), al colocar las guías se usa la que sugiere la cabeza
    "plantilla_elegida": False,
    "sugerencia": None,         # la plantilla que sugiere la cabeza: {plantilla, r_D, abertura_D, indice, dudosa}
    "plantilla_modulos": None,  # la plantilla con la que se pusieron los módulos la última vez (api.colocar_guias)
    "cartoon_de_plantilla": False,  # el módulo cartoon lo puso la plantilla cartoon (no el usuario)
    "boca": "cerrada",          # cerrada | entreabierta
    "hueco": 0.0,
    "guias": {},
    "modulos": ["mandibula", "ojos", "cejas", "boca", "mejillas", "piel", "labios_pegajosos"],
    "n_labio": 5,
    "construido": False,
    # la versión de FaceRig que hizo el rig (``facerig.__version__``). None: sin rig, o hecho por un FaceRig de antes de
    # apuntarla (sus formas de partida pueden no ser las que hace esta versión: ``api.rig_de_otra_version``)
    "version_rig": None,
    # la firma de los pesos que FaceRig copió de la piel a cada accesorio la última vez (UUID -> firma:
    # ``rig_maya.firmas_accesorios``). Al quitar el rig, uno que siga con ellos no está pintado a mano, aunque la cabeza
    # se haya pintado después sin pasar por FaceRig
    "firmas_accesorios": {},
    "formas": {},               # nombre -> partida | esculpida | espejo | importada | edicion | anterior
    "paso": 0,
    "comprobacion": None,       # la última autocomprobación del rig: [[clave, estado, valores], ...]
    "interior": {},             # caras de dentro de la cabeza (por si se pierden sus conjuntos): reparar_maya.interior
}


def _nodo(crear=False):
    if cmds.objExists(nombres.DATOS):
        return nombres.DATOS
    if not crear:
        return None
    nodo = cmds.createNode("network", name=nombres.DATOS)
    cmds.addAttr(nodo, longName="datos", dataType="string")
    return nodo


def leer():
    datos = json.loads(json.dumps(DEFECTO))
    nodo = _nodo()
    if nodo is None:
        return datos
    try:
        guardado = json.loads(cmds.getAttr(nodo + ".datos") or "{}")
    except ValueError:
        guardado = {}
    for clave, valor in guardado.items():
        if clave == "mallas" and isinstance(valor, dict):
            datos["mallas"].update(valor)
        elif clave in datos:
            datos[clave] = valor
    if guardado and "plantilla_elegida" not in guardado:
        # escenas de antes de saber si la eligió el usuario: la cartoon solo se ponía a mano, así que cuenta como
        # elegida; la realista era la de siempre (la tienen todas las escenas de antes, también las de cabezas
        # cartoon), así que va en «Automático»: al volver a colocar las guías se usa la que sugiere la cabeza, y el
        # panel enseña cuál es y deja elegir otra
        datos["plantilla_elegida"] = guardado.get("plantilla") == "cartoon"
    if guardado and "plantilla_modulos" not in guardado:
        # los módulos de una escena de antes se pusieron con su plantilla; el módulo cartoon de una escena realista
        # lo puso el usuario
        datos["plantilla_modulos"] = guardado.get("plantilla")
        datos["cartoon_de_plantilla"] = guardado.get("plantilla") == "cartoon" and "cartoon" in datos["modulos"]
    return datos


def escribir(datos):
    nodo = _nodo(crear=True)
    cmds.setAttr(nodo + ".datos", json.dumps(datos, ensure_ascii=False), type="string")


def cambiar(**cambios):
    datos = leer()
    datos.update(cambios)
    escribir(datos)
    return datos


def hay_proyecto():
    return _nodo() is not None
