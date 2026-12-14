"""Controlador falso (sin Maya) con los mismos métodos que ``facerig.api.Controlador``."""

import contextlib

from facerig import comprobaciones, controles, formas, plantillas, poses
from facerig.errores import ErrorFaceRig

import sintetica

TODOS = ["mandibula", "ojos", "cejas", "boca", "mejillas", "piel", "labios_pegajosos"]


class ControladorFalso(object):
    def __init__(self, ajustes, ruta_poses):
        self.ajustes = ajustes
        self.biblioteca = poses.Biblioteca(ruta_poses)
        self.llamadas = []
        self._datos = {"mallas": {k: "" for k in ("cabeza", "ojo_L", "ojo_R", "dientes_sup", "dientes_inf",
                                                  "lengua", "union")},
                       "plantilla": "realista", "boca": "cerrada", "modulos": list(TODOS), "paso": 0}
        self._guias = False
        self._rig = False
        self._estados = {}
        self._edicion = None
        self._modo = False
        self._valores = {}
        self.seleccion = []
        self._avisos_piezas = []  # los de «Reconocer piezas» (las pruebas los ponen)
        self.ausentes = set()  # mallas de los datos que no están en la escena (datos viejos; las pruebas las ponen)
        self.otra_version = False  # el rig lo hizo otra versión de FaceRig (las pruebas lo ponen)
        self.bloques = []  # los bloques de deshacer abiertos, por nombre

    def controles_visibles(self, visible=None):
        if visible is not None:
            self.visibles = bool(visible)
        return getattr(self, "visibles", True)

    def _apuntar(self, *args):
        self.llamadas.append(args)

    # estado
    def datos(self):
        return dict(self._datos, mallas=dict(self._datos["mallas"]), modulos=list(self._datos["modulos"]))

    def paso(self):
        return self._datos["paso"]

    def poner_paso(self, n):
        self._datos["paso"] = n

    def construido(self):
        return self._rig

    @contextlib.contextmanager
    def bloque_deshacer(self, nombre):
        self.bloques.append(nombre)
        yield

    def al_abrir(self):
        return False

    def rig_de_otra_version(self):
        return self._rig and self.otra_version

    def hay_guias(self):
        return self._guias

    # preparar
    def mallas(self):
        return dict(self._datos["mallas"])

    def piezas_en_escena(self):
        return [k for k in ("cabeza", "ojo_L", "ojo_R", "dientes_sup", "dientes_inf", "lengua")
                if self._datos["mallas"].get(k) and self._datos["mallas"][k] not in self.ausentes]

    def asignar(self, clave, nombre=None):
        if nombre is None:
            if not self.seleccion:
                raise ErrorFaceRig("error_seleccion")
            nombre = self.seleccion[0]
        self._datos["mallas"][clave] = nombre
        return nombre

    def quitar(self, clave):
        self._datos["mallas"][clave] = ""

    def detectar(self):
        piezas = {"cabeza": "CARA", "ojo_L": "L_ojo_geo", "ojo_R": "R_ojo_geo"}
        self._datos["mallas"].update(piezas)
        return piezas

    def avisos_piezas(self):
        return list(self._avisos_piezas)

    def cambiar(self, **cambios):
        if "boca" in cambios and self._rig:
            raise ErrorFaceRig("error_ya_construido")
        self._datos.update(cambios)
        return self.datos()

    def revisar(self):
        if not self._datos["mallas"]["cabeza"]:
            return [comprobaciones.Resultado("chk_malla", comprobaciones.ERROR, {}, None)]
        info = {"es_malla": True, "caras": 8000, "ngons": 2, "historial": True, "congelada": True,
                "pivote_origen": True, "caja": sintetica.caja(), "simetria": 0.95, "bordes": {"boca": None},
                "ojos": sintetica.rasgos()["ojos"]}
        return comprobaciones.revisar(info)

    def arreglar(self, que):
        self._apuntar("arreglar", que)

    def arreglar_todo(self):
        hechos = comprobaciones.pendientes(self.revisar())
        self._apuntar("arreglar_todo")
        return hechos

    # guías
    def colocar_guias(self, plantilla=None):
        if not self._datos["mallas"]["cabeza"]:
            raise ErrorFaceRig("error_sin_cabeza")
        self._guias = True
        return len(plantillas.todas())

    def espejo_guias(self, activo):
        self.ajustes["espejo_guias"] = activo

    def pegar_guias(self, activo):
        self.ajustes["pegar_guias"] = activo

    def guias_por_zona(self):
        return plantillas.por_zona()

    def seleccionar_guia(self, clave):
        self.seleccion = [clave + "_guia"]

    def guardar_guias_en_escena(self):
        return sintetica.guias()

    def exportar_guias(self, ruta):
        return 24

    def importar_guias(self, ruta):
        if self._rig:
            raise ErrorFaceRig("error_ya_construido")
        self._guias = True
        return 24

    # construir
    def modulos(self):
        return list(self._datos["modulos"])

    def poner_modulos(self, modulos):
        self._datos["modulos"] = list(modulos)

    def construir(self):
        if not self._guias:
            raise ErrorFaceRig("error_sin_guias")
        if self._rig:
            raise ErrorFaceRig("error_ya_construido")
        self._rig = True
        self._estados = {n: "partida" for n in formas.lista(self._datos["modulos"])}
        self.comprobar_rig()  # como en Maya: se comprueba solo al construir
        return {"joints": 12, "formas": len(self._estados), "controles": 30}

    def comprobar_rig(self, corregir=True):
        if not self._rig:
            raise ErrorFaceRig("error_sin_rig")
        self._apuntar("comprobar_rig", corregir)
        self._comprobacion = [comprobaciones.Resultado("rig_boca_corregida", "bien", {"baja": 0.0, "sigue": 97, "n": 4}, None),
                              comprobaciones.Resultado("rig_parpado", "bien", {"lado": "L", "grados": 0.8}, None),
                              comprobaciones.Resultado("rig_parpado", "aviso", {"lado": "R", "grados": 7.5}, None)]
        return list(self._comprobacion)

    def comprobacion(self):
        return list(getattr(self, "_comprobacion", []))

    def volver_a_guias(self, formas_de_antes=False):
        self._apuntar("volver_a_guias", formas_de_antes)
        self._rig = False

    def reconstruir(self, formas_de_antes=False):
        self.volver_a_guias(formas_de_antes)
        return self.construir()

    def borrar_todo(self):
        self._rig = self._guias = False

    # formas
    def formas(self):
        if not self._rig:
            return []
        return [(n, formas.zona_de(n), "edicion" if n == self._edicion else e) for n, e in self._estados.items()]

    def ver_forma(self, nombre, activo=True):
        self._apuntar("ver", nombre, activo)

    def esculpir(self, nombre):
        self._edicion = nombre

    def terminar(self):
        nombre, self._edicion = self._edicion, None
        if nombre:
            self._estados[nombre] = "esculpida"
        return nombre

    def en_edicion(self):
        return self._edicion

    def espejar_forma(self, nombre):
        destino = nombre[:-1] + ("R" if nombre.endswith("L") else "L")
        self._estados[destino] = "espejo"
        return destino

    def simetrizar_forma(self, nombre, desde="L"):
        self._estados[nombre] = "esculpida"

    def restablecer_forma(self, nombre):
        self._estados[nombre] = "partida"

    def exportar_formas(self, ruta):
        return len(self._estados)

    def importar_formas(self, ruta):
        return []

    # ajustar
    def influencias(self):
        return ["C_cabeza_jnt", "C_mandibula_jnt"] if self._rig else []

    def pintar_pesos(self, influencia=None):
        if not self._rig:
            raise ErrorFaceRig("error_sin_rig")
        self._apuntar("pintar", influencia)

    def espejar_pesos(self, desde="L"):
        self._apuntar("espejo_pesos", desde)
        return getattr(self, "espejo", {"vertices": 12, "sin_pareja": 0, "boca": [2.0, 2.0], "boca_peor": False})

    def restablecer_pesos(self):
        self._apuntar("pesos_iniciales")

    def tamano_controles(self, valor):
        self.ajustes["tamano_controles"] = valor

    # probar
    def poses(self):
        return self.biblioteca.nombres()

    def es_propia(self, nombre):
        return self.biblioteca.es_propia(nombre)

    def aplicar_pose(self, nombre, porcentaje=1.0, zonas=None, clave=False):
        self._apuntar("pose", nombre, porcentaje, zonas, clave)
        return 10

    def empezar_pose(self, nombre, zonas=None):
        self._apuntar("empezar", nombre, zonas)

    def mover_pose(self, porcentaje):
        self._apuntar("mover", porcentaje)

    def terminar_pose(self, clave=False):
        self._apuntar("soltar", clave)

    def guardar_pose(self, nombre):
        self.biblioteca.anadir(nombre, {"L_comisura_CTRL.translateY": 0.5})
        return 1

    def borrar_pose(self, nombre):
        self.biblioteca.borrar(nombre)

    def espejar_pose(self, clave=False):
        self._apuntar("espejar_pose")

    def copiar_lado(self, desde="L", clave=False):
        self._apuntar("copiar", desde)

    def restablecer(self, zonas=None, clave=False):
        self._valores = {}

    def poner_clave(self, zonas=None):
        self.zonas_clave = getattr(self, "zonas_clave", []) + [zonas]
        return 42

    def seleccionar(self, zonas=None, anadir=False):
        self.seleccion = ["C_mandibula_CTRL"]
        return self.seleccion

    def seleccionar_control(self, nombre, anadir=False):
        self.seleccion = (self.seleccion if anadir else []) + [nombre]

    def animacion_rango(self):
        return (1, 131)

    def quitar_animacion(self):
        self._valores = {}

    def valor(self, control, canal):
        return self._valores.get((control, canal), 0.0)

    def poner_valor(self, control, canal, valor, clave=False):
        self._valores[(control, canal)] = valor

    def existe_control(self, control, canal=None):
        if not self._rig:
            return False
        pos = sintetica.guias()
        for d in controles.definir(pos, plantillas.medidas(pos), self._datos["modulos"]):
            if d["nombre"] == control:
                return canal is None or canal.startswith("translate") or canal in [a[0] for a in d["atributos"]]
        return False

    def reposo(self, control, canal):
        return 0.0

    def estado_claves(self, pares):
        controles_ = {c for c, _ in pares}
        return {c: e for c, e in getattr(self, "claves", {}).items() if c in controles_}

    def rango(self, control, canal):
        return (0.0, 1.0) if canal == "parpadeo" else (-1.0, 1.0)

    # espacios de trabajo FaceRig / FaceRig Avanzado
    def modo_activo(self):
        return bool(self._modo)

    def entrar_modo(self, modo=None):
        self._modo = modo or self.ajustes["modo"]
        self._apuntar("espacio", self._modo)

    def salir_modo(self):
        self._modo = False

    def visores_paso(self, n):
        self._apuntar("visores", n)
