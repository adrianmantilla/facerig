"""Controles de la cara: dónde van, cómo son, qué mueven. No depende de Maya.

Cada control cuelga de un grupo de desfase (``_OFS``) colocado en su sitio y escalado a la
«unidad» del control, así que sus canales trabajan siempre en el rango -1..1 sea cual sea
el tamaño de la cabeza. Los controles del lado derecho no se escalan en negativo: «hacia
fuera» es +X en el izquierdo y -X en el derecho.

``CONDUCTORES`` dice qué canales de qué controles mueven cada blendshape. El peso de cada
forma sale de la suma de sus conductores (``peso_forma``): recortada a 0..1 si tiene uno; si
tiene varios, pasa de 1 sin esquina hasta 1 + ``SATURACION``.
"""

from collections import namedtuple

from facerig import nombres

TX, TY, TZ = "translateX", "translateY", "translateZ"
RX, RY, RZ = "rotateX", "rotateY", "rotateZ"

ZONAS = ("cabeza", "mandibula", "ojos", "cejas", "boca", "mejillas", "lengua", "orejas")

# Visemas y fruncidos que van como atributos del control de la boca
ATRIBUTOS_BOCA = ("fruncir_O", "fruncir_U", "vis_A", "vis_E", "vis_O", "vis_M", "vis_F", "labios_apretar")

# Colores RGB por lado (costumbre de Maya: izquierda azul, derecha rojo, centro amarillo). Intensos y algo
# oscuros para que se lean sobre la piel gris clara del visor.
COLORES = {"L": (0.12, 0.45, 0.92), "R": (0.9, 0.2, 0.17), "C": (0.88, 0.6, 0.0)}

# Grosor de línea (px) de los controles grandes y de los de detalle
GROSOR = {"principal": 2.5, "detalle": 1.5}

# Controles de detalle: más finos y se ocultan con el atributo «detalle» del control de la cabeza
DETALLE = ("ceja_int", "ceja_med", "ceja_ext", "labio_sup", "labio_inf", "nariz", "punta_nariz", "boca", "aleta", "menton",
           "cuello")

# Capa de retoque: controles pequeños que mueven un joint cada uno, encima de las formas.
# (sitio, lados, zona, va con): sitio es la guía o el tramo del labio.
RETOQUE = (("labio_sup", ("C", "L", "R"), "boca", "cabeza"),
           ("labio_inf", ("C", "L", "R"), "boca", "mandibula"),
           ("comisura", ("L", "R"), "boca", "medio"),
           ("ceja_int", ("L", "R"), "cejas", "cabeza"),
           ("ceja_med", ("L", "R"), "cejas", "cabeza"),
           ("ceja_ext", ("L", "R"), "cejas", "cabeza"))
UNIDAD_RETOQUE = 0.06        # en D: lo que mueve un control de retoque a 1
RADIO_RETOQUE = {"labio_sup": 0.16, "labio_inf": 0.16, "comisura": 0.16, "ceja_int": 0.2, "ceja_med": 0.2,
                 "ceja_ext": 0.2}

# Párpados y mirada: los párpados siguen al ojo cuando mira arriba o abajo (``seguimiento`` en su control, esto de
# partida). El giro del ojo pasa antes por una curva que va igual que él hasta unos 15° y se satura en
# MIRADA_TOPE (con el ojo girado MIRADA_ENTRADA o más), como en los rigs de Face Robot (±0,5 de deformación a ±30°,
# con la mayor pendiente cerca de 0°). Al mirar de lado, los dos párpados se cierran algo (MIRADA_LADO grados por
# grado de giro, por el dial «auto_mirada» de la cabeza)
SEGUIMIENTO = 0.4
MIRADA_ENTRADA = 45.0
MIRADA_TOPE = 32.0
MIRADA_LADO = 0.12
# la curva de la mirada (grados del ojo → grados que siguen los párpados), por tramos: de 0 a 15°, igual; a 30°, 27°
MIRADA_CURVA = ((0.0, 0.0), (15.0, 15.0), (30.0, 27.0), (MIRADA_ENTRADA, MIRADA_TOPE))


def mirada_curva(grados):
    """Lo que siguen los párpados (antes de ``seguimiento``) con el ojo girado ``grados`` hacia arriba o abajo:
    ``MIRADA_CURVA`` (simétrica) en línea entre sus puntos, y el tope de ahí en adelante."""
    g = abs(grados)
    signo = 1.0 if grados >= 0.0 else -1.0
    puntos = MIRADA_CURVA
    if g >= puntos[-1][0]:
        return signo * puntos[-1][1]
    for (x0, y0), (x1, y1) in zip(puntos, puntos[1:]):
        if g <= x1:
            return signo * (y0 + (y1 - y0) * (g - x0) / (x1 - x0))
    return signo * puntos[-1][1]


GIRO_BOCA = 30.0              # grados de rotateZ del control de toda la boca para girarla del todo
GIRO_CEJA = 30.0              # grados de rotateZ del control de la ceja para inclinarla del todo

# Canales con forma hacia un solo lado (rangos del control izquierdo; el derecho, en X, al revés: rango_del_lado).
# Hacia el otro no hay forma (la ceja hacia fuera, la comisura hacia dentro): con el rango
# entero, la mitad del recorrido no movía nada (ni 0,01 D) y el animador arrastraba el control sin ver nada.
CEJA_TX = (-1.0, 0.0)         # solo juntar (hacia dentro): ceja_juntar
COMISURA_TX = (0.0, 1.0)      # solo hacia fuera: estirar
MEJILLA_TZ = (-1.0, 1.0)      # hacia fuera, hinchar; hacia dentro, chupar el carrillo

ANGULO_MANDIBULA = 25.0       # grados con el control a -1
CIERRE_MANDIBULA = 0.2        # lo que el control de la mandíbula sube por encima del reposo (cerrar más, apretar)
AVANCE_APERTURA = 0.3         # en D: al abrir, la mandíbula también se adelanta (el cóndilo resbala)
ANGULO_LATERAL = 10.0
ADELANTE_MANDIBULA = 0.12     # en D

# Lengua: cadena de cuatro controles (de la raíz hacia la punta) orientados a lo largo de la lengua: rotateX sube
# (negativo) y baja la punta, rotateY la lleva de lado y rotateZ la gira sobre sí misma. Topes de los controles, en
# grados: con los cuatro en el tope, la punta sigue dentro de la boca (hacia arriba, hasta detrás de los dientes de
# arriba: abierta a medias, arriba y de lado, con 12 se metía 0,03-0,05 D en ellos; hacia abajo, poco: la lengua ya
# descansa en el suelo de la boca, pero con menos de 5 el control de la punta movía menos de 0,01 D). Hacia abajo y de
# lado, cada control solo tiene lo que le toca de ellos (ver giro_lengua)
GIRO_LENGUA = {RX: (-10.0, 5.0), RY: (-10.0, 10.0), RZ: (-12.0, 12.0)}
# De la raíz a la punta, lo que cada control tiene del tope hacia abajo (rotateX positivo) y de lado. Lo de atrás no
# baja ni va de lado; lo de delante se dobla. Bajando y llevando de lado toda la lengua desde la raíz, su parte de atrás
# se metía en la carne: hacia abajo, en el suelo de la boca (con la boca abierta, 0,04-0,07 D); de lado, por los lados
# de la lengua, en el saco (con la boca abierta, 0,02-0,05 D; así, 0,007-0,019 D, y la punta va de lado 0,12-0,16 D)
LENGUA_ABAJO = (0.0, 0.0, 1.0, 1.0)
LENGUA_LADO = (0.0, 0.4, 1.0, 1.0)
# Dónde van los joints con control, de la raíz (0) a la punta (1): uno en cada cuarto, y en la punta uno más sin
# control (al que apunta el último). Con el cuarto en la punta misma, su control la giraba sobre sí misma y casi no
# movía nada (de 0,010 a 0,026 D en su tope); así dobla el último cuarto de la lengua
LENGUA_TRAMOS = (0.0, 0.25, 0.5, 0.75)
# Al abrir la boca, lo que gira la parte de atrás de la lengua de lo que gira la mandíbula, y alrededor de dónde (de
# la raíz, 0, a la punta, 1; es uno de LENGUA_TRAMOS): girando toda, su parte de atrás subía hacia el paladar y la
# lengua llenaba la boca vista de frente; alrededor de la punta, la de atrás bajaba al suelo de la boca y se metía en
# él (O4). Lo de delante de ese punto sigue a la mandíbula del todo: la punta se queda detrás de los dientes de abajo,
# como en reposo (si girara a medias con la de atrás, abierta del todo quedaba 0,02 D por delante del filo de los
# incisivos de abajo y 0,04 D por encima: parecía que iba a lamer)
LENGUA_SIGUE = 0.5
LENGUA_GIRA_EN = 0.5


# Labios pegajosos: atributos del control de la boca (cuánto se pegan y a qué apertura se despega el centro)
PEGAJOSOS = (("pegajosos", 0.0, 1.0, 0.0), ("despegar", 0.1, 1.0, 0.5))


def con_labios_pegajosos(modulos):
    return all(m in modulos for m in ("labios_pegajosos", "boca", "mandibula"))


def en_piel(d):
    """¿Este control va pegado a la piel? (los de la cara; no la cabeza, la mirada, la lengua ni las orejas)"""
    return (d["sigue"] in ("cabeza", "medio", "mandibula") and d["zona"] not in ("cabeza", "lengua", "orejas")
            and not d["nombre"].endswith("mirada_CTRL"))


def es_retoque(nombre):
    return "_retoque_" in nombre


def nombre_retoque(lado, sitio):
    return nombres.control(lado, "retoque_" + sitio)


def joint_retoque(lado, sitio):
    return nombres.joint(lado, "retoque_" + sitio)


def puntos_retoque(pos, modulos=None):
    """``[(lado, sitio, posición, zona, va_con)]`` de la capa de retoque (con ``modulos``, solo los de las
    zonas que lleva el rig)."""
    salida = []
    for sitio, lados, zona, con in RETOQUE:
        if modulos is not None and (zona not in modulos or (con == "mandibula" and "mandibula" not in modulos)):
            continue
        for lado in lados:
            if sitio in ("labio_sup", "labio_inf") and lado != "C":
                a, b = pos["C_" + sitio], pos[nombres.con_lado(lado, "comisura")]
                p = tuple(a[k] + 0.55 * (b[k] - a[k]) for k in range(3))
            else:
                p = pos[nombres.con_lado(lado, sitio)]
            salida.append((lado, sitio, p, zona, con))
    return salida


def es_detalle(nombre):
    """¿Control fino (se dibuja más fino y se oculta con «detalle»)?"""
    base = nombre[2:] if nombre[:2] in ("L_", "R_", "C_") else nombre
    if base.endswith("_CTRL"):
        base = base[:-5]
    return base in DETALLE


def flechas(d):
    """Hacia dónde se mueve un control, para dibujar sus flechas. Los de detalle, los ojos, la cabeza y la
    lengua no llevan (su forma ya lo dice). «z» (un punto en el centro) solo en los redondos."""
    sin_flechas = ((d["zona"] in ("cabeza", "lengua", "ojos", "orejas") and not d["nombre"].endswith("estirar_CTRL"))
                   or d["nombre"] == "C_boca_entera_CTRL")  # la cápsula alrededor de la boca ya lo dice
    if d["detalle"] or sin_flechas:
        return []
    salida = []
    for canal, eje in ((TX, "x"), (TY, "y")):
        if canal in d["canales"]:
            mn, mx = d["canales"][canal]
            if mx > 0.5:
                salida.append("+" + eje)
            if mn < -0.5:
                salida.append("-" + eje)
    if TZ in d["canales"] and d["canales"][TZ][1] > 0.5 and d["tipo"] == "circulo":
        salida.append("z")
    return salida


def _desplazado(p, d, D):
    return (p[0] + d[0] * D, p[1] + d[1] * D, p[2] + d[2] * D)


def giro_lengua(i):
    """Canales y topes del control ``i`` de la lengua (0, el de la raíz): los de GIRO_LENGUA, hacia abajo y de lado
    solo lo que le toca (LENGUA_ABAJO, LENGUA_LADO). El que no va de lado no tiene ese canal."""
    k = min(i, len(LENGUA_LADO) - 1)
    canales = {RX: (GIRO_LENGUA[RX][0], GIRO_LENGUA[RX][1] * LENGUA_ABAJO[k]), RZ: GIRO_LENGUA[RZ]}
    if LENGUA_LADO[k] > 0.0:
        canales[RY] = (GIRO_LENGUA[RY][0] * LENGUA_LADO[k], GIRO_LENGUA[RY][1] * LENGUA_LADO[k])
    return canales


def rango_del_lado(rango, lado, canal):
    """Rango de ``canal`` en el control del ``lado`` a partir del del izquierdo: en X, el derecho va al revés
    (los controles de la derecha no se escalan en negativo: ver ``poses.en_espejo``)."""
    if canal == TX and nombres.SIGNO.get(lado, 1.0) < 0.0:
        return (-rango[1], -rango[0])
    return rango


def definir(pos, med, modulos, cerrar_labios=False, n_lengua=4):
    """Lista de controles para un rig. Cada uno es un diccionario con:

    nombre, lado, zona, tipo (forma de la curva), posicion (mundo), unidad (escala del _OFS),
    tamano (ancho, alto en unidades de mundo), sigue (cabeza | mandibula | medio | mirada | None),
    canales {canal: (min, max)}, atributos [(nombre, min, max, defecto)], detalle (bool: control fino),
    flechas (hacia dónde se mueve, para dibujarlo: "+x", "-x", "+y", "-y", "z"), padre (control del que
    cuelga en una cadena, o None) y retoque (bool: capa de retoque).

    ``med`` puede traer ``y_arriba`` (lo más alto de la cabeza) para el control de estirar.
    """
    D = med["D"]
    u = 0.12 * D
    salida = []

    def nuevo(nombre, lado, zona, tipo, posicion, tamano, sigue="cabeza", unidad=u, canales=None, atributos=(),
              padre=None):
        d = {"nombre": nombre, "lado": lado, "zona": zona, "tipo": tipo, "posicion": posicion,
             "tamano": tamano, "sigue": sigue, "unidad": unidad, "canales": dict(canales or {}),
             "atributos": list(atributos), "detalle": es_detalle(nombre) or es_retoque(nombre), "padre": padre,
             "retoque": es_retoque(nombre)}
        d["flechas"] = flechas(d)
        salida.append(d)

    def por_lados(base, zona, tipo, guia, desplazar, tamano, canales=None, **kw):
        """Los dos controles de ``base``; ``canales``, los del izquierdo (en el derecho, X al revés)."""
        for lado in nombres.LADOS:
            p = pos[nombres.con_lado(lado, guia)]
            d = (desplazar[0] * nombres.SIGNO[lado], desplazar[1], desplazar[2])
            propios = {canal: rango_del_lado(r, lado, canal) for canal, r in (canales or {}).items()}
            nuevo(nombres.control(lado, base), lado, zona, tipo, _desplazado(p, d, D), tamano, canales=propios, **kw)

    cuello = pos["C_cuello"]
    nuevo("C_cabeza_CTRL", "C", "cabeza", "circulo_y", cuello, (1.6 * D, 1.6 * D), sigue=None, unidad=1.0)
    cartoon = "cartoon" in modulos
    if cartoon:  # estirar y aplastar toda la cabeza
        arriba = med.get("y_arriba", pos["L_ojo"][1] + 2.2 * D)
        nuevo("C_estirar_CTRL", "C", "cabeza", "circulo", (0.0, arriba + 0.35 * D, pos["L_ojo"][2] - 0.5 * D),
              (0.3 * D, 0.3 * D), canales={TY: (-1.0, 1.0)})

    if "mandibula" in modulos:
        nuevo("C_mandibula_CTRL", "C", "mandibula", "arco_u", _desplazado(pos["C_menton"], (0, 0.03, 0.18), D),
              (0.7 * D, 0.25 * D), unidad=0.25 * D,
              canales={TY: (-1.0, CIERRE_MANDIBULA), TX: (-1.0, 1.0), TZ: (-1.0, 1.0)})
        nuevo("C_menton_CTRL", "C", "mandibula", "pildora_v", _desplazado(pos["C_menton"], (0, -0.06, 0.1), D),
              (0.07 * D, 0.11 * D), sigue="mandibula", canales={TY: (-1.0, 1.0)})
        for lado in nombres.LADOS:
            m = pos["C_menton"]
            p = (m[0] + 0.32 * D * nombres.SIGNO[lado], m[1] - 0.6 * D, m[2] - 0.25 * D)
            nuevo(nombres.control(lado, "cuello"), lado, "mandibula", "pildora_v", p, (0.07 * D, 0.13 * D),
                  canales={TY: (-1.0, 0.0)})

    if "ojos" in modulos:
        ojo = pos["L_ojo"]
        delante = ojo[2] + 2.5 * D
        nuevo("C_mirada_CTRL", "C", "ojos", "capsula", (0.0, ojo[1], delante),
              (2.0 * ojo[0] + 2.6 * med["radio_ojo"], 2.6 * med["radio_ojo"]), unidad=1.0,
              atributos=[("sigue_cabeza", 0.0, 1.0, 1.0)])
        extra = [("pupila", -1.0, 1.0, 0.0), ("tamano_ojo", 0.5, 1.8, 1.0)] if cartoon else []
        for lado in nombres.LADOS:
            o = pos[nombres.con_lado(lado, "ojo")]
            nuevo(nombres.control(lado, "mirada"), lado, "ojos", "diana", (o[0], o[1], delante),
                  (1.2 * med["radio_ojo"], 1.2 * med["radio_ojo"]), sigue="mirada", unidad=1.0, atributos=extra)
        por_lados("parpado", "ojos", "arco", "parpado_sup", (0.0, 0.05, 0.1), (0.35 * D, 0.1 * D),
                  canales={TY: (-1.0, 1.0)},
                  atributos=[("parpadeo", 0.0, 1.0, 0.0), ("altura_cierre", 0.0, 1.0, 0.3),
                             ("seguimiento", 0.0, 1.0, SEGUIMIENTO), ("apretar", 0.0, 1.0, 0.0)])
        por_lados("parpado_inf", "ojos", "arco_u", "parpado_inf", (0.0, -0.05, 0.1), (0.3 * D, 0.08 * D),
                  canales={TY: (-1.0, 1.0)})

    if "cejas" in modulos:
        # girarla (rotateZ) la inclina: la punta de fuera sube y la de dentro baja, o al revés
        por_lados("ceja", "cejas", "ceja", "ceja_med", (0.0, 0.16, 0.12), (0.55 * D, 0.14 * D),
                  canales={TY: (-1.0, 1.0), TX: CEJA_TX, RZ: (-GIRO_CEJA, GIRO_CEJA)})
        for sub in ("ceja_int", "ceja_med", "ceja_ext"):
            por_lados(sub, "cejas", "pildora_v", sub, (0.0, 0.0, 0.08), (0.09 * D, 0.09 * D),
                      canales={TY: (-1.0, 1.0)})

    if "boca" in modulos:
        por_lados("comisura", "boca", "circulo", "comisura", (0.03, 0.0, 0.1), (0.11 * D, 0.11 * D), sigue="medio",
                  canales={TX: COMISURA_TX, TY: (-1.0, 1.0), TZ: (-1.0, 1.0)})
        nuevo("C_labio_sup_CTRL", "C", "boca", "labio_sup", _desplazado(pos["C_labio_sup"], (0, 0.04, 0.12), D),
              (0.22 * D, 0.06 * D), canales={TY: (-1.0, 1.0), TZ: (-1.0, 1.0)})
        nuevo("C_labio_inf_CTRL", "C", "boca", "arco_u", _desplazado(pos["C_labio_inf"], (0, -0.04, 0.12), D),
              (0.22 * D, 0.06 * D), sigue="mandibula", canales={TY: (-1.0, 1.0), TZ: (-1.0, 1.0)})
        for lado in nombres.LADOS:  # tramos de los labios, entre el centro y la comisura
            com = pos[nombres.con_lado(lado, "comisura")]
            for labio, dy, tipo, sigue in (("labio_sup", 0.03, "arco", "cabeza"),
                                           ("labio_inf", -0.03, "arco_u", "mandibula")):
                c = pos["C_" + labio]
                p = tuple(c[k] + 0.55 * (com[k] - c[k]) for k in range(3))
                nuevo(nombres.control(lado, labio), lado, "boca", tipo, _desplazado(p, (0, dy, 0.12), D),
                      (0.12 * D, 0.045 * D), sigue=sigue, canales={TY: (-1.0, 1.0)})
        # toda la boca: a un lado, arriba y abajo, y girada (rotateZ)
        nuevo("C_boca_entera_CTRL", "C", "boca", "capsula", (0.0, med["y_boca"], med["z_boca"] + 0.22 * D),
              (med["ancho_boca"] * 1.4 + 0.1 * D, 0.55 * D), sigue="medio", unidad=0.12 * D,
              canales={TX: (-1.0, 1.0), TY: (-1.0, 1.0), RZ: (-GIRO_BOCA, GIRO_BOCA)})
        atributos = [(a, 0.0, 1.0, 0.0) for a in ATRIBUTOS_BOCA]
        if cerrar_labios:
            atributos.append(("cerrar_labios", 0.0, 1.0, 1.0))
        if con_labios_pegajosos(modulos):
            atributos.extend(PEGAJOSOS)
        # Solo lleva atributos: va al mentón, delante, para no tapar los labios
        menton = pos["C_menton"]
        y = pos["C_labio_inf"][1] + 0.42 * (menton[1] - pos["C_labio_inf"][1])
        nuevo("C_boca_CTRL", "C", "boca", "rombo_rayas", (0.0, y, med["z_boca"] + 0.3 * D),
              (0.1 * D, 0.1 * D), sigue="medio", atributos=atributos)

    if "mejillas" in modulos:
        por_lados("mejilla", "mejillas", "circulo", "mejilla", (0.03, 0.0, 0.1), (0.14 * D, 0.14 * D),
                  canales={TY: (-1.0, 1.0), TZ: MEJILLA_TZ})
        nuevo("C_nariz_CTRL", "C", "mejillas", "triangulo", _desplazado(pos["C_nariz"], (0, -0.05, 0.12), D),
              (0.09 * D, 0.075 * D), canales={TY: (0.0, 1.0), TX: (-1.0, 1.0)})
        # la punta de la nariz (con el tabique): arriba, abajo y de lado
        nuevo("C_punta_nariz_CTRL", "C", "mejillas", "circulo", _desplazado(pos["C_nariz"], (0, 0.03, 0.08), D),
              (0.05 * D, 0.05 * D), canales={TX: (-1.0, 1.0), TY: (-1.0, 1.0)})
        por_lados("aleta", "mejillas", "circulo", "aleta", (0.04, 0.0, 0.08), (0.06 * D, 0.06 * D),
                  canales={TX: (-1.0, 1.0)})

    if "lengua" in modulos:
        for i in range(n_lengua):
            nuevo("C_lengua{:02d}_CTRL".format(i + 1), "C", "lengua", "circulo_z", None,
                  (0.35 * D * (1.0 - 0.15 * i), 0.2 * D * (1.0 - 0.15 * i)), sigue="lengua", unidad=1.0,
                  canales=giro_lengua(i))

    if "orejas" in modulos and "L_oreja" in pos:
        for lado in nombres.LADOS:
            raiz, punta = pos[nombres.con_lado(lado, "oreja")], pos[nombres.con_lado(lado, "oreja_punta")]
            largo = max(sum((punta[k] - raiz[k]) ** 2 for k in range(3)) ** 0.5, 0.2 * D)
            medio = tuple((raiz[k] + punta[k]) / 2.0 for k in range(3))
            base = nombres.control(lado, "oreja")
            nuevo(base, lado, "orejas", "circulo_x", raiz, (0.55 * largo, 0.55 * largo), unidad=1.0)
            nuevo(nombres.control(lado, "oreja_punta"), lado, "orejas", "circulo_x", medio,
                  (0.4 * largo, 0.4 * largo), unidad=1.0, padre=base)

    if "retoque" in modulos:
        for lado, sitio, p, zona, con in puntos_retoque(pos, modulos):
            nuevo(nombre_retoque(lado, sitio), lado, zona, "circulo", _desplazado(p, (0, 0, 0.04), D),
                  (0.05 * D, 0.05 * D), sigue=con, unidad=UNIDAD_RETOQUE * D,
                  canales={TX: (-1.0, 1.0), TY: (-1.0, 1.0), TZ: (-1.0, 1.0)})
    return salida


# formas con varios conductores: con dos controles a la vez la forma sigue subiendo un poco (hasta 1 + esto), cada
# vez menos, en lugar de pararse en seco al llegar a 1. Con 0,25 las cejas de O2 se doblaban (8 caras del revés con
# las cejas arriba del todo); con 0,1, 2
SATURACION = 0.1


def peso_forma(suma, n=1):
    """Peso de una forma cuyos ``n`` conductores suman ``suma``. Con uno, la suma recortada a 0..1. Con varios,
    igual hasta 1 (un control solo a 1 da 1) y después sigue subiendo cada vez menos hasta 1 + SATURACION, con
    la derivada continua: s - (s - 1)² / (4k) entre 1 y 1 + 2k, y 1 + k de ahí en adelante (k = SATURACION)."""
    if suma <= 0.0:
        return 0.0
    if n < 2 or suma <= 1.0:
        return min(suma, 1.0)
    k = SATURACION
    u = suma - 1.0
    if u >= 2.0 * k:
        return 1.0 + k
    return 1.0 + u - u * u / (4.0 * k)


# --- Reacciones: lo que un gesto, o la mirada, arrastra en otra forma sin que el animador lo mueva (la piel es una
# sola). Cada una sale de un canal (``fuente``, con «{l}» para el lado de la forma), que ``escala`` lleva a 0..1 (lo
# que pase se recorta), pasa por una curva y entra en el peso de la forma por ``factor``, como un conductor más (con
# la misma saturación), multiplicada por su dial del control de la cabeza (``dial``, de 0 a 2, 1 de partida) y por
# «reactividad». Curvas: «lineal»; «concava», x² (casi nada al principio y mucho al final: la mejilla solo sube de
# verdad con la sonrisa fuerte, porque AU6 aparece más cuanto más intensa es AU12); «suave», 3x² - 2x³.
Reaccion = namedtuple("Reaccion", "forma lateral fuente canal escala curva factor dial")
DIALES = ("auto_mejillas", "auto_mirada", "auto_boca")
_OJO = "{l}_ojo_jnt"
REACCIONES = (
    # sonrisa → mejilla arriba (y, en el joint del párpado de abajo, el ojo se cierra algo: rig_maya._conectar_ojo)
    Reaccion("mejilla_arriba", True, "{l}_comisura_CTRL", TY, 1.0, "concava", 0.6, "auto_mejillas"),
    # morritos (la U) → los carrillos se meten
    Reaccion("mejilla_chupar", True, "C_boca_CTRL", "fruncir_U", 1.0, "suave", 0.3, "auto_mejillas"),
    # mirar arriba → las cejas suben un poco (y la frente con ellas)
    Reaccion("ceja_int_subir", True, _OJO, RX, -1.0 / 30.0, "suave", 0.12, "auto_mirada"),
    Reaccion("ceja_med_subir", True, _OJO, RX, -1.0 / 30.0, "suave", 0.18, "auto_mirada"),
    Reaccion("ceja_ext_subir", True, _OJO, RX, -1.0 / 30.0, "suave", 0.10, "auto_mirada"),
    # la piel de alrededor del ojo sigue a la mirada (ojo carnoso)
    Reaccion("ojo_mira_arriba", True, _OJO, RX, -1.0 / 30.0, "lineal", 1.0, "auto_mirada"),
    Reaccion("ojo_mira_abajo", True, _OJO, RX, 1.0 / 30.0, "lineal", 1.0, "auto_mirada"),
    # arrugar la nariz → las aletas se abren
    Reaccion("aleta_abrir", True, "C_nariz_CTRL", TY, 1.0, "suave", 0.3, "auto_boca"),
    # apretar los labios → la barbilla sube
    Reaccion("menton_arriba", False, "C_boca_CTRL", "labios_apretar", 1.0, "suave", 0.25, "auto_boca"),
)
# sonrisa → el párpado de abajo sube (en grados del recorrido del párpado por unidad; se suma a lo que lo sube la
# mejilla: rig_maya._conectar_ojo), con la misma curva que la mejilla
SONRISA_PARPADO = 0.6


def exagerable(forma):
    """¿Se multiplica por la exageración (cartoon)? Las formas de expresión sí; los correctivos (de la mandíbula, de
    la sonrisa abierta, de combinación) y «cerrar labios», no."""
    base = forma[:-2] if forma[-2:] in ("_L", "_R") else forma
    return not (base.endswith("_corr") or base.startswith("comb_") or base == "cerrar_labios")


def curva_reaccion(curva, x):
    """La curva de una reacción en ``x`` (recortado a 0..1)."""
    x = min(max(x, 0.0), 1.0)
    if curva == "concava":
        return x * x
    if curva == "suave":
        return x * x * (3.0 - 2.0 * x)
    return x


def reacciones(formas_presentes):
    """``{forma: [Reaccion con la fuente ya con su lado]}`` de las formas del rig."""
    tabla = {}
    for r in REACCIONES:
        lados = nombres.LADOS if r.lateral else ("C",)
        for lado in lados:
            forma = nombres.forma(r.forma, lado)
            if forma in formas_presentes:
                tabla.setdefault(forma, []).append(r._replace(fuente=r.fuente.format(l=lado)))
    return tabla


def peso_reaccion(r, valor, dial=1.0, reactividad=1.0):
    """Lo que la reacción ``r`` suma al peso de su forma con su canal a ``valor``."""
    return curva_reaccion(r.curva, valor * r.escala) * r.factor * dial * reactividad


# correctivos de la mandíbula que se aflojan al abrir la boca: lo que queda de su peso con la mandíbula abierta del
# todo (de 1 con la boca cerrada hasta esto, en línea). «Atrás» solo deja el labio de abajo delante de los dientes
# de arriba, y con la boca abierta ya no los toca (sin aflojarlo, abierta a 0,3 y atrás, CHICA_CARTOON y
# CABEZA_3D_C empeoraban 0,4 de nota en la simulación); de lado, la comisura sigue a la mandíbula también con la
# boca abierta, pero lo que adelanta el labio de abajo sobra en parte (del todo, abierta y de lado empeoraban 0,2;
# sin nada, CHICO_CARTOON y CABEZA_A_TEXT, hasta 0,6) y lo que baja su borde para no pasar por encima del de
# arriba, del todo: abiertos, los labios no se tocan (con la mitad, CABEZA_HUMANA_HOMBRE empeoraba 0,2)
AFLOJAR_AL_ABRIR = {"mandibula_atras_corr": 0.0, "mandibula_lado_corr": 0.5, "mandibula_lado_labios_corr": 0.0}


def aflojar_al_abrir(forma):
    """Lo que queda del peso de la forma con la mandíbula abierta del todo (``AFLOJAR_AL_ABRIR``), o None si no se
    afloja al abrir."""
    base = forma[:-2] if forma[-2:] in ("_L", "_R") else forma
    return AFLOJAR_AL_ABRIR.get(base)


def factor_al_abrir(forma, ty):
    """Lo que se multiplica el peso de la forma con la mandíbula en translateY = ``ty``: 1 con la boca cerrada (o
    más que cerrada, o si la forma no se afloja) y, en línea, ``aflojar_al_abrir(forma)`` abierta del todo."""
    f = aflojar_al_abrir(forma)
    if f is None:
        return 1.0
    return 1.0 - (1.0 - f) * min(max(-ty, 0.0), 1.0)


# correctivos que solo hacen falta con la mandíbula cerrada más allá del reposo (translateY > 0, apretar): su peso
# va, además, de 0 en reposo (o abierta) a 1 cerrada del todo (CIERRE_MANDIBULA), en línea. «Atrás y cerrada» es lo
# que le falta a «atrás» con el giro de cerrar, que inclina hacia arriba lo que adelanta el labio de abajo (va antes
# del skin): sin ella, atrás y cerrada, el labio de abajo se subía 0,011-0,013 D al de arriba (CABEZA_HUMANA_HOMBRE
# pasaba de 0,02 de nota sin los correctivos de la mandíbula a 0,58)
SOLO_AL_CERRAR = ("mandibula_atras_cerrada_corr",)


def factor_al_cerrar(forma, ty):
    """Lo que se multiplica el peso de la forma con la mandíbula en translateY = ``ty``: las de ``SOLO_AL_CERRAR``,
    de 0 en reposo (o abierta) a 1 cerrada del todo (``CIERRE_MANDIBULA``), en línea; las demás, 1."""
    if forma not in SOLO_AL_CERRAR:
        return 1.0
    return min(max(ty / CIERRE_MANDIBULA, 0.0), 1.0)


# correctivos que solo hacen algo con la boca abierta (de los dos lados): su peso va, además, de 0 con la boca cerrada
# (o más que cerrada) a 1 abierta del todo, en línea. Con los labios juntos, la sonrisa sube el de abajo con el de
# arriba; abierta, en el centro lo sube menos (formas.SONRISA_RADIO_ABIERTA): en la risa (abierta 0,45), el centro del
# labio de abajo ya queda por debajo del filo de los dientes de abajo. Y abierta, la comisura ya no va hacia atrás
SOLO_AL_ABRIR = ("sonrisa_abierta_corr",)


def solo_al_abrir(forma):
    """¿Es de las que solo hacen algo con la boca abierta (``SOLO_AL_ABRIR``)?"""
    return (forma[:-2] if forma[-2:] in ("_L", "_R") else forma) in SOLO_AL_ABRIR


def factor_solo_al_abrir(forma, ty):
    """Lo que se multiplica el peso de la forma con la mandíbula en translateY = ``ty``: las de ``SOLO_AL_ABRIR``,
    de 0 con la boca cerrada (o más que cerrada) a 1 abierta del todo, en línea; las demás, 1."""
    if not solo_al_abrir(forma):
        return 1.0
    return min(max(-ty, 0.0), 1.0)


def conductores(formas_presentes):
    """``{forma: [(control, canal, factor)]}`` para las formas del rig (algunas, además, se aflojan al abrir la
    boca: ``factor_al_abrir``; o solo hacen algo cerrada más allá del reposo: ``factor_al_cerrar``; o solo con la
    boca abierta: ``factor_solo_al_abrir``)."""
    tabla = {}
    for lado in nombres.LADOS:
        s = nombres.SIGNO[lado]
        c = lambda base: nombres.control(lado, base)  # noqa: E731
        f = lambda base: nombres.forma(base, lado)    # noqa: E731
        tabla[f("sonrisa")] = [(c("comisura"), TY, 1.0)]
        tabla[f("sonrisa_abierta_corr")] = [(c("comisura"), TY, 1.0)]
        tabla[f("tristeza")] = [(c("comisura"), TY, -1.0)]
        tabla[f("estirar")] = [(c("comisura"), TX, s)]
        # la comisura también la sube, pero como reacción (``REACCIONES``: poco al principio y mucho al final)
        tabla[f("mejilla_arriba")] = [(c("mejilla"), TY, 1.0)]
        tabla[f("hinchar")] = [(c("mejilla"), TZ, 1.0)]
        tabla[f("mejilla_chupar")] = [(c("mejilla"), TZ, -1.0)]
        tabla[f("ojo_abrir")] = [(c("parpado"), TY, 1.0)]
        tabla[f("arrugar_nariz")] = [("C_nariz_CTRL", TY, 1.0), ("C_nariz_CTRL", TX, 0.5 * s)]
        tabla[f("nariz_punta_lado")] = [("C_punta_nariz_CTRL", TX, s)]
        # inclinar la ceja (rotateZ): girar hacia fuera sube la punta de fuera y baja la de dentro
        inclinar = {"int": -s / GIRO_CEJA, "med": 0.0, "ext": s / GIRO_CEJA}
        for zona in ("int", "med", "ext"):
            sub = [(c("ceja"), TY, 1.0), (c("ceja_" + zona), TY, 1.0)]
            baja = [(c("ceja_" + zona), TY, -1.0)]
            if inclinar[zona]:
                sub.append((c("ceja"), RZ, inclinar[zona]))
                baja.append((c("ceja"), RZ, -inclinar[zona]))
            tabla[f("ceja_{}_subir".format(zona))] = sub
            tabla[f("ceja_{}_bajar".format(zona))] = baja
        tabla[f("ceja_bajar")] = [(c("ceja"), TY, -1.0)]
        tabla[f("ceja_juntar")] = [(c("ceja"), TX, -s)]
        tabla[f("labio_sup_tramo_arriba")] = [(nombres.control(lado, "labio_sup"), TY, 1.0)]
        tabla[f("labio_sup_tramo_abajo")] = [(nombres.control(lado, "labio_sup"), TY, -1.0)]
        tabla[f("labio_inf_tramo_arriba")] = [(nombres.control(lado, "labio_inf"), TY, 1.0)]
        tabla[f("labio_inf_tramo_abajo")] = [(nombres.control(lado, "labio_inf"), TY, -1.0)]
        tabla[f("boca_lado")] = [("C_boca_entera_CTRL", TX, s)]
        tabla[f("boca_girar")] = [("C_boca_entera_CTRL", RZ, s / GIRO_BOCA)]
        tabla[f("entrecerrar")] = [(c("parpado_inf"), TY, 1.0)]
        tabla[f("aleta_abrir")] = [(c("aleta"), TX, s)]
        tabla[f("aleta_cerrar")] = [(c("aleta"), TX, -s)]
        tabla[f("cuello_tension")] = [(c("cuello"), TY, -1.0)]
        tabla[f("ojo_apretar")] = [(c("parpado"), "apretar", 1.0)]
        tabla[f("comisura_dentro")] = [(c("comisura"), TZ, -1.0)]
        tabla[f("comisura_fuera")] = [(c("comisura"), TZ, 1.0)]
        # reacción y arrugas (formas.MULTIPLICADORES): con los mismos controles que su gesto
        tabla[f("sonrisa_reac")] = [(c("comisura"), TY, 1.0)]
        tabla[f("tristeza_reac")] = [(c("comisura"), TY, -1.0)]
        tabla[f("estirar_reac")] = [(c("comisura"), TX, s)]
        tabla[f("arrugar_nariz_reac")] = [("C_nariz_CTRL", TY, 1.0), ("C_nariz_CTRL", TX, 0.5 * s)]
        tabla[f("ceja_subir_reac")] = [(c("ceja"), TY, 1.0), (c("ceja_int"), TY, 0.5), (c("ceja_med"), TY, 0.5)]
        tabla[f("ceja_bajar_reac")] = [(c("ceja"), TY, -1.0), (c("ceja_int"), TY, -1.0), (c("ceja"), TX, -s)]
        tabla[f("arrugas_frente")] = [(c("ceja"), TY, 1.0), (c("ceja_int"), TY, 0.7), (c("ceja_med"), TY, 0.7)]
        tabla[f("arrugas_entrecejo")] = [(c("ceja"), TX, -s), (c("ceja_int"), TY, -1.0), (c("ceja"), TY, -0.5)]
        tabla[f("patas_gallo")] = [(c("comisura"), TY, 0.7), (c("parpado"), "apretar", 1.0),
                                   (c("parpado_inf"), TY, 0.5)]
        tabla[f("arrugas_nariz")] = [("C_nariz_CTRL", TY, 1.0), ("C_nariz_CTRL", TX, 0.5 * s)]
        tabla[f("surco_nasogeniano")] = [(c("comisura"), TY, 1.0), (c("mejilla"), TY, 0.6), ("C_nariz_CTRL", TY, 0.6)]
        tabla[f("mandibula_lado_corr")] = [("C_mandibula_CTRL", TX, s)]
        tabla[f("mandibula_lado_labios_corr")] = [("C_mandibula_CTRL", TX, s)]
    for a in ATRIBUTOS_BOCA:
        tabla[a] = [("C_boca_CTRL", a, 1.0)]
    tabla["cerrar_labios"] = [("C_boca_CTRL", "cerrar_labios", 1.0)]
    tabla["labio_sup_arriba"] = [("C_labio_sup_CTRL", TY, 1.0)]
    tabla["labio_sup_abajo"] = [("C_labio_sup_CTRL", TY, -1.0)]
    tabla["labio_inf_arriba"] = [("C_labio_inf_CTRL", TY, 1.0)]
    tabla["labio_inf_abajo"] = [("C_labio_inf_CTRL", TY, -1.0)]
    tabla["boca_abierta_corr"] = [("C_mandibula_CTRL", TY, -1.0)]
    tabla["boca_abierta_reac"] = [("C_mandibula_CTRL", TY, -1.0)]
    tabla["fruncir_reac"] = [("C_boca_CTRL", "fruncir_O", 1.0), ("C_boca_CTRL", "fruncir_U", 1.0),
                             ("C_boca_CTRL", "vis_O", 0.5)]
    tabla["apretar_reac"] = [("C_boca_CTRL", "labios_apretar", 1.0), ("C_boca_CTRL", "vis_M", 0.5)]
    tabla["arrugas_menton"] = [("C_menton_CTRL", TY, 1.0), ("C_boca_CTRL", "labios_apretar", 0.6),
                               ("L_comisura_CTRL", TY, -0.4), ("R_comisura_CTRL", TY, -0.4)]
    tabla["boca_cerrada_corr"] = [("C_mandibula_CTRL", TY, 1.0 / CIERRE_MANDIBULA)]
    tabla["mandibula_atras_corr"] = [("C_mandibula_CTRL", TZ, -1.0)]
    tabla["mandibula_atras_cerrada_corr"] = [("C_mandibula_CTRL", TZ, -1.0)]
    tabla["labio_sup_fuera"] = [("C_labio_sup_CTRL", TZ, 1.0)]
    tabla["labio_sup_dentro"] = [("C_labio_sup_CTRL", TZ, -1.0)]
    tabla["labio_inf_fuera"] = [("C_labio_inf_CTRL", TZ, 1.0)]
    tabla["labio_inf_dentro"] = [("C_labio_inf_CTRL", TZ, -1.0)]
    tabla["boca_arriba"] = [("C_boca_entera_CTRL", TY, 1.0)]
    tabla["boca_abajo"] = [("C_boca_entera_CTRL", TY, -1.0)]
    tabla["menton_arriba"] = [("C_menton_CTRL", TY, 1.0)]
    tabla["menton_abajo"] = [("C_menton_CTRL", TY, -1.0)]
    tabla["nariz_punta_arriba"] = [("C_punta_nariz_CTRL", TY, 1.0)]
    tabla["nariz_punta_abajo"] = [("C_punta_nariz_CTRL", TY, -1.0)]
    return {k: v for k, v in tabla.items() if k in formas_presentes}


def zona_de_control(nombre, definidos):
    for d in definidos:
        if d["nombre"] == nombre:
            return d["zona"]
    return None


def _banda_arqueada(a, b, n=10):
    """Banda curvada hacia arriba (como una ceja), con las puntas redondas, en un rectángulo de 2a × 2b."""
    import math
    grueso = 0.45 * b           # medio grosor
    arco = 0.8 * b
    ac = a - grueso

    def centro(x):
        return arco * (1.0 - (x / ac) ** 2) - 0.5 * arco

    arriba = [(-ac + 2 * ac * i / n, 0.0) for i in range(n + 1)]
    arriba = [(x, centro(x) + grueso) for x, _ in arriba]
    abajo = [(x, y - 2 * grueso) for x, y in reversed(arriba)]

    def tapa(x, y0, lado):
        # media vuelta alrededor de (x, y0) por fuera (lado +1 derecha, -1 izquierda)
        return [(x + lado * grueso * math.sin(math.pi * k / 4), y0 + grueso * math.cos(math.pi * k / 4))
                for k in range(1, 4)]

    pts = arriba + tapa(ac, centro(ac), 1) + abajo + list(reversed(tapa(-ac, centro(-ac), -1)))
    pts.append(pts[0])
    return [(x, y, 0.0) for x, y in pts]


def formas_control(tipo, ancho, alto, flechas_=()):
    """Todas las curvas de un control: la forma principal, sus marcas y sus flechas. Lista de
    (puntos, grado, cerrada) en el plano XY local."""
    import math
    principal = puntos_curva(tipo, ancho, alto)
    salida = [principal]
    a, b = ancho / 2.0, alto / 2.0
    if tipo == "diana":  # cuatro marcas alrededor del anillo
        for ang in (0.0, 90.0, 180.0, 270.0):
            c, s = math.cos(math.radians(ang)), math.sin(math.radians(ang))
            salida.append(([(1.3 * a * c, 1.3 * b * s, 0.0), (1.75 * a * c, 1.75 * b * s, 0.0)], 1, False))
    if tipo == "rombo_rayas":  # tres rayas: «atributos»
        for k in (-0.3, 0.0, 0.3):
            ancho_raya = 0.35 * a
            salida.append(([(-ancho_raya, k * b, 0.0), (ancho_raya, k * b, 0.0)], 1, False))
    if flechas_:
        xs = [p[0] for p in principal[0]]
        ys = [p[1] for p in principal[0]]
        x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
        cx, cy = (x0 + x1) / 2.0, (y0 + y1) / 2.0
        ref = min(x1 - x0, y1 - y0) / 2.0
        t = 0.32 * ref          # tamaño de la punta
        g = 0.5 * t             # separación de la forma
        for f in flechas_:
            if f == "+y":
                salida.append(([(cx - t, y1 + g, 0), (cx, y1 + g + t, 0), (cx + t, y1 + g, 0)], 1, False))
            elif f == "-y":
                salida.append(([(cx - t, y0 - g, 0), (cx, y0 - g - t, 0), (cx + t, y0 - g, 0)], 1, False))
            elif f == "+x":
                salida.append(([(x1 + g, cy + t, 0), (x1 + g + t, cy, 0), (x1 + g, cy - t, 0)], 1, False))
            elif f == "-x":
                salida.append(([(x0 - g, cy + t, 0), (x0 - g - t, cy, 0), (x0 - g, cy - t, 0)], 1, False))
            elif f == "z":  # punto en el centro: «hacia delante»
                r = 0.18 * ref
                salida.append(([(cx + r * math.cos(2 * math.pi * i / 8), cy + r * math.sin(2 * math.pi * i / 8), 0.0)
                                for i in range(8)], 3, True))
    return salida


def puntos_curva(tipo, ancho, alto):
    """CVs de la curva de un control en su plano local XY (mira a +Z). Devuelve (puntos, grado, cerrada)."""
    import math
    a, b = ancho / 2.0, alto / 2.0
    if tipo in ("circulo", "circulo_y", "circulo_z", "circulo_x"):
        pts = [(a * math.cos(2 * math.pi * i / 8), b * math.sin(2 * math.pi * i / 8), 0.0) for i in range(8)]
        if tipo == "circulo_y":
            pts = [(x, 0.0, y) for x, y, _ in pts]
        elif tipo == "circulo_x":  # anillo alrededor del eje X (orejas)
            pts = [(0.0, y, x) for x, y, _ in pts]
        return pts, 3, True
    if tipo == "rect":
        return [(-a, -b, 0), (a, -b, 0), (a, b, 0), (-a, b, 0), (-a, -b, 0)], 1, False
    if tipo == "capsula":
        pts = []
        for i in range(13):
            t = math.pi / 2 + math.pi * i / 12
            pts.append((-a + b + b * math.cos(t), b * math.sin(t), 0.0))
        for i in range(13):
            t = -math.pi / 2 + math.pi * i / 12
            pts.append((a - b + b * math.cos(t), b * math.sin(t), 0.0))
        pts.append(pts[0])
        return pts, 1, False
    if tipo in ("arco", "arco_u"):
        signo = 1.0 if tipo == "arco" else -1.0  # arco: ∩ ; arco_u: ∪
        return [(a * math.cos(math.pi + math.pi * i / 16), signo * (b * math.sin(math.pi * i / 16) - 0.5 * b), 0.0)
                for i in range(17)], 1, False
    if tipo in ("rombo", "rombo_rayas"):
        return [(0, b, 0), (a, 0, 0), (0, -b, 0), (-a, 0, 0), (0, b, 0)], 1, False
    if tipo == "diana":
        return puntos_curva("circulo", ancho, alto)
    if tipo == "ceja":
        return _banda_arqueada(a, b), 1, False
    if tipo == "pildora_v":
        r = 0.45 * min(a, b)
        largo = max(b - r, 0.0)
        pts = [(r * math.cos(math.pi * i / 6), largo + r * math.sin(math.pi * i / 6), 0.0) for i in range(7)]
        pts += [(r * math.cos(math.pi + math.pi * i / 6), -largo + r * math.sin(math.pi + math.pi * i / 6), 0.0)
                for i in range(7)]
        pts.append(pts[0])
        return pts, 1, False
    if tipo == "labio_sup":  # arco de cupido
        return [(-a, -0.4 * b, 0), (-0.7 * a, 0.1 * b, 0), (-0.35 * a, 0.6 * b, 0), (0, 0.05 * b, 0),
                (0.35 * a, 0.6 * b, 0), (0.7 * a, 0.1 * b, 0), (a, -0.4 * b, 0)], 3, False
    if tipo == "triangulo":
        return [(-a, b, 0), (a, b, 0), (0, -b, 0), (-a, b, 0)], 1, False
    if tipo == "flecha_arriba":
        return [(-a, -b, 0), (0, b, 0), (a, -b, 0)], 1, False
    if tipo == "flecha_abajo":
        return [(-a, b, 0), (0, -b, 0), (a, b, 0)], 1, False
    raise ValueError(tipo)
