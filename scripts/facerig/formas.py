"""Blendshapes de FaceRig: lista de formas y sus formas de partida. No depende de Maya.

Cada forma de partida es una suma de «componentes»: una zona elipsoidal alrededor de una guía
con caída suave, que desplaza los vértices un vector (y, si se pide, a lo largo de su normal).
Las medidas van en unidades de D (distancia vertical ojo-boca), así sirven para cabezas
realistas y cartoon de cualquier tamaño. El usuario las esculpe después encima.

Las formas laterales se definen para el lado izquierdo; las del derecho salen con la X
cambiada de signo y las guías del otro lado.
"""

import math
from collections import namedtuple

from facerig import controles, nombres, pesos, plantillas

# centro: base de guía lateral («comisura») o de centro («C:labio_sup»); «C:boca» es el centro de la boca;
# «X:labio_sup» / «X:labio_inf», el tramo del labio entre el centro y la comisura de ese lado;
# «O:comisura», la guía del otro lado (para formas laterales que tiran de los dos lados)
# radios y delta en unidades de D; normal = empuje a lo largo de la normal (en D)
# mascara: None, "sup" (por encima de la línea de la boca) o "inf"
# desplazar: mover el centro de la zona (en D) respecto a la guía
# fuera_mandibula: solo mueve lo que no va con la mandíbula (peso de la mandíbula 0 = mueve del todo)
# encoger: estrecha la boca hacia su eje (lo que entra la comisura, en D). Cada punto se mueve en X en proporción
#   a su distancia al eje (dx = -k·x·W, con W = 1 hasta las comisuras): nada cruza el centro ni se dobla, por
#   ancha o estrecha que sea la boca. Va con centro «C:boca»; radios: caída por fuera de las comisuras (X), en
#   alto (Y) y hacia atrás (Z)
# apretar: los labios ya se tocan (en reposo están cerrados): lo que la componente acerca un labio al otro no
#   mueve su borde, aprieta el labio (el borde se queda y lo de más arriba o más abajo baja o sube), así no se
#   cruzan. Solo para componentes con máscara de labio
Componente = namedtuple("Componente",
                        "centro radios delta normal mascara desplazar fuera_mandibula encoger apretar")
Forma = namedtuple("Forma", "base lateral zona modulo componentes")


def C(centro, radios, delta=(0.0, 0.0, 0.0), normal=0.0, mascara=None, desplazar=(0.0, 0.0, 0.0),
      fuera_mandibula=False, encoger=0.0, apretar=False):
    return Componente(centro, radios, delta, normal, mascara, desplazar, fuera_mandibula, encoger, apretar)


# encoger: la boca se estrecha como mucho hasta el 40 % de su ancho (k ≤ 0,6)
ENCOGER_MAX = 0.6
# apretar: el borde de los labios no se mueve y lo que está a esta distancia (en D, por la piel) se mueve del todo
BANDA_APRETAR = 0.1


LS, LI = "C:labio_sup", "C:labio_inf"

FORMAS = (
    # boca (por lado)
    Forma("sonrisa", True, "boca", "boca", (
        C("comisura", (0.45, 0.35, 0.45), (0.10, 0.16, -0.05)),
        C("mejilla", (0.40, 0.30, 0.40), (0.0, 0.05, 0.03)))),
    Forma("tristeza", True, "boca", "boca", (
        C("comisura", (0.40, 0.35, 0.40), (0.02, -0.15, 0.0)),)),
    Forma("estirar", True, "boca", "boca", (
        C("comisura", (0.45, 0.30, 0.40), (0.14, -0.02, -0.05)),)),
    # mejillas y nariz
    Forma("mejilla_arriba", True, "mejillas", "mejillas", (
        C("mejilla", (0.42, 0.35, 0.42), (0.0, 0.08, 0.02)),)),
    Forma("hinchar", True, "mejillas", "mejillas", (
        C("mejilla", (0.50, 0.45, 0.50), normal=0.08, desplazar=(0.0, -0.2, 0.0)),
        C("comisura", (0.30, 0.30, 0.30), (0.02, 0.0, 0.0), normal=0.03))),
    Forma("arrugar_nariz", True, "nariz", "mejillas", (
        C("aleta", (0.22, 0.20, 0.22), (0.0, 0.07, 0.01)),
        C("ceja_int", (0.25, 0.20, 0.25), (0.0, -0.04, 0.0)))),
    # cejas
    Forma("ceja_int_subir", True, "cejas", "cejas", (C("ceja_int", (0.28, 0.25, 0.30), (0.0, 0.10, 0.0)),)),
    Forma("ceja_med_subir", True, "cejas", "cejas", (C("ceja_med", (0.30, 0.25, 0.30), (0.0, 0.10, 0.0)),)),
    Forma("ceja_ext_subir", True, "cejas", "cejas", (C("ceja_ext", (0.28, 0.25, 0.30), (0.0, 0.09, 0.0)),)),
    Forma("ceja_bajar", True, "cejas", "cejas", (C("ceja_med", (0.60, 0.25, 0.40), (0.0, -0.08, 0.01)),)),
    # bajar cada tramo por separado (enfado: la punta de dentro baja y la de fuera no)
    Forma("ceja_int_bajar", True, "cejas", "cejas", (C("ceja_int", (0.28, 0.25, 0.30), (-0.015, -0.08, 0.01)),)),
    Forma("ceja_med_bajar", True, "cejas", "cejas", (C("ceja_med", (0.30, 0.25, 0.30), (0.0, -0.08, 0.01)),)),
    Forma("ceja_ext_bajar", True, "cejas", "cejas", (C("ceja_ext", (0.28, 0.25, 0.30), (0.0, -0.07, 0.0)),)),
    Forma("ceja_juntar", True, "cejas", "cejas", (C("ceja_int", (0.35, 0.25, 0.30), (-0.07, -0.02, 0.01)),)),
    # boca (centro)
    # fruncir: las comisuras entran encogiendo la boca hacia su eje (si entraran cada una con su elipse, en las
    # bocas estrechas los puntos del centro pasarían al otro lado y el labio se doblaría)
    Forma("fruncir_O", False, "boca", "boca", (
        C("C:boca", (0.40, 0.35, 0.40), encoger=0.12),
        C("comisura", (0.40, 0.35, 0.40), (0.0, 0.0, 0.04)),
        C(LS, (0.50, 0.18, 0.30), (0.0, 0.0, 0.06), mascara="sup"),
        C(LI, (0.50, 0.18, 0.30), (0.0, 0.0, 0.06), mascara="inf"))),
    Forma("fruncir_U", False, "boca", "boca", (
        C("C:boca", (0.45, 0.35, 0.45), encoger=0.20),
        C("comisura", (0.45, 0.35, 0.45), (0.0, 0.0, 0.05)),
        C(LS, (0.50, 0.20, 0.30), (0.0, 0.0, 0.12), mascara="sup"),
        C(LI, (0.50, 0.20, 0.30), (0.0, 0.0, 0.12), mascara="inf"))),
    Forma("labio_sup_arriba", False, "boca", "boca", (C(LS, (0.55, 0.20, 0.35), (0.0, 0.09, 0.02), mascara="sup"),)),
    Forma("labio_sup_abajo", False, "boca", "boca", (C(LS, (0.55, 0.20, 0.35), (0.0, -0.05, 0.0), mascara="sup"),)),
    Forma("labio_inf_arriba", False, "boca", "boca", (C(LI, (0.55, 0.20, 0.35), (0.0, 0.05, 0.0), mascara="inf"),)),
    Forma("labio_inf_abajo", False, "boca", "boca", (C(LI, (0.55, 0.20, 0.35), (0.0, -0.09, 0.02), mascara="inf"),)),
    # visemas básicos
    Forma("vis_A", False, "boca", "boca", (
        C(LI, (0.55, 0.22, 0.35), (0.0, -0.08, 0.0), mascara="inf"),
        C(LS, (0.50, 0.18, 0.35), (0.0, 0.03, 0.0), mascara="sup"),
        C("comisura", (0.35, 0.30, 0.35), (-0.03, 0.0, 0.0)))),
    Forma("vis_E", False, "boca", "boca", (
        C("comisura", (0.40, 0.30, 0.40), (0.08, 0.01, -0.03)),
        C(LI, (0.50, 0.20, 0.35), (0.0, -0.04, 0.0), mascara="inf"))),
    Forma("vis_O", False, "boca", "boca", (
        C("C:boca", (0.40, 0.35, 0.40), encoger=0.10),
        C("comisura", (0.40, 0.35, 0.40), (0.0, 0.0, 0.03)),
        C(LS, (0.50, 0.18, 0.30), (0.0, 0.02, 0.05), mascara="sup"),
        C(LI, (0.50, 0.18, 0.30), (0.0, -0.05, 0.05), mascara="inf"))),
    Forma("vis_M", False, "boca", "boca", (
        C(LS, (0.55, 0.15, 0.30), (0.0, -0.03, 0.0), mascara="sup", apretar=True),
        C(LI, (0.55, 0.15, 0.30), (0.0, 0.03, 0.0), mascara="inf", apretar=True))),
    Forma("vis_F", False, "boca", "boca", (C(LI, (0.50, 0.20, 0.30), (0.0, 0.05, -0.05), mascara="inf"),)),
    # correctivos
    Forma("boca_abierta_corr", False, "boca", "mandibula", (
        C("comisura", (0.35, 0.35, 0.35), (-0.04, 0.0, 0.0)),
        # garganta: al bajar el mentón, el rincón entre la papada y el cuello baja también
        # (si no, queda un pellizco en ángulo cerrado)
        C("C:menton", (0.56, 0.40, 0.56), (0.0, -0.10, 0.0), desplazar=(0.0, -0.03, -0.65),
          fuera_mandibula=True))),
    Forma("cerrar_labios", False, "boca", "boca", ()),  # especial: depende del hueco entre labios
    # correctivo de la mandíbula cerrada más allá del reposo (translateY > 0): los labios ya se tocan, así que no
    # suben con ella (especial: deshace lo que la mandíbula los mueve)
    Forma("boca_cerrada_corr", False, "boca", "mandibula", ()),
    # labios por tramos (izquierda y derecha; el del centro mueve el labio entero)
    Forma("labio_sup_tramo_arriba", True, "boca", "boca", (
        C("X:labio_sup", (0.22, 0.20, 0.30), (0.0, 0.075, 0.015), mascara="sup"),)),
    Forma("labio_sup_tramo_abajo", True, "boca", "boca", (
        C("X:labio_sup", (0.22, 0.20, 0.30), (0.0, -0.045, 0.0), mascara="sup"),)),
    Forma("labio_inf_tramo_arriba", True, "boca", "boca", (
        C("X:labio_inf", (0.22, 0.20, 0.30), (0.0, 0.045, 0.0), mascara="inf"),)),
    Forma("labio_inf_tramo_abajo", True, "boca", "boca", (
        C("X:labio_inf", (0.22, 0.20, 0.30), (0.0, -0.075, 0.015), mascara="inf"),)),
    # enrollar los labios: hacia fuera (morritos) y hacia dentro (labios metidos)
    Forma("labio_sup_fuera", False, "boca", "boca", (C(LS, (0.55, 0.15, 0.30), (0.0, 0.025, 0.05), mascara="sup"),)),
    Forma("labio_sup_dentro", False, "boca", "boca", (C(LS, (0.55, 0.15, 0.30), (0.0, -0.02, -0.05), mascara="sup"),)),
    Forma("labio_inf_fuera", False, "boca", "boca", (C(LI, (0.55, 0.15, 0.30), (0.0, -0.025, 0.05), mascara="inf"),)),
    Forma("labio_inf_dentro", False, "boca", "boca", (C(LI, (0.55, 0.15, 0.30), (0.0, 0.02, -0.05), mascara="inf"),)),
    # toda la boca a la vez: a un lado, arriba, abajo y girada (sube la comisura de ese lado)
    Forma("boca_lado", True, "boca", "boca", (C("C:boca", (0.80, 0.50, 0.55), (0.10, 0.0, -0.01)),)),
    Forma("boca_arriba", False, "boca", "boca", (C("C:boca", (0.80, 0.50, 0.55), (0.0, 0.08, 0.0)),)),
    Forma("boca_abajo", False, "boca", "boca", (C("C:boca", (0.80, 0.50, 0.55), (0.0, -0.08, 0.0)),)),
    Forma("boca_girar", True, "boca", "boca", (
        C("comisura", (0.45, 0.40, 0.45), (0.0, 0.08, 0.0)),
        C("O:comisura", (0.45, 0.40, 0.45), (0.0, -0.08, 0.0)))),
    # ojos: entrecerrar (la piel de debajo del ojo sube con el párpado inferior)
    Forma("entrecerrar", True, "ojos", "ojos", (
        C("parpado_inf", (0.45, 0.25, 0.35), (0.0, 0.045, 0.01), desplazar=(0.0, -0.12, 0.0)),)),
    # aletas de la nariz
    Forma("aleta_abrir", True, "nariz", "mejillas", (C("aleta", (0.17, 0.15, 0.17), (0.035, 0.01, 0.0), normal=0.01),)),
    Forma("aleta_cerrar", True, "nariz", "mejillas", (C("aleta", (0.17, 0.15, 0.17), (-0.03, 0.0, 0.0)),)),
    # mentón (puchero: la barbilla sube y se arruga, y empuja el labio de abajo, que se aprieta contra el de
    # arriba y sale hacia delante; su borde no sube, que en reposo los labios ya se tocan y lo cruzaría)
    Forma("menton_arriba", False, "mandibula", "mandibula", (
        C("C:menton", (0.42, 0.32, 0.35), (0.0, 0.05, 0.025), desplazar=(0.0, 0.1, 0.0)),
        C(LI, (0.45, 0.20, 0.30), (0.0, 0.025, 0.02), mascara="inf", apretar=True))),
    Forma("menton_abajo", False, "mandibula", "mandibula", (
        C("C:menton", (0.42, 0.32, 0.35), (0.0, -0.04, -0.01), desplazar=(0.0, 0.1, 0.0)),)),
    # tensión del cuello: tira de la comisura hacia abajo y marca el cuello de ese lado
    Forma("cuello_tension", True, "mandibula", "mandibula", (
        C("C:menton", (0.35, 0.60, 0.40), (0.01, -0.03, 0.0), normal=0.025, desplazar=(0.32, -0.6, -0.35)),
        C("comisura", (0.30, 0.30, 0.30), (0.02, -0.05, -0.01)))),
    # apretar el ojo (risa, rabia, guiño fuerte): sube la mejilla y la piel de debajo, baja la ceja y la
    # esquina de fuera se arruga hacia el ojo (patas de gallo). Los párpados se cierran con sus joints.
    Forma("ojo_apretar", True, "ojos", "ojos", (
        C("parpado_inf", (0.45, 0.25, 0.35), (0.0, 0.05, 0.015), desplazar=(0.0, -0.10, 0.0)),
        C("mejilla", (0.42, 0.35, 0.42), (0.0, 0.05, 0.02)),
        C("ceja_med", (0.55, 0.22, 0.40), (0.0, -0.035, 0.01), desplazar=(0.0, -0.04, 0.0)),
        C("ojo", (0.22, 0.24, 0.35), (-0.025, 0.005, 0.0), desplazar=(0.32, 0.0, 0.1)))),
    # la comisura hacia dentro (hoyuelo, media sonrisa de lado) y hacia fuera (morro en esa esquina)
    Forma("comisura_dentro", True, "boca", "boca", (
        C("comisura", (0.30, 0.28, 0.30), (-0.015, 0.0, -0.05)),
        C("comisura", (0.32, 0.30, 0.30), normal=0.012, desplazar=(0.14, 0.0, -0.05)))),
    Forma("comisura_fuera", True, "boca", "boca", (C("comisura", (0.30, 0.28, 0.30), (-0.03, 0.0, 0.05)),)),
    # labios apretados: finos, uno contra otro, y la barbilla sube un poco
    Forma("labios_apretar", False, "boca", "boca", (
        C(LS, (0.55, 0.15, 0.30), (0.0, -0.02, -0.025), mascara="sup", apretar=True),
        C(LI, (0.55, 0.15, 0.30), (0.0, 0.02, -0.025), mascara="inf", apretar=True),
        C("comisura", (0.30, 0.30, 0.30), (-0.01, 0.0, -0.01)),
        C("C:menton", (0.40, 0.30, 0.35), (0.0, 0.015, 0.01), desplazar=(0.0, 0.1, 0.0)))),
)

ZONAS = ("boca", "cejas", "mejillas", "nariz", "ojos", "mandibula")

# Labios pegajosos: franjas de la boca, de la del centro (1) a la de las comisuras (N_PEGAR).
# Cada una junta los labios lo que los separa la mandíbula abierta a APERTURA_PEGAR
# (en unidades del control: -0,5 en translateY); su peso crece con la apertura y cae al despegar.
N_PEGAR = 4
APERTURA_PEGAR = 0.5


def nombre_pegar(banda):
    return "pegar_labios_{}".format(banda)


def lista(modulos=None, cerrar_labios=False):
    """Nombres de las formas que lleva un rig con esos módulos (todos si es None)."""
    salida = []
    for f in FORMAS:
        if modulos is not None and f.modulo not in modulos:
            continue
        if f.base == "cerrar_labios" and not cerrar_labios:
            continue
        if f.lateral:
            salida.extend(nombres.forma(f.base, lado) for lado in nombres.LADOS)
        else:
            salida.append(f.base)
    return salida


def buscar(nombre):
    """(Forma, lado) de un nombre como ``sonrisa_L`` o ``fruncir_O``."""
    lado = nombres.lado_de(nombre)
    base = nombre[:-2] if lado in ("L", "R") else nombre
    for f in FORMAS:
        if f.base == base:
            return f, lado
    raise KeyError(nombre)


def zona_de(nombre):
    return buscar(nombre)[0].zona


class Zonas(object):
    """Lo que las formas saben de cada vértice de la cabeza: de qué labio es (``abajo``, de 0 a 1, de
    ``zonas.Lados``), cuánto sigue a la mandíbula y, si la malla tiene el borde de los labios, la distancia por
    la piel a ese borde. Sin esto, las formas cortan por la altura de la boca.

    ``mandibula``: la tabla de pesos entera (de ``pesos.calcular`` o del skin), de la que se saca lo que sigue de
    verdad a la mandíbula (``pesos.mandibula_efectiva``: con la capa de retoque, el peso de la mandíbula solo se
    queda corto), o directamente ese peso por vértice."""

    def __init__(self, lados, mandibula=None):
        self.lados = lados
        if isinstance(mandibula, dict):
            mandibula = pesos.mandibula_efectiva(mandibula)
        self.mandibula = mandibula
        D, cx = lados.D, lados.cx
        self.abajo = [lados.abajo(i, (0.015 + 0.045 * pesos.suave(0.6 * cx, 1.2 * cx, abs(p[0]))) * D, arriba=1.0)
                      for i, p in enumerate(lados.puntos)]

    def con_boca(self):
        return self.lados.con_boca()


def _centro(comp, lado, pos, med):
    centro = comp.centro
    if centro.startswith("O:"):  # el que llama ya ha cambiado de lado
        centro = centro[2:]
    if centro == "C:boca":
        p = (0.0, med["y_boca"], med["z_boca"])
    elif centro.startswith("X:"):  # tramo del labio: entre el centro del labio y la comisura
        a = pos["C_" + centro[2:]]
        b = pos[nombres.con_lado(lado, "comisura")]
        p = tuple(a[k] + 0.55 * (b[k] - a[k]) for k in range(3))
    elif centro.startswith("C:"):
        p = pos["C_" + centro[2:]]
    else:
        p = pos[nombres.con_lado(lado, centro)]
    D = med["D"]
    s = nombres.SIGNO[lado] or 1.0
    return (p[0] + comp.desplazar[0] * D * s, p[1] + comp.desplazar[1] * D, p[2] + comp.desplazar[2] * D)


def _encoger(comp, puntos, pos, med, salida):
    """Componente que estrecha la boca hacia su eje: entre las comisuras, dx = -k·x·W (k = encoger·D / media
    boca, como mucho ``ENCOGER_MAX``: la comisura entra ``encoger`` D); por fuera, lo que entra la comisura, cada
    vez menos. W vale 1 entre las comisuras (y delante de ellas) y cae fuera con los radios. Como 1 - k·W > 0 y
    por fuera el empuje no crece, la X de los puntos sigue en el mismo orden: el labio no se dobla ni cruza el
    centro, y la mejilla se estira en vez de arrugarse."""
    D = med["D"]
    izq, der = pos["L_comisura"], pos["R_comisura"]
    x0 = (izq[0] + der[0]) / 2.0
    media = max(abs(izq[0] - der[0]) / 2.0, 1e-3 * D)
    k = min(comp.encoger * D / media, ENCOGER_MAX)
    cy = (izq[1] + der[1]) / 2.0 + comp.desplazar[1] * D
    cz = (izq[2] + der[2]) / 2.0 + comp.desplazar[2] * D
    rx, ry, rz = (r * D for r in comp.radios)
    for i, p in enumerate(puntos):
        x = p[0] - x0
        ux = max(abs(x) - media, 0.0) / rx
        uy = (p[1] - cy) / ry
        uz = min(p[2] - cz, 0.0) / rz
        q = ux * ux + uy * uy + uz * uz
        if q >= 1.0:
            continue
        d = salida.get(i)
        if d is None:
            d = salida[i] = [0.0, 0.0, 0.0]
        d[0] -= k * math.copysign(min(abs(x), media), x) * (1.0 - q) ** 2


# las formas que empujan por la normal usan la media de las normales hasta este radio (en D): en un pliegue
# cóncavo (el nasolabial) las normales de cada lado se cruzan y, sin promediar, la piel se mete en el pliegue
RADIO_NORMALES = 0.1


def _normales_suaves(puntos, normales, indices, radio, hacia=None, donde=None):
    """``{i: vector}`` de los vértices ``indices``: la media de las normales de alrededor (hasta ``radio``, con
    caída suave). Con ``hacia`` (la dirección hacia fuera de la zona), las que miran hacia dentro (el interior
    de la boca o de la nariz) cuentan menos. Las dos paredes de un pliegue cuentan igual, así que la media sale
    hacia fuera. No se normaliza: donde las normales se anulan (dentro de un agujero) el empuje se acorta en vez
    de saltar de una dirección a otra entre vecinos. ``donde``: ``{i: punto}`` alrededor del que se toma la media
    de cada vértice (sin él, en su sitio)."""
    if not indices:
        return {}
    donde = donde or puntos
    caja = [min(donde[i][k] for i in indices) - radio for k in range(3)]
    caja += [max(donde[i][k] for i in indices) + radio for k in range(3)]
    rejilla = {}
    for j, q in enumerate(puntos):
        if all(caja[k] <= q[k] <= caja[k + 3] for k in range(3)):
            clave = (int(math.floor(q[0] / radio)), int(math.floor(q[1] / radio)), int(math.floor(q[2] / radio)))
            rejilla.setdefault(clave, []).append(j)
    r2max = radio * radio
    salida = {}
    for i in indices:
        p = donde[i]
        cx, cy, cz = (int(math.floor(p[k] / radio)) for k in range(3))
        sx = sy = sz = total = 0.0
        for a in (cx - 1, cx, cx + 1):
            for b in (cy - 1, cy, cy + 1):
                for c in (cz - 1, cz, cz + 1):
                    for j in rejilla.get((a, b, c), ()):
                        q = puntos[j]
                        r2 = (p[0] - q[0]) ** 2 + (p[1] - q[1]) ** 2 + (p[2] - q[2]) ** 2
                        if r2 >= r2max:
                            continue
                        m = normales[j]
                        w = (1.0 - r2 / r2max) ** 2
                        if hacia is not None:
                            w *= (1.0 + m[0] * hacia[0] + m[1] * hacia[1] + m[2] * hacia[2]) / 2.0
                        sx += m[0] * w
                        sy += m[1] * w
                        sz += m[2] * w
                        total += w
        salida[i] = (sx / total, sy / total, sz / total) if total > 1e-12 else (0.0, 0.0, 0.0)
    return salida


def _hacia_fuera(normales, pesos_):
    """Dirección media (normalizada) de las normales de una zona, pesadas con ``pesos_`` [(i, w)]; None si se
    anulan."""
    sx = sum(normales[i][0] * w for i, w in pesos_)
    sy = sum(normales[i][1] * w for i, w in pesos_)
    sz = sum(normales[i][2] * w for i, w in pesos_)
    largo = math.sqrt(sx * sx + sy * sy + sz * sz)
    return (sx / largo, sy / largo, sz / largo) if largo > 1e-9 else None


def _lejos_del_borde(i, p, mapa, y_boca, banda):
    """0 en el borde de los labios (la línea donde se tocan), 1 a ``banda`` o más, con caída suave. Por la piel si
    hay ``mapa``; si no, por la altura."""
    d = mapa.borde_boca(i) if mapa is not None else None
    if d is None:
        d = abs(p[1] - y_boca)
    return _suave(0.0, banda, d)


def _componente(comp, lado, puntos, normales, pos, med, salida, zonas=None, parejas=None):
    """Suma a ``salida`` lo que mueve la componente. ``parejas``: ver :func:`_parejas`; las componentes de los dos
    labios a la vez (sin máscara) igualan junto al borde cada punto con su pareja del otro labio."""
    if comp.mascara is not None:
        parejas = None  # las de un labio solo mueven cada labio por su lado
    if comp.encoger:  # solo mueve en X (hacia el eje): no cruza los labios, cada punto con lo suyo
        _encoger(comp, puntos, pos, med, salida)
        return
    D = med["D"]
    cx, cy, cz = _centro(comp, lado, pos, med)
    rx, ry, rz = (r * D for r in comp.radios)
    s = nombres.SIGNO[lado] or 1.0
    dx, dy, dz = comp.delta[0] * D * s, comp.delta[1] * D, comp.delta[2] * D
    empuje = comp.normal * D if normales is not None else 0.0
    y_boca = med["y_boca"]
    mapa = zonas.lados.mapa if comp.apretar and zonas is not None and zonas.con_boca() else None
    banda = BANDA_APRETAR * D

    def peso(p):
        ux, uy, uz = (p[0] - cx) / rx, (p[1] - cy) / ry, (p[2] - cz) / rz
        q = ux * ux + uy * uy + uz * uz
        return (1.0 - q) ** 2 if q < 1.0 else 0.0

    pesos_ = []
    partes = {}  # los que se igualan con su pareja: {i: [lo suyo, lo de la pareja]}, que suman su peso
    for i, p in enumerate(puntos):
        par = parejas.get(i) if parejas else None
        if par is None:
            ux, uy, uz = (p[0] - cx) / rx, (p[1] - cy) / ry, (p[2] - cz) / rz
            q = ux * ux + uy * uy + uz * uz
            if q >= 1.0:
                continue
            w = (1.0 - q) ** 2
        else:
            t, otro = par
            partes[i] = [peso(p) * (1.0 - t / 2.0), peso(otro) * t / 2.0]
            w = partes[i][0] + partes[i][1]
            if w <= 0.0:
                del partes[i]
                continue
        if comp.mascara is not None:
            if zonas is not None:
                w *= zonas.abajo[i] if comp.mascara == "inf" else 1.0 - zonas.abajo[i]
            elif (comp.mascara == "sup") != (p[1] >= y_boca):
                continue
            if w <= 0.0:
                continue
        if comp.fuera_mandibula:
            f = 1.0 - (zonas.mandibula[i] if zonas is not None and zonas.mandibula is not None
                       else pesos.peso_mandibula(p, pos, med))
            w *= f
            if i in partes:
                partes[i] = [partes[i][0] * f, partes[i][1] * f]
        pesos_.append((i, w))
    suaves = suaves_par = {}
    if empuje:
        hacia = _hacia_fuera(normales, pesos_)
        suaves = _normales_suaves(puntos, normales, [i for i, _ in pesos_], RADIO_NORMALES * D, hacia)
        if partes:
            suaves_par = _normales_suaves(puntos, normales, list(partes), RADIO_NORMALES * D, hacia,
                                          {i: parejas[i][1] for i in partes})
    for i, w in pesos_:
        d = salida.get(i)
        if d is None:
            d = salida[i] = [0.0, 0.0, 0.0]
        d[0] += dx * w
        d[1] += dy * w * (_lejos_del_borde(i, puntos[i], mapa, y_boca, banda) if comp.apretar else 1.0)
        d[2] += dz * w
        if empuje:
            n = suaves[i]
            if i in partes and w > 0.0:  # el empuje por la normal también, a medias con el de la pareja
                (a, b), m = partes[i], suaves_par[i]
                n = tuple(n[k] * a / w + m[k] * b / w for k in range(3))
            d[0] += n[0] * empuje * w
            d[1] += n[1] * empuje * w
            d[2] += n[2] * empuje * w


# junto al borde de los labios (hasta aquí, en D, por la piel), lo que mueven las componentes de los dos labios a
# la vez se iguala con lo que moverían en la pareja del punto en el otro labio (del todo en el borde)
BANDA_PAREJA = 0.12


def _parejas(puntos, med, zonas=None):
    """``{i: (t, pareja)}`` de los puntos de junto al borde de los labios: ``pareja`` es el punto que le toca
    en el otro labio (el mismo, movido lo que separa en su X el borde de su labio del borde del otro) y ``t``
    cuánto se iguala con ella (1 en el borde, 0 a ``BANDA_PAREJA`` por la piel). Vacío sin el borde de la boca.

    Las componentes que mueven los dos labios a la vez (la comisura, la boca entera, la mejilla, el mentón)
    caen con la distancia a su guía. Si el modelo tiene la boca entreabierta, el borde de arriba y el de abajo
    quedan a distinta distancia de la guía (y aun con la boca cerrada, junto a las comisuras el de arriba suele
    quedar más adelante), así que se moverían distinto; en reposo «Cerrar labios» los junta, y uno pasaría por
    encima del otro. Con la media de lo que hace la componente en el punto y en su pareja, los dos bordes se mueven
    igual y siguen juntos; un poco más allá del borde, cada punto vuelve a lo suyo."""
    mapa = zonas.lados.mapa if zonas is not None and zonas.con_boca() else None
    if mapa is None or not mapa.boca:
        return {}
    guardado = getattr(zonas, "_parejas", None)
    if guardado is not None and guardado[0] is puntos and guardado[1] == med["D"]:
        return guardado[2]
    arriba, abajo, esquinas = mapa.boca
    bordes = [sorted((puntos[v][0], puntos[v][1], puntos[v][2]) for v in list(arco) + list(esquinas))
              for arco in (arriba, abajo)]
    banda = BANDA_PAREJA * med["D"]
    salida = {}
    for i, p in enumerate(puntos):
        d = mapa.borde_boca(i)
        lado = mapa.lado_boca(i) if d is not None and d < banda else None
        if not lado:  # lejos del borde, sin lado o justo en la línea (las comisuras)
            continue
        (ya, za), (yb, zb) = (_en_x(borde, p[0]) for borde in bordes)
        s = 1.0 if lado < 0.0 else -1.0  # del labio de arriba al de abajo, o al revés
        salida[i] = (1.0 - _suave(0.0, banda, d), (p[0], p[1] + s * (yb - ya), p[2] + s * (zb - za)))
    zonas._parejas = (puntos, med["D"], salida)
    return salida


def _en_x(borde, x):
    """``(y, z)`` de un borde ``[(x, y, z)]`` ordenado por x, en ``x`` (más allá de sus puntas, el de la
    punta)."""
    if x <= borde[0][0]:
        return borde[0][1], borde[0][2]
    if x >= borde[-1][0]:
        return borde[-1][1], borde[-1][2]
    lo, hi = 0, len(borde) - 1
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if borde[mid][0] <= x:
            lo = mid
        else:
            hi = mid
    a, b = borde[lo], borde[hi]
    t = (x - a[0]) / (b[0] - a[0]) if b[0] > a[0] else 0.0
    return a[1] + t * (b[1] - a[1]), a[2] + t * (b[2] - a[2])


def _cerrar_labios(puntos, med, salida, zonas=None):
    """Junta los labios: cada uno va hasta la mitad del hueco. Con el borde de los labios medido en la
    malla (``zonas``), el hueco de cada punto de la boca es el suyo (no el del centro), así que se tocan a
    lo largo de toda la boca, y cada vértice se mueve con su labio aunque esté por encima o por debajo de la
    línea."""
    hueco = med.get("hueco", 0.0)
    if hueco <= 0.0:
        return
    D = med["D"]
    if zonas is not None and zonas.con_boca():
        mapa = zonas.lados.mapa
        alcance = 0.3 * D
        for i, p in enumerate(puntos):
            d = mapa.borde_boca(i)
            if d is None or d >= alcance:
                continue
            h = mapa.hueco(p[0])
            if h <= 0.0:
                continue
            w = (1.0 - (d / alcance) ** 2) ** 2
            # el lado: los bordes (a medio hueco o más de la línea, por la piel) llegan justo a la mitad; lo de
            # entre los dos (el saco, junto a las comisuras) pasa de un labio al otro poco a poco, sin escalón
            lado = mapa.lado_boca(i)
            banda = max(0.005 * D, 0.5 * h)
            abajo = zonas.abajo[i] if lado is None else pesos.suave(-banda, banda, lado)
            salida[i] = [0.0, (2.0 * abajo - 1.0) * h / 2.0 * w, 0.0]
        return
    cx = max(med["ancho_boca"] / 2.0, 1e-3) * 1.2
    alto = 0.3 * D
    y_boca, z_boca = med["y_boca"], med["z_boca"]
    for i, p in enumerate(puntos):
        if p[2] < z_boca - 0.5 * D:
            continue
        ux, uy = p[0] / cx, (p[1] - y_boca) / alto
        if abs(ux) >= 1.0 or abs(uy) >= 1.0:
            continue
        w = (1.0 - ux * ux) ** 2 * (1.0 - uy * uy) ** 2
        signo = -1.0 if p[1] >= y_boca else 1.0
        salida[i] = [0.0, signo * hueco / 2.0 * w, 0.0]


# hueco mínimo entre la piel de los labios y lo de delante de los dientes (en D)
MARGEN_DIENTES = 0.04


class Dientes(object):
    """Lo más adelantado de los dientes visto de frente (una rejilla en X, Y), para que las formas de la
    boca no metan la piel por detrás de ellos: al fruncir los labios (U, O) las comisuras van hacia
    dentro y, si los dientes están cerca de los labios, los atraviesan.

    ``interiores``: vértices de la cabeza que no son piel (el interior de la boca), que no se tocan.
    """

    def __init__(self, puntos, D, interiores=()):
        self.celda = 0.03 * D
        self.margen = MARGEN_DIENTES * D
        self.interiores = set(interiores)
        self.tabla = {}
        for x, y, z in puntos:
            k = self._clave(x, y)
            if z > self.tabla.get(k, -1e30):
                self.tabla[k] = z

    def _clave(self, x, y):
        return int(math.floor(x / self.celda)), int(math.floor(y / self.celda))

    def z(self, x, y, alrededor=1):
        """Z de lo de delante de los dientes en (x, y), o None si ahí no hay dientes. Con ``alrededor``
        mira también las celdas vecinas (para quedarse del lado seguro)."""
        cx, cy = self._clave(x, y)
        vecinas = range(-alrededor, alrededor + 1)
        zs = [self.tabla.get((cx + i, cy + j)) for i in vecinas for j in vecinas]
        zs = [v for v in zs if v is not None]
        return max(zs) if zs else None

    def falta(self, p, d, suelo=True):
        """Lo que hay que adelantar el punto ``p`` movido ``d`` para que no se meta en los dientes (0 si no hace
        falta). La holgura que tenía en reposo (con los dientes de alrededor) se conserva hasta el margen: lo que
        estaba a un margen o más de lo de delante de los dientes se queda a un margen, y lo que estaba más cerca
        o algo metido (menos que el margen), igual que estaba: la forma no lo mete más, pero tampoco lo saca. Lo
        que estaba más metido (el saco de la boca) no cuenta. Y nunca más de lo que la forma mueve el punto: así
        no hay saltos entre un vértice que la forma apenas mueve y su vecino.

        Con ``suelo``, lo que solo quedaba por detrás de los dientes de una celda vecina (junto a un canto, o
        donde la arcada se curva) no estaba metido en los que tiene detrás: al moverse tampoco acaba por detrás
        de los que tenga detrás entonces (lo justo para no atravesarlos, sin margen)."""
        antes = self.z(p[0], p[1], alrededor=1)
        if antes is not None and p[2] < antes - self.margen:  # ya estaba por detrás (dentro de la boca)
            return 0.0
        x, y, z = p[0] + d[0], p[1] + d[1], p[2] + d[2]
        ahora = self.z(x, y)
        if ahora is None:
            return 0.0
        hueco = self.margen if antes is None else min(self.margen, p[2] - antes)
        f = ahora + hueco - z
        if suelo and hueco < 0.0:
            suyos = self.z(p[0], p[1], alrededor=0)
            if suyos is None or p[2] >= suyos:
                detras = self.z(x, y, alrededor=0)
                if detras is not None:
                    f = max(f, detras - z)
        if f <= 0.0:
            return 0.0
        return min(f, math.sqrt(d[0] * d[0] + d[1] * d[1] + d[2] * d[2]))

    def apartar(self, salida, puntos, suave=0.12, suelo=True):
        """Corrige los deltas de ``salida`` para que la piel que estaba delante de los dientes no acabe
        detrás: la adelanta lo justo (:meth:`falta`, con su ``suelo``), y a los vecinos (hasta ``suave`` D) un
        poco menos, para que no quede un escalón."""
        falta = {}
        for i, d in salida.items():
            if i in self.interiores:
                continue
            f = self.falta(puntos[i], d, suelo)
            if f > 0.0:
                falta[i] = f
        if not falta:
            return
        radio = suave * self.margen / MARGEN_DIENTES
        for i, d in salida.items():
            if i in self.interiores:
                continue
            p = puntos[i]
            mas = falta.get(i, 0.0)
            for j, f in falta.items():
                if f <= mas:
                    continue
                q = puntos[j]
                r2 = ((p[0] - q[0]) ** 2 + (p[1] - q[1]) ** 2 + (p[2] - q[2]) ** 2) / (radio * radio)
                if r2 < 1.0:
                    mas = max(mas, f * (1.0 - r2) ** 2)
            d[2] += mas


def _iguala_labios(forma):
    """Las formas de la boca, las mejillas y el mentón igualan los dos labios junto al borde (:func:`_parejas`).
    Los correctivos de la mandíbula no: actúan con la boca abierta, cuando «Cerrar labios» ya no los junta."""
    return forma.zona in ("boca", "mejillas", "mandibula") and not forma.base.endswith("_corr")


def generar(nombre, puntos, pos, normales=None, med=None, dientes=None, zonas=None):
    """Forma de partida: ``(indices, deltas)`` solo de los vértices que se mueven.

    Con ``dientes`` (un :class:`Dientes`), las formas de la boca no dejan la piel por detrás de ellos. Con
    ``zonas`` (un :class:`Zonas`), las que son solo de un labio lo saben por la piel, no por la altura.
    """
    forma, lado = buscar(nombre)
    med = dict(med or plantillas.medidas(pos))
    salida = {}
    if forma.base == "cerrar_labios":
        _cerrar_labios(puntos, med, salida, zonas)
    elif forma.base == "boca_cerrada_corr":
        _boca_cerrada(puntos, pos, med, salida, zonas)
    else:
        lados = (lado,) if forma.lateral else None
        parejas = _parejas(puntos, med, zonas) if _iguala_labios(forma) else None
        for comp in forma.componentes:
            if lados is not None:
                lado_comp = nombres.espejo("x_" + lado)[-1] if comp.centro.startswith("O:") else lado
                _componente(comp, lado_comp, puntos, normales, pos, med, salida, zonas, parejas)
            elif comp.centro.startswith("C:"):
                _componente(comp, "C", puntos, normales, pos, med, salida, zonas, parejas)
            else:  # componente lateral de una forma de centro: a los dos lados
                for l in nombres.LADOS:
                    _componente(comp, l, puntos, normales, pos, med, salida, zonas, parejas)
    if dientes is not None and forma.zona == "boca" and forma.modulo != "mandibula":
        # cerrar_labios está puesta en reposo: su empuje es la cara en reposo, y se queda con la holgura de
        # alrededor tal cual (con el suelo de los dientes de detrás cambia el reposo, y con él todas las poses)
        dientes.apartar(salida, puntos, suelo=forma.base != "cerrar_labios")
    indices = sorted(i for i, d in salida.items() if abs(d[0]) + abs(d[1]) + abs(d[2]) > 1e-7)
    return indices, [tuple(salida[i]) for i in indices]


def pupila(puntos, centro, cantidad, angulo=40.0):
    """Pupila más grande (``cantidad`` > 0) o más pequeña (< 0) en un ojo que mira a +Z: los vértices
    de la parte de delante se abren (o se cierran) alrededor del eje, sin salirse de la esfera.
    Devuelve ``(indices, deltas)``."""
    limite = math.radians(angulo)
    indices, deltas = [], []
    for i, p in enumerate(puntos):
        v = (p[0] - centro[0], p[1] - centro[1], p[2] - centro[2])
        r = math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])
        if r < 1e-9 or v[2] <= 0.0:
            continue
        theta = math.acos(max(-1.0, min(1.0, v[2] / r)))
        if theta >= limite or theta < 1e-6:
            continue
        nuevo = theta + cantidad * theta * (1.0 - theta / limite)
        lateral = math.sqrt(v[0] * v[0] + v[1] * v[1])
        ux, uy = v[0] / lateral, v[1] / lateral
        q = (r * math.sin(nuevo) * ux, r * math.sin(nuevo) * uy, r * math.cos(nuevo))
        d = (q[0] - v[0], q[1] - v[1], q[2] - v[2])
        if abs(d[0]) + abs(d[1]) + abs(d[2]) > 1e-9:
            indices.append(i)
            deltas.append(d)
    return indices, deltas


def apertura_suelta(pos, med):
    """Apertura de la mandíbula (en unidades del control, 0 a 1) a la que «Cerrar labios» ya no hace falta:
    cuando la mandíbula ha bajado el labio de abajo lo que medía el hueco entre los labios. None sin hueco."""
    hueco = med.get("hueco", 0.0)
    if hueco <= 0.0:
        return None
    piv, lab = pos["L_mandibula"], pos["C_labio_inf"]
    ry, rz = lab[1] - piv[1], lab[2] - piv[2]

    def baja(t):
        a = math.radians(controles.ANGULO_MANDIBULA * t)
        return ry - (ry * math.cos(a) - rz * math.sin(a))

    if baja(1.0) <= hueco:
        return 1.0
    lo, hi = 0.0, 1.0
    for _ in range(40):
        mid = (lo + hi) / 2.0
        if baja(mid) < hueco:
            lo = mid
        else:
            hi = mid
    return max(hi, 0.05)


def _suave(e0, e1, x):
    return pesos.suave(e0, e1, x)


def _sigue_mandibula(puntos, indices, pos, med, mandibula=None, lados=None):
    """``{i: lo que el vértice va con la mandíbula}`` de los ``indices``.

    Con ``mandibula`` (``Zonas.mandibula``, que de la tabla de pesos entera saca lo que sigue de verdad a la
    mandíbula, retoques incluidos: ``pesos.mandibula_efectiva``), ese mismo. Sin ella, el peso de la mandíbula de
    ``pesos.peso_mandibula`` (sin capa de retoque)."""
    if mandibula is not None:
        return {i: mandibula[i] for i in indices}
    D = med["D"]
    salida = {}
    for i in indices:
        p = puntos[i]
        fy = lados.abajo(i, pesos.banda_mandibula(p[0], D, lados.cx)) if lados is not None else None
        salida[i] = pesos.peso_mandibula(p, pos, med, fy)
    return salida


def _boca_cerrada(puntos, pos, med, salida, zonas=None):
    """Correctivo de la mandíbula cerrada más allá del reposo, del todo (translateY = CIERRE_MANDIBULA): en
    reposo los labios ya se tocan (o los junta «Cerrar labios»), así que no suben con ella, se aprietan; lo que
    sube es el mentón. Cada vértice cerca de la línea de la boca deshace lo que la mandíbula lo mueve (con lo que
    la sigue: ``_sigue_mandibula``). Los deltas van antes del skin: se corrigen con el giro."""
    D = med["D"]
    mapa = zonas.lados.mapa if zonas is not None and zonas.con_boca() else None
    y_boca, z_boca = med["y_boca"], med["z_boca"]
    cx = max(med["ancho_boca"] / 2.0, 1e-3)
    cuanto = {}
    for i, p in enumerate(puntos):
        x, y, z = p
        if z < z_boca - 0.6 * D:
            continue
        if mapa is not None:  # por la piel: el labio se enrolla hacia dentro
            d = mapa.borde_boca(i)
            cerca = 0.0 if d is None else 1.0 - _suave(0.1 * D, 0.45 * D, d)
        else:
            cerca = 1.0 - _suave(0.0, 0.3 * D, abs(y - y_boca))
        f = cerca * (1.0 - _suave(1.0, 1.5, abs(x) / cx))
        if f > 1e-4:
            cuanto[i] = f
    sigue = _sigue_mandibula(puntos, sorted(cuanto), pos, med, zonas.mandibula if zonas is not None else None,
                             zonas.lados if zonas is not None else None)
    piv = pos["L_mandibula"]
    t = controles.CIERRE_MANDIBULA
    ang = math.radians(-controles.ANGULO_MANDIBULA * t)
    co, se = math.cos(ang), math.sin(ang)
    avance = -controles.AVANCE_APERTURA * D * t
    for i, f in cuanto.items():
        w = min(sigue[i], 1.0)
        if w <= 1e-4:
            continue
        # lo que la mandíbula mueve el punto (giro alrededor del pivote y hacia atrás)
        ry, rz = puntos[i][1] - piv[1], puntos[i][2] - piv[2]
        gy = ry * co - rz * se - ry
        gz = ry * se + rz * co - rz + avance
        ty, tz = -f * w * gy, -f * w * gz
        # antes del skin: (1 - w)·d + w·giro(d) = t
        a, b = 1.0 - w + w * co, w * se
        det = a * a + b * b
        salida[i] = [0.0, (a * ty + b * tz) / det, (-b * ty + a * tz) / det]


def pegar_labios(puntos, pos, med, banda, n=N_PEGAR, zonas=None):
    """Forma de una franja de labios pegajosos: ``(indices, deltas)``.

    Con la mandíbula abierta a ``APERTURA_PEGAR``, cada labio va hasta la mitad del hueco que
    abre la mandíbula, así que se tocan. Los deltas van antes del skin: se corrigen con el giro
    de la mandíbula para que, ya deformados, caigan donde deben. Con ``zonas`` (y lo que sigue cada
    vértice a la mandíbula, retoques incluidos: ``Zonas.mandibula``), la pareja de cada vértice en el
    otro labio se busca por la piel.
    """
    mand = zonas.mandibula if zonas is not None else None
    mapa = zonas.lados.mapa if zonas is not None and zonas.con_boca() else None
    D = med["D"]
    y_boca, z_boca = med["y_boca"], med["z_boca"]
    cx = max(med["ancho_boca"] / 2.0, 1e-3)
    medio_hueco = med.get("hueco", 0.0) / 2.0
    piv = pos["L_mandibula"]
    py, pz = piv[1], piv[2]
    ang = math.radians(controles.ANGULO_MANDIBULA * APERTURA_PEGAR)
    co, se = math.cos(ang), math.sin(ang)
    avance = controles.AVANCE_APERTURA * D * APERTURA_PEGAR
    centro = (banda - 1) / float(max(n - 1, 1))  # 0 = centro de la boca, 1 = comisura
    indices, deltas = [], []
    for i, p in enumerate(puntos):
        x, y, z = p
        if z < z_boca - 0.45 * D:
            continue
        u = abs(x) / cx
        franja = max(0.0, 1.0 - abs(u - centro) * (n - 1))
        if banda == n and u > 1.0:
            franja = 1.0
        if franja <= 0.0:
            continue
        if mapa is not None:  # por la piel la distancia es mayor que de alto (el labio se enrolla hacia dentro)
            d = mapa.borde_boca(i)
            cerca = 0.0 if d is None else 1.0 - _suave(0.1 * D, 0.45 * D, d)
        else:
            cerca = 1.0 - _suave(0.0, 0.3 * D, abs(y - y_boca) - medio_hueco)
        f = franja * cerca * (1.0 - _suave(0.9, 1.15, u))
        if f <= 1e-4:
            continue
        if mand is not None:
            w = mand[i]
            j = zonas.lados.pareja(i)
            wp = mand[j] if j is not None else pesos.peso_mandibula((x, 2.0 * y_boca - y, z), pos, med)
        else:
            w = pesos.peso_mandibula(p, pos, med)
            wp = pesos.peso_mandibula((x, 2.0 * y_boca - y, z), pos, med)  # el punto del otro labio
        if abs(wp - w) < 1e-4:
            continue
        # cuánto abre la mandíbula en la línea de la boca
        ry, rz = y_boca - py, z - pz
        gy = ry * co - rz * se - ry
        gz = ry * se + rz * co - rz + avance
        k = f * (wp - w) / 2.0
        ty, tz = k * gy, k * gz
        # antes del skin: (1 - w)·d + w·giro(d) = t
        a, b = 1.0 - w + w * co, w * se
        det = a * a + b * b
        dy, dz = (a * ty + b * tz) / det, (-b * ty + a * tz) / det
        indices.append(i)
        deltas.append((0.0, dy, dz))
    return indices, deltas

