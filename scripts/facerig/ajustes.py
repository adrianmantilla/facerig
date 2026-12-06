"""Ajustes de FaceRig en ``<carpeta de Maya>/facerig/ajustes.json``. No depende de Maya."""

import json
import os

DEFECTOS = {
    "modo": "sencillo",          # sencillo | avanzado
    "plantilla": "realista",     # realista | cartoon
    "espacio_auto": True,        # cambiar los visores de Maya al cambiar de paso (Modo FaceRig)
    "espejo_guias": True,
    "pegar_guias": True,
    "tamano_controles": 1.0,
    "carpeta_datos": "",         # vacío = <prefs>/facerig (poses propias, guías y formas exportadas)
}


class Ajustes(object):
    def __init__(self, carpeta):
        self.carpeta = carpeta
        self.ruta = os.path.join(carpeta, "ajustes.json")
        self._datos = dict(DEFECTOS)
        self.cargar()

    def cargar(self):
        try:
            with open(self.ruta, encoding="utf-8") as f:
                datos = json.load(f)
            if isinstance(datos, dict):
                self._datos.update({k: v for k, v in datos.items() if k in DEFECTOS})
        except (OSError, ValueError):
            pass

    def guardar(self):
        os.makedirs(self.carpeta, exist_ok=True)
        temporal = self.ruta + ".tmp"
        with open(temporal, "w", encoding="utf-8") as f:
            json.dump(self._datos, f, ensure_ascii=False, indent=1)
        os.replace(temporal, self.ruta)

    def __getitem__(self, clave):
        return self._datos.get(clave, DEFECTOS.get(clave))

    def __setitem__(self, clave, valor):
        if clave not in DEFECTOS:
            raise KeyError(clave)
        self._datos[clave] = valor
        self.guardar()

    @property
    def datos(self):
        return self["carpeta_datos"] or self.carpeta

    @property
    def ruta_poses(self):
        return os.path.join(self.datos, "poses.json")
