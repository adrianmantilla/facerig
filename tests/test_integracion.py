"""Lo que une las partes de FaceRig, sin Maya (o con lo de Maya hecho a mano): la boca del mapa a la altura de los
dientes y una sola lista de caras de piel, la plantilla de las escenas de antes, las formas que FaceRig rehace solo
(ni se exportan ni se importan), las que salen de los pesos (se rehacen como al construir), restablecer una forma
con las guías y las normales de construir, volver a guías y reconstruir con las guías de construir (comprobando el
rig), auditar con el rig hecho sin cambiar la boca con la que se hizo y los avisos de «Reconocer piezas»."""

import contextlib
import json
import os
import shutil
import tempfile
import unittest
from unittest import mock

import cara_malla
import sintetica
from facerig import api, deteccion, escena, formas, formas_maya, pesos, plantillas, reparar, rig_maya, zonas
from facerig.ajustes import Ajustes
from facerig.i18n import t

OJOS = cara_malla.ojos()


def _media(puntos, cara, eje):
    return sum(puntos[v][eje] for v in cara) / len(cara)


def _con_desgarro(boca, y=6.0, media=0.5, alto=0.15):
    """Cara de ``cara_malla`` con un agujero en el centro, a la altura del mentón (lejos de los dientes)."""
    m = cara_malla.cara(boca=boca)
    P = m.puntos
    m.quitar_caras([f for f, c in enumerate(m.caras)
                    if abs(_media(P, c, 0)) < media and abs(_media(P, c, 1) - y) < alto])
    return m


class MapaConDientes(unittest.TestCase):
    """``zonas.Mapa`` reconoce la boca como al revisar la cabeza: el borde a la altura de los dientes."""

    def test_un_desgarro_lejos_de_los_dientes_no_es_la_boca(self):
        m = _con_desgarro("cerrada")
        sin = zonas.Mapa(m, OJOS)
        self.assertAlmostEqual(sin.media_boca(), 0.5)  # sin los dientes, el desgarro del mentón hace de boca
        self.assertLess(max(m.puntos[v][1] for v in sin.boca[0] + sin.boca[1]), 6.5)
        con = zonas.Mapa(m, OJOS, cara_malla.Y_BOCA)
        self.assertIsNone(con.boca)  # con ellos no hay boca: las zonas salen de las guías
        lados = zonas.Lados(m.puntos, cara_malla.guias(), plantillas.medidas(cara_malla.guias()), con)
        self.assertFalse(lados.con_boca())

    def test_con_la_boca_abierta_es_la_de_los_dientes(self):
        m = _con_desgarro("abierta")
        mapa = zonas.Mapa(m, OJOS, cara_malla.Y_BOCA)
        ys = [m.puntos[v][1] for v in mapa.boca[0] + mapa.boca[1]]
        self.assertLess(abs(min(ys) - cara_malla.Y_BOCA), 0.3)
        self.assertLess(abs(max(ys) - cara_malla.Y_BOCA), 0.3)
        self.assertAlmostEqual(mapa.media_boca(), 2.5)

    def test_una_sola_lista_de_caras_de_piel(self):
        # con el saco de la boca sin etiquetar (de la propia malla) hay piel que no se ve de frente: ``tapados``
        # la busca con las mismas caras de piel que usan los párpados (``caras_piel``)
        m = cara_malla.cara()
        _, ciclos, ind = reparar.reconocer(m, OJOS)
        reparar.saco_boca(m, ciclos[ind["boca"]], cara_malla.OJO[1] - cara_malla.Y_BOCA)
        m.etiquetas = [None] * len(m.caras)
        mapa = zonas.Mapa(m, OJOS)
        self.assertFalse(hasattr(mapa, "_caras_piel"))
        self.assertEqual(mapa.caras_piel, [c for f, c in enumerate(m.caras) if m.piel(f)])
        caja = (-3.0, 3.0, cara_malla.Y_BOCA - 1.5, cara_malla.Y_BOCA + 1.5)
        self.assertTrue(mapa.tapados(caja, 0.05))
        mapa.caras_piel = []
        self.assertEqual(mapa.tapados(caja, 0.05), set())


class _CmdsDatos(object):
    """Lo de ``maya.cmds`` que usa ``escena``: el nodo de datos con su texto."""

    def __init__(self, guardado=None):
        self.texto = None if guardado is None else json.dumps(guardado)

    def objExists(self, nodo):
        return self.texto is not None

    def getAttr(self, plug):
        return self.texto

    def createNode(self, tipo, name=None):
        self.texto = ""
        return name

    def addAttr(self, *args, **kwargs):
        pass

    def setAttr(self, plug, valor, type=None):
        self.texto = valor


class EscenasDeAntes(unittest.TestCase):
    """Escenas guardadas antes de ``plantilla_elegida``: la cartoon (solo se ponía a mano) cuenta como elegida; la
    realista (la de siempre, también en cabezas cartoon) va en «Automático»."""

    def _leer(self, guardado):
        with mock.patch.object(escena, "cmds", _CmdsDatos(guardado)):
            return escena.leer()

    def test_la_cartoon_guardada_cuenta_como_elegida_y_la_realista_no(self):
        for plantilla, elegida in (("realista", False), ("cartoon", True)):
            datos = self._leer({"plantilla": plantilla, "guias": {"C_cuello": [0, 1, 2]}})
            self.assertEqual(datos["plantilla"], plantilla)
            self.assertEqual(datos["plantilla_elegida"], elegida)

    def test_las_de_ahora_se_quedan_como_estan(self):
        self.assertFalse(self._leer({"plantilla": "realista", "plantilla_elegida": False})["plantilla_elegida"])
        self.assertTrue(self._leer({"plantilla": "cartoon", "plantilla_elegida": True})["plantilla_elegida"])
        self.assertFalse(self._leer(None)["plantilla_elegida"])          # sin nodo de datos
        self.assertFalse(self._leer({})["plantilla_elegida"])            # nodo vacío
        self.assertFalse(self._leer({"paso": 1})["plantilla_elegida"])   # sin plantilla guardada

    def _colocar(self, guardado, sugerencia=None):
        """``colocar_guias`` en una escena con esos datos, con una cabeza que sugiere claramente ``sugerencia``
        (cartoon si no se da)."""
        cmds_ = _CmdsDatos(guardado)
        pos = sintetica.guias()
        sugerencia = sugerencia or {"plantilla": "cartoon", "r_D": 0.3, "abertura_D": 0.5, "dudosa": False}
        carpeta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, carpeta, True)
        c = api.Controlador(Ajustes(carpeta))
        with mock.patch.object(escena, "cmds", cmds_), \
                mock.patch.object(api.deteccion_maya, "resolver", lambda d: d), \
                mock.patch.object(api.guias_maya, "rasgos", lambda mallas: {}), \
                mock.patch.object(api.guias_maya, "estimar", lambda mallas, plantilla, medidos=None: (pos, None)), \
                mock.patch.object(api.guias_maya, "sugerencia", lambda medidos, p: dict(sugerencia)), \
                mock.patch.object(api.guias_maya, "crear", lambda *a, **k: None), \
                mock.patch.object(api.guias_maya, "mostrar_zona", lambda *a, **k: None), \
                mock.patch.object(api.Controlador, "_cabeza", lambda self: "cabeza"), \
                mock.patch.object(api.Controlador, "construido", lambda self: False), \
                mock.patch.object(api.Controlador, "_encuadrar_guias", lambda self: None):
            c.colocar_guias()
            return escena.leer()

    def test_colocar_guias_no_cambia_sola_la_plantilla_de_antes(self):
        # la cartoon de antes se queda aunque la cabeza sugiera otra
        sugerencia = {"plantilla": "realista", "r_D": 0.1, "abertura_D": 0.2, "dudosa": False}
        datos = self._colocar({"plantilla": "cartoon", "mallas": {"cabeza": "cabeza"}}, sugerencia)
        self.assertEqual(datos["plantilla"], "cartoon")
        self.assertTrue(datos["plantilla_elegida"])
        self.assertEqual(datos["sugerencia"]["plantilla"], "realista")  # se sigue enseñando en el panel
        # la realista de antes y una escena de ahora sin plantilla elegida toman la sugerida (con su módulo)
        for guardado in ({"plantilla": "realista"}, {"plantilla": "realista", "plantilla_elegida": False}):
            datos = self._colocar(dict(guardado, mallas={"cabeza": "cabeza"}))
            self.assertEqual(datos["plantilla"], "cartoon")
            self.assertFalse(datos["plantilla_elegida"])
            self.assertIn("cartoon", datos["modulos"])


class FormasAutomaticas(unittest.TestCase):
    """Las formas que FaceRig rehace solo no son del usuario: ni se exportan ni se importan."""

    AUTOMATICAS = ([formas.nombre_pegar(b) for b in range(1, formas.N_PEGAR + 1)]
                   + [rig_maya._RENDIJA.format(cual, lado) for lado in "LR" for cual in ("sup", "inf")]
                   + [rig_maya._TAMANO_OJO.format(lado) for lado in "LR"])

    def test_cuales_son(self):
        for n in self.AUTOMATICAS:
            self.assertTrue(formas_maya.automatica(n), n)
        for n in formas.lista(cerrar_labios=True):  # las que se esculpen (las del panel)
            self.assertFalse(formas_maya.automatica(n), n)

    def test_exportar_e_importar(self):
        carpeta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, carpeta, True)
        ruta = os.path.join(carpeta, "formas.json")
        suyas = ["sonrisa_L", "boca_cerrada_corr", "cerrar_labios"]
        todas = {n: ([1, 2], [(0.1, 0.0, 0.0), (0.0, 0.2, 0.0)]) for n in suyas + self.AUTOMATICAS}
        with mock.patch.object(formas_maya, "leer_todas", lambda bs=None: todas):
            self.assertEqual(formas_maya.exportar(ruta, 10), len(suyas))
        with open(ruta, encoding="utf-8") as f:
            self.assertEqual(sorted(json.load(f)["formas"]), sorted(suyas))
        # un archivo de antes con las automáticas: solo se cargan las del usuario
        with open(ruta, "w", encoding="utf-8") as f:
            json.dump({"facerig_formas": 1, "vertices": 10,
                       "formas": {n: {"i": [1], "d": [[0.0, 0.3, 0.0]]} for n in todas}}, f)
        escritas = []
        with mock.patch.object(formas_maya, "alias", lambda bs=None: {n: i for i, n in enumerate(todas)}), \
                mock.patch.object(formas_maya, "escribir", lambda n, i, d, bs=None: escritas.append(n)):
            cargadas = formas_maya.importar(ruta, 10)
        self.assertEqual(sorted(cargadas), sorted(suyas))
        self.assertEqual(sorted(escritas), sorted(suyas))


class FormasDeLosPesos(unittest.TestCase):
    """Las formas que salen de los pesos (labios pegajosos, correctivos de la mandíbula) se rehacen como al
    construir cuando los pesos cambian."""

    def setUp(self):
        self.pts = sintetica.puntos()
        self.pos = sintetica.guias()
        self.datos = {"guias": {k: list(v) for k, v in self.pos.items()}, "boca": "entreabierta", "hueco": 0.2,
                      "formas": {"boca_abierta_corr": "esculpida"}}
        self.med = formas_maya.medidas_del_rig(self.datos, self.pos)
        self.lados = zonas.Lados(self.pts, self.pos, self.med)
        self.tabla = pesos.calcular(self.pts, self.pos, lados=self.lados)

    def test_cuales(self):
        presentes = formas.lista(cerrar_labios=True) + [formas.nombre_pegar(b) for b in (1, 2, 3, 4)] + \
            ["rendija_sup_L", "tamano_ojo_R"]
        # los correctivos de la mandíbula atrás y de lado también salen de lo que sigue a la mandíbula
        mandibula = ["mandibula_atras_corr", "mandibula_atras_cerrada_corr", "mandibula_lado_corr_L",
                     "mandibula_lado_corr_R", "mandibula_lado_labios_corr_L", "mandibula_lado_labios_corr_R"]
        self.assertEqual(sorted(formas_maya.de_los_pesos(presentes)),
                         sorted(["boca_abierta_corr", "boca_abierta_reac", "boca_cerrada_corr", "pegar_labios_1",
                                 "pegar_labios_2", "pegar_labios_3", "pegar_labios_4"] + mandibula))
        # lo esculpido, importado o en espejo se respeta
        estados = {"boca_cerrada_corr": "esculpida", "boca_abierta_corr": "importada"}
        self.assertEqual(sorted(formas_maya.de_los_pesos(presentes, estados)),
                         sorted(["boca_abierta_reac"] + ["pegar_labios_{}".format(b) for b in (1, 2, 3, 4)] +
                                mandibula))
        for n in formas_maya.de_los_pesos(formas.lista(cerrar_labios=True)):
            # correctivos de la mandíbula: ``formas.generar`` no les aparta los dientes (los de atrás y de lado los
            # usan a su manera: ``formas_maya.rehacer_de_pesos`` les da los de construir)
            self.assertEqual(formas.buscar(n)[0].modulo, "mandibula", n)

    def test_los_pesos_cambian_lo_que_sale_de_ellos(self):
        # el labio de abajo pasa entero a la mandíbula (como ``autocomprobar.corregir_pesos``)
        y_boca, D = self.med["y_boca"], self.med["D"]
        labio = [i for i, p in enumerate(self.pts)
                 if 0.0 < y_boca - p[1] < 0.15 * D and abs(p[0]) < self.med["ancho_boca"] and p[2] > 0.0]
        self.assertTrue(any(0.0 < self.tabla[pesos.MANDIBULA][i] < 1.0 for i in labio))  # seguía a medias
        otra = {k: list(v) for k, v in self.tabla.items()}
        for i in labio:
            for k in otra:
                otra[k][i] = 1.0 if k == pesos.MANDIBULA else 0.0
        cambian = [n for n in ["boca_cerrada_corr"] + [formas.nombre_pegar(b) for b in range(1, formas.N_PEGAR + 1)]
                   if not formas_maya._iguales(self._hacer(n, self.tabla), self._hacer(n, otra))]
        self.assertIn("boca_cerrada_corr", cambian)
        self.assertTrue([n for n in cambian if n.startswith("pegar_labios_")])  # las franjas de lo que ha cambiado

    def _hacer(self, n, tabla):
        en_zonas = formas.Zonas(self.lados, tabla)
        if n.startswith("pegar_labios_"):
            return formas.pegar_labios(self.pts, self.pos, self.med, int(n[-1]), zonas=en_zonas)
        return formas.generar(n, self.pts, self.pos, sintetica.normales(self.pts), self.med, None, en_zonas)

    def test_rehacer_como_al_construir(self):
        presentes = {n: i for i, n in enumerate(["sonrisa_L", "boca_cerrada_corr", "boca_abierta_corr",
                                                 "pegar_labios_1", "pegar_labios_2"])}
        guardadas = {n: ([], []) for n in presentes}
        guardadas["pegar_labios_2"] = self._hacer("pegar_labios_2", self.tabla)  # esta no ha cambiado
        escritas = {}

        def escribir(n, i, d, bs=None):
            escritas[n] = (list(i), list(d))

        with mock.patch.object(formas_maya, "existe", lambda bs=None: True), \
                mock.patch.object(formas_maya, "alias", lambda bs=None: dict(presentes)), \
                mock.patch.object(formas_maya, "leer", lambda n, bs=None: guardadas[n]), \
                mock.patch.object(formas_maya, "escribir", escribir), \
                mock.patch.object(formas_maya.malla_maya, "puntos_base", lambda cabeza: self.pts), \
                mock.patch.object(formas_maya.malla_maya, "normales_base", lambda cabeza: sintetica.normales(self.pts)):
            hechas = formas_maya.rehacer_de_pesos("cabeza", None, self.tabla, self.datos)
            # sin las guías del rig no se rehace nada (con otras saldrían otras formas)
            self.assertEqual(formas_maya.rehacer_de_pesos("cabeza", None, self.tabla, {"formas": {}}), [])
        self.assertEqual(sorted(hechas), ["boca_cerrada_corr", "pegar_labios_1"])  # la esculpida no se toca
        self.assertEqual(sorted(escritas), sorted(hechas))
        for n in hechas:
            i, d = self._hacer(n, self.tabla)
            self.assertEqual(escritas[n][0], list(i))
            self.assertEqual(escritas[n][1], list(d))
        self.assertGreater(self.med["hueco"], 0.0)  # con el hueco de la boca, como al construir


class _Llamadas(object):
    """Funciones de mentira que apuntan ``(nombre, args, kwargs)`` en orden."""

    def __init__(self):
        self.lista = []

    def __call__(self, nombre, devuelve=None):
        def f(*args, **kwargs):
            self.lista.append((nombre, args, kwargs))
            return devuelve
        return f


class Reconstruir(unittest.TestCase):
    """Reconstruir quita el rig guardando pesos y formas, devuelve las guías a donde estaban al construir,
    construye y se comprueba (como al construir)."""

    def setUp(self):
        carpeta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, carpeta, True)
        self.c = api.Controlador(Ajustes(carpeta))
        self.guias = {k: tuple(v) for k, v in sintetica.guias().items()}
        self.datos = {"guias": {k: list(v) for k, v in self.guias.items()}, "modulos": ["mandibula"]}

    def _reconstruir(self, construido, metodo="reconstruir"):
        ll = _Llamadas()
        datos = self.datos
        estado = {"construido": construido}

        def desmontar(*args, **kwargs):
            ll.lista.append(("desmontar", args, kwargs))
            estado["construido"] = False

        with mock.patch.object(api.Controlador, "construido", lambda self: estado["construido"]), \
                mock.patch.object(api.Controlador, "datos", lambda self: dict(datos)), \
                mock.patch.object(api.Controlador, "_cabeza", lambda self: "cab"), \
                mock.patch.object(api.Controlador, "_soltar_vistas", lambda self: None), \
                mock.patch.object(api.Controlador, "_nombres_al_dia", lambda self: None), \
                mock.patch.object(api.Controlador, "guardar_guias_en_escena", ll("guardar_guias")), \
                mock.patch.object(api.Controlador, "comprobar_rig", ll("comprobar_rig")), \
                mock.patch.object(api.guias_maya, "existen", lambda: True), \
                mock.patch.object(api.rig_maya, "desmontar", desmontar), \
                mock.patch.object(api.rig_maya, "restos", lambda: []), \
                mock.patch.object(api.rig_maya, "leer_respaldo", lambda: None), \
                mock.patch.object(api.rig_maya, "construir", ll("construir", {"joints": 3})), \
                mock.patch.object(api, "_devolver_guias", ll("devolver_guias")):
            hecho = getattr(self.c, metodo)()
        return hecho, ll.lista

    def test_volver_a_guias(self):
        # al quitar el rig, las guías vuelven a donde estaban al construir (la piel deformada las arrastra: con la
        # boca abierta, la del labio de abajo baja hacia la barbilla), y construir después hace el mismo rig
        _, llamadas = self._reconstruir(True, "volver_a_guias")
        self.assertEqual([x[0] for x in llamadas], ["desmontar", "devolver_guias"])
        self.assertEqual(llamadas[0][2], {"conservar": True, "formas_de_antes": False})
        self.assertEqual(llamadas[1][1], (self.guias,))
        # sin todas las guías guardadas (escenas de antes), se quedan como estén; sin el rig, no hace nada
        self.datos = {"guias": {"C_cuello": [0.0, 1.0, 2.0]}, "modulos": ["mandibula"]}
        self.assertEqual([x[0] for x in self._reconstruir(True, "volver_a_guias")[1]], ["desmontar"])
        self.assertEqual(self._reconstruir(False, "volver_a_guias")[1], [])

    def test_con_el_rig_hecho(self):
        hecho, llamadas = self._reconstruir(True)
        self.assertEqual(hecho, {"joints": 3})
        self.assertEqual([x[0] for x in llamadas],
                         ["desmontar", "devolver_guias", "guardar_guias", "construir", "comprobar_rig"])
        self.assertEqual(llamadas[0][2], {"conservar": True, "formas_de_antes": False})   # guarda pesos y formas
        self.assertEqual(llamadas[1][1], (self.guias,))          # las guías con las que se hizo
        self.assertEqual(llamadas[3][2], {"respaldo": None})  # con lo que se guardó al quitarlo
        self.assertEqual(llamadas[4][2], {"corregir": True})    # y se comprueba como al construir

    def test_sin_rig(self):
        # después de «Volver a guías»: con las guías como estén y lo que se guardó al quitar el rig
        _, llamadas = self._reconstruir(False)
        self.assertEqual([x[0] for x in llamadas], ["guardar_guias", "construir", "comprobar_rig"])
        self.assertEqual(llamadas[1][2], {"respaldo": None})


class RevisarConElRig(unittest.TestCase):
    """«Auditar» con el rig hecho no cambia la boca ni el hueco con los que se hizo el rig, aunque la malla que mide
    no los dé (si no, «Reconstruir» lo haría sin cerrar_labios, y restablecer una forma no daría la de construir)."""

    def _revisar(self, construido, guardado):
        escritos = []
        info = {"es_malla": True, "bordes": {"boca": {"hueco": 0.0}}}  # los labios se tocan en la cara deformada
        carpeta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, carpeta, True)
        c = api.Controlador(Ajustes(carpeta))
        with mock.patch.object(api.Controlador, "datos", lambda self: json.loads(json.dumps(guardado))), \
                mock.patch.object(api.Controlador, "construido", lambda self: construido), \
                mock.patch.object(api.Controlador, "_datos_viejos", lambda self, d: {}), \
                mock.patch.object(api.Controlador, "_ojos", lambda self, m: {}), \
                mock.patch.object(api.Controlador, "_auditoria", lambda self, m: {}), \
                mock.patch.object(api.Controlador, "_cara_como_se_modelo", lambda self: contextlib.nullcontext()), \
                mock.patch.object(api.malla_maya, "es_malla", lambda m: True), \
                mock.patch.object(api.malla_maya, "y_dientes", lambda *a, **k: None), \
                mock.patch.object(api.malla_maya, "datos", lambda *a, **k: dict(info)), \
                mock.patch.object(api.malla_maya, "historial_de_modelado", lambda m: []), \
                mock.patch.object(api.reparar_maya, "interior", lambda *a, **k: {}), \
                mock.patch.object(api.comprobaciones, "revisar", lambda i: []), \
                mock.patch.object(api.escena, "escribir", escritos.append):
            c.revisar()
        return escritos[-1]

    def test_con_el_rig_se_queda_el_hueco_de_construir(self):
        guardado = {"mallas": {"cabeza": "cabeza"}, "boca": "entreabierta", "hueco": 1.2}
        datos = self._revisar(True, guardado)
        self.assertEqual((datos["boca"], datos["hueco"]), ("entreabierta", 1.2))
        datos = self._revisar(False, guardado)  # sin el rig, la malla es la de verdad
        self.assertEqual((datos["boca"], datos["hueco"]), ("entreabierta", 0.0))


class RestablecerForma(unittest.TestCase):
    """Restablecer una forma la hace como al construir: con las guías guardadas al construir (las de la escena se
    mueven con la piel) y las normales de la cara en reposo."""

    def test_con_las_guias_y_las_normales_de_construir(self):
        pts = sintetica.puntos()
        guias = {k: tuple(v) for k, v in sintetica.guias().items()}
        movidas = dict(guias, C_labio_inf=(0.0, guias["C_labio_inf"][1] - 1.0, guias["C_labio_inf"][2]))
        normales = sintetica.normales(pts)
        datos = {"guias": {k: list(v) for k, v in guias.items()}, "modulos": ["mandibula", "boca"],
                 "boca": "entreabierta", "hueco": 0.25, "mallas": {}}
        generadas, escritas = [], []

        def generar(nombre, puntos, pos, normales_, med, dientes, zonas_):
            generadas.append((nombre, pos, normales_, med))
            return [0], [(0.0, 0.1, 0.0)]

        carpeta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, carpeta, True)
        c = api.Controlador(Ajustes(carpeta))
        with mock.patch.object(api.Controlador, "datos", lambda self: datos), \
                mock.patch.object(api.Controlador, "_cabeza", lambda self: "cabeza"), \
                mock.patch.object(api.Controlador, "_marcar", lambda self, n, e: escritas.append((n, e))), \
                mock.patch.object(api.guias_maya, "leer", lambda *a, **k: dict(movidas)), \
                mock.patch.object(api.malla_maya, "puntos_base", lambda cabeza: pts), \
                mock.patch.object(api.malla_maya, "normales_base", lambda cabeza: normales), \
                mock.patch.object(api.rig_maya, "dientes_para_formas", lambda *a: None), \
                mock.patch.object(api.rig_maya, "zonas_cabeza", lambda m, cab, p, pos, med: zonas.Lados(p, pos, med)), \
                mock.patch.object(api.cmds, "objExists", lambda n: False, create=True), \
                mock.patch.object(api.formas, "generar", generar), \
                mock.patch.object(api.formas_maya, "escribir", lambda n, i, d, bs=None: escritas.append(n)):
            c.restablecer_forma("sonrisa_L")
        nombre, pos, normales_, med = generadas[0]
        self.assertEqual(nombre, "sonrisa_L")
        self.assertEqual(pos["C_labio_inf"], guias["C_labio_inf"])  # no la que ha arrastrado la piel
        self.assertIs(normales_, normales)
        self.assertEqual(med["hueco"], 0.25)
        self.assertEqual(escritas, ["sonrisa_L", ("sonrisa_L", "partida")])
        # sin guías guardadas (escenas de antes), las de la escena
        datos["guias"] = {}
        with mock.patch.object(api.guias_maya, "leer", lambda *a, **k: dict(movidas)):
            self.assertEqual(c._guias_del_rig(datos, False)["C_labio_inf"], movidas["C_labio_inf"])


class AvisosPiezas(unittest.TestCase):
    """Los avisos de «Reconocer piezas» salen en el panel, junto a las piezas reconocidas."""

    def test_asignada_a_mano_y_pieza_vaciada(self):
        reconocidas = {"cabeza": "|CARA", "dientes_inf": "|grp|DIENTES_B", "lengua": "|grp|MALLA_X"}
        previas = {"cabeza": "|CARA", "dientes_inf": "|grp|MALLA_X"}
        final, _, avisos = deteccion.combinar(reconocidas, previas, a_mano=["dientes_inf"])
        self.assertIsNone(final["lengua"])  # su malla es la de los dientes de abajo, asignada a mano
        textos = api.avisos_deteccion(reconocidas, final, avisos)
        self.assertEqual(textos, [
            t("aviso_pieza_a_mano", pieza=t("pieza_dientes_inf"), nombre="MALLA_X", otra="DIENTES_B"),
            t("aviso_pieza_vaciada", pieza=t("pieza_lengua"), nombre="MALLA_X", otra=t("pieza_dientes_inf"))])
        self.assertIn(t("pieza_lengua"), textos[1])

    def test_sin_avisos(self):
        # las dos arcadas en una malla: los dientes de arriba y los de abajo la comparten sin vaciarse
        reconocidas = {"cabeza": "|CARA", "dientes_sup": "|DIENTES", "dientes_inf": "|DIENTES"}
        final, _, avisos = deteccion.combinar(reconocidas, {"dientes_sup": "|DIENTES"}, a_mano=["dientes_sup"])
        self.assertEqual(api.avisos_deteccion(reconocidas, final, avisos), [])
        final, _, avisos = deteccion.combinar(reconocidas, {})
        self.assertEqual(api.avisos_deteccion(reconocidas, final, avisos), [])

    def test_si_reconocer_falla_no_quedan_los_de_antes(self):
        # el panel sencillo los lee después de «Reconocer piezas» aunque haya fallado
        carpeta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, carpeta, True)
        c = api.Controlador(Ajustes(carpeta))
        c._avisos_piezas = ["de otra escena"]

        def falla(*args, **kwargs):
            raise RuntimeError("falla")

        datos = {"mallas": {}, "a_mano": [], "modulos": []}
        with mock.patch.object(api.cmds, "ls", lambda *a, **k: [], create=True), \
                mock.patch.object(api.Controlador, "datos", lambda self: datos), \
                mock.patch.object(api.deteccion_maya, "sigue", lambda *a, **k: None), \
                mock.patch.object(api.deteccion_maya, "reconocer", falla):
            self.assertRaises(RuntimeError, c.detectar)
        self.assertEqual(c.avisos_piezas(), [])


class AvisosEnElPanel(unittest.TestCase):
    def setUp(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6 import QtWidgets
        self.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        from falsos import ControladorFalso
        from facerig.panel import PanelFaceRig
        self.carpeta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.carpeta, True)
        self.ajustes = Ajustes(self.carpeta)
        self.c = ControladorFalso(self.ajustes, os.path.join(self.carpeta, "poses.json"))
        self.c._avisos_piezas = ["Lengua: se queda vacía (prueba)."]
        self.Panel = PanelFaceRig

    def _panel(self, modo):
        self.ajustes["modo"] = modo
        p = self.Panel(self.c)
        p._pregunta = lambda *a, **k: True
        self.addCleanup(p.deleteLater)
        self.addCleanup(p.close)
        self.addCleanup(p.cerrar)
        return p

    def test_en_reconocer_piezas(self):
        from PySide6 import QtWidgets
        p = self._panel("avanzado")
        p.ir_a(0)
        boton = [b for b in p.findChildren(QtWidgets.QPushButton) if b.text() == t("reconocer_piezas")][0]
        boton.click()
        self.assertIn(t("reconocidas", n=3, piezas=", ".join(t("pieza_" + k) for k in ("cabeza", "ojo_L", "ojo_R"))),
                      p.mensaje.text())
        self.assertIn("Lengua: se queda vacía (prueba).", p.mensaje.text())
        self.c._avisos_piezas = []
        boton.click()
        self.assertNotIn("se queda vacía", p.mensaje.text())

    def test_en_preparar_cabeza(self):
        from PySide6 import QtWidgets
        p = self._panel("sencillo")
        p.boton_preparar.click()
        textos = [e.text() for e in p.findChildren(QtWidgets.QLabel)]
        fila = [x for x in textos if "se queda vacía (prueba)" in x]
        self.assertEqual(fila, ["!  Lengua: se queda vacía (prueba)."])
        piezas = [i for i, x in enumerate(textos) if x.startswith("✓  " + t("n_estado_piezas", piezas="")[:6])]
        self.assertTrue(piezas)


if __name__ == "__main__":
    unittest.main()
