"""Los flujos del panel con el rig hecho (sin Maya: lo de Maya hecho a mano).

Quitar el rig quita todos los deformadores de FaceRig, estén en la malla que estén, y deja cada malla que deformaban
sin historial (sin la forma de partida ni los restos que dejan los deformadores al quitarlos). Los pesos y las formas
que se guardan al quitarlo son solo los de la cabeza de ahora. Construir quita antes los restos de un rig que no se
quitó entero (y lo avisa) y no deja un rig a medias si falla.

«Comprobar rig» mide con las guías con las que se hizo el rig y dice solo lo que el rig tiene. Cuando los pesos
cambian desde el panel (pintar, espejo, restablecer, comprobar y corregir), lo que sale de ellos se rehace: los
accesorios, la piel que va en arco, las formas de los pesos y las de la rendija del ojo cerrado.
"""

import contextlib
import fnmatch
import json
import shutil
import tempfile
import unittest
from unittest import mock

from facerig import api, autocomprobar, formas_maya, malla_maya, nombres, rig_maya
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
        self.assertEqual(respaldo, {"pesos": None, "formas": {}, "estados": datos["formas"], "guias": None,
                                    "hueco": 0.0, "version": None, "accesorios": []})
        todas = {"sonrisa_L": ([1], [(0.0, 1.0, 0.0)]), "sonrisa_R": ([2], [(0.0, 2.0, 0.0)])}
        with mock.patch.object(rig_maya, "_deforma", lambda nodo, malla: malla == "nueva"), \
                mock.patch.object(rig_maya, "leer_pesos", lambda skin, malla: {"C_cabeza_jnt": [1.0]}), \
                mock.patch.object(rig_maya, "_accesorios_pintados", lambda datos, cabeza, tabla: []), \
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
                mock.patch.object(rig_maya, "respaldo_actual", lambda d, *a: {"pesos": None}), \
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
                mock.patch.object(api.Controlador, "_cabeza", lambda self: "cab"), \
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
                mock.patch.object(api.rig_maya, "poner_accesorios_pintados", lambda respaldo: []), \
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
        self.assertEqual((hecho.clave, llamadas), ("error_ya_construido", []))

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
    con las que se hizo el rig y, al corregir, los accesorios copian otra vez los pesos de la piel."""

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

    def _comprobar(self, corregir, refrescados=("|pelo",)):
        ll = _Llamadas()
        del_rig = {"C_labio_sup": (0.0, 1.0, 2.0)}
        medidas = {"boca": self.BOCA, "parpados": {"L": 0.5}}
        guardado = []

        def autocomprobar_(cabeza, mapa, pos, med, corregir_):
            ll.lista.append(("autocomprobar", (cabeza, mapa, pos, med, corregir_), {}))
            return medidas, None

        @contextlib.contextmanager
        def en_reposo():  # mide en reposo y después deja la pose en que estaba
            ll.lista.append(("reposo", (), {}))
            yield
            ll.lista.append(("pose_de_antes", (), {}))

        with mock.patch.object(api.Controlador, "construido", lambda self: True), \
                mock.patch.object(api.rig_maya, "_cara_en_reposo", en_reposo), \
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
                mock.patch.object(api.rig_maya, "refrescar_accesorios", ll("refrescar", list(refrescados))), \
                mock.patch.object(api.rig_maya, "accesorios_en_arco", ll("en_arco")), \
                mock.patch.object(api.escena, "cambiar", lambda **k: guardado.append(k)):
            res = self.c.comprobar_rig(corregir=corregir)
        return res, ll, guardado, del_rig

    def test_con_las_guias_del_rig_y_los_accesorios_al_dia(self):
        res, ll, guardado, del_rig = self._comprobar(True)
        self.assertEqual(ll.nombres(), ["reposo", "autocomprobar", "refrescar", "en_arco", "pose_de_antes"])
        cabeza, mapa, pos, med, corregir = ll.lista[1][1]
        self.assertIs(pos, del_rig)  # no las de la escena, que se mueven con la piel deformada
        self.assertEqual((cabeza, mapa, med, corregir), ("cab", "mapa", {"D": 1.0, "de": del_rig}, True))
        self.assertEqual(ll.lista[2][1], ("cab",))
        self.assertEqual([(r.clave, r.estado) for r in res],
                         [("rig_boca", "bien"), ("rig_parpado", "bien"), ("rig_sin_parpado", "aviso")])
        self.assertEqual(guardado[-1]["comprobacion"], [[r.clave, r.estado, r.valores] for r in res])
        # sin corregir no se toca nada; si ningún accesorio cambia, el arco se queda
        _, ll, _, _ = self._comprobar(False)
        self.assertEqual(ll.nombres(), ["reposo", "autocomprobar", "pose_de_antes"])
        _, ll, _, _ = self._comprobar(True, refrescados=())
        self.assertEqual(ll.nombres(), ["reposo", "autocomprobar", "refrescar", "pose_de_antes"])


class _CmdsUndo(object):
    """``objExists`` y los bloques de deshacer, apuntados."""

    def __init__(self, ll, existe=True):
        self.ll = ll
        self.existe = existe

    def objExists(self, nodo):
        return self.existe

    def undoInfo(self, **kwargs):
        self.ll.lista.append(("deshacer_abre" if kwargs.get("openChunk") else "deshacer_cierra", (), kwargs))


class LoQueSaleDeLosPesos(unittest.TestCase):
    """Cuando los pesos cambian desde el panel, lo que sale de ellos se rehace con los de ahora: los accesorios, la
    piel que va en arco, las formas de los pesos, las de la rendija del ojo cerrado y el tope del cierre."""

    def setUp(self):
        self.c, carpeta = _controlador()
        self.addCleanup(shutil.rmtree, carpeta, True)

    def _rehacer(self, mapa="mapa", falla=None):
        ll = _Llamadas()
        cara = {"pose": "sonrisa"}  # la pose en que está la cara (un canal de mentira)
        tabla = {"C_cabeza_jnt": [1.0]}
        cerrado = {"parpadeo": "P", "parpadeo_sup": "S", "parpadeo_inf": "I"}
        de_quien = {id(valores): nombre for nombre, valores in autocomprobar.POSES}
        rellenadas = []

        def con_pose(nombre, devuelve=None):
            def f(*args, **kwargs):
                ll.lista.append((nombre, args, dict(kwargs, pose=cara["pose"])))
                return devuelve
            return f

        def posar(cabeza, valores):
            ll.lista.append(("posar", (cabeza,), {"pose": cara["pose"]}))
            if falla:
                raise falla
            return cerrado[de_quien[id(valores)]]

        def rellenar(mapa_, pos, cerrados, rendijas):
            rellenadas.append((mapa_, pos, cerrados, rendijas))
            ll.lista.append(("rellenar", (), {"pose": cara["pose"]}))
            return True

        with mock.patch.object(rig_maya, "cmds", _CmdsUndo(ll)), \
                mock.patch.object(rig_maya, "leer_pesos", lambda skin, cabeza: tabla), \
                mock.patch.object(rig_maya, "refrescar_accesorios", con_pose("refrescar", ["|pelo"])), \
                mock.patch.object(rig_maya, "arco_con_los_pesos", con_pose("arco", 120)), \
                mock.patch.object(rig_maya.formas_maya, "rehacer_de_pesos", con_pose("formas", ["pegar_labios_1"])), \
                mock.patch.object(rig_maya.formas_maya, "escribir", con_pose("escribir")), \
                mock.patch.object(rig_maya, "_rendijas", lambda: ["rendija_sup_L", "rendija_inf_L"]), \
                mock.patch.object(rig_maya, "posar_y_leer", posar), \
                mock.patch.object(rig_maya, "_rellenar_rendijas", rellenar), \
                mock.patch.object(rig_maya, "_ajustar_cierres", con_pose("cierres")), \
                mock.patch.object(rig_maya, "formas_accesorios", con_pose("formas_acc")), \
                mock.patch("facerig.animacion_maya.todos_los_canales", lambda: ["C_x_CTRL.pose"]), \
                mock.patch("facerig.animacion_maya.leer", lambda lista: {"C_x_CTRL.pose": cara["pose"]}), \
                mock.patch("facerig.animacion_maya.defectos", lambda lista: {"C_x_CTRL.pose": "reposo"}), \
                mock.patch("facerig.animacion_maya.poner", lambda valores: cara.update(pose=valores["C_x_CTRL.pose"])):
            try:
                hecho = rig_maya.rehacer_de_los_pesos("cab", mapa, "guias")
            except Exception as error:  # noqa: BLE001
                hecho = error
        return hecho, ll, cara, rellenadas, tabla

    def test_rehacer_en_reposo_y_vuelve_a_la_pose(self):
        hecho, ll, cara, rellenadas, tabla = self._rehacer()
        self.assertEqual(hecho, {"accesorios": ["|pelo"], "arco": 120, "formas": ["pegar_labios_1"],
                                 "rendijas": ["rendija_sup_L", "rendija_inf_L"]})
        self.assertEqual(ll.nombres(), ["deshacer_abre", "refrescar", "arco", "formas", "escribir", "escribir",
                                        "posar", "posar", "posar", "rellenar", "cierres", "formas_acc",
                                        "deshacer_cierra"])
        # todo con la cara en reposo (las rendijas, sin ellas) y después, la pose de antes
        self.assertEqual({x[2]["pose"] for x in ll.lista if "pose" in x[2]}, {"reposo"})
        self.assertEqual(cara["pose"], "sonrisa")
        self.assertEqual([x[1] for x in ll.lista if x[0] == "escribir"],
                         [("rendija_sup_L", [], []), ("rendija_inf_L", [], [])])
        self.assertIs(ll.lista[1][1][1], tabla)  # los accesorios, con los pesos que se acaban de leer
        self.assertEqual(ll.lista[3][1], ("cab", "mapa", tabla))
        self.assertEqual(rellenadas, [("mapa", "guias", {"sup": ["P", "S"], "inf": ["P", "I"]},
                                       ["rendija_sup_L", "rendija_inf_L"])])
        # el tope del cierre, con el ojo cerrado como queda con las rendijas nuevas (como en autocomprobar)
        self.assertEqual([x[1] for x in ll.lista if x[0] == "cierres"], [("mapa", "guias", "cab")])

    def test_rehacer_si_falla_deja_la_pose_y_cierra_el_bloque(self):
        error = RuntimeError("pose")
        hecho, ll, cara, _, _ = self._rehacer(falla=error)
        self.assertIs(hecho, error)
        self.assertEqual(cara["pose"], "sonrisa")
        self.assertEqual(ll.nombres()[-1], "deshacer_cierra")

    def test_rehacer_sin_mapa_ni_skin(self):
        hecho, ll, _, rellenadas, _ = self._rehacer(mapa=None)
        self.assertEqual(hecho["rendijas"], [])
        self.assertEqual(rellenadas, [])
        self.assertNotIn("posar", ll.nombres())
        ll = _Llamadas()
        with mock.patch.object(rig_maya, "cmds", _CmdsUndo(ll, existe=False)):
            self.assertEqual(rig_maya.rehacer_de_los_pesos("cab", "mapa", "guias"),
                             {"accesorios": [], "arco": 0, "formas": [], "rendijas": []})
        self.assertEqual(ll.lista, [])

    def test_mismos_pesos(self):
        self.assertTrue(rig_maya._mismos_pesos({"a": [1.0, 0.0]}, {"a": [1.0, 0.0], "b": [0.0, 0.0]}))
        self.assertTrue(rig_maya._mismos_pesos({"a": [1.0]}, {"a": [1.0 - 1e-8]}))
        self.assertFalse(rig_maya._mismos_pesos({"a": [1.0]}, {"a": [0.999]}))
        self.assertFalse(rig_maya._mismos_pesos({"a": [1.0, 0.0]}, {"a": [1.0, 0.0], "b": [0.0, 0.1]}))

    def test_refrescar_accesorios(self):
        puntos = {"cab": [(0.0, 0.0, 0.0), (0.0, 10.0, 0.0)], "|pelo": [(0.0, 9.0, 0.0)],
                  "|pestanas": [(1.0, 5.0, 1.0)], "|suelto": [(0.0, 1.0, 0.0)]}
        nuevos = {"|pelo": {"C_cabeza_jnt": [1.0]},
                  "|pestanas": {"C_cabeza_jnt": [0.4], "L_parpadoSup_jnt": [0.5], "L_parpadoInf_jnt": [0.1]}}
        actuales = {"|pelo": {"C_cabeza_jnt": [1.0 - 1e-8]},
                    "|pestanas": {"C_cabeza_jnt": [0.5], "L_parpadoSup_jnt": [0.5]}}
        skins = {"|pelo": "frn_pelo_skin", "|pestanas": "frn_pestanas_skin"}  # el suelto no tiene skin de FaceRig
        tabla = {"C_cabeza_jnt": [1.0, 1.0], "L_parpadoSup_jnt": [0.0, 0.0]}
        calculados, ll = [], _Llamadas()

        def pesos_accesorio(t_, cabeza, tabla_, influencias, puntos_, alto, medidos=None):
            calculados.append((t_, cabeza, tabla_, influencias, puntos_, alto))
            return nuevos[t_]

        with mock.patch.object(rig_maya, "cmds", _CmdsUndo(ll)), \
                mock.patch.object(rig_maya.malla_maya, "es_malla", lambda m: True), \
                mock.patch.object(rig_maya.malla_maya, "puntos_base", lambda m, espacio=None: puntos[m]), \
                mock.patch.object(rig_maya.escena, "leer", lambda: {}), \
                mock.patch.object(rig_maya, "_accesorios_unidos", lambda datos: ["|pelo", "|pestanas", "|suelto"]), \
                mock.patch.object(rig_maya, "_skin_propio", skins.get), \
                mock.patch.object(rig_maya, "_pesos_accesorio", pesos_accesorio), \
                mock.patch.object(rig_maya, "leer_pesos", lambda skin, malla: actuales[malla]), \
                mock.patch.object(rig_maya, "_anadir_influencia", ll("anadir")), \
                mock.patch.object(rig_maya, "poner_pesos", ll("poner")), \
                mock.patch.object(rig_maya, "formas_accesorios", ll("formas")):
            cambiados = rig_maya.refrescar_accesorios("cab", tabla)
        self.assertEqual(cambiados, ["|pestanas"])  # el pelo sigue igual y el suelto no es de FaceRig
        self.assertEqual(ll.lista[:2], [("anadir", ("frn_pestanas_skin", "L_parpadoInf_jnt"), {}),
                                        ("poner", ("frn_pestanas_skin", "|pestanas", nuevos["|pestanas"]), {})])
        # y las formas de la cabeza, otra vez en los dos (aunque no cambien sus pesos)
        self.assertEqual([x[1][:2] for x in ll.lista[2:]], [("cab", ["|pelo", "|pestanas"])])
        # como al construir: con los puntos en reposo, todas las influencias de la cabeza y el alto de la cabeza
        self.assertEqual([x[0] for x in calculados], ["|pelo", "|pestanas"])
        self.assertEqual(calculados[1][1:], ("cab", tabla, list(tabla), puntos["|pestanas"], (0.0, 10.0)))

    def test_accesorios_unidos_sin_las_piezas_renombradas(self):
        # después de construir se han renombrado el ojo y los dientes (los datos guardados aún tienen los nombres de
        # antes) y se ha quitado el otro ojo de las piezas: sus skins (frn_*) no son los de un accesorio
        skins = {"frn_pelo_skin": (["peloShape"], ["C_cabeza_jnt", "L_parpadoSup_jnt"]),
                 "frn_ojo_L_skin": (["ojo_izqShape"], ["L_ojo_jnt"]),
                 "frn_ojo_R_skin": (["ojo_RShape"], ["R_ojo_jnt"]),
                 "frn_dientes_skin": (["dientes_arribaShape"], ["C_cabeza_jnt"]),
                 "frn_lengua_skin": (["lenguaShape"], ["C_lengua_01_jnt", "C_lengua_02_jnt"]),
                 "frn_barba_skin": (["barbaShape"], ["C_cabeza_jnt", "C_mandibula_jnt"])}
        hoy = {"ojo_L": "ojo_izq", "dientes_sup": "dientes_arriba"}
        guardados = {"mallas": {"cabeza": "cab", "ojo_L": "ojo_L", "dientes_sup": "dientes", "lengua": "lengua"},
                     "partes": {}}
        resueltos = []

        class _Cmds(object):
            def ls(self, patron, type=None, long=False):
                if long:
                    return ["|" + patron]
                assert (patron, type) == ("frn_*", "skinCluster")
                return sorted(skins)

            def skinCluster(self, skin, query=False, geometry=False, influence=False):
                return skins[skin][0] if geometry else skins[skin][1]

            def attributeQuery(self, atributo, node=None, exists=False):
                return False  # un rig de antes: ningún skin lleva la marca de los accesorios

        def resolver(datos):
            resueltos.append(datos)
            datos["mallas"] = {k: hoy.get(k, v) for k, v in datos["mallas"].items()}
            return datos

        with mock.patch.object(rig_maya, "cmds", _Cmds()), \
                mock.patch.object(rig_maya.malla_maya, "transform_de", lambda forma: forma[:-len("Shape")]), \
                mock.patch("facerig.deteccion_maya.resolver", resolver), \
                mock.patch("facerig.deteccion_maya.no_accesorios",
                           lambda datos: {"|" + n for n in datos["mallas"].values()}):
            unidos = rig_maya._accesorios_unidos(guardados)
        self.assertEqual(sorted(unidos), ["|barba", "|pelo"])
        # con los nombres de hoy, sin cambiar los datos que le pasan
        self.assertEqual(len(resueltos), 1)
        self.assertIsNot(resueltos[0], guardados)
        self.assertEqual(guardados["mallas"]["ojo_L"], "ojo_L")

    def test_formas_de_los_pesos_con_los_dientes_renombrados(self):
        # los dientes se han renombrado después de construir: los correctivos de la mandíbula se rehacen con ellos
        guardados = {"mallas": {"cabeza": "cab", "dientes_sup": "dientes", "dientes_inf": ""}, "partes": {},
                     "formas": {}}
        vistos = []

        def resolver(datos):
            datos["mallas"] = dict(datos["mallas"], dientes_sup="dientes_renombrados")
            return datos

        def dientes(mallas, cabeza, D):
            vistos.append(("dientes", mallas["dientes_sup"]))
            return "los dientes" if mallas["dientes_sup"] == "dientes_renombrados" else None

        def generar(n, puntos, pos, normales, med, con_dientes, en_zonas):
            vistos.append((n, con_dientes))
            return [0], [(0.0, 0.0, 0.0)]

        with mock.patch.object(formas_maya, "existe", lambda bs=None: True), \
                mock.patch.object(formas_maya, "alias", lambda bs=None: {"mandibula_atras_corr": 0}), \
                mock.patch.object(formas_maya, "de_los_pesos", lambda presentes, estados=None: list(presentes)), \
                mock.patch.object(formas_maya, "guias_del_rig", lambda datos: {"C_menton": (0.0, 0.0, 0.0)}), \
                mock.patch.object(formas_maya, "medidas_del_rig", lambda datos, pos: {"D": 1.0}), \
                mock.patch.object(formas_maya.escena, "leer", lambda: json.loads(json.dumps(guardados))), \
                mock.patch("facerig.deteccion_maya.resolver", resolver), \
                mock.patch.object(formas_maya.malla_maya, "puntos_base", lambda cabeza: []), \
                mock.patch.object(formas_maya.malla_maya, "normales_base", lambda cabeza: []), \
                mock.patch.object(formas_maya.zonas, "Lados", lambda *a: None), \
                mock.patch.object(formas_maya.formas, "Zonas", lambda *a: None), \
                mock.patch.object(formas_maya, "dientes", dientes), \
                mock.patch.object(formas_maya.formas, "generar", generar), \
                mock.patch.object(formas_maya, "leer", lambda n, bs=None: ([0], [(0.0, 0.0, 0.0)])):
            self.assertEqual(formas_maya.rehacer_de_pesos("cab", None, {}), [])
            self.assertEqual(vistos, [("dientes", "dientes_renombrados"), ("mandibula_atras_corr", "los dientes")])
            # con los datos que le dan, esos
            del vistos[:]
            formas_maya.rehacer_de_pesos("cab", None, {}, guardados)
            self.assertEqual(vistos, [("dientes", "dientes"), ("mandibula_atras_corr", None)])

    def test_anadir_influencia_unida_como_en_la_cabeza(self):
        class _Cmds(object):
            def __init__(self):
                self.hecho = []

            def skinCluster(self, skin, edit=False, addInfluence=None, weight=None):
                self.hecho.append(("anadir", skin, addInfluence, weight))

            def listConnections(self, plug, **kwargs):
                assert plug == "C_mandibula_jnt.worldMatrix[0]", plug
                return ["facerig_skin.matrix[7]", "frn_pelo_skin.matrix[2]", "frn_pelo_skin.otra[3]"]

            def getAttr(self, plug):
                self.hecho.append(("lee", plug))
                return [2.0] * 16

            def setAttr(self, plug, valor, type=None):
                self.hecho.append(("pone", plug, valor, type))

        cmds_ = _Cmds()
        with mock.patch.object(rig_maya, "cmds", cmds_):
            rig_maya._anadir_influencia("frn_pelo_skin", "C_mandibula_jnt")
        # sin peso y unida en la postura en que lo está en el skin de la cabeza (da igual la pose de la cara)
        self.assertEqual(cmds_.hecho, [("anadir", "frn_pelo_skin", "C_mandibula_jnt", 0.0),
                                       ("lee", "facerig_skin.bindPreMatrix[7]"),
                                       ("pone", "frn_pelo_skin.bindPreMatrix[2]", [2.0] * 16, "matrix")])

    def test_espejar_rehace(self):
        # por las parejas de espejo de la malla en reposo (con todas exactas, sin copySkinWeights) y desde R: el
        # vértice de la izquierda toma los de su pareja con las influencias cambiadas de lado
        ll = _Llamadas()
        puntos = [(1.0, 0.0, 0.0), (-1.0, 0.0, 0.0), (0.0, 1.0, 0.0)]
        tabla = {"C_cabeza_jnt": [0.2, 0.6, 1.0], "L_parpado_sup_jnt": [0.8, 0.0, 0.0],
                 "R_parpado_sup_jnt": [0.0, 0.4, 0.0]}
        with mock.patch.object(api.cmds, "objExists", lambda n: True, create=True), \
                mock.patch.object(api.cmds, "copySkinWeights", ll("copySkinWeights"), create=True), \
                mock.patch.object(api.Controlador, "_cabeza", lambda self: "cab"), \
                mock.patch.object(api.Controlador, "_boca_comprobada", lambda self: None), \
                mock.patch.object(api.rig_maya, "leer_pesos", lambda skin, malla: tabla), \
                mock.patch.object(api.malla_maya, "puntos_base", lambda m: puntos), \
                mock.patch.object(api.rig_maya, "poner_pesos", ll("poner")), \
                mock.patch.object(api.Controlador, "_rehacer_de_los_pesos", ll("rehacer")):
            r = self.c.espejar_pesos("R")
        self.assertEqual(ll.nombres(), ["poner", "rehacer"])
        self.assertEqual(ll.lista[0][1][2], {"C_cabeza_jnt": [0.6, 0.6, 1.0], "L_parpado_sup_jnt": [0.4, 0.0, 0.0],
                                            "R_parpado_sup_jnt": [0.0, 0.4, 0.0]})
        self.assertEqual(r, {"vertices": 1, "sin_pareja": 0, "boca": [None, None], "boca_peor": False})

    def test_rehacer_con_las_guias_del_rig(self):
        ll = _Llamadas()
        estado = {"construido": True}
        with mock.patch.object(api.Controlador, "construido", lambda self: estado["construido"]), \
                mock.patch.object(api.cmds, "objExists", lambda n: True, create=True), \
                mock.patch.object(api.Controlador, "datos", lambda self: {"mallas": {"cabeza": "cab"}}), \
                mock.patch.object(api.Controlador, "_cabeza", lambda self: "cab"), \
                mock.patch.object(api.Controlador, "_guias_del_rig", lambda self, d, lengua, orejas=False: "guias"), \
                mock.patch.object(api.rig_maya, "mapa_cabeza", lambda mallas, cabeza: "mapa"), \
                mock.patch.object(api.rig_maya, "rehacer_de_los_pesos", ll("rehacer", {"arco": 3})):
            self.assertEqual(self.c._rehacer_de_los_pesos(), {"arco": 3})
            estado["construido"] = False
            self.assertIsNone(self.c._rehacer_de_los_pesos())
        self.assertEqual(ll.lista, [("rehacer", ("cab", "mapa", "guias"), {})])

    def test_restablecer_comprueba_como_al_construir(self):
        ll = _Llamadas()

        class _Lados(object):
            mapa = "mapa"

        with mock.patch.object(api.cmds, "objExists", lambda n: True, create=True), \
                mock.patch.object(api.Controlador, "datos", lambda self: {"modulos": [], "mallas": {}}), \
                mock.patch.object(api.Controlador, "_cabeza", lambda self: "cab"), \
                mock.patch.object(api.Controlador, "influencias", lambda self: [api.pesos.CABEZA]), \
                mock.patch.object(api.Controlador, "_guias_del_rig", lambda self, d, lengua, orejas=False: {}), \
                mock.patch.object(api.rig_maya.controles, "puntos_retoque", lambda pos: []), \
                mock.patch.object(api.malla_maya, "puntos_base", lambda m: [(0.0, 0.0, 0.0)]), \
                mock.patch.object(api.formas_maya, "medidas_del_rig", lambda datos, pos: {}), \
                mock.patch.object(api.rig_maya, "zonas_cabeza", lambda *a: _Lados()), \
                mock.patch.object(api.rig_maya.pesos, "calcular", lambda *a, **k: {api.pesos.CABEZA: [1.0]}), \
                mock.patch.object(api.rig_maya, "poner_pesos", ll("poner")), \
                mock.patch.object(api.rig_maya, "arco_con_los_pesos", ll("arco")), \
                mock.patch.object(api.formas_maya, "rehacer_de_pesos", ll("formas")), \
                mock.patch.object(api.Controlador, "_comprobar_al_construir", ll("comprobar", True)):
            self.c.restablecer_pesos()
        # «Comprobar y corregir» rehace las formas, la rendija y los accesorios con los pesos nuevos
        self.assertEqual(ll.nombres(), ["poner", "arco", "comprobar"])
        self.assertEqual(ll.lista[1][2], {"activar": True})


class _CmdsPintar(object):
    """Lo de ``maya.cmds`` del scriptJob que espera a que se deje de pintar."""

    def __init__(self, batch=False):
        self.batch = batch
        self.trabajos = {}
        self.diferidos = []
        self.avisos = []
        self.herramienta = "artAttrSkinContext"

    def about(self, batch=False):
        return self.batch

    def scriptJob(self, event=None, killWithScene=False, exists=None, kill=None, force=False):
        if event is not None:
            assert event[0] == "ToolChanged" and killWithScene
            n = len(self.trabajos) + 100
            self.trabajos[n] = event[1]
            return n
        if exists is not None:
            return exists in self.trabajos
        assert force
        del self.trabajos[kill]

    def currentCtx(self):
        return self.herramienta

    def evalDeferred(self, funcion):
        self.diferidos.append(funcion)

    def warning(self, texto):
        self.avisos.append(texto)

    def cambiar(self, herramienta):
        """Cambia de herramienta: Maya llama a los scriptJobs y después a lo diferido."""
        self.herramienta = herramienta
        for f in list(self.trabajos.values()):
            f()
        diferidos, self.diferidos = self.diferidos, []
        for f in diferidos:
            f()


class AlDejarDePintar(unittest.TestCase):
    """Lo pintado se rehace (arco, rendija, accesorios, formas de los pesos) al dejar la herramienta de pintar."""

    def setUp(self):
        self.c, carpeta = _controlador()
        self.addCleanup(shutil.rmtree, carpeta, True)

    def test_al_cambiar_de_herramienta(self):
        cmds_ = _CmdsPintar()
        ll = _Llamadas()
        with mock.patch.object(api, "cmds", cmds_), \
                mock.patch.object(api.Controlador, "_rehacer_de_los_pesos", ll("rehacer")):
            self.c._al_dejar_de_pintar("artAttrSkinContext")
            self.c._al_dejar_de_pintar("artAttrSkinContext")  # otra influencia: uno solo
            self.assertEqual(len(cmds_.trabajos), 1)
            cmds_.cambiar("artAttrSkinContext")  # sigue pintando
            self.assertEqual(ll.nombres(), [])
            cmds_.cambiar("selectSuperContext")
            self.assertEqual(ll.nombres(), ["rehacer"])
            self.assertEqual(cmds_.trabajos, {})  # se quita solo, después
            cmds_.cambiar("moveSuperContext")
            self.assertEqual(ll.nombres(), ["rehacer"])
            # al volver a pintar, otra vez
            self.c._al_dejar_de_pintar("artAttrSkinContext")
            cmds_.cambiar("selectSuperContext")
            self.assertEqual(ll.nombres(), ["rehacer", "rehacer"])

    def test_si_falla_avisa_sin_romper(self):
        cmds_ = _CmdsPintar()
        with mock.patch.object(api, "cmds", cmds_), \
                mock.patch.object(api.Controlador, "_rehacer_de_los_pesos",
                                  mock.Mock(side_effect=RuntimeError("sin skin"))):
            self.c._al_dejar_de_pintar("artAttrSkinContext")
            cmds_.cambiar("selectSuperContext")
        self.assertEqual(cmds_.avisos, ["FaceRig: " + t("aviso_rehacer_pesos", error="sin skin")])
        self.assertEqual(cmds_.trabajos, {})

    def test_sin_interfaz_nada(self):
        cmds_ = _CmdsPintar(batch=True)
        with mock.patch.object(api, "cmds", cmds_):
            self.c._al_dejar_de_pintar("artAttrSkinContext")
        self.assertEqual(cmds_.trabajos, {})

    def test_pintar_lo_pone(self):
        cmds_ = _CmdsPintar()
        cmds_.objExists = lambda n: True
        cmds_.select = lambda *a, **k: None
        evaluado = []
        with mock.patch.object(api, "cmds", cmds_), \
                mock.patch.object(api, "mel", mock.Mock(eval=evaluado.append)), \
                mock.patch.object(api.Controlador, "_cabeza", lambda self: "cab"):
            self.c.pintar_pesos("L_parpadoSup_jnt")
        self.assertEqual(evaluado, ["ArtPaintSkinWeightsTool",
                                    'artSkinSelectInfluence("artAttrSkinPaintCtx", "L_parpadoSup_jnt")'])
        self.assertEqual(len(cmds_.trabajos), 1)


class Estirar(unittest.TestCase):
    """El squash de «estirar» empieza suave en su base: el cuello y el pelo que la cruzan no se doblan en ella."""

    def test_empieza_suave(self):
        cmds_ = mock.MagicMock()
        cmds_.objExists.return_value = True
        cmds_.ls.side_effect = lambda x, long=False: [x]
        cmds_.nonLinear.return_value = ["frn_estirar", "frn_estirarHandle"]
        pos = {"C_menton": (0.0, 1.0, 0.0), "L_ojo": (1.0, 3.0, 1.0)}
        with mock.patch.object(rig_maya, "cmds", cmds_), \
                mock.patch.object(rig_maya, "_nodo", lambda tipo, nombre: "frn_" + nombre), \
                mock.patch.object(rig_maya.malla_maya, "es_malla", lambda n: True), \
                mock.patch.object(rig_maya.malla_maya, "transform_de", lambda n: "|" + n):
            hecho = rig_maya._estirar({"cabeza": "cab"}, "C_cabeza_jnt", pos, {"D": 1.0, "y_arriba": 5.0},
                                      accesorios=["pelo"])
        self.assertEqual(hecho, "frn_estirar")
        self.assertEqual(cmds_.nonLinear.call_args[0][0], ["|cab", "|pelo"])
        puestos = {c[0][0]: c[0][1] for c in cmds_.setAttr.call_args_list}
        self.assertEqual((puestos["frn_estirar.lowBound"], puestos["frn_estirar.highBound"],
                          puestos["frn_estirar.startSmoothness"]), (0.0, 1.0, 1.0))


if __name__ == "__main__":
    unittest.main()
