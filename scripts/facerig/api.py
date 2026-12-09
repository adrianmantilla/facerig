"""Controlador de FaceRig: lo que pide el panel, hecho en Maya.

El panel solo habla con esta clase (en las pruebas sin Maya se usa una falsa con los mismos
métodos). Los fallos que el usuario puede arreglar salen como ``ErrorFaceRig`` con una clave
de texto; el panel los muestra traducidos.
"""

import json
import os

from maya import cmds, mel

from facerig import (animacion_maya, autocomprobar, comprobaciones, controles, deteccion, deteccion_maya, escena,
                     espacio_maya, formas, formas_maya, guias_maya, malla_maya, nombres, pesos, plantillas, poses,
                     reparar, reparar_maya, rig_maya)
from facerig.errores import ErrorFaceRig
from facerig.i18n import t

PASOS = ("preparar", "guias", "construir", "formas", "ajustar", "probar")


def _modulo_de_plantilla(datos):
    """El módulo cartoon (estirar la cabeza, pupilas y tamaño de los ojos) va con la plantilla cartoon. Cuando la
    plantilla de ``datos`` no es con la que se pusieron los módulos la última vez (``plantilla_modulos``): con la
    cartoon se pone y, con la realista, se quita si lo puso la plantilla (``cartoon_de_plantilla``); uno que puso el
    usuario se queda."""
    plantilla = datos.get("plantilla")
    modulos = list(datos.get("modulos") or [])
    if "cartoon" not in modulos:  # lo quitó el usuario: si vuelve a ponerlo, será suyo
        datos["cartoon_de_plantilla"] = False
    if datos.get("plantilla_modulos") == plantilla:
        return
    if plantilla == "cartoon" and "cartoon" not in modulos:
        modulos.append("cartoon")
        datos["cartoon_de_plantilla"] = True
    elif plantilla != "cartoon" and "cartoon" in modulos and datos.get("cartoon_de_plantilla"):
        modulos.remove("cartoon")
        datos["cartoon_de_plantilla"] = False
    datos["modulos"] = modulos
    datos["plantilla_modulos"] = plantilla


def bloqueos(resultados):
    """Los errores de la revisión que impiden preparar la cabeza (todos menos el de los labios, que se separan
    después con las guías)."""
    return [r for r in resultados if r.estado == comprobaciones.ERROR and r.arreglo != "labios"]


class Controlador(object):
    def __init__(self, ajustes):
        self.ajustes = ajustes
        self.biblioteca = poses.Biblioteca(ajustes.ruta_poses)
        self._deslizador = None
        self._vistas = {}  # forma -> conexión que la movía (mientras se ve o se esculpe)
        self._avisos_piezas = []  # lo que avisó el último «Reconocer piezas» (``avisos_piezas``)

    # --- estado ------------------------------------------------------------------------------------

    def datos(self):
        """Los datos de FaceRig de la escena, con las piezas y sus partes por su nombre de hoy: se buscan por su
        UUID, así que siguen aunque se renombren o cambien de grupo (sin escribir nada en la escena)."""
        return deteccion_maya.resolver(escena.leer())

    def paso(self):
        return int(self.datos().get("paso", 0))

    def poner_paso(self, n):
        escena.cambiar(paso=int(n))
        if espacio_maya.activo():
            self.visores_paso(n)

    def construido(self):
        return rig_maya.construido()

    def hay_guias(self):
        return guias_maya.existen()

    def _cabeza(self):
        cabeza = self.datos()["mallas"].get("cabeza")
        if not malla_maya.es_malla(cabeza):
            raise ErrorFaceRig("error_sin_cabeza")
        return cabeza

    # --- 1 · preparar ------------------------------------------------------------------------------

    def mallas(self):
        return dict(self.datos()["mallas"])

    def piezas_en_escena(self):
        """Las piezas cuya malla sigue en la escena (sus claves, en el orden de ``deteccion.PIEZAS``), para listarlas:
        los datos de una escena de antes pueden nombrar mallas que ya no están, hasta que se olvidan (``reiniciar``)."""
        mallas = self.datos()["mallas"]
        return [k for k in deteccion.PIEZAS if malla_maya.es_malla(mallas.get(k))]

    def asignar(self, clave, nombre=None):
        """Pone la malla seleccionada (o ``nombre``) como ``clave`` (cabeza, ojo_L...). Queda como asignada a mano:
        «Reconocer piezas» la respeta mientras siga en la escena. Se vuelven a buscar las partes de las piezas, y si
        la malla era un accesorio deja de serlo; con otra cabeza, también los accesorios (si no se han tocado a mano:
        los de una cabeza mal reconocida no son los de esta). Con ``clave`` «accesorios», añade lo seleccionado a los
        accesorios (``_anadir_accesorios``). Con el rig hecho solo se pueden cambiar los accesorios
        (``_piezas_sin_rig``). Si el nodo lleva más mallas, la pieza es la seleccionada (o la primera) y las demás
        pasan a su propio nodo, con copia antes (``deteccion_maya.una_malla``), y se avisa. Si a un ojo se le asigna
        una malla con los dos (``deteccion.con_los_dos_ojos``), también se avisa: el rig la giraría entera con el
        joint de ese ojo."""
        if clave == "accesorios":
            return self._anadir_accesorios(nombre)
        self._piezas_sin_rig()
        if nombre is None:
            sel = cmds.ls(selection=True, long=False, objectsOnly=True) or []
            if not sel:
                raise ErrorFaceRig("error_seleccion")
            nombre = sel[0]
        if clave != "union" and not malla_maya.es_malla(nombre):
            raise ErrorFaceRig("error_no_malla", nombre=nombre)
        if clave != "union" and deteccion_maya.vacia(nombre):
            raise ErrorFaceRig("error_malla_vacia", nombre=nombre)
        datos = self.datos()
        separadas = {}
        juntos = False
        if clave == "union":
            datos["mallas"][clave] = nombre
        else:
            forma = cmds.ls(malla_maya.forma_de(nombre), long=True)[0]
            separadas = deteccion_maya.una_malla(forma)
            nombre = deteccion_maya.poner(datos, clave, malla_maya.transform_de(forma))
            if clave in ("ojo_L", "ojo_R"):
                leida = malla_maya.leer_mundo(malla_maya.transform_de(forma))
                juntos = deteccion.con_los_dos_ojos(leida.puntos, leida.caras)
            if clave not in datos["a_mano"]:
                datos["a_mano"].append(clave)
            self._buscar_partes(datos)
            if clave == "cabeza":
                self._reconocer_accesorios(datos, a_mano="accesorios" in datos["a_mano"])
            else:
                self._accesorios_sin_piezas(datos)
        if clave == "lengua" and "lengua" not in datos["modulos"]:
            datos["modulos"].append("lengua")
        escena.escribir(datos)
        transform = cmds.ls(malla_maya.transform_de(forma), long=True)[0] if separadas else None
        for texto in avisos_mallas([], [(None, transform, n) for _, n in sorted(separadas.items())]):
            cmds.warning("FaceRig: " + texto)
        if juntos:
            cmds.warning("FaceRig: " + t("aviso_ojo_con_los_dos", nombre=nombre.split("|")[-1],
                                         pieza=t("pieza_" + clave).lower()))
        return nombre

    def quitar(self, clave):
        """Deja vacía la pieza ``clave`` (sin sus partes), o quita accesorios (``_quitar_accesorios``). Con el rig hecho
        solo se pueden quitar accesorios (``_piezas_sin_rig``)."""
        if clave == "accesorios":
            self._quitar_accesorios()
            return
        self._piezas_sin_rig()
        datos = self.datos()
        datos["mallas"][clave] = ""
        if clave in datos["a_mano"]:
            datos["a_mano"].remove(clave)
        datos["partes"].pop(clave, None)
        deteccion_maya.limpiar_ids(datos)
        if clave == "lengua" and "lengua" in datos["modulos"]:
            datos["modulos"].remove("lengua")
        escena.escribir(datos)

    def _piezas_sin_rig(self):
        """Con el rig hecho, las piezas (y la unión al cuerpo) no se cambian: el rig se ha hecho con ellas y se
        quedaría con unas y los datos con otras. Antes hay que volver a guías. Los accesorios, sí: cuentan al volver
        a construir."""
        if self.construido():
            raise ErrorFaceRig("error_piezas_con_rig")

    def _nombres_al_dia(self):
        """Guarda en la escena los nombres de hoy de las piezas y de sus partes si alguna se ha renombrado o movido
        (``datos`` los pone al día sin escribir): desmontar y reconstruir el rig leen los datos guardados tal cual."""
        guardados = escena.leer()
        datos = deteccion_maya.resolver(escena.leer())
        if any(datos.get(k) != guardados.get(k) for k in ("mallas", "partes", "ids")):
            escena.escribir(datos)

    def _buscar_partes(self, datos):
        """Vuelve a buscar las partes de las piezas de ``datos`` (córneas, iris, encías...)."""
        piezas = {k: v for k, v in datos["mallas"].items() if k in deteccion.PIEZAS and v}
        deteccion_maya.poner_partes(datos, deteccion_maya.buscar_partes(piezas))

    # --- accesorios: lo que va pegado a la cabeza sin ser una pieza (pelo, cejas, pestañas, barba...) ---

    @staticmethod
    def _largos(nombres_):
        """Los transforms (ruta larga) de las mallas de ``nombres_``; de un grupo, los de las mallas que se ven dentro
        de él."""
        salida = []
        for n in nombres_:
            if not cmds.ls(n):
                continue
            if malla_maya.es_malla(n):
                formas_ = [malla_maya.forma_de(n)]
            else:
                formas_ = [f for f in cmds.listRelatives(n, allDescendents=True, fullPath=True, type="mesh") or []
                           if deteccion_maya.visible(f)]
            for f in formas_:
                if cmds.getAttr(f + ".intermediateObject"):
                    continue
                t = cmds.ls(malla_maya.transform_de(f), long=True)[0]
                if t not in salida:
                    salida.append(t)
        return salida

    def _accesorios_sin_piezas(self, datos):
        """Quita de los accesorios lo que ya no es una malla o es ahora una pieza o una parte."""
        if datos.get("accesorios") is None:
            return
        fuera = deteccion_maya.no_accesorios(datos)
        datos["accesorios"] = [n for n in datos["accesorios"] if malla_maya.es_malla(n) and
                               cmds.ls(malla_maya.transform_de(n), long=True)[0] not in fuera]
        deteccion_maya.limpiar_ids(datos)

    def _reconocer_accesorios(self, datos, seleccion=None, vistas=None, a_mano=False, avisos=None):
        """Pone en ``datos`` los accesorios, con las piezas y las partes ya puestas: los que se ven pegados a la cabeza
        (``deteccion_maya.accesorios``). Mirando toda la escena se vuelven a buscar todos; con una selección
        (``seleccion``, con ``vistas`` las mallas que se han mirado) solo cambia lo seleccionado. Si se han tocado a
        mano (``a_mano``) se quedan como estaban, sin lo que es ahora una pieza o una parte. En ``avisos`` (una lista),
        los de la búsqueda: lo que toca la cabeza pero no la seguirá y los trozos sueltos diminutos."""
        datos["accesorios"] = datos.get("accesorios") or []
        self._accesorios_sin_piezas(datos)
        previos = [cmds.ls(malla_maya.transform_de(n), long=True)[0] for n in datos["accesorios"]]
        if a_mano:
            return
        encontrados = deteccion_maya.accesorios(datos["mallas"].get("cabeza"), deteccion_maya.no_accesorios(datos),
                                                seleccion if vistas is not None else None, avisos=avisos)
        if vistas is not None:
            encontrados += [p for p in previos if p not in vistas]
        deteccion_maya.poner_accesorios(datos, sorted(set(encontrados)))

    def _anadir_accesorios(self, nombres_=None):
        """«Usar selección» de los accesorios: añade las mallas seleccionadas (o ``nombres_``; de un grupo, las que se
        ven dentro) que no son piezas ni partes. Lo que ya mueve otra cosa (otro rig, una restricción...) no se añade,
        y se avisa. Los accesorios quedan como tocados a mano: «Reconocer piezas» los deja como están. Devuelve los
        nombres añadidos, separados por comas."""
        if nombres_ is None:
            nombres_ = cmds.ls(selection=True, long=True, objectsOnly=True) or []
        elif not isinstance(nombres_, (list, tuple)):
            nombres_ = [nombres_]
        if not nombres_:
            raise ErrorFaceRig("error_seleccion")
        datos = self.datos()
        fuera = deteccion_maya.no_accesorios(datos)
        nuevos, piezas, atadas = [], [], []
        for n in self._largos(nombres_):
            if n in fuera or deteccion_maya.de_facerig(n):
                piezas.append(n)
            elif deteccion_maya.atada(n):
                atadas.append(n)
            else:
                nuevos.append(n)
        if not nuevos:
            if atadas:
                raise ErrorFaceRig("error_accesorio_atado", nombre=atadas[0].split("|")[-1])
            if piezas:
                raise ErrorFaceRig("error_accesorio_pieza", nombre=piezas[0].split("|")[-1])
            raise ErrorFaceRig("error_no_malla", nombre=nombres_[0].split("|")[-1])
        for n in atadas:
            cmds.warning("FaceRig: " + t("aviso_accesorio_atado", malla=n.split("|")[-1]))
        self._accesorios_sin_piezas(datos)
        previos = [cmds.ls(malla_maya.transform_de(n), long=True)[0] for n in datos.get("accesorios") or []]
        deteccion_maya.poner_accesorios(datos, previos + [n for n in nuevos if n not in previos])
        if "accesorios" not in datos["a_mano"]:
            datos["a_mano"].append("accesorios")
        escena.escribir(datos)
        return ", ".join(n.split("|")[-1] for n in nuevos)

    def _quitar_accesorios(self):
        """× de los accesorios: quita los seleccionados (o los que lleva dentro un grupo seleccionado) o, sin nada
        seleccionado, todos. Si lo seleccionado no es ningún accesorio (la cabeza, un control...) no quita nada y lo
        dice. Quedan como tocados a mano: «Reconocer piezas» no los vuelve a poner."""
        datos = self.datos()
        seleccion = cmds.ls(selection=True, long=True, objectsOnly=True) or []
        seleccionados = set(self._largos(seleccion))
        lista = datos.get("accesorios") or []
        quitar = [n for n in lista if malla_maya.es_malla(n) and
                  cmds.ls(malla_maya.transform_de(n), long=True)[0] in seleccionados]
        if seleccion and not quitar:
            raise ErrorFaceRig("error_no_accesorio", nombre=seleccion[0].split("|")[-1])
        datos["accesorios"] = [n for n in lista if n not in quitar] if quitar else []
        if "accesorios" not in datos["a_mano"]:
            datos["a_mano"].append("accesorios")
        deteccion_maya.limpiar_ids(datos)
        escena.escribir(datos)

    def detectar(self):
        """Reconoce las piezas entre lo que se ve de lo seleccionado (o de toda la escena) y las guarda todas, con
        sus partes. Mirando toda la escena, las que no aparecen quedan vacías; con una selección solo cambia lo que
        se reconoce en ella (si lo seleccionado cabe dentro de la cabeza que ya había, se reconoce junto a ella: unos
        dientes o unos ojos nuevos sustituyen a los de antes). Se respeta lo asignado a mano que sigue en la escena
        (y se avisa si se ha reconocido otra malla, o si otra pieza se queda vacía porque se ha reconocido en esa
        malla: ``avisos_piezas``). Pone o quita el módulo de la lengua según haya lengua. Con las piezas, los
        accesorios (``_reconocer_accesorios``). Devuelve ``{pieza: nombre}`` con lo reconocido.

        Con el rig hecho no cambia nada (``_piezas_sin_rig``). Cada pieza queda como la única malla de su nodo: las
        demás mallas de ese nodo (otra pieza, una parte o una malla de más) pasan a uno propio, con copia antes
        (``deteccion_maya.elegir``), y se avisa, como de los nodos de malla vacíos, que no se miran. Una malla con los
        dos ojos se parte en dos, también con copia antes y aviso, y otra con algo de los dos (sus córneas), igual."""
        self._avisos_piezas = []  # si falla, que no queden los de la vez anterior
        seleccion = cmds.ls(selection=True, long=True) or []
        datos = self.datos()
        accesorios_a_mano = "accesorios" in datos["a_mano"]
        # con una selección cuenta también lo que está oculto (se esconde la cabeza para llegar a los dientes)
        previas = {k: deteccion_maya.sigue(datos["mallas"].get(k), ocultas=True) for k in deteccion.PIEZAS}
        reconocidas, partes, vistas, vacias = deteccion_maya.reconocer(seleccion, previas["cabeza"])
        self._piezas_sin_rig()  # hasta aquí solo se ha mirado la escena
        reconocidas, partes, separadas = deteccion_maya.elegir(reconocidas, partes)
        if vistas is None:  # mirando toda la escena, lo que no se ve no se queda, ni lo asignado a mano
            previas = {k: deteccion_maya.sigue(datos["mallas"].get(k)) for k in deteccion.PIEZAS}
        a_mano = [k for k in datos["a_mano"] if k in deteccion.PIEZAS]
        final, conservadas, avisos = deteccion.combinar(reconocidas, previas, a_mano, vistas)
        for k in deteccion.PIEZAS:
            deteccion_maya.poner(datos, k, final[k])
        if conservadas or vistas is not None:  # las partes, en toda la escena: pueden no estar seleccionadas
            partes = deteccion_maya.buscar_partes({k: v for k, v in final.items() if v})
        deteccion_maya.poner_partes(datos, partes)
        datos["a_mano"] = [k for k in a_mano if final[k] and final[k] == previas[k]]
        de_accesorios = []
        self._reconocer_accesorios(datos, seleccion, vistas, accesorios_a_mano, de_accesorios)
        if accesorios_a_mano:
            datos["a_mano"].append("accesorios")
        if final["lengua"] and "lengua" not in datos["modulos"]:
            datos["modulos"].append("lengua")
        elif not final["lengua"] and "lengua" in datos["modulos"]:
            datos["modulos"].remove("lengua")
        escena.escribir(datos)
        self._avisos_piezas = avisos_mallas(vacias, separadas) + avisos_deteccion(reconocidas, final, avisos,
                                                                                  datos.get("partes")) + de_accesorios
        for texto in self._avisos_piezas:
            cmds.warning("FaceRig: " + texto)
        return {k: datos["mallas"][k] for k in deteccion.PIEZAS if final[k] and final[k] == reconocidas.get(k)}

    def avisos_piezas(self):
        """Los avisos del último «Reconocer piezas» (textos): los nodos de malla vacíos que no se han mirado, las
        piezas y las mallas que han pasado a su propio nodo, lo asignado a mano que se queda aunque se haya reconocido
        otra malla, las piezas que se quedan vacías porque su malla es la de otra asignada a mano, y de los accesorios,
        lo que toca la cabeza pero no la seguirá y los trozos sueltos diminutos."""
        return list(self._avisos_piezas)

    def cambiar(self, **cambios):
        return escena.cambiar(**cambios)

    @staticmethod
    def _lados_ojos(mallas):
        """``{lado: malla}`` de los ojos: con los dos, el izquierdo del personaje es el de más X (con la cabeza movida
        pueden quedar los dos al mismo lado de X = 0); con uno, por el lado de X = 0 en que queda."""
        ojos = [mallas.get(k) for k in ("ojo_L", "ojo_R") if malla_maya.es_malla(mallas.get(k))]
        centros = [malla_maya.centro_y_radio(m)[0][0] for m in ojos]
        if len(ojos) == 2 and ojos[0] != ojos[1]:
            return {"L": ojos[0], "R": ojos[1]} if centros[0] >= centros[1] else {"L": ojos[1], "R": ojos[0]}
        return {"L" if x >= 0 else "R": m for m, x in zip(ojos, centros)}

    def _ojos(self, mallas):
        return {lado: malla_maya.centro_y_radio(m) for lado, m in self._lados_ojos(mallas).items()}

    @staticmethod
    def _otras_mallas(mallas):
        """Las mallas que se ven y no son piezas, como las quiere ``reparar``: ``({clave: (caja, vértices)},
        vértices de la cabeza, claves de los ojos)``."""
        largos = {}
        for clave, m in mallas.items():
            if m and malla_maya.es_malla(m):
                largos[cmds.ls(malla_maya.transform_de(m), long=True)[0]] = clave
        info = deteccion_maya.Candidatas().info
        otras = {clave: v for clave, v in info.items() if clave not in largos}
        cabeza = cmds.ls(malla_maya.transform_de(mallas["cabeza"]), long=True)[0]
        vertices = info[cabeza][1] if cabeza in info else cmds.polyEvaluate(mallas["cabeza"], vertex=True)
        return otras, vertices, [k for k in info if largos.get(k, "").startswith("ojo")]

    def _ojos_sueltos(self, mallas, otras=None):
        """Sin ojos reconocidos: la pareja de mallas que se ven, sin ser piezas, que más parece los ojos de la cabeza
        (``reparar.ojos_sueltos``; con la cabeza de espaldas, de lado o inclinada no se reconocen), o None."""
        otras = otras or self._otras_mallas(mallas)[0]
        return reparar.ojos_sueltos(malla_maya.caja(mallas["cabeza"]), {k: caja for k, (caja, _) in otras.items()})

    def _escena_de_la_cabeza(self, mallas):
        """Lo que dice el resto de la escena (para ``_auditoria``): las mallas que parecen otra cabeza completa
        (``reparar.otras_cabezas``, nombres cortos) y, sin ojos reconocidos, los que podrían serlo
        (``ojos_sueltos``)."""
        cabeza = mallas["cabeza"]
        otras, vertices, ojos = self._otras_mallas(mallas)
        salida = {"nombre_cabeza": malla_maya.transform_de(cabeza).split("|")[-1],
                  "otras_cabezas": [n.split("|")[-1] for n in reparar.otras_cabezas(malla_maya.caja(cabeza), vertices,
                                                                                     otras, ojos)]}
        if not self._ojos(mallas):
            salida["ojos_sueltos"] = self._ojos_sueltos(mallas, otras)
        return salida

    def _datos_viejos(self, datos):
        """Lo que FaceRig guardó en la escena y ya no cuadra: piezas que no existen y guías fuera de la cabeza."""
        faltan = [k for k, m in datos["mallas"].items() if m and not malla_maya.es_malla(m)]
        fuera = 0
        cabeza = datos["mallas"].get("cabeza")
        # con guías en la escena, las que valen son esas: las guardadas se vuelven a escribir al construir
        if datos.get("guias") and malla_maya.es_malla(cabeza) and not guias_maya.existen():
            (x0, y0, z0), (x1, y1, z1) = malla_maya.caja(cabeza)
            h = 0.25 * max(x1 - x0, y1 - y0, z1 - z0)
            for p in datos["guias"].values():
                if not (x0 - h <= p[0] <= x1 + h and y0 - h <= p[1] <= y1 + h and z0 - h <= p[2] <= z1 + h):
                    fuera += 1
        return {"faltan": faltan, "guias_fuera": fuera}

    def _auditoria(self, mallas):
        """Lo que mira la auditoría del modelo en todas las piezas, no solo en la cabeza, y en el resto de la escena
        (``_escena_de_la_cabeza``)."""
        piezas = {k: m for k, m in mallas.items() if k != "union" and malla_maya.es_malla(m)}
        sobrantes = {}
        sin_congelar = []
        for m in piezas.values():
            n = len(malla_maya.formas_sobrantes(m))
            if n:
                sobrantes[malla_maya.transform_de(m).split("|")[-1]] = n
            for nodo in malla_maya.sin_congelar(m):
                if nodo not in sin_congelar:
                    sin_congelar.append(nodo)
        excluir = (nombres.GRUPO, nombres.ORIGINALES, nombres.GRUPO_REFERENCIA, espacio_maya.REFERENCIA)
        # las partes de las piezas (córneas, encías...) tampoco son restos
        partes = [p for lista in (self.datos().get("partes") or {}).values() for p in lista if malla_maya.es_malla(p)]
        salida = {"formas_sobrantes": sobrantes, "sin_congelar": sin_congelar,
                  "piezas": {k: malla_maya.caja(m) for k, m in piezas.items() if k != "cabeza"},
                  "restos": malla_maya.restos(list(piezas.values()) + partes, excluir)}
        salida.update(self._escena_de_la_cabeza(mallas))
        return salida

    def revisar(self):
        """Comprobaciones de la cabeza y auditoría del modelo (todas sus piezas). Si la boca está entreabierta,
        lo apunta (con su hueco); con el rig hecho se quedan la boca y el hueco con los que se hizo."""
        datos = self.datos()
        cabeza = datos["mallas"].get("cabeza")
        viejos = self._datos_viejos(datos)
        if not malla_maya.es_malla(cabeza):
            return comprobaciones.revisar({"es_malla": False, "datos_viejos": viejos})
        ojos = self._ojos(datos["mallas"])
        y_dientes = malla_maya.y_dientes(datos["mallas"], ojos)
        construido = self.construido()
        if not construido:  # el saco de la boca y las cuencas, aunque hayan perdido su conjunto
            datos["interior"] = reparar_maya.interior(cabeza, ojos, y_dientes, datos.get("interior"))
        # con el rig hecho, las piezas llevan sus deformadores y sus grupos: no se auditan. Sin ojos reconocidos, la
        # auditoría da unos que podrían serlo (con la cabeza girada no se reconocen): con ellos se busca su plano
        auditoria = self._auditoria(datos["mallas"]) if not construido else {}
        info = malla_maya.datos(cabeza, ojos, y_dientes, auditoria.get("ojos_sueltos"))
        info["datos_viejos"] = viejos
        info.update(auditoria)
        # con el rig hecho, la cara que se mira es la deformada, con los labios juntos en reposo (cerrar_labios): su
        # hueco no es el de la malla, y el rig (reconstruir, restablecer cerrar_labios) sigue con el que se hizo
        if not construido:
            boca = (info.get("bordes") or {}).get("boca")
            datos.update({"boca": "entreabierta" if boca else "cerrada", "hueco": boca["hueco"] if boca else 0.0})
        escena.escribir(datos)
        return comprobaciones.revisar(info)

    def _mallas_ojos(self, mallas):
        return self._lados_ojos(mallas)

    def _partes_ojos(self, mallas):
        """Las partes de cada ojo (córneas, iris...: ``datos["partes"]``) por el lado de ``_mallas_ojos``: ``{lado:
        [mallas]}``. El arreglo de los ojos las mueve con su ojo."""
        partes = self.datos().get("partes") or {}
        lados = {m: lado for lado, m in self._mallas_ojos(mallas).items()}
        return {lados[mallas[k]]: [p for p in partes.get(k, []) if malla_maya.es_malla(p)]
                for k in ("ojo_L", "ojo_R") if mallas.get(k) in lados}

    def _arreglar_formas(self, mallas):
        """«Arreglar» las formas de más de las piezas (``malla_maya.formas_sobrantes``) sin perder nada: antes se guarda
        una copia de la pieza como estaba (``malla_maya.respaldo``); las intermedias que no mueven nada se borran y las
        demás (mallas, otra pieza a veces, o curvas, localizadores...) pasan a su propio nodo
        (``deteccion_maya.separar``), y se avisa, de las mallas y de lo que no lo es por separado. Si al nodo lo mueve
        otra cosa (una restricción, una expresión o una animación: ``deteccion_maya.separable``), no se toca, ni se
        guarda la copia (separadas, se quedarían quietas), y se avisa.

        Si el nodo era a la vez varias piezas (en una escena de antes, las dos arcadas como dos formas del mismo nodo:
        los dientes de arriba y los de abajo eran ese nodo), las piezas se vuelven a reconocer entre él y los nodos
        nuevos (``detectar`` con ellos seleccionados): si no, las dos seguirían en un nodo con una sola arcada, y la
        otra se quedaría fuera del rig.

        Devuelve los nodos con formas que no se han separado porque los mueve otra cosa."""
        piezas_de = {}
        for clave, m in self.datos()["mallas"].items():
            if clave != "union" and m and malla_maya.es_malla(m):
                piezas_de.setdefault(cmds.ls(malla_maya.transform_de(m), long=True)[0], []).append(clave)
        separadas, otras, otra_vez, quietos = [], [], [], []
        for m in mallas:
            sobrantes = malla_maya.formas_sobrantes(m)
            if not sobrantes:
                continue
            nodo = cmds.ls(malla_maya.transform_de(m), long=True)[0]
            intermedias = [f for f in sobrantes if cmds.getAttr(f + ".intermediateObject")]
            if len(intermedias) < len(sobrantes) and not deteccion_maya.separable(nodo):
                quietos.append(nodo)
                cmds.warning("FaceRig: " + t("aviso_formas_movido", nombre=nodo.split("|")[-1]))
                continue
            malla_maya.respaldo(m)
            if intermedias:
                cmds.delete(intermedias)
            resto = [(f, malla_maya.es_malla(f)) for f in sobrantes if f not in intermedias]
            nuevas = [(deteccion_maya.separar(f), es_malla) for f, es_malla in resto]
            nuevas = [(n, es_malla) for n, es_malla in nuevas if n]
            separadas += [n for n, es_malla in nuevas if es_malla]
            otras += [n for n, es_malla in nuevas if not es_malla]
            if nuevas and len(piezas_de.get(nodo, [])) > 1:
                otra_vez += [nodo] + [n for n, _ in nuevas]
                cmds.warning("FaceRig: " + t("aviso_formas_varias_piezas", nombre=nodo.split("|")[-1],
                                             piezas=" y ".join(t("pieza_" + k).lower() for k in piezas_de[nodo])))
        if separadas:
            cmds.warning("FaceRig: " + t("aviso_formas_separadas", n=len(separadas),
                                         mallas=", ".join(s.split("|")[-1] for s in separadas)))
        if otras:
            cmds.warning("FaceRig: " + t("aviso_formas_otras_separadas", n=len(otras),
                                         formas=", ".join(s.split("|")[-1] for s in otras)))
        if otra_vez:
            antes = cmds.ls(selection=True, long=True) or []
            cmds.select(otra_vez, replace=True)
            try:
                self.detectar()
            finally:
                antes = cmds.ls(antes, long=True) if antes else []  # sin lo que ya no está (una forma separada)
                if antes:
                    cmds.select(antes, replace=True)
                else:
                    cmds.select(clear=True)
        return quietos

    def arreglar(self, que):
        """Hace uno de los arreglos que propone ``revisar`` (``Resultado.arreglo``)."""
        if que == "reiniciar":
            # se olvidan las piezas que ya no existen y las guías guardadas sin guías en la escena, y se vuelven
            # a reconocer las piezas; las guías que haya en la escena, los módulos y las formas se quedan
            if self.construido():
                raise ErrorFaceRig("error_arreglar_con_rig")
            datos = self.datos()
            for clave in self._datos_viejos(datos)["faltan"]:
                datos["mallas"][clave] = ""
            if not guias_maya.existen():
                datos["guias"] = {}
            escena.escribir(datos)
            cmds.select(clear=True)
            self.detectar()
            return
        cabeza = self._cabeza()
        mallas = self.mallas()
        otras = [m for k, m in mallas.items() if k not in ("cabeza", "union") and malla_maya.es_malla(m)]
        # con el rig hecho, el historial de la cabeza son sus deformadores: ningún arreglo los toca (salvo
        # las UV, que van a la malla en reposo)
        if que == "uv":
            reparar_maya.uv(cabeza)
            return
        # abrir los ojos, separar los labios y el interior de la boca no mueven la cara: valen con las guías puestas
        if self.construido() or (que not in ("formas", "historial", "congelar", "pivote", "normales", "abrir_ojos",
                                             "labios", "boca") and guias_maya.existen()):
            raise ErrorFaceRig("error_arreglar_con_rig")
        if que == "formas":  # no cambia la malla que se ve: vale con las guías puestas
            self._arreglar_formas([cabeza] + otras)
            return
        if que in ("historial", "congelar", "pivote"):
            for m in [cabeza] + (otras if que == "congelar" else []):  # ojos y dientes también, congelados
                malla_maya.arreglar(m, que)
            return
        if que != "normales":  # copia oculta de cómo estaban las piezas (solo la primera vez)
            for m in [cabeza] + otras:
                malla_maya.respaldo(m)
        if que == "escala":
            reparar_maya.escala([cabeza] + otras)
        elif que == "normales":  # con guías puestas, sin cambiar la malla (solo las normales)
            reparar_maya.normales(cabeza, desplegar=not guias_maya.existen())
        elif que == "agujeros":
            ojos = self._ojos(mallas)
            reparar_maya.agujeros(cabeza, ojos, malla_maya.y_dientes(mallas, ojos))
        elif que == "simetria":
            reparar_maya.simetria(cabeza)
        elif que == "centrar":  # a X = 0 y recta, con todas sus piezas y lo pegado a ella, sin cambiar su forma
            ojos = self._ojos(mallas)
            pareja = ojos if len(ojos) == 2 else self._ojos_sueltos(mallas)
            plano = reparar.plano_propio(malla_maya.puntos(cabeza), pareja,
                                         caras=malla_maya.leer_mundo(cabeza).caras)  # (como al revisar)
            reparar_maya.centrar([cabeza] + otras,
                                 reparar.transformacion_centrar((plano["normal"], plano["d"]), plano["centro"]))
            # el saco de la boca y las cuencas que han perdido su conjunto se buscaron con la cabeza fuera de su sitio
            # (el saco, por X = 0): se olvida lo que se encontró para que la próxima revisión los busque con ella en
            # su sitio. Si no, con la misma malla se daría por bueno y la boca de una cabeza ya preparada antes
            # parecería cerrada («separar los labios»)
            escena.cambiar(interior=None)
            if len(ojos) < 2:  # con la cabeza girada no se reconocían los ojos (ni lo de la boca): ahora sí
                cmds.select(clear=True)
                self.detectar()
        elif que == "abrir_ojos":  # quita piel, no mueve la cara: vale con las guías puestas
            reparar_maya.abrir_ojos(cabeza, self._ojos(mallas))
        elif que == "ojos":  # si la piel aún los tapa, primero se abren (con los ojos movidos ya no se vería)
            reparar_maya.abrir_ojos(cabeza, self._ojos(mallas))
            reparar_maya.ojos(cabeza, self._mallas_ojos(mallas), self._partes_ojos(mallas))
        elif que == "labios":  # por las guías de la boca si valen; si no, por el pliegue que se ve junto a los dientes
            ojos = self._ojos(mallas)
            reparar_maya.labios(cabeza, guias_maya.leer(False) if guias_maya.existen() else None, ojos,
                                malla_maya.y_dientes(mallas, ojos))
        elif que == "boca":
            interiores = [mallas.get(k) for k in ("dientes_sup", "dientes_inf", "lengua")]
            ojos = self._ojos(mallas)
            reparar_maya.boca(cabeza, [m for m in interiores if malla_maya.es_malla(m)], ojos,
                              malla_maya.y_dientes(mallas, ojos))
        else:
            raise ValueError(que)
        # la malla cambia por OpenMaya y eso no se deshace: que Ctrl+Z no deje la escena a medias
        # (la copia de antes queda oculta en originales_facerig_GRP)
        cmds.flushUndo()

    def arreglar_todo(self):
        """Todos los arreglos que propone ``revisar``, en orden. Devuelve los que ha hecho. Si la revisión da un error
        que impide seguir (``bloqueos``: la cara no mira hacia +Z, la cabeza va unida al cuerpo, piezas que no caben en
        ella...), no se hace nada más que volver a reconocer las piezas si hace falta («reiniciar»): arreglar una
        cabeza así la estropearía."""
        hechos = []
        sin_labios = None
        for que in comprobaciones.ORDEN_ARREGLOS:
            if que == "boca" and sin_labios is not None:  # sin separar los labios no hay por dónde entrar
                continue
            resultados = self.revisar()
            if que != "reiniciar" and bloqueos(resultados):  # volver a reconocer las piezas puede quitar el error
                break
            if que in comprobaciones.pendientes(resultados):
                try:
                    self.arreglar(que)
                except ErrorFaceRig as error:
                    if error.clave != "error_sin_labios":
                        raise
                    sin_labios = error  # sigue con lo demás y lo dice al final
                    continue
                hechos.append(que)
                # al reflejar la mitad pueden quedar agujeritos nuevos (en el centro, en los párpados)
                if que == "simetria" and "agujeros" in comprobaciones.pendientes(self.revisar()):
                    self.arreglar("agujeros")
        if sin_labios is not None:
            raise sin_labios
        return hechos

    # --- 2 · guías ---------------------------------------------------------------------------------

    def colocar_guias(self, plantilla=None):
        """Coloca las guías automáticas y devuelve cuántas son.

        ``plantilla``: la que elige el usuario; se usa tal cual y queda elegida. Sin ella se usa la de la escena,
        salvo en «Automático» (el usuario no ha elegido ninguna, ``plantilla_elegida``) si la cabeza dice claramente
        otra (``guias_maya.sugerencia``, con la boca ya colocada): entonces se usa la sugerida, pero sin darla por
        elegida (la próxima vez se vuelve a mirar). La sugerencia queda en los datos (``sugerencia``) para enseñarla
        y, si es dudosa, preguntar. Los módulos siguen a la plantilla con la que quedan las guías
        (``_modulo_de_plantilla``).
        """
        datos = self.datos()
        if plantilla:
            datos["plantilla"] = plantilla
            datos["plantilla_elegida"] = True
        cabeza = self._cabeza()
        if self.construido():
            raise ErrorFaceRig("error_ya_construido")
        medidos = guias_maya.rasgos(datos["mallas"])
        pos, _ = guias_maya.estimar(datos["mallas"], datos["plantilla"], medidos)
        sugerencia = guias_maya.sugerencia(medidos, pos)
        datos["sugerencia"] = sugerencia
        if not datos.get("plantilla_elegida") and sugerencia and not sugerencia["dudosa"] \
                and sugerencia["plantilla"] != datos["plantilla"]:
            datos["plantilla"] = sugerencia["plantilla"]
            pos, _ = guias_maya.estimar(datos["mallas"], datos["plantilla"], medidos)
        _modulo_de_plantilla(datos)
        guias_maya.crear(pos, cabeza, espejo=self.ajustes["espejo_guias"], pegar=self.ajustes["pegar_guias"])
        guias_maya.mostrar_zona("orejas", "orejas" in datos["modulos"])
        datos["guias"] = {k: list(v) for k, v in pos.items()}
        escena.escribir(datos)
        self._encuadrar_guias()
        return len(pos)

    def _encuadrar_guias(self):
        if espacio_maya.activo():
            espacio_maya.encuadrar(self.datos()["mallas"].get("cabeza"))

    def espejo_guias(self, activo):
        self.ajustes["espejo_guias"] = bool(activo)
        if guias_maya.existen():
            guias_maya.activar_espejo(activo)

    def pegar_guias(self, activo):
        self.ajustes["pegar_guias"] = bool(activo)
        if guias_maya.existen():
            guias_maya.pegar_a_piel(self._cabeza(), activo)

    def guias_por_zona(self):
        return plantillas.por_zona(con_orejas="orejas" in self.datos()["modulos"])

    def seleccionar_guia(self, clave):
        g = guias_maya.nodo(clave)
        if cmds.objExists(g):
            cmds.select(g, replace=True)

    def guardar_guias_en_escena(self):
        pos = guias_maya.leer(con_orejas=all(cmds.objExists(guias_maya.nodo(k)) for k in plantillas.todas()))
        escena.cambiar(guias={k: list(v) for k, v in pos.items()})
        return pos

    def exportar_guias(self, ruta):
        pos = guias_maya.leer(con_orejas=all(cmds.objExists(guias_maya.nodo(k)) for k in plantillas.todas()))
        datos = {"facerig_guias": 1, "plantilla": self.datos()["plantilla"],
                 "caja": [list(c) for c in malla_maya.caja(self._cabeza())],
                 "guias": {k: [round(c, 5) for c in v] for k, v in pos.items()}}
        with open(ruta, "w", encoding="utf-8") as f:
            json.dump(datos, f, ensure_ascii=False, indent=1)
        return len(pos)

    def importar_guias(self, ruta):
        """Carga guías guardadas de otra cabeza: se ajustan a la caja de esta y se pegan a la piel."""
        try:
            with open(ruta, encoding="utf-8") as f:
                datos = json.load(f)
            guias = datos["guias"]
            (a0, a1) = datos.get("caja") or (None, None)
        except (OSError, ValueError, KeyError, TypeError):
            raise ErrorFaceRig("error_archivo", ruta=ruta)
        cabeza = self._cabeza()
        b0, b1 = malla_maya.caja(cabeza)
        pos = {}
        for clave, p in guias.items():
            if a0 is None:
                pos[clave] = tuple(p)
                continue
            q = []
            for k in range(3):
                ancho_a = (a1[k] - a0[k]) or 1.0
                q.append(b0[k] + (p[k] - a0[k]) / ancho_a * (b1[k] - b0[k]))
            pos[clave] = tuple(q)
        if any(clave not in pos for clave in plantillas.todas()):  # archivo antiguo o sin lengua
            estimadas, _ = guias_maya.estimar(self.datos()["mallas"], self.datos()["plantilla"])
            for clave, p in estimadas.items():
                pos.setdefault(clave, p)
        guias_maya.crear(pos, cabeza, espejo=self.ajustes["espejo_guias"], pegar=self.ajustes["pegar_guias"])
        self.guardar_guias_en_escena()
        return len(pos)

    # --- 3 · construir -----------------------------------------------------------------------------

    def modulos(self):
        return list(self.datos()["modulos"])

    def poner_modulos(self, modulos):
        escena.cambiar(modulos=list(modulos))
        if guias_maya.existen():
            if "orejas" in modulos:
                self._completar_guias()
            guias_maya.mostrar_zona("orejas", "orejas" in modulos)

    def _completar_guias(self):
        """Escenas de antes: crea las guías que falten (las de las orejas) donde se calcula que van."""
        if all(cmds.objExists(guias_maya.nodo(k)) for k in plantillas.todas()):
            return
        estimadas, _ = guias_maya.estimar(self.datos()["mallas"], self.datos()["plantilla"])
        guias_maya.completar(estimadas, espejo=self.ajustes["espejo_guias"])

    def construir(self):
        if not guias_maya.existen():
            raise ErrorFaceRig("error_sin_guias")
        self._nombres_al_dia()
        if not self.construido():
            self._una_malla_por_pieza()
        self._quitar_restos()
        if "orejas" in self.datos()["modulos"]:
            self._completar_guias()
        self.guardar_guias_en_escena()
        respaldo = rig_maya.leer_respaldo()
        antes = self.construido()
        try:
            hecho = rig_maya.construir(self.datos(), self.ajustes["tamano_controles"], respaldo=respaldo)
        except Exception:
            if not antes and (self.construido() or rig_maya.restos()):
                rig_maya.desmontar(conservar=False)  # sin un rig a medias; lo guardado al quitarlo se queda
            raise
        self._comprobar_al_construir()
        return hecho

    def _una_malla_por_pieza(self):
        """Antes de construir: cada pieza, la única malla de su nodo. Con otra malla en el nodo, el skin de la pieza
        falla y el rig no se puede hacer. «Reconocer piezas», «Usar selección» y «Arreglar» las formas de más ya lo
        dejan así, pero no una escena guardada antes (las dos arcadas como dos formas del mismo nodo) ni una malla
        añadida después: se arregla como con «Arreglar» (``_arreglar_formas``: con copia antes y aviso; si el nodo
        era varias piezas, se vuelven a reconocer). Si no se ha podido (al nodo lo mueve otra cosa), error: sin él,
        el skin fallaría con un error de Maya."""
        varias = []
        for clave, malla in sorted(self.datos().get("mallas", {}).items()):
            if clave not in deteccion.PIEZAS or not malla or not malla_maya.es_malla(malla):
                continue
            nodo = cmds.ls(malla_maya.transform_de(malla), long=True)[0]
            mallas = cmds.listRelatives(nodo, shapes=True, type="mesh", noIntermediate=True, fullPath=True) or []
            if len(mallas) > 1 and nodo not in varias:
                varias.append(nodo)
        quietos = self._arreglar_formas(varias) if varias else None
        if quietos:
            raise ErrorFaceRig("error_pieza_varias_mallas", nombre=quietos[0].split("|")[-1])

    def _quitar_restos(self):
        """Antes de construir, sin el rig: quita los restos de un rig que no se quitó entero (``rig_maya.restos``: las
        formas que se quedaban en la cabeza al quitarla o cambiarla con el rig hecho, en escenas de antes) y lo avisa.
        Con ellos no se podría construir (Maya no deja poner dos veces las mismas formas). Los pesos y las formas que se
        guardaron al quitar el rig se quedan."""
        restos = rig_maya.restos()
        if restos:
            rig_maya.desmontar(conservar=False)
            cmds.warning("FaceRig: " + t("aviso_restos_rig", lista=", ".join(restos)))

    def _comprobar_al_construir(self):
        """Autocomprobación justo después de construir (corrige lo que puede). Si falla, el rig se queda."""
        try:
            self.comprobar_rig(corregir=True)
        except Exception:  # noqa: BLE001 - la comprobación no puede romper lo ya construido
            escena.cambiar(comprobacion=None)

    def comprobar_rig(self, corregir=True):
        """Pone la cara en las poses de prueba (boca abierta, ojos cerrados), corrige lo que puede (con
        ``corregir``) y devuelve los resultados, como ``revisar``. También quedan guardados en la escena. Mide con las
        guías con las que se hizo el rig (las de la escena van pegadas a la piel deformada y se mueven con ella) y
        dice solo lo que el rig tiene (``_partes_del_rig``). Con ``corregir``, los accesorios copian otra vez los
        pesos de la piel, que han podido cambiar (``rig_maya.refrescar_accesorios``)."""
        if not self.construido():
            raise ErrorFaceRig("error_sin_rig")
        datos = self.datos()
        cabeza = self._cabeza()
        self.restablecer()
        pos = self._guias_del_rig(datos, False)
        med = plantillas.medidas(pos)
        mapa = rig_maya.mapa_cabeza(datos["mallas"], cabeza)
        medidas, corregido = rig_maya.autocomprobar(cabeza, mapa, pos, med, corregir)
        if corregir and rig_maya.refrescar_accesorios(cabeza):
            rig_maya.accesorios_en_arco()  # con sus pesos nuevos
        res = autocomprobar.resultados(medidas, corregido, self._partes_del_rig())
        escena.cambiar(comprobacion=[[r.clave, r.estado, r.valores] for r in res])
        return res

    def _partes_del_rig(self):
        """Lo que tiene el rig de lo que se comprueba (``autocomprobar.resultados``): la boca, si tiene mandíbula (la
        pose de abrir la mueve), y los párpados de cada lado que los tenga."""
        return {"boca": bool(cmds.objExists("C_mandibula_CTRL")),
                "parpados": [lado for lado in nombres.LADOS if rig_maya.recorrido_parpado(lado) is not None]}

    def comprobacion(self):
        """Los resultados de la última autocomprobación guardados en la escena (o [])."""
        return [comprobaciones.Resultado(c, e, v, None) for c, e, v in (self.datos().get("comprobacion") or [])]

    def volver_a_guias(self):
        """Quita el rig guardando los pesos y las formas (para construir otra vez) y deja las guías donde estaban al
        construirlo: mientras está hecho, las de la piel van pegadas a la cara deformada y se mueven con ella (al
        posar, o con la boca que cierra el rig en reposo), y al quitarlo no vuelven solas. En escenas sin todas las
        guías guardadas, se quedan como estén."""
        self._soltar_vistas()
        if self.construido():
            self._nombres_al_dia()
            guias = formas_maya.guias_del_rig(self.datos())
            rig_maya.desmontar(conservar=True)  # deja guardados los pesos y las formas para construir
            if guias is not None:
                _devolver_guias(guias)

    def reconstruir(self):
        """Rehace el rig conservando pesos y formas, y lo comprueba como al construir (recorrido de los párpados,
        rendija del ojo cerrado, pesos de los labios). Con el rig hecho, lo quita como «Volver a guías» (las guías
        vuelven a donde estaban al construirlo); sin el rig (después de «Volver a guías»), con las guías como
        estén y los pesos y las formas que se guardaron al quitarlo."""
        self.volver_a_guias()
        return self.construir()

    def borrar_todo(self):
        """Quita el rig, las guías y los datos de FaceRig de la escena (las mallas quedan como estaban, sin historial).
        También los restos de un rig que no se quitó entero (``rig_maya.restos``)."""
        self._soltar_vistas()
        if self.construido() or rig_maya.restos():
            self._nombres_al_dia()
            rig_maya.desmontar(conservar=False)
        guias_maya.borrar()
        espacio_maya.borrar_referencia()
        if cmds.objExists(nombres.DATOS):
            cmds.delete(nombres.DATOS)

    # --- 4 · formas --------------------------------------------------------------------------------

    def formas(self):
        """``[(nombre, zona, estado)]`` de las formas del rig, en el orden de la lista fija."""
        if not formas_maya.existe():
            return []
        estados = self.datos().get("formas", {})
        presentes = formas_maya.alias()
        salida = []
        for nombre in formas.lista(cerrar_labios=True):
            if nombre in presentes:
                estado = estados.get(nombre, "partida")
                if nombre in self._vistas:
                    estado = "edicion" if formas_maya.en_edicion() == nombre else estado
                salida.append((nombre, formas.zona_de(nombre), estado))
        return salida

    def _marcar(self, nombre, estado):
        datos = self.datos()
        datos.setdefault("formas", {})[nombre] = estado
        escena.escribir(datos)

    def ver_forma(self, nombre, activo=True):
        """Pone la forma al 100 % (sin el control que la mueve) o la devuelve a su control."""
        destino = formas_maya.peso(nombre)
        if activo:
            if nombre not in self._vistas:
                fuente = cmds.listConnections(destino, source=True, destination=False, plugs=True) or []
                self._vistas[nombre] = fuente[0] if fuente else None
                if fuente:
                    cmds.disconnectAttr(fuente[0], destino)
            cmds.setAttr(destino, 1.0)
        else:
            if nombre in self._vistas:
                fuente = self._vistas.pop(nombre)
                if fuente and cmds.objExists(fuente.split(".")[0]):
                    cmds.connectAttr(fuente, destino, force=True)
                else:
                    cmds.setAttr(destino, 0.0)

    def _soltar_vistas(self):
        if formas_maya.existe():
            formas_maya.terminar()
            for nombre in list(self._vistas):
                try:
                    self.ver_forma(nombre, False)
                except RuntimeError:
                    self._vistas.pop(nombre, None)
        self._vistas.clear()

    def esculpir(self, nombre):
        """Abre la forma para esculpirla con las herramientas de Maya (la cara en reposo)."""
        self._soltar_vistas()
        animacion_maya.restablecer()
        self.ver_forma(nombre, True)
        formas_maya.esculpir(nombre)
        cmds.select(self._cabeza(), replace=True)
        if espacio_maya.activo():
            espacio_maya.referencia_neutra(self._cabeza())

    def terminar(self):
        """Cierra la edición: la forma vuelve a su control y queda como esculpida (y así llega a los accesorios:
        ``_formas_a_los_accesorios``)."""
        nombre = formas_maya.en_edicion()
        formas_maya.terminar()
        if nombre:
            self._marcar(nombre, "esculpida")
            self._formas_a_los_accesorios()
        self._soltar_vistas()
        return nombre

    def _formas_a_los_accesorios(self):
        """Después de cambiar una forma de la cabeza, los accesorios la siguen como es ahora
        (``rig_maya.formas_accesorios``)."""
        rig_maya.formas_accesorios(self._cabeza())

    def en_edicion(self):
        return formas_maya.en_edicion()

    def espejar_forma(self, nombre):
        destino = formas_maya.espejar(nombre, self._cabeza())
        self._marcar(destino, "espejo")
        self._formas_a_los_accesorios()
        return destino

    def simetrizar_forma(self, nombre, desde="L"):
        formas_maya.simetrizar(nombre, self._cabeza(), desde)
        self._marcar(nombre, "esculpida")
        self._formas_a_los_accesorios()

    def _guias_del_rig(self, datos, con_lengua, con_orejas=False):
        """Las guías con las que se hizo el rig (``formas_maya.guias_del_rig``): las de la escena se mueven con la
        piel deformada. En escenas sin ellas guardadas, las de la escena."""
        claves = plantillas.todas(con_lengua, con_orejas)
        guias = formas_maya.guias_del_rig(datos, claves)
        if guias is None:
            return guias_maya.leer(con_lengua, con_orejas)
        return {k: guias[k] for k in claves}

    def restablecer_forma(self, nombre):
        """Vuelve a la forma de partida que genera el plugin: la de construir (con las guías, las normales de la cara
        en reposo y los dientes de entonces) y los pesos que tenga ahora el skin (pueden estar pintados)."""
        datos = self.datos()
        cabeza = self._cabeza()
        pos = self._guias_del_rig(datos, "lengua" in datos["modulos"])
        med = formas_maya.medidas_del_rig(datos, pos)
        puntos = malla_maya.puntos_base(cabeza)
        dientes = rig_maya.dientes_para_formas(datos["mallas"], cabeza, med["D"])
        lados = rig_maya.zonas_cabeza(datos["mallas"], cabeza, puntos, pos, med)
        mandibula = None
        if cmds.objExists(nombres.SKIN):  # con los pesos que tenga ahora (pueden estar pintados), retoques incluidos
            mandibula = rig_maya.leer_pesos(nombres.SKIN, cabeza)
        indices, deltas = formas.generar(nombre, puntos, pos, malla_maya.normales_base(cabeza), med, dientes,
                                         formas.Zonas(lados, mandibula))
        formas_maya.escribir(nombre, indices, deltas)
        self._marcar(nombre, "partida")
        self._formas_a_los_accesorios()

    def exportar_formas(self, ruta):
        return formas_maya.exportar(ruta, len(malla_maya.puntos_base(self._cabeza())))

    def importar_formas(self, ruta):
        cargadas = formas_maya.importar(ruta, len(malla_maya.puntos_base(self._cabeza())))
        datos = self.datos()
        for n in cargadas:
            datos.setdefault("formas", {})[n] = "importada"
        escena.escribir(datos)
        if cargadas:
            self._formas_a_los_accesorios()
        return cargadas

    # --- 5 · ajustar -------------------------------------------------------------------------------

    def influencias(self):
        if not cmds.objExists(nombres.SKIN):
            return []
        return cmds.skinCluster(nombres.SKIN, query=True, influence=True) or []

    _trabajo_pintar = None  # el scriptJob que espera a que se deje de pintar (``_al_dejar_de_pintar``)

    def pintar_pesos(self, influencia=None):
        if not cmds.objExists(nombres.SKIN):
            raise ErrorFaceRig("error_sin_rig")
        cmds.select(self._cabeza(), replace=True)
        mel.eval("ArtPaintSkinWeightsTool")
        if influencia:
            try:
                mel.eval('artSkinSelectInfluence("artAttrSkinPaintCtx", "{}")'.format(influencia))
            except RuntimeError:
                pass
        self._al_dejar_de_pintar(cmds.currentCtx())

    def _al_dejar_de_pintar(self, pintando):
        """Cuando se deja la herramienta de pintar pesos (``pintando``, la que acaba de poner Maya) por otra, rehace lo
        que sale de los pesos con los pintados (``_rehacer_de_los_pesos``): si no, lo pintado en los párpados no iría
        en arco ni cerraría la rendija del ojo, y los accesorios y los labios pegajosos seguirían con los pesos de
        antes hasta «Comprobar y corregir». Un scriptJob que se quita solo la primera vez (y con la escena); uno solo
        aunque se vuelva a pintar con otra influencia. Sin interfaz (``mayapy``) no hay herramientas: nada."""
        if cmds.about(batch=True):
            return
        if self._trabajo_pintar is not None and cmds.scriptJob(exists=self._trabajo_pintar):
            return
        trabajo = {"id": None}

        def al_cambiar():
            if trabajo["id"] is None or cmds.currentCtx() == pintando:
                return  # ya hecho, o sigue pintando
            uno, trabajo["id"], self._trabajo_pintar = trabajo["id"], None, None
            cmds.evalDeferred(lambda: cmds.scriptJob(exists=uno) and cmds.scriptJob(kill=uno, force=True))
            try:
                self._rehacer_de_los_pesos()
            except Exception as error:  # noqa: BLE001 - desde un scriptJob: que se vea, sin romper nada
                cmds.warning("FaceRig: " + t("aviso_rehacer_pesos", error=str(error).strip()))

        trabajo["id"] = self._trabajo_pintar = cmds.scriptJob(event=["ToolChanged", al_cambiar], killWithScene=True)

    def _rehacer_de_los_pesos(self):
        """Rehace lo que sale de los pesos con los de ahora, sin corregirlos (``rig_maya.rehacer_de_los_pesos``: la
        piel que va en arco, los accesorios, los labios pegajosos y los correctivos de la mandíbula y la rendija del
        ojo cerrado): después de pintarlos o de espejarlos. Con las guías con las que se hizo el rig. None sin el
        rig."""
        if not self.construido() or not cmds.objExists(nombres.SKIN):
            return None
        datos = self.datos()
        cabeza = self._cabeza()
        return rig_maya.rehacer_de_los_pesos(cabeza, rig_maya.mapa_cabeza(datos["mallas"], cabeza),
                                             self._guias_del_rig(datos, False))

    def espejar_pesos(self, desde="L"):
        """Copia los pesos de un lado al otro y rehace lo que sale de ellos (``_rehacer_de_los_pesos``)."""
        if not cmds.objExists(nombres.SKIN):
            raise ErrorFaceRig("error_sin_rig")
        cmds.copySkinWeights(sourceSkin=nombres.SKIN, destinationSkin=nombres.SKIN, mirrorMode="YZ",
                             mirrorInverse=(desde == "R"), surfaceAssociation="closestPoint",
                             influenceAssociation=["label", "closestJoint"], normalize=True)
        self._rehacer_de_los_pesos()

    def restablecer_pesos(self):
        """Vuelve a los pesos iniciales por regiones (los que calcula construir, con las guías de entonces) y comprueba
        el rig como al construir (``comprobar_rig``): corrige los labios y el recorrido de los párpados para esos
        pesos y rehace lo que sale de ellos (labios pegajosos, correctivos de la mandíbula, la rendija del ojo cerrado
        y los accesorios). Queda como recién construido. Los párpados van en arco, como en un rig nuevo
        (``rig_maya.arco_con_los_pesos``), también en un rig de antes que iba lineal."""
        if not cmds.objExists(nombres.SKIN):
            raise ErrorFaceRig("error_sin_rig")
        datos = self.datos()
        cabeza = self._cabeza()
        infl = set(self.influencias())
        con_orejas = pesos.oreja("L", 1) in infl
        pos = self._guias_del_rig(datos, "lengua" in datos["modulos"], con_orejas)
        retoque = [r for r in controles.puntos_retoque(pos) if controles.joint_retoque(r[0], r[1]) in infl]
        puntos = malla_maya.puntos_base(cabeza)
        lados = rig_maya.zonas_cabeza(datos["mallas"], cabeza, puntos, pos, formas_maya.medidas_del_rig(datos, pos))
        tabla = pesos.calcular(puntos, pos,
                               con_parpados=pesos.parpado("L", "sup") in infl, con_mandibula=pesos.MANDIBULA in infl,
                               con_orejas=con_orejas, retoque=retoque, lados=lados)
        rig_maya.poner_pesos(nombres.SKIN, cabeza, tabla)
        rig_maya.arco_con_los_pesos(activar=True)  # son los pesos calculados: van en arco, también en un rig de antes
        self._comprobar_al_construir()  # como al construir: si la comprobación falla, los pesos se quedan

    def tamano_controles(self, valor):
        """Cambia el tamaño de las curvas de los controles (no mueve nada)."""
        anterior = float(self.ajustes["tamano_controles"]) or 1.0
        valor = max(0.1, float(valor))
        factor = valor / anterior
        for c in animacion_maya.controles_rig():
            for forma in cmds.listRelatives(c, shapes=True, fullPath=True, type="nurbsCurve") or []:
                # En una curva cerrada (periódica) los últimos CVs son los primeros otra vez: se leen
                # todos antes de mover ninguno para que cada punto se escale una sola vez.
                n = cmds.getAttr(forma + ".spans") + cmds.getAttr(forma + ".degree")
                cvs = ["{}.cv[{}]".format(forma, i) for i in range(n)]
                antes = [cmds.xform(cv, query=True, objectSpace=True, translation=True) for cv in cvs]
                for cv, p in zip(cvs, antes):
                    cmds.xform(cv, objectSpace=True, translation=[v * factor for v in p])
        self.ajustes["tamano_controles"] = valor

    # --- 6 · probar --------------------------------------------------------------------------------

    def poses(self):
        return self.biblioteca.nombres()

    def es_propia(self, nombre):
        return self.biblioteca.es_propia(nombre)

    def aplicar_pose(self, nombre, porcentaje=1.0, zonas=None, clave=False):
        return animacion_maya.aplicar_pose(self.biblioteca.pose(nombre), porcentaje, zonas, clave)

    def empezar_pose(self, nombre, zonas=None):
        self._deslizador = animacion_maya.Deslizador(self.biblioteca.pose(nombre), zonas)

    def mover_pose(self, porcentaje):
        if self._deslizador is not None:
            self._deslizador.mover(porcentaje)

    def terminar_pose(self, clave=False):
        if self._deslizador is not None:
            self._deslizador.terminar(clave)
            self._deslizador = None

    def guardar_pose(self, nombre):
        valores = animacion_maya.pose_actual()
        if not valores:
            raise ErrorFaceRig("error_pose_vacia")
        self.biblioteca.anadir(nombre, valores)
        return len(valores)

    def borrar_pose(self, nombre):
        self.biblioteca.borrar(nombre)

    def espejar_pose(self, clave=False):
        animacion_maya.espejar_pose(clave)

    def copiar_lado(self, desde="L", clave=False):
        animacion_maya.copiar_lado(desde, clave)

    def restablecer(self, zonas=None, clave=False):
        animacion_maya.restablecer(zonas, clave)

    def poner_clave(self, zonas=None):
        return animacion_maya.poner_clave(zonas)

    def seleccionar(self, zonas=None, anadir=False):
        return animacion_maya.seleccionar(zonas, anadir)

    def seleccionar_control(self, nombre, anadir=False):
        if cmds.objExists(nombre):
            cmds.select(nombre, add=anadir, replace=not anadir)

    def animacion_rango(self):
        return animacion_maya.animacion_rango()

    def quitar_animacion(self):
        animacion_maya.quitar_animacion()

    def valor(self, control, canal):
        clave = "{}.{}".format(control, canal)
        return cmds.getAttr(clave) if cmds.objExists(control) else 0.0

    def poner_valor(self, control, canal, valor, clave=False):
        if cmds.objExists(control):
            animacion_maya.poner({"{}.{}".format(control, canal): valor}, clave)

    def existe_control(self, control, canal=None):
        if not cmds.objExists(control):
            return False
        return canal is None or cmds.attributeQuery(canal, node=control, exists=True)

    def reposo(self, control, canal):
        return animacion_maya.defecto("{}.{}".format(control, canal))

    def estado_claves(self, pares):
        """``{control: "clave" | "animado"}`` de los ``(control, canal)`` dados que tienen animación:
        «clave» si alguno de sus canales tiene clave en el fotograma actual."""
        ahora = cmds.currentTime(query=True)
        salida = {}
        for control, canal in pares:
            atributo = "{}.{}".format(control, canal)
            if salida.get(control) == "clave" or not cmds.objExists(atributo):
                continue
            if not cmds.keyframe(atributo, query=True, keyframeCount=True):
                continue
            aqui = cmds.keyframe(atributo, query=True, time=(ahora, ahora), keyframeCount=True)
            salida[control] = "clave" if aqui else "animado"
        return salida

    def rango(self, control, canal):
        """Límites de un canal: los del control, los del atributo o, en la mirada, unos razonables."""
        if not cmds.objExists(control):
            return (-1.0, 1.0)
        if canal.startswith("translate"):
            eje = canal[-1].lower()
            activo = cmds.transformLimits(control, query=True, **{"et" + eje: True})
            if activo and all(activo):
                return tuple(cmds.transformLimits(control, query=True, **{"t" + eje: True}))
            ojo = "L_mirada_CTRL_OFS"
            r = abs(cmds.getAttr(ojo + ".translateX")) * 1.5 if cmds.objExists(ojo) else 1.0
            return (-max(r, 0.1), max(r, 0.1))
        if canal.startswith("rotate"):
            eje = canal[-1].lower()
            activo = cmds.transformLimits(control, query=True, **{"er" + eje: True})
            if activo and all(activo):
                return tuple(cmds.transformLimits(control, query=True, **{"r" + eje: True}))
            return (-180.0, 180.0)
        try:
            mn = cmds.attributeQuery(canal, node=control, minimum=True)[0]
            mx = cmds.attributeQuery(canal, node=control, maximum=True)[0]
            return (mn, mx)
        except (RuntimeError, IndexError, TypeError):
            return (0.0, 1.0)

    # --- espacios de trabajo FaceRig y FaceRig Avanzado ------------------------------------------------

    def modo_activo(self):
        """¿Se está dentro de un espacio de trabajo de FaceRig?"""
        return espacio_maya.activo()

    def entrar_modo(self, modo=None):
        """Entra en el espacio de trabajo de ``modo`` (sencillo | avanzado; por defecto, el de los ajustes)
        o cambia de uno a otro, y pone los visores del paso."""
        espacio_maya.entrar(modo or self.ajustes["modo"])
        self.visores_paso(self.paso())

    def salir_modo(self):
        espacio_maya.salir()

    def visores_paso(self, n):
        mallas = self.datos()["mallas"]
        espacio_maya.paso(PASOS[int(n)], mallas.get("cabeza"))


def avisos_mallas(vacias, separadas):
    """Los avisos de «Reconocer piezas» (textos) sobre las mallas: los nodos de malla vacíos (sin vértices), que no
    se han podido mirar (``vacias``, sus formas), y lo que ha pasado del nodo de una pieza a uno propio
    (``separadas``: ``[(qué, nodo de antes, nodo nuevo)]``, de ``deteccion_maya.elegir``): otra pieza, una malla que
    no es ninguna (None), la malla de los dos ojos («ojos», partida en dos) o una parte de los dos («partes_ojos»: las
    córneas de los dos en una malla, partida también). Sin nodo nuevo (None), lo que no se ha podido separar: lo mueve
    otra cosa o, lo de los ojos, no se puede partir sin perder algo."""
    salida = []
    if vacias:
        nombres_ = sorted({v.split("|")[-2] if v.count("|") > 1 else v.split("|")[-1] for v in vacias})
        salida.append(t("aviso_mallas_vacias", n=len(nombres_),
                        mallas=", ".join(nombres_[:10]) + (", …" if len(nombres_) > 10 else "")))
    for pieza, antes, nuevo in separadas:
        nombre = antes.split("|")[-1]
        if pieza == "ojos":
            salida.append(t("aviso_ojos_separados", nombre=nombre, nuevo=nuevo.split("|")[-1]) if nuevo else
                          t("aviso_ojos_juntos", nombre=nombre))
        elif pieza == "partes_ojos":
            salida.append(t("aviso_partes_ojos_separadas", nombre=nombre, nuevo=nuevo.split("|")[-1]) if nuevo else
                          t("aviso_partes_ojos_juntas", nombre=nombre))
        elif not nuevo:
            salida.append(t("aviso_pieza_no_separada", pieza=t("pieza_" + pieza), nombre=nombre) if pieza else
                          t("aviso_malla_no_separada", nombre=nombre))
        elif pieza:
            salida.append(t("aviso_pieza_separada", pieza=t("pieza_" + pieza), nombre=nombre,
                            nuevo=nuevo.split("|")[-1]))
        else:
            salida.append(t("aviso_malla_separada", nombre=nombre, nuevo=nuevo.split("|")[-1]))
    return salida


def avisos_deteccion(reconocidas, final, avisos, partes=None):
    """Los avisos de «Reconocer piezas» (textos), de lo que da ``deteccion.combinar`` (``final`` y ``avisos``) con
    lo reconocido (``reconocidas``): cada pieza asignada a mano que se queda aunque se haya reconocido otra malla y
    cada pieza que se queda vacía porque la malla en la que se ha reconocido es la de otra asignada a mano. Y, con las
    partes (``partes``: ``{pieza: [mallas]}``), si con los dientes van mallas sueltas (más de las dos encías): cada
    una se mueve de una pieza con su arcada, y conviene saber cuáles son por si alguna no es de la que parece."""
    salida = [t("aviso_pieza_a_mano", pieza=t("pieza_" + k), nombre=previa.split("|")[-1], otra=otra.split("|")[-1])
              for k, previa, otra in avisos]
    for k in deteccion.PIEZAS:
        malla = reconocidas.get(k)
        if not malla or final.get(k):
            continue
        for duena in deteccion.PIEZAS:
            if duena != k and final.get(duena) == malla:
                salida.append(t("aviso_pieza_vaciada", pieza=t("pieza_" + k), nombre=malla.split("|")[-1],
                                otra=t("pieza_" + duena)))
                break
    sueltos = [len((partes or {}).get(k) or []) for k in ("dientes_sup", "dientes_inf")]
    if sum(sueltos) > 2:
        salida.append(t("aviso_dientes_sueltos", n=sum(sueltos), sup=sueltos[0], inf=sueltos[1]))
    return salida


def _devolver_guias(posiciones):
    """Pone las guías en ``posiciones`` (``{clave: (x, y, z)}``, en el mundo). Las R que van en espejo de las L no
    se tocan: las siguen."""
    for clave, p in posiciones.items():
        g = guias_maya.nodo(clave)
        if not cmds.objExists(g) or cmds.listConnections(g + ".translate", source=True, destination=False):
            continue
        cmds.xform(g, worldSpace=True, translation=list(p))


def carpeta_por_defecto(ajustes):
    carpeta = ajustes.datos
    os.makedirs(carpeta, exist_ok=True)
    return carpeta
