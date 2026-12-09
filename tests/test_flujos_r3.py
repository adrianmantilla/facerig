"""Los flujos del panel con el rig hecho (sin Maya: lo de Maya hecho a mano).

Quitar el rig quita todos los deformadores de FaceRig, estén en la malla que estén, y deja cada malla que deformaban
sin historial (sin la forma de partida ni los restos que dejan los deformadores al quitarlos). Los pesos y las formas
que se guardan al quitarlo son solo los de la cabeza de ahora. Construir quita antes los restos de un rig que no se
quitó entero (y lo avisa) y no deja un rig a medias si falla.

«Comprobar rig» mide con las guías con las que se hizo el rig y dice solo lo que el rig tiene.
"""

import fnmatch
import shutil
import tempfile
import unittest
from unittest import mock

from facerig import api, autocomprobar, malla_maya, nombres, rig_maya
from facerig.ajustes import Ajustes
from facerig.errores import ErrorFaceRig
from facerig.i18n import t


class _Llamadas(object):
    """Funciones de mentira que apuntan ``(nombre, args, kwargs)`` en orden."""

    def __init__(self):
        self.lista = []

    def __call__(self, nombre, devuelve=None):
        def f(*args, **kwargs):
            self.lista.append((nombre, args, kwargs))
            return devuelve
        return f

    def nombres(self):
        return [x[0] for x in self.lista]


class _Grafo(object):
    """Lo de ``maya.cmds`` que usa ``malla_maya.restos_de_deformar``: nodos con tipo y conexiones
    ``(nodo.atributo de salida, nodo.atributo de entrada)``."""

    def __init__(self, tipos, conexiones, intermedias=()):
        self.tipos = dict(tipos)
        self.conexiones = list(conexiones)
        self.intermedias = set(intermedias)
        self.borrados = []

    def ls(self, nombre=None, long=False, **kwargs):
        if isinstance(nombre, (list, tuple)):
            return [n for x in nombre for n in self.ls(x)]
        return [nombre] if nombre in self.tipos else []

    def nodeType(self, nombre):
        return self.tipos[nombre.split(".")[0]]

    def getAttr(self, plug):
        nodo, attr = plug.split(".", 1)
        assert attr == "intermediateObject", plug
        return nodo in self.intermedias

    def listConnections(self, plug, source=True, destination=True, shapes=False, **kwargs):
        salida = []
        for a, b in self.conexiones:
            if source and not destination and b == plug:
                salida.append(a.split(".")[0])
            if destination and not source and (a == plug or (a.startswith(plug + "[") and "." not in plug[-1:])):
                salida.append(b.split(".")[0])
        return salida or None

    def delete(self, nodo, constructionHistory=False):
        self.borrados.append((nodo, constructionHistory))


FORMA, ORIG = "|cabeza|cabezaShape", "|cabeza|cabezaShapeOrig"


def _cadena(*medio, extra=()):
    """La forma de partida -> ``medio`` (nodos con su tipo) -> la que se ve."""
    tipos = {FORMA: "mesh", ORIG: "mesh"}
    tipos.update(dict(medio))
    nombres_ = [ORIG] + [n for n, _ in medio] + [FORMA]
    conexiones = []
    for a, b in zip(nombres_, nombres_[1:]):
        sale = "outMesh" if tipos[a] == "mesh" else "outputGeometry"
        entra = {"mesh": "inMesh", "groupParts": "inputGeometry", "tweak": "input[0].inputGeometry"}.get(
            tipos[b], "inputPolymesh")
        conexiones.append(("{}.{}".format(a, sale), "{}.{}".format(b, entra)))
    for a, b, tipo in extra:
        tipos.setdefault(b.split(".")[0], tipo)
        conexiones.append((a, b))
    return _Grafo(tipos, conexiones, intermedias=[ORIG])


class RestosDeDeformar(unittest.TestCase):
    """Tras quitar un skin y un blendShape, Maya deja la forma de partida («Orig») y los groupParts: la malla queda con
    historial y la auditoría pide borrarlo. Se quitan solo si no hay nada más."""

    def _restos(self, grafo):
        with mock.patch.object(malla_maya, "cmds", grafo):
            restos = malla_maya.restos_de_deformar(FORMA)
            hecho = malla_maya.quitar_restos_de_deformar(FORMA)
        return restos, hecho

    def test_solo_restos(self):
        grafo = _cadena(("groupParts1", "groupParts"), ("groupParts2", "groupParts"))
        restos, hecho = self._restos(grafo)
        self.assertEqual(restos, ["groupParts2", "groupParts1", ORIG])
        self.assertTrue(hecho)
        self.assertEqual(grafo.borrados, [(FORMA, True)])  # el historial de la forma, no del transform
        # sin groupParts (ojos, dientes) y con un tweak, también
        for medio in ((), (("tweak1", "tweak"),)):
            grafo = _cadena(*medio)
            self.assertEqual(self._restos(grafo), ([n for n, _ in medio] + [ORIG], True))

    def test_historial_de_verdad_no_se_toca(self):
        casos = {
            "modelado": _cadena(("polySmoothFace1", "polySmoothFace")),
            "otro deformador": _cadena(("groupParts1", "groupParts"), ("skinCluster9", "skinCluster")),
            # la forma de partida da la malla a algo más (otro rig, un wrap...)
            "orig compartida": _cadena(("groupParts1", "groupParts"),
                                       extra=[(ORIG + ".worldMesh[0]", "wrap1.driverPoints[0]", "wrap")]),
            "groupParts compartido": _cadena(("groupParts1", "groupParts"),
                                             extra=[("groupParts1.outputGeometry", "|otra|otraShape.inMesh", "mesh")]),
        }
        for nombre, grafo in casos.items():
            self.assertEqual(self._restos(grafo), ([], False), nombre)
            self.assertEqual(grafo.borrados, [], nombre)
        # la forma de partida con entrada (es historial de modelado) o sin ser intermedia (otra malla conectada)
        grafo = _cadena(("groupParts1", "groupParts"), extra=[("polyCube1.output", ORIG + ".inMesh", "polyCube")])
        self.assertEqual(self._restos(grafo), ([], False))
        grafo = _cadena(("groupParts1", "groupParts"))
        grafo.intermedias = set()
        self.assertEqual(self._restos(grafo), ([], False))
        # sin historial
        grafo = _Grafo({FORMA: "mesh"}, [])
        self.assertEqual(self._restos(grafo), ([], False))


class _CmdsRig(object):
    """Lo de ``maya.cmds`` que usan los deformadores de ``rig_maya``: nodos por nombre y lo que deforma cada uno."""

    def __init__(self, deformadores, existen=()):
        self.deformadores = dict(deformadores)  # {nodo: [formas]}
        self.existen = set(existen) | set(self.deformadores)
        self.borrados = []

    def ls(self, *patrones, **kwargs):
        lista = []
        for p in patrones:
            for x in (p if isinstance(p, (list, tuple)) else [p]):
                lista.append(x)
        if kwargs.get("type") == "geometryFilter":
            todos = sorted(self.deformadores)
        else:
            todos = sorted(self.existen)
        if kwargs.get("long"):
            return [x for x in lista if x.startswith("|")]
        return [n for n in todos if any(fnmatch.fnmatchcase(n, p) for p in lista)]

    def deformer(self, nodo, query=False, geometry=False):
        return list(self.deformadores[nodo])

    def objExists(self, nodo):
        return nodo in self.existen

    def delete(self, nodo):
        self.borrados.append(nodo)
        self.existen.discard(nodo)

    def undoInfo(self, **kwargs):
        pass


class Deformadores(unittest.TestCase):
    """Los deformadores de FaceRig se encuentran por su nombre, estén en la malla que estén."""

    def test_por_su_nombre(self):
        cmds_ = _CmdsRig({"facerig_skin": ["|cabeza|cabezaShape"], "facerig_formas1": ["|otra|otraShape"],
                          "facerig_formasDeOtro": ["|x|xShape"], "frn_pelo_skin": ["|pelo|peloShape"],
                          "frn_estirar": ["|cabeza|cabezaShape", "|ojo|ojoShape"], "skinCluster1": ["|y|yShape"]})
        with mock.patch.object(rig_maya, "cmds", cmds_):
            deformadores = rig_maya._deformadores()
            self.assertEqual(sorted(deformadores), ["facerig_formas1", "facerig_skin", "frn_estirar", "frn_pelo_skin"])
            self.assertEqual(rig_maya._deformadas(["frn_estirar", "facerig_skin"]),
                             ["|cabeza|cabezaShape", "|ojo|ojoShape"])
            with mock.patch.object(rig_maya, "construido", lambda: True):
                self.assertEqual(rig_maya.restos(), [])  # con el rig hecho no son restos
            with mock.patch.object(rig_maya, "construido", lambda: False):
                self.assertEqual(sorted(rig_maya.restos()), sorted(deformadores))

    def test_respaldo_solo_de_la_cabeza_de_ahora(self):
        # con la cabeza cambiada con el rig hecho, el skin deforma otra malla: leer sus pesos con la cabeza nueva
        # fallaba (kInvalidParameter) y sus formas no son de esa malla
        datos = {"mallas": {"cabeza": "nueva"}, "formas": {"sonrisa_L": "esculpida", "sonrisa_R": "partida"}}
        leidas = []
        with mock.patch.object(rig_maya, "_deforma", lambda nodo, malla: False), \
                mock.patch.object(rig_maya, "leer_pesos", lambda *a: leidas.append(a)), \
                mock.patch.object(rig_maya.formas_maya, "leer_todas", lambda: leidas.append("formas")):
            respaldo = rig_maya.respaldo_actual(datos)
        self.assertEqual(leidas, [])
        self.assertEqual(respaldo, {"pesos": None, "formas": {}, "estados": datos["formas"]})
        todas = {"sonrisa_L": ([1], [(0.0, 1.0, 0.0)]), "sonrisa_R": ([2], [(0.0, 2.0, 0.0)])}
        with mock.patch.object(rig_maya, "_deforma", lambda nodo, malla: malla == "nueva"), \
                mock.patch.object(rig_maya, "leer_pesos", lambda skin, malla: {"C_cabeza_jnt": [1.0]}), \
                mock.patch.object(rig_maya.formas_maya, "leer_todas", lambda: todas):
            respaldo = rig_maya.respaldo_actual(datos)
        self.assertEqual(respaldo["pesos"], {"C_cabeza_jnt": [1.0]})
        self.assertEqual(respaldo["formas"], {"sonrisa_L": {"i": [1], "d": [[0.0, 1.0, 0.0]]}})  # solo la esculpida

    def test_desmontar_quita_todos_y_los_restos(self):
        cmds_ = _CmdsRig({nombres.SKIN: ["|vieja|viejaShape"], nombres.BLENDSHAPE: ["|vieja|viejaShape"],
                          "frn_pelo_skin": ["|pelo|peloShape"]},
                         existen=[nombres.GRUPO, "frn_estirar_mdl", "facerig_boca_SET", "|vieja|viejaShape",
                                  "|pelo|peloShape"])
        ll = _Llamadas()
        datos = {"mallas": {"cabeza": "nueva"}, "construido": True}
        with mock.patch.object(rig_maya, "cmds", cmds_), \
                mock.patch.object(rig_maya, "construido", lambda: True), \
                mock.patch.object(rig_maya.escena, "leer", lambda: dict(datos)), \
                mock.patch.object(rig_maya.escena, "escribir", ll("escribir")), \
                mock.patch.object(rig_maya, "respaldo_actual", lambda d: {"pesos": None}), \
                mock.patch.object(rig_maya, "guardar_respaldo", ll("guardar_respaldo")), \
                mock.patch.object(rig_maya.formas_maya, "terminar", ll("terminar")), \
                mock.patch.object(rig_maya.guias_maya, "mostrar", ll("mostrar")), \
                mock.patch.object(rig_maya.malla_maya, "quitar_restos_de_deformar", ll("quitar_restos")):
            rig_maya.desmontar(conservar=True)
        # los de la cabeza que ya no está en los datos también, y después el grupo y los frn_*
        self.assertEqual(sorted(cmds_.borrados[:3]), sorted([nombres.SKIN, nombres.BLENDSHAPE, "frn_pelo_skin"]))
        self.assertEqual(set(cmds_.borrados[3:]), {nombres.GRUPO, "facerig_boca_SET", "frn_estirar_mdl"})
        # cada malla que deformaban, sin restos, y después lo demás
        self.assertEqual(ll.nombres(), ["terminar", "quitar_restos", "quitar_restos", "mostrar", "escribir",
                                        "guardar_respaldo"])
        self.assertEqual(sorted(x[1][0] for x in ll.lista if x[0] == "quitar_restos"),
                         ["|pelo|peloShape", "|vieja|viejaShape"])
        self.assertFalse(ll.lista[4][1][0]["construido"])


class Construir(unittest.TestCase):
    """Construir quita antes los restos de un rig que no se quitó entero (y lo avisa) y, si falla a medias, no deja el
    rig a medias; Borrar todo también quita los restos."""

    def setUp(self):
        carpeta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, carpeta, True)
        self.c = api.Controlador(Ajustes(carpeta))

    def _construir(self, restos=(), falla=None, construido=(False, False), metodo="construir"):
        """``construido``: (antes, después de que falle)."""
        ll = _Llamadas()
        estado = {"construido": construido[0], "restos": list(restos)}
        avisos = []

        def desmontar(conservar=True):
            ll.lista.append(("desmontar", (), {"conservar": conservar}))
            estado["restos"] = []
            estado["construido"] = False

        def construir_(*args, **kwargs):
            ll.lista.append(("construir", args, kwargs))
            if falla:
                estado["construido"] = construido[1]
                raise falla
            return {"joints": 3}

        with mock.patch.object(api.Controlador, "construido", lambda self: estado["construido"]), \
                mock.patch.object(api.Controlador, "datos", lambda self: {"modulos": ["mandibula"]}), \
                mock.patch.object(api.Controlador, "_soltar_vistas", lambda self: None), \
                mock.patch.object(api.Controlador, "_nombres_al_dia", lambda self: None), \
                mock.patch.object(api.Controlador, "guardar_guias_en_escena", ll("guardar_guias")), \
                mock.patch.object(api.Controlador, "_comprobar_al_construir", ll("comprobar")), \
                mock.patch.object(api.guias_maya, "existen", lambda: True), \
                mock.patch.object(api.guias_maya, "borrar", ll("borrar_guias")), \
                mock.patch.object(api.espacio_maya, "borrar_referencia", lambda: None), \
                mock.patch.object(api.cmds, "objExists", lambda n: False, create=True), \
                mock.patch.object(api.cmds, "warning", avisos.append, create=True), \
                mock.patch.object(api.rig_maya, "restos", lambda: [] if estado["construido"] else estado["restos"]), \
                mock.patch.object(api.rig_maya, "desmontar", desmontar), \
                mock.patch.object(api.rig_maya, "leer_respaldo", lambda: "respaldo"), \
                mock.patch.object(api.rig_maya, "construir", construir_):
            try:
                hecho = getattr(self.c, metodo)()
            except Exception as error:  # noqa: BLE001
                hecho = error
        return hecho, ll.nombres(), avisos, ll.lista

    def test_quita_los_restos_antes(self):
        hecho, llamadas, avisos, lista = self._construir(restos=["facerig_formas"])
        self.assertEqual(hecho, {"joints": 3})
        self.assertEqual(llamadas, ["desmontar", "guardar_guias", "construir", "comprobar"])
        self.assertEqual(lista[0][2], {"conservar": False})  # lo guardado al quitar el rig (pesos, formas) se queda
        self.assertEqual(lista[2][2], {"respaldo": "respaldo"})
        self.assertEqual(avisos, ["FaceRig: " + t("aviso_restos_rig", lista="facerig_formas")])
        # sin restos, nada
        hecho, llamadas, avisos, _ = self._construir()
        self.assertEqual((llamadas, avisos), (["guardar_guias", "construir", "comprobar"], []))

    def test_si_falla_no_deja_un_rig_a_medias(self):
        error = RuntimeError("Object will not allow alias")
        hecho, llamadas, _, _ = self._construir(falla=error, construido=(False, True))
        self.assertIs(hecho, error)  # el error sigue saliendo
        self.assertEqual(llamadas, ["guardar_guias", "construir", "desmontar"])
        # si falla antes de empezar (sin nada puesto), no hay nada que quitar
        hecho, llamadas, _, _ = self._construir(falla=ErrorFaceRig("error_no_congelada", malla="x"))
        self.assertEqual(llamadas, ["guardar_guias", "construir"])
        # con el rig ya hecho, no se toca
        hecho, llamadas, _, _ = self._construir(falla=ErrorFaceRig("error_ya_construido"), construido=(True, True))
        self.assertEqual(llamadas, ["guardar_guias", "construir"])

    def test_borrar_todo_quita_los_restos(self):
        _, llamadas, _, lista = self._construir(restos=["facerig_formas"], metodo="borrar_todo")
        self.assertEqual(llamadas, ["desmontar", "borrar_guias"])
        self.assertEqual(lista[0][2], {"conservar": False})
        _, llamadas, _, _ = self._construir(metodo="borrar_todo")
        self.assertEqual(llamadas, ["borrar_guias"])


def _controlador():
    carpeta = tempfile.mkdtemp()
    return api.Controlador(Ajustes(carpeta)), carpeta


class Comprobacion(unittest.TestCase):
    """«Comprobar rig» dice solo lo que el rig tiene y avisa de lo que tiene y no ha podido medir; mide con las guías
    con las que se hizo el rig."""

    BOCA = {"baja_sup": 0.0, "sigue_inf": 0.97, "sup_malos": [], "inf_flojos": []}

    def setUp(self):
        self.c, carpeta = _controlador()
        self.addCleanup(shutil.rmtree, carpeta, True)

    @staticmethod
    def _lineas(medidas, tiene=None):
        return [(r.clave, r.estado, r.valores.get("lado")) for r in autocomprobar.resultados(medidas, None, tiene)]

    def test_solo_lo_que_tiene(self):
        # sin mandíbula, abrir la boca no mueve nada (el labio de abajo «se queda atrás»); sin párpados, el ojo no
        # cierra: eran avisos de cosas que el rig no tiene
        quieto = {"boca": dict(self.BOCA, sigue_inf=0.0, inf_flojos=[1, 2]), "parpados": {"L": 30.0, "R": 30.0}}
        self.assertEqual(self._lineas(quieto, {"boca": False, "parpados": []}), [])
        self.assertEqual([x[1] for x in self._lineas(quieto)], ["aviso"] * 3)  # sin decir qué tiene, como antes
        bien = {"boca": self.BOCA, "parpados": {"L": 1.0, "R": -2.0}}
        self.assertEqual(self._lineas(bien, {"boca": True, "parpados": ["L", "R"]}),
                         [("rig_boca", "bien", None), ("rig_parpado", "bien", "L"), ("rig_parpado", "bien", "R")])
        self.assertEqual(self._lineas(bien, {"boca": False, "parpados": ["R"]}), [("rig_parpado", "bien", "R")])

    def test_lo_que_tiene_y_no_se_puede_medir(self):
        sin = {"boca": None, "parpados": {"L": 1.0}}
        self.assertEqual(self._lineas(sin, {"boca": True, "parpados": ["L", "R"]}),
                         [("rig_sin_boca", "aviso", None), ("rig_parpado", "bien", "L"),
                          ("rig_sin_parpado", "aviso", "R")])
        self.assertEqual(self._lineas(sin), [("rig_sin_boca", "aviso", None), ("rig_parpado", "bien", "L")])
        self.assertIn("R", t("rig_sin_parpado_aviso", lado="R"))

    def test_partes_del_rig(self):
        with mock.patch.object(api.cmds, "objExists", lambda n: n == "C_mandibula_CTRL", create=True), \
                mock.patch.object(api.rig_maya, "recorrido_parpado", lambda lado: 55.0 if lado == "R" else None):
            self.assertEqual(self.c._partes_del_rig(), {"boca": True, "parpados": ["R"]})
        with mock.patch.object(api.cmds, "objExists", lambda n: False, create=True), \
                mock.patch.object(api.rig_maya, "recorrido_parpado", lambda lado: None):
            self.assertEqual(self.c._partes_del_rig(), {"boca": False, "parpados": []})

    def _comprobar(self, corregir):
        ll = _Llamadas()
        del_rig = {"C_labio_sup": (0.0, 1.0, 2.0)}
        medidas = {"boca": self.BOCA, "parpados": {"L": 0.5}}
        guardado = []

        def autocomprobar_(cabeza, mapa, pos, med, corregir_):
            ll.lista.append(("autocomprobar", (cabeza, mapa, pos, med, corregir_), {}))
            return medidas, None

        with mock.patch.object(api.Controlador, "construido", lambda self: True), \
                mock.patch.object(api.Controlador, "datos", lambda self: {"mallas": {"cabeza": "cab"}}), \
                mock.patch.object(api.Controlador, "_cabeza", lambda self: "cab"), \
                mock.patch.object(api.Controlador, "restablecer", ll("restablecer")), \
                mock.patch.object(api.Controlador, "_guias_del_rig", lambda self, d, lengua, orejas=False: del_rig), \
                mock.patch.object(api.Controlador, "_partes_del_rig",
                                  lambda self: {"boca": True, "parpados": ["L", "R"]}), \
                mock.patch.object(api.guias_maya, "leer", mock.Mock(side_effect=AssertionError("de la escena"))), \
                mock.patch.object(api.plantillas, "medidas", lambda pos: {"D": 1.0, "de": pos}), \
                mock.patch.object(api.rig_maya, "mapa_cabeza", lambda mallas, cabeza: "mapa"), \
                mock.patch.object(api.rig_maya, "autocomprobar", autocomprobar_), \
                mock.patch.object(api.escena, "cambiar", lambda **k: guardado.append(k)):
            res = self.c.comprobar_rig(corregir=corregir)
        return res, ll, guardado, del_rig

    def test_con_las_guias_del_rig(self):
        res, ll, guardado, del_rig = self._comprobar(True)
        self.assertEqual(ll.nombres(), ["restablecer", "autocomprobar"])
        cabeza, mapa, pos, med, corregir = ll.lista[1][1]
        self.assertIs(pos, del_rig)  # no las de la escena, que se mueven con la piel deformada
        self.assertEqual((cabeza, mapa, med, corregir), ("cab", "mapa", {"D": 1.0, "de": del_rig}, True))
        self.assertEqual([(r.clave, r.estado) for r in res],
                         [("rig_boca", "bien"), ("rig_parpado", "bien"), ("rig_sin_parpado", "aviso")])
        self.assertEqual(guardado[-1]["comprobacion"], [[r.clave, r.estado, r.valores] for r in res])

if __name__ == "__main__":
    unittest.main()
