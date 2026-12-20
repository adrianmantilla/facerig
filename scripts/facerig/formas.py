"""Blendshapes de FaceRig: lista de formas y sus formas de partida. No depende de Maya.

Cada forma de partida es una suma de «componentes»: una zona elipsoidal alrededor de una guía
con caída suave, que desplaza los vértices un vector (y, si se pide, a lo largo de su normal).
Las medidas van en unidades de D (distancia vertical ojo-boca), así sirven para cabezas
realistas y cartoon de cualquier tamaño. El usuario las esculpe después encima.

Las formas laterales se definen para el lado izquierdo; las del derecho salen con la X
cambiada de signo y las guías del otro lado.
"""

import bisect
import copy
import math
from collections import namedtuple

from facerig import controles, nombres, pesos, plantillas

# centro: base de guía lateral («comisura») o de centro («C:labio_sup»); «C:boca» es el centro de la boca;
# «X:labio_sup» / «X:labio_inf», el tramo del labio entre el centro y la comisura de ese lado;
# «O:comisura», la guía del otro lado (para formas laterales que tiran de los dos lados)
# radios y delta en unidades de D; normal = empuje a lo largo de la normal (en D)
# mascara: None, "sup" (por encima de la línea de la boca) o "inf"; en las cejas, "tramo": la interior, la media y
#   la exterior se reparten la ceja en lugar de solaparse (``_tramo_ceja``)
# desplazar: mover el centro de la zona (en D) respecto a la guía
# fuera_mandibula: solo mueve lo que no va con la mandíbula (peso de la mandíbula 0 = mueve del todo)
# encoger: estrecha la boca hacia su eje (lo que entra la comisura, en D). Cada punto se mueve en X en proporción
#   a su distancia al eje (dx = -k·x·W, con W = 1 hasta las comisuras): nada cruza el centro ni se dobla, por
#   ancha o estrecha que sea la boca. Va con centro «C:boca»; radios: caída por fuera de las comisuras (X), en
#   alto (Y) y hacia atrás (Z). En una forma lateral, solo la mitad de la boca de su lado; negativo, la ensancha
#   (la comisura sale y el labio de ese lado se estira por igual del centro a la comisura)
# apretar: los labios ya se tocan (en reposo están cerrados): lo que la componente acerca un labio al otro no
#   mueve su borde, aprieta el labio (el borde se queda y lo de más arriba o más abajo baja o sube), así no se
#   cruzan. Solo para componentes con máscara de labio
# arco: con encoger, cuánto sigue la boca su arco al estrecharse (de 0 a 1). La boca va en arco, sobre los dientes:
#   la comisura queda detrás del centro de los labios. Con arco, al entrar, cada punto sale hacia delante lo que el
#   arco sube en su camino (``arco`` de eso); con 0, solo en X, la comisura se queda atrás, en un hoyo afilado
# fuera_boca: la componente (lateral) solo mueve lo que queda por fuera de su comisura: nada entre las comisuras (ni la
#   comisura misma) y del todo a ``fuera_boca`` D por fuera, poco a poco. Así lo que empuja el carrillo no mueve la boca
# arrugas: (modo, onda, hondo): en vez de mover la zona, le hace arrugas por la normal. ``onda``, la distancia entre
#   arrugas (en D; en el abanico, en grados), y ``hondo``, lo que entran (en D). Modos: «h», líneas horizontales (la
#   frente, la nariz); «v», verticales (el entrecejo); «abanico», líneas que salen del centro (patas de gallo);
#   «hoyuelos», la piel de naranja de la barbilla; «surco», el surco nasogeniano (de la aleta a la comisura: se hunde
#   y la mejilla de su lado se abulta). En mallas con pocos vértices para su onda se apagan (``_finura``)
Componente = namedtuple("Componente",
                        "centro radios delta normal mascara desplazar fuera_mandibula encoger apretar arco fuera_boca "
                        "arrugas")
Forma = namedtuple("Forma", "base lateral zona modulo componentes")


def C(centro, radios, delta=(0.0, 0.0, 0.0), normal=0.0, mascara=None, desplazar=(0.0, 0.0, 0.0),
      fuera_mandibula=False, encoger=0.0, apretar=False, arco=0.0, fuera_boca=0.0, arrugas=None):
    return Componente(centro, radios, delta, normal, mascara, desplazar, fuera_mandibula, encoger, apretar, arco,
                      fuera_boca, arrugas)


# encoger: la boca se estrecha como mucho hasta el 40 % de su ancho (k ≤ 0,6)
ENCOGER_MAX = 0.6
# arco: lo que sale hacia delante la boca al estrecharse cae hacia atrás hasta aquí (en D, por detrás de las
# comisuras), mucho más despacio que lo que entra en X. Sin caída, todo lo que estaba a la altura de la boca iba hacia
# delante, también la nuca (en N1, 0,084 D con la U) y el fondo del saco de la boca
ARCO_FONDO = 1.0
# apretar: el borde de los labios no se mueve y lo que está a esta distancia (en D, por la piel) se mueve del todo
BANDA_APRETAR = 0.1


LS, LI = "C:labio_sup", "C:labio_inf"

# sonrisa: lo que sube la comisura (en D) y cómo cae alrededor (radios, en D). Hacia el centro de la boca cae en
# 0,45 D y los dos labios suben igual (con las dos comisuras, el centro 0,13 D): la línea de la boca sigue redonda.
# Cayendo antes (0,40 D), se quebraba en V y, con la mandíbula de lado, los labios se cruzaban más (en
# CHICO_REALISTA, nota 8,0 → 14,2). Con la boca abierta, en el labio de abajo cae en SONRISA_RADIO_ABIERTA
# (``sonrisa_abierta_corr``). SONRISA_ATRAS: lo que va hacia atrás la comisura (en D), con la boca abierta del todo
# deshecho por el mismo correctivo
SONRISA_SUBE = 0.16
SONRISA_RADIOS = (0.45, 0.35, 0.45)
SONRISA_RADIO_ABIERTA = 0.35
SONRISA_ATRAS = 0.05

# Nariz y frente (en D). La punta y el tabique (la columela, que cae por debajo de la punta hasta el labio) se mueven
# con PUNTA_RADIOS alrededor de la guía de la nariz; TABIQUE baja el centro para que mueva sobre todo el tabique. Las
# aletas, con NARIZ_RADIOS. La frente sube y baja con cada tramo de la ceja menos que ella, hasta FRENTE por encima
# (la caída llega al nacimiento del pelo); la máscara del párpado de la ceja también la frena junto al ojo
PUNTA_RADIOS = (0.16, 0.14, 0.22)
TABIQUE = (0.0, -0.06, -0.02)
NARIZ_RADIOS = (0.14, 0.12, 0.14)
FRENTE_RADIOS = (0.24, 0.40, 0.35)
FRENTE = (0.0, 0.35, -0.02)

FORMAS = (
    # boca (por lado)
    # sonrisa: la comisura sale (su mitad de la boca se ensancha por igual: ver _encoger), sube (SONRISA_SUBE) y va
    # algo hacia atrás (SONRISA_ATRAS)
    Forma("sonrisa", True, "boca", "boca", (
        C("C:boca", (0.45, 0.35, 0.45), encoger=-0.10),
        C("comisura", (0.45, 0.35, 0.45), (0.0, 0.0, -SONRISA_ATRAS)),
        C("comisura", SONRISA_RADIOS, (0.0, SONRISA_SUBE, 0.0)),
        C("mejilla", (0.40, 0.30, 0.40), (0.0, 0.05, 0.03)),
        # la aleta de la nariz sube y se abre algo con la comisura (la nariz no se queda quieta al sonreír)
        C("aleta", NARIZ_RADIOS, (0.010, 0.016, -0.004)))),
    Forma("tristeza", True, "boca", "boca", (
        C("comisura", (0.40, 0.35, 0.40), (0.02, -0.15, 0.0)),)),
    Forma("estirar", True, "boca", "boca", (
        C("C:boca", (0.45, 0.30, 0.40), encoger=-0.14),
        C("comisura", (0.45, 0.30, 0.40), (0.0, -0.02, -0.05)))),
    # mejillas y nariz
    Forma("mejilla_arriba", True, "mejillas", "mejillas", (
        C("mejilla", (0.42, 0.35, 0.42), (0.0, 0.08, 0.02)),)),
    # hinchar: el aire empuja el carrillo (por fuera de la comisura, a su altura; no el pómulo) hacia fuera y algo
    # hacia delante, todo en la misma dirección: por la normal de cada punto, junto al pliegue nasolabial las
    # normales se cruzan y desde unos 0,16 D salen dobleces (así, ni con 0,22 D). La boca no se mueve (fuera_boca:
    # los labios la tienen cerrada): antes la zona llegaba a la comisura y la sacaba 0,12 D, la boca se ensanchaba y,
    # con fruncir_U («soplar»), no llegaba a fruncirse. Lo que no se mueve junto a la boca se compensa algo más fuerte
    # (0,20 D en vez de 0,17 D), pero no del todo: la máscara va por X y a 0,15 D por fuera de la comisura deja 0,26
    # y a 0,25 D, 0,58. De 0,15 D a 0,25 D el carrillo se hincha la mitad que antes (CHICO_REALISTA: 0,08-0,11 D
    # frente a 0,19 D; el máximo, 0,12 D frente a 0,19 D, y en otras cabezas 0,095 D) y desde 0,30 D, como antes
    Forma("hinchar", True, "mejillas", "mejillas", (
        C("mejilla", (0.55, 0.50, 0.55), (0.20, 0.0, 0.09), desplazar=(0.08, -0.35, 0.0), fuera_boca=0.45),)),
    # chupar el carrillo (lo contrario de hinchar, con la misma zona): se mete hacia dentro por la normal, sin mover
    # la boca. También lo mete algo la U (``controles.REACCIONES``)
    Forma("mejilla_chupar", True, "mejillas", "mejillas", (
        C("mejilla", (0.50, 0.45, 0.50), normal=-0.05, desplazar=(0.08, -0.32, 0.0), fuera_boca=0.40),)),
    Forma("arrugar_nariz", True, "nariz", "mejillas", (
        C("aleta", (0.22, 0.20, 0.22), (0.0, 0.07, 0.01)),
        C("ceja_int", (0.25, 0.20, 0.25), (0.0, -0.04, 0.0)),
        # la punta sube con las aletas (con los dos lados, 0,024 D)
        C("C:nariz", PUNTA_RADIOS, (0.0, 0.012, 0.0)))),
    # cejas
    # subir y bajar cada tramo (el control de la ceja entera sube los tres a la vez: juntos suben toda la ceja lo
    # mismo, ``_tramo_ceja``)
    Forma("ceja_int_subir", True, "cejas", "cejas", (
        C("ceja_int", (0.28, 0.25, 0.30), (0.0, 0.10, 0.0), mascara="tramo"),
        C("ceja_int", FRENTE_RADIOS, (0.0, 0.03, 0.0), desplazar=FRENTE))),
    Forma("ceja_med_subir", True, "cejas", "cejas", (
        C("ceja_med", (0.30, 0.25, 0.30), (0.0, 0.10, 0.0), mascara="tramo"),
        C("ceja_med", FRENTE_RADIOS, (0.0, 0.03, 0.0), desplazar=FRENTE))),
    Forma("ceja_ext_subir", True, "cejas", "cejas", (
        C("ceja_ext", (0.28, 0.25, 0.30), (0.0, 0.09, 0.0), mascara="tramo"),
        C("ceja_ext", FRENTE_RADIOS, (0.0, 0.025, 0.0), desplazar=FRENTE))),
    Forma("ceja_bajar", True, "cejas", "cejas", (C("ceja_med", (0.60, 0.25, 0.40), (0.0, -0.08, 0.01)),)),
    # bajar cada tramo por separado (enfado: la punta de dentro baja y la de fuera no). La de dentro cae en alto con
    # 0,30 D (no 0,25): en la rabia baja junto con ceja_juntar, la ceja de arrugar_nariz y la de ojo_apretar, y con
    # la caída más corta la piel de entre las cejas se encogía de golpe y se doblaba (O2: 6 caras dadas la vuelta en
    # el entrecejo; con 0,30, ninguna, y la guía baja lo mismo)
    Forma("ceja_int_bajar", True, "cejas", "cejas", (
        C("ceja_int", (0.28, 0.30, 0.30), (-0.015, -0.08, 0.01), mascara="tramo"),
        C("ceja_int", FRENTE_RADIOS, (0.0, -0.015, 0.0), desplazar=FRENTE))),
    Forma("ceja_med_bajar", True, "cejas", "cejas", (
        C("ceja_med", (0.30, 0.25, 0.30), (0.0, -0.08, 0.01), mascara="tramo"),
        C("ceja_med", FRENTE_RADIOS, (0.0, -0.015, 0.0), desplazar=FRENTE))),
    Forma("ceja_ext_bajar", True, "cejas", "cejas", (
        C("ceja_ext", (0.28, 0.25, 0.30), (0.0, -0.07, 0.0), mascara="tramo"),
        C("ceja_ext", FRENTE_RADIOS, (0.0, -0.012, 0.0), desplazar=FRENTE))),
    Forma("ceja_juntar", True, "cejas", "cejas", (C("ceja_int", (0.35, 0.25, 0.30), (-0.07, -0.02, 0.01)),)),
    # boca (centro)
    # fruncir: las comisuras entran encogiendo la boca hacia su eje (si entraran cada una con su elipse, en las
    # bocas estrechas los puntos del centro pasarían al otro lado y el labio se doblaría)
    Forma("fruncir_O", False, "boca", "boca", (
        C("C:boca", (0.40, 0.35, 0.40), encoger=0.12),
        C("C:nariz", PUNTA_RADIOS, (0.0, -0.010, 0.0), desplazar=TABIQUE),
        C("comisura", (0.40, 0.35, 0.40), (0.0, 0.0, 0.04)),
        C(LS, (0.50, 0.18, 0.30), (0.0, 0.0, 0.06), mascara="sup"),
        C(LI, (0.50, 0.18, 0.30), (0.0, 0.0, 0.06), mascara="inf"))),
    # la U redonda: la boca entra menos que antes (0,20 D, con la comisura en un hoyo: la boca en rombo y un pliegue
    # en V en el filtrum) y las comisuras salen hacia delante siguiendo el arco de la boca; lo que entra la mejilla
    # se reparte más lejos (en X y en alto), así no se estira junto a las comisuras ni se pliega el filtrum
    Forma("fruncir_U", False, "boca", "boca", (
        C("C:boca", (0.75, 0.45, 0.45), encoger=0.13, arco=0.6),
        C("C:nariz", PUNTA_RADIOS, (0.0, -0.010, 0.0), desplazar=TABIQUE),
        C("comisura", (0.45, 0.35, 0.45), (0.0, 0.0, 0.05)),
        C(LS, (0.50, 0.20, 0.30), (0.0, 0.0, 0.12), mascara="sup"),
        C(LI, (0.50, 0.20, 0.30), (0.0, 0.0, 0.12), mascara="inf"))),
    Forma("labio_sup_arriba", False, "boca", "boca", (
        C(LS, (0.55, 0.20, 0.35), (0.0, 0.09, 0.02), mascara="sup"),
        C("C:nariz", PUNTA_RADIOS, (0.0, 0.015, 0.0), desplazar=TABIQUE))),
    Forma("labio_sup_abajo", False, "boca", "boca", (
        C(LS, (0.55, 0.20, 0.35), (0.0, -0.05, 0.0), mascara="sup"),
        C("C:nariz", PUNTA_RADIOS, (0.0, -0.012, 0.0), desplazar=TABIQUE))),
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
        # la punta de la nariz y el tabique bajan algo con la boca (los tira el labio de arriba)
        C("C:nariz", PUNTA_RADIOS, (0.0, -0.014, 0.0), desplazar=TABIQUE),
        # garganta: al bajar el mentón, el rincón entre la papada y el cuello baja también
        # (si no, queda un pellizco en ángulo cerrado)
        C("C:menton", (0.56, 0.40, 0.56), (0.0, -0.10, 0.0), desplazar=(0.0, -0.03, -0.65),
          fuera_mandibula=True))),
    # correctivo de la sonrisa con la boca abierta (por lado): con los labios juntos, el de abajo sube con el de
    # arriba lo que sube la comisura; abierta, va con la mandíbula y, subiendo así, tapaba en el centro los dientes de
    # abajo que se veían a los lados (la risa). Abierta del todo, en el labio de abajo lo que sube cae en
    # SONRISA_RADIO_ABIERTA en lugar de SONRISA_RADIOS: la comisura sube igual y el centro, con las dos, 0,05 D en
    # lugar de 0,13 D. Y la comisura ya no va hacia atrás (lo deshace, con la misma elipse que la sonrisa): abierta,
    # iba atrás por detrás de la mejilla, que sube y va hacia delante, y en 3/4 la del fondo quedaba en un pliegue
    # oscuro (la risa de CHICO_REALISTA). Solo con la boca abierta: controles.SOLO_AL_ABRIR
    Forma("sonrisa_abierta_corr", True, "boca", "mandibula", (
        C("comisura", SONRISA_RADIOS, (0.0, -SONRISA_SUBE, 0.0), mascara="inf"),
        C("comisura", (SONRISA_RADIO_ABIERTA,) + SONRISA_RADIOS[1:], (0.0, SONRISA_SUBE, 0.0), mascara="inf"),
        C("comisura", (0.45, 0.35, 0.45), (0.0, 0.0, SONRISA_ATRAS)))),
    Forma("cerrar_labios", False, "boca", "boca", ()),  # especial: depende del hueco entre labios
    # correctivo de la mandíbula cerrada más allá del reposo (translateY > 0): los labios ya se tocan, así que no
    # suben con ella (especial: deshace lo que la mandíbula los mueve)
    Forma("boca_cerrada_corr", False, "boca", "mandibula", ()),
    # correctivos de la mandíbula atrás (translateZ < 0) y de lado (translateX, hacia ese lado): los dientes de
    # arriba no se mueven, así que el labio de abajo no se mete en ellos ni pasa por encima del de arriba; de
    # lado, la comisura hacia la que va la mandíbula la sigue y la otra se queda. De lado van en dos: lo que
    # sigue la comisura y adelanta el labio, y lo que baja su borde (los labios, que solo se tocan con la boca
    # cerrada). Especiales: _mandibula_movida; se aflojan al abrir la boca: controles.AFLOJAR_AL_ABRIR
    Forma("mandibula_atras_corr", False, "boca", "mandibula", ()),
    Forma("mandibula_lado_corr", True, "boca", "mandibula", ()),
    Forma("mandibula_lado_labios_corr", True, "boca", "mandibula", ()),
    # y lo que le falta a «atrás» con la mandíbula cerrada más allá del reposo: el giro de cerrar inclina hacia arriba
    # lo que adelanta el labio de abajo (va antes del skin) y se le sube al de arriba. Especial: _mandibula_movida;
    # solo al cerrar: controles.SOLO_AL_CERRAR
    Forma("mandibula_atras_cerrada_corr", False, "boca", "mandibula", ()),
    # labios por tramos (izquierda y derecha; el del centro mueve el labio entero)
    Forma("labio_sup_tramo_arriba", True, "boca", "boca", (
        C("X:labio_sup", (0.22, 0.20, 0.30), (0.0, 0.075, 0.015), mascara="sup"),
        C("aleta", NARIZ_RADIOS, (0.0, 0.018, 0.0)))),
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
    # ojo muy abierto (sorpresa, miedo): la piel de entre el párpado y la ceja sube con el párpado de arriba (lo
    # sube su control) y el pliegue se recoge; la frente, un poco. Centrada en la ceja: no mueve el filo del párpado
    Forma("ojo_abrir", True, "ojos", "ojos", (
        C("ceja_med", (0.42, 0.20, 0.35), (0.0, 0.035, 0.006), desplazar=(0.0, -0.10, 0.0)),
        C("ceja_med", FRENTE_RADIOS, (0.0, 0.008, 0.0), desplazar=FRENTE))),
    # la piel de alrededor del ojo sigue a la mirada (ojo carnoso): mirando arriba, el pliegue de encima del párpado
    # sube y la piel de debajo del párpado de abajo, algo; mirando abajo, al revés. Ni el filo de un párpado ni el
    # del otro (los mueven sus joints). Las mueve la mirada (``controles.REACCIONES``)
    Forma("ojo_mira_arriba", True, "ojos", "ojos", (
        C("ceja_med", (0.40, 0.18, 0.32), (0.0, 0.018, 0.004), desplazar=(0.0, -0.12, 0.0)),
        C("parpado_inf", (0.38, 0.16, 0.30), (0.0, 0.012, 0.0), desplazar=(0.0, -0.19, 0.0)))),
    Forma("ojo_mira_abajo", True, "ojos", "ojos", (
        C("ceja_med", (0.40, 0.18, 0.32), (0.0, -0.014, 0.002), desplazar=(0.0, -0.12, 0.0)),
        C("parpado_inf", (0.38, 0.16, 0.30), (0.0, -0.012, 0.0), desplazar=(0.0, -0.19, 0.0)))),
    # aletas de la nariz
    Forma("aleta_abrir", True, "nariz", "mejillas", (C("aleta", (0.17, 0.15, 0.17), (0.035, 0.01, 0.0), normal=0.01),)),
    Forma("aleta_cerrar", True, "nariz", "mejillas", (C("aleta", (0.17, 0.15, 0.17), (-0.03, 0.0, 0.0)),)),
    # punta de la nariz (con el tabique, que cae con ella): arriba, abajo y de lado
    Forma("nariz_punta_arriba", False, "nariz", "mejillas", (
        C("C:nariz", PUNTA_RADIOS, (0.0, 0.045, -0.005)),
        C("aleta", NARIZ_RADIOS, (0.0, 0.012, 0.0)))),
    Forma("nariz_punta_abajo", False, "nariz", "mejillas", (C("C:nariz", PUNTA_RADIOS, (0.0, -0.040, 0.0)),)),
    Forma("nariz_punta_lado", True, "nariz", "mejillas", (C("C:nariz", PUNTA_RADIOS, (0.040, 0.0, 0.0)),)),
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

    # --- reacción: lo que el gesto arrastra en el resto de la cara (la piel es una sola). Van aparte de su gesto,
    # con los mismos controles, para poder bajarlas o subirlas todas con «reactividad» en el control de la cabeza
    # (``MULTIPLICADORES``) y esculpirlas por separado
    # sonrisa: la mejilla sube y sale, empuja el párpado de abajo (el ojo se cierra algo) y la esquina del ojo se
    # arruga hacia dentro; la aleta sube y la barbilla se estira hacia ese lado
    Forma("sonrisa_reac", True, "boca", "boca", (
        C("mejilla", (0.55, 0.42, 0.50), (0.0, 0.05, 0.035)),
        C("parpado_inf", (0.42, 0.24, 0.32), (0.0, 0.04, 0.01), desplazar=(0.0, -0.10, 0.0)),
        C("ojo", (0.22, 0.24, 0.30), (-0.02, 0.008, 0.0), desplazar=(0.32, 0.0, 0.1)),
        C("aleta", NARIZ_RADIOS, (0.008, 0.014, 0.0)),
        # la barbilla y el cuello de ese lado se estiran hacia la comisura
        C("C:menton", (0.45, 0.50, 0.45), (0.018, 0.012, 0.0), desplazar=(0.22, -0.12, -0.05)),
        # y la sien y la piel de delante de la oreja se llevan algo hacia delante
        C("mejilla", (0.35, 0.45, 0.35), (-0.01, 0.015, 0.012), desplazar=(0.45, 0.25, -0.35)))),
    # tristeza: la barbilla sube y empuja el labio de abajo (que se abomba), se hace un pliegue bajo la comisura y la
    # mejilla cae un poco
    Forma("tristeza_reac", True, "boca", "boca", (
        C("C:menton", (0.30, 0.25, 0.30), (0.0, 0.04, 0.022), desplazar=(0.08, 0.12, 0.0)),
        C(LI, (0.35, 0.18, 0.30), (0.0, 0.018, 0.018), mascara="inf", apretar=True, desplazar=(0.10, 0.0, 0.0)),
        C("comisura", (0.15, 0.18, 0.20), normal=-0.016, desplazar=(0.05, -0.13, 0.0)),
        C("mejilla", (0.50, 0.40, 0.45), (0.0, -0.03, 0.0)))),
    # estirar (miedo): la boca tira del cuello, que se tensa
    Forma("estirar_reac", True, "boca", "boca", (
        C("C:menton", (0.40, 0.45, 0.45), (0.015, -0.025, 0.0), desplazar=(0.25, -0.25, -0.1)),
        C("mejilla", (0.45, 0.40, 0.45), (0.012, -0.02, -0.01), desplazar=(0.0, -0.2, 0.0)))),
    # arrugar la nariz: sube el labio de arriba de ese lado, la mejilla y el párpado de abajo
    Forma("arrugar_nariz_reac", True, "nariz", "mejillas", (
        C("X:labio_sup", (0.25, 0.20, 0.30), (0.0, 0.03, 0.01), mascara="sup"),
        C("mejilla", (0.45, 0.38, 0.45), (0.0, 0.05, 0.02)),
        C("parpado_inf", (0.40, 0.22, 0.32), (0.0, 0.03, 0.008), desplazar=(0.0, -0.10, 0.0)))),
    # cejas arriba: la frente entera se desliza hacia arriba hasta la coronilla
    Forma("ceja_subir_reac", True, "cejas", "cejas", (
        C("ceja_med", (0.45, 0.55, 0.45), (0.0, 0.02, 0.0), desplazar=(0.0, 0.65, -0.05)),)),
    # cejas abajo y juntas: el puente de la nariz se encoge
    Forma("ceja_bajar_reac", True, "cejas", "cejas", (
        C("ceja_int", (0.16, 0.16, 0.20), (-0.006, -0.015, 0.006), desplazar=(-0.10, -0.12, 0.0)),)),
    # boca abierta: las mejillas se vacían, el párpado de abajo baja un poco y las aletas bajan
    Forma("boca_abierta_reac", False, "boca", "mandibula", (
        C("mejilla", (0.38, 0.35, 0.40), normal=-0.025, desplazar=(0.06, -0.28, 0.0), fuera_boca=0.3),
        C("parpado_inf", (0.40, 0.20, 0.30), (0.0, -0.014, 0.0), desplazar=(0.0, -0.15, 0.0)),
        # el cuello se estira por delante
        C("C:menton", (0.50, 0.45, 0.50), (0.0, -0.035, 0.0), desplazar=(0.0, -0.45, -0.25), fuera_mandibula=True),
        C("aleta", NARIZ_RADIOS, (-0.004, -0.008, 0.0)))),
    # fruncir: los labios se abultan (el volumen se conserva) y los carrillos se meten
    Forma("fruncir_reac", False, "boca", "boca", (
        C(LS, (0.45, 0.15, 0.30), normal=0.014, mascara="sup"),
        C(LI, (0.45, 0.15, 0.30), normal=0.014, mascara="inf"),
        C("mejilla", (0.32, 0.30, 0.35), normal=-0.014, desplazar=(0.08, -0.30, 0.0), fuera_boca=0.3))),
    # labios apretados: la piel de alrededor de la boca se abulta
    Forma("apretar_reac", False, "boca", "boca", (
        C("C:boca", (0.55, 0.40, 0.40), normal=0.008, fuera_boca=0.05),
        C(LS, (0.40, 0.20, 0.30), normal=0.006, mascara="sup", desplazar=(0.0, 0.10, 0.0)))),

    # --- arrugas: salen donde la piel se encoge. Con «arrugas» en el control de la cabeza (``MULTIPLICADORES``)
    Forma("arrugas_frente", True, "cejas", "cejas", (
        C("ceja_med", (0.38, 0.22, 0.45), desplazar=(-0.08, 0.30, 0.0), arrugas=("h", 0.085, 0.007)),)),
    Forma("arrugas_entrecejo", True, "cejas", "cejas", (
        C("ceja_int", (0.12, 0.18, 0.25), desplazar=(-0.12, 0.0, 0.0), arrugas=("v", 0.06, 0.008)),)),
    Forma("patas_gallo", True, "ojos", "ojos", (
        C("ojo", (0.20, 0.20, 0.30), desplazar=(0.40, -0.02, 0.0), arrugas=("abanico", 22.0, 0.005)),)),
    Forma("arrugas_nariz", True, "nariz", "mejillas", (
        C("aleta", (0.10, 0.12, 0.22), desplazar=(-0.05, 0.32, 0.0), arrugas=("h", 0.05, 0.005)),)),
    Forma("arrugas_menton", False, "mandibula", "mandibula", (
        C("C:menton", (0.28, 0.20, 0.30), desplazar=(0.0, 0.12, 0.0), arrugas=("hoyuelos", 0.06, 0.006)),)),
    Forma("surco_nasogeniano", True, "mejillas", "mejillas", (
        C("mejilla", (0.32, 0.38, 0.40), desplazar=(-0.10, -0.25, 0.0), arrugas=("surco", 0.05, 0.012)),)),

    # --- correctivos de combinación (``COMBINACIONES``): especiales, salen de sus dos formas
)

# Correctivos de combinación: dos formas de controles distintos que mueven la misma piel hacia el mismo lado (la risa:
# apretar el ojo, entrecerrar y la mejilla empujan las tres el párpado de abajo) la llevan el doble de lejos de lo que
# llega la carne. Lo que se mueve dos veces se deshace en parte: un correctivo por pareja, con peso = el de una por el
# de la otra (solo cuenta del todo con las dos a 1; la corrección de segundo orden w1·w2 de los blendshapes, Lewis et
# al. 2014), que quita QUITAR_DOBLE de lo que se solapan, vértice a vértice, en la dirección que comparten (la de su
# suma): lo que la menor de las dos avanza en esa dirección. Se calcula al construir con las formas tal como estén
# (también esculpidas); (nombre, forma 1, forma 2, lateral). Solo parejas de controles independientes: las que ya van
# juntas por diseño (la sonrisa y su reacción) se ajustaron así a propósito
COMBINACIONES = (
    ("apretar_mejilla", "ojo_apretar", "mejilla_arriba", True),
    ("apretar_entrecerrar", "ojo_apretar", "entrecerrar", True),
    ("entrecerrar_mejilla", "entrecerrar", "mejilla_arriba", True),
    ("sonrisa_apretar", "sonrisa_reac", "ojo_apretar", True),
    ("sonrisa_entrecerrar", "sonrisa_reac", "entrecerrar", True),
    ("nariz_labio", "arrugar_nariz", "labio_sup_tramo_arriba", True),
    ("ceja_bajar_juntar", "ceja_int_bajar", "ceja_juntar", True),
    ("fruncir_OU", "fruncir_O", "fruncir_U", False),
    ("apretar_menton", "labios_apretar", "menton_arriba", False),
)
QUITAR_DOBLE = 0.5


def combinacion(nombre):
    """``(forma 1, forma 2)`` (con su lado) de un correctivo de combinación (``comb_apretar_mejilla_L``), o None."""
    lado = nombres.lado_de(nombre)
    base = nombre[:-2] if lado in ("L", "R") else nombre
    if not base.startswith("comb_"):
        return None
    for n, a, b, lateral in COMBINACIONES:
        if "comb_" + n == base:
            return (nombres.forma(a, lado), nombres.forma(b, lado)) if lateral else (a, b)
    return None


def mascara_combinacion(puntos, pos, med, zonas=None):
    """``{vértice: m}``: lo que deja corregir a los correctivos de combinación la piel de junto a los ojos (0 en el
    borde de los párpados): lo que cierra el ojo dos veces (apretar y la mejilla en el guiño) no se deshace, que el
    ojo tiene que cerrar del todo."""
    salida = {}
    for lado in nombres.LADOS:
        for v, m in _mascara_parpado(lado, puntos, pos, med, zonas).items():
            salida[v] = min(salida.get(v, 1.0), m)
    return salida


def solapar(a, b, quitar=QUITAR_DOBLE, mascara=None):
    """El correctivo de dos formas ``(indices, deltas)``: en cada vértice que las dos mueven hacia el mismo lado, menos
    ``quitar`` veces lo que la menor avanza en la dirección de su suma (por ``mascara[v]``, si está).
    ``(indices, deltas)``."""
    mascara = mascara or {}
    da = dict(zip(*a))
    salida = {}
    for i, db in zip(*b):
        d1 = da.get(i)
        if d1 is None:
            continue
        if d1[0] * db[0] + d1[1] * db[1] + d1[2] * db[2] <= 0.0:
            continue
        s = (d1[0] + db[0], d1[1] + db[1], d1[2] + db[2])
        n = math.sqrt(s[0] * s[0] + s[1] * s[1] + s[2] * s[2])
        if n < 1e-12:
            continue
        u = (s[0] / n, s[1] / n, s[2] / n)
        doble = min(d1[0] * u[0] + d1[1] * u[1] + d1[2] * u[2], db[0] * u[0] + db[1] * u[1] + db[2] * u[2])
        if doble <= 0.0:
            continue
        k = quitar * doble * mascara.get(i, 1.0)
        salida[i] = (-k * u[0], -k * u[1], -k * u[2])
    indices = sorted(i for i, d in salida.items() if abs(d[0]) + abs(d[1]) + abs(d[2]) > 1e-7)
    return indices, [salida[i] for i in indices]


# formas que se multiplican por un atributo del control de la cabeza (de 0 a 2; 1 de partida)
MULTIPLICADORES = {"reactividad": ("sonrisa_reac", "tristeza_reac", "estirar_reac", "arrugar_nariz_reac",
                                   "ceja_subir_reac", "ceja_bajar_reac", "boca_abierta_reac", "fruncir_reac",
                                   "apretar_reac"),
                   "arrugas": ("arrugas_frente", "arrugas_entrecejo", "patas_gallo", "arrugas_nariz",
                               "arrugas_menton", "surco_nasogeniano")}


def multiplicador(nombre):
    """El atributo del control de la cabeza que multiplica la forma ``nombre`` (``sonrisa_reac_L``...), o None."""
    base = nombre[:-2] if nombre[-2:] in ("_L", "_R") else nombre
    for atributo, bases in MULTIPLICADORES.items():
        if base in bases:
            return atributo
    return None

ZONAS = ("boca", "cejas", "mejillas", "nariz", "ojos", "mandibula")

# Labios pegajosos: franjas de la boca, de la del centro (1) a la de las comisuras (N_PEGAR).
# Cada una junta los labios lo que los separa la mandíbula abierta a APERTURA_PEGAR
# (en unidades del control: -0,5 en translateY); su peso crece con la apertura y cae al despegar.
N_PEGAR = 4
APERTURA_PEGAR = 0.5


def _forma_comb(nombre, a, b, lateral):
    fa = next(f for f in FORMAS if f.base == a)
    return Forma("comb_" + nombre, lateral, fa.zona, fa.modulo, ())


FORMAS = FORMAS + tuple(_forma_comb(*c) for c in COMBINACIONES)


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
        if f.base.startswith("comb_"):  # con sus dos formas
            a, b = combinacion(f.base + ("_L" if f.lateral else ""))
            if modulos is not None and not all(buscar(x)[0].modulo in modulos for x in (a, b)):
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


def _encoger(comp, puntos, pos, med, salida, zonas=None, lado="C", parejas=None):
    """Componente que estrecha la boca hacia su eje: entre las comisuras, dx = -k·x·W (k = encoger·D / media
    boca, como mucho ``ENCOGER_MAX``: la comisura entra ``encoger`` D); por fuera, lo que entra la comisura, cada
    vez menos. W vale 1 entre las comisuras (y delante de ellas) y cae fuera con los radios. Como 1 - k·W > 0 y
    por fuera el empuje no crece, la X de los puntos sigue en el mismo orden: el labio no se dobla ni cruza el
    centro, y la mejilla se estira en vez de arrugarse.

    Con ``arco``, cada punto sigue además el arco de la boca (una parábola con la flecha de :func:`_arco_boca`):
    sale hacia delante ``arco`` veces lo que el arco sube de x a x·(1 - k·W); por fuera de las comisuras, lo de la
    comisura, cada vez menos. Hacia atrás, ese empuje cae mucho más despacio que lo que entra en X (hasta
    ``ARCO_FONDO`` por detrás de las comisuras): lo de detrás (la mejilla que se curva hacia atrás, el saco de la
    boca) va hacia delante casi como lo de delante, y no se estira de delante a atrás; la nuca y las orejas, a la
    altura de la boca, no se mueven.

    En una forma lateral (``lado`` L o R) mueve solo la mitad de la boca de ese lado, y con ``encoger`` negativo la
    ensancha: la comisura sale ``-encoger`` D y el labio de ese lado se estira igual del centro a la comisura. Con
    la caída de una elipse alrededor de la comisura, casi todo el estirón se juntaba en el centro de la boca (donde
    la elipse cae más deprisa), y con las dos comisuras fuera se sumaban los dos: con las dos sonriendo, las
    aristas del centro de los labios crecían un 75 %, y estirando del todo, casi el doble. Como las de la elipse, la
    lateral iguala junto al borde cada punto con su pareja del otro labio (``parejas``, ver :func:`_parejas`)."""
    D = med["D"]
    izq, der = pos["L_comisura"], pos["R_comisura"]
    x0 = (izq[0] + der[0]) / 2.0
    media = max(abs(izq[0] - der[0]) / 2.0, 1e-3 * D)
    k = min(comp.encoger * D / media, ENCOGER_MAX)
    a = comp.arco * _arco_boca(puntos, pos, med, zonas) / (media * media) if comp.arco else 0.0
    cy = (izq[1] + der[1]) / 2.0 + comp.desplazar[1] * D
    cz = (izq[2] + der[2]) / 2.0 + comp.desplazar[2] * D
    rx, ry, rz = (r * D for r in comp.radios)
    fondo = ARCO_FONDO * D
    s = nombres.SIGNO.get(lado) or 0.0  # lateral: solo su mitad de la boca
    if not s:
        parejas = None

    def mueve(p):  # (dx, dz) del punto p, o None si no se mueve
        x = p[0] - x0
        if s and x * s <= 0.0:
            return None
        ux = max(abs(x) - media, 0.0) / rx
        uy = (p[1] - cy) / ry
        q_xy = ux * ux + uy * uy
        if q_xy >= 1.0:
            return None
        detras = min(p[2] - cz, 0.0)
        q = q_xy + (detras / rz) ** 2
        q_arco = q_xy + (detras / fondo) ** 2 if a else 1.0
        if q >= 1.0 and q_arco >= 1.0:
            return None
        xc = min(abs(x), media)
        dx = dz = 0.0
        if q < 1.0:
            dx = -k * math.copysign(xc, x) * (1.0 - q) ** 2
        if q_arco < 1.0:
            w = (1.0 - q_arco) ** 2
            dz = a * xc * xc * k * w * (2.0 - k * w)  # el arco en x·(1 - k·W) menos en x
        return dx, dz

    for i, p in enumerate(puntos):
        par = parejas.get(i) if parejas else None
        if par is None:
            m = mueve(p)
        else:  # junto al borde: a medias con lo de la pareja, como en _componente
            t = par[0]
            propio, otro = mueve(par[2] if len(par) > 2 else p), mueve(par[1])
            if propio is None and otro is None:
                continue
            propio, otro = propio or (0.0, 0.0), otro or (0.0, 0.0)
            m = tuple(propio[j] * (1.0 - t / 2.0) + otro[j] * t / 2.0 for j in range(2))
        if m is None:
            continue
        d = salida.get(i)
        if d is None:
            d = salida[i] = [0.0, 0.0, 0.0]
        d[0] += m[0]
        d[2] += m[1]


def _arco_boca(puntos, pos, med, zonas=None):
    """Lo que la comisura queda detrás del centro de la línea de la boca (la flecha del arco, ≥ 0): con el borde
    de los labios, de sus vértices (el centro, a medias entre el borde de arriba y el de abajo); sin él, de las
    guías (los labios abultan por delante de su línea: en las cabezas de prueba, la línea va a un 60 % de lo que
    la comisura queda detrás de las guías de los labios)."""
    mapa = zonas.lados.mapa if zonas is not None and zonas.con_boca() else None
    if mapa is not None and mapa.boca and mapa.boca[0] and mapa.boca[1]:
        arriba, abajo, esquinas = mapa.boca
        x0 = (pos["L_comisura"][0] + pos["R_comisura"][0]) / 2.0
        z = sum(puntos[min(borde, key=lambda v: abs(puntos[v][0] - x0))][2] for borde in (arriba, abajo)) / 2.0
        return max(z - sum(puntos[v][2] for v in esquinas) / len(esquinas), 0.0)
    return max(0.6 * (med["z_boca"] - (pos["L_comisura"][2] + pos["R_comisura"][2]) / 2.0), 0.0)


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


# los tres tramos de cada ceja, de dentro a fuera
CEJA_TRAMOS = ("ceja_int", "ceja_med", "ceja_ext")
# lo menos que tarda (en D) el paso de un tramo de la ceja al de al lado (``reparto_ceja``), lo mismo que el radio
# en X de los tramos. Con las guías muy juntas, de una a otra el paso era muy brusco: un tramo solo (o uno que sube
# y el de al lado que no) hacía picos en la piel (N1, con las guías a 0,16 D: en el llanto, con el de dentro arriba,
# de 0,12 a 0,46 % de picos) y en O2 alguna cara del revés. Con las guías así de juntas, un tramo solo ya no llega
# entero a su guía: en N1 (a 0,14 y 0,15 D en X, que es lo que cuenta aquí) los de las puntas llegan a 0,84 y 0,86 y
# el del medio solo a 0,70 (su control solo sube o baja el centro de la ceja un 70 % de lo de antes); en N3, a 0,92
PASO_CEJA = 0.28


def _paso_ceja(ts, j, t, paso):
    """El paso suave del tramo ``j`` de la ceja al ``j + 1`` en ``t``: 0 antes, 1 después; de una guía a la otra
    o, si están más juntas que ``paso``, a lo largo de ``paso`` alrededor del punto medio."""
    medio = 0.5 * (ts[j] + ts[j + 1])
    mitad = max(0.5 * (ts[j + 1] - ts[j]), 0.5 * paso)
    return _suave(medio - mitad, medio + mitad, t)


def reparto_ceja(ts, k, t, paso=0.0):
    """Lo que le toca al tramo ``k`` de la ceja (0 el de dentro, 2 el de fuera) en ``t`` (la x hacia fuera), con
    las guías en ``ts`` (en orden): lo que le llega del paso del de antes menos lo que se lleva el paso al de
    después (``_paso_ceja``), así que los tres siempre suman 1. Con las guías a más de ``paso``, 1 en su guía y 0
    en las de al lado; más juntas, el paso más largo empieza antes y acaba después de ellas (en su guía, algo
    menos de 1). Más allá de las guías de las puntas, el de esa punta sigue entero."""
    entra = _paso_ceja(ts, k - 1, t, paso) if k > 0 else 1.0
    sale = _paso_ceja(ts, k, t, paso) if k < len(ts) - 1 else 0.0
    return entra - sale


def _tramo_ceja(comp, lado, puntos, pos, med, salida):
    """Componente de un tramo de la ceja (``mascara="tramo"``). Cada tramo era una elipse alrededor de su guía y,
    con el control de la ceja entera, que sube los tres a la vez, entre dos guías se sumaban: cuanto más juntas
    las guías (en D), más subía la ceja ahí (en N3 y O1, con las guías a 0,24 D, hasta 1,4 veces lo de una sola, y
    la piel de encima se doblaba; en N1, a 0,16 D, hasta 1,7). Ahora, a lo largo de la ceja, se reparte con los
    otros dos (``reparto_ceja``, con un paso de al menos ``PASO_CEJA``): solo, sube su tramo, entero en su guía y
    nada en las de al lado; los tres juntos, toda la ceja lo mismo. Las puntas caen con el radio en X de la
    componente; arriba, abajo y en Z, con los suyos alrededor de la ceja a esa altura (las guías repartidas igual,
    también más allá de las de las puntas: con el paso más largo que la distancia entre guías, en la guía de la punta
    el reparto aún no es solo suyo, y saltar ahí a su altura cortaba la forma en una línea; en N1, junto a la de
    fuera, que está 0,9 cm más atrás que la del medio, un 16 % de lo que sube, con un pico en la piel).
    Devuelve False (para hacerla como una elipse) si las guías no están en orden de dentro a fuera."""
    if comp.centro not in CEJA_TRAMOS:
        return False
    D = med["D"]
    s = nombres.SIGNO[lado] or 1.0
    centros = [_centro(comp._replace(centro=c), lado, pos, med) for c in CEJA_TRAMOS]
    ts = [s * c[0] for c in centros]
    if not ts[0] < ts[1] < ts[2]:
        return False
    k = CEJA_TRAMOS.index(comp.centro)
    paso = PASO_CEJA * D
    rx, ry, rz = (r * D for r in comp.radios)
    dx, dy, dz = comp.delta[0] * D * s, comp.delta[1] * D, comp.delta[2] * D
    for i, p in enumerate(puntos):
        t = s * p[0]
        h = reparto_ceja(ts, k, t, paso)
        if h <= 0.0:
            continue
        ux = (ts[0] - t) / rx if t < ts[0] else ((t - ts[2]) / rx if t > ts[2] else 0.0)
        partes = [reparto_ceja(ts, j, t, paso) for j in range(3)]
        cy = sum(f * c[1] for f, c in zip(partes, centros))
        cz = sum(f * c[2] for f, c in zip(partes, centros))
        q = ux * ux + ((p[1] - cy) / ry) ** 2 + ((p[2] - cz) / rz) ** 2
        if q >= 1.0:
            continue
        w = h * (1.0 - q) ** 2
        d = salida.get(i)
        if d is None:
            d = salida[i] = [0.0, 0.0, 0.0]
        d[0] += dx * w
        d[1] += dy * w
        d[2] += dz * w
    return True


# Lo que mueve la ceja no mueve el filo del párpado de arriba: lo mueve su joint. Las componentes de la ceja (en las
# formas de la ceja y en las demás: la ceja de ojo_apretar y de arrugar_nariz) bajaban o subían el borde del párpado y,
# al parpadear con la ceja abajo, los párpados se cruzaban (en N1, con las cejas abajo del todo, 15°; en O2, 14°) y con
# la ceja arriba el ojo cerrado se abría (11 y 14°). El tope del cierre lo quita en el medio del ojo, pero las puntas
# de la ceja mueven sobre todo su tramo del ojo (ceja_ext_subir en N1: 2° en el medio y 12,5° junto a la esquina de
# fuera), y con el ojo abierto el borde subía y se separaba del ojo. Lo que mueven se va soltando desde el borde del
# ojo (nada) hasta ``CEJA_PARPADO`` D de él (todo), o antes si la ceja está más cerca: ``CEJA_PARPADO_CEJA`` de lo que
# hay del borde a la ceja (a sus guías, repartidas como sus tramos), pero nunca antes de ``CEJA_PARPADO_MIN`` D: más
# corto, la piel de entre la ceja y el párpado se encoge y se dobla con la ceja abajo (y se estira con ella arriba).
# La distancia, en el espacio (al borde más cercano): por la piel cambia de golpe entre vértices vecinos en los
# pliegues del párpado y las caras finas de allí se daban la vuelta (O2: 8 caras con las cejas abajo, apretando y
# arrugando la nariz, y 10 en la rabia; sin máscara, 4 y 6); en el espacio cambia poco a poco (0 y 6). Las
# guías de dentro y del medio se mueven lo mismo que sin máscara; la de fuera, que queda a 0,12-0,19 D del borde, un
# 68-95 % (N1 68 %, O4 95 %).
CEJA_PARPADO = 0.3
CEJA_PARPADO_MIN = 0.2
CEJA_PARPADO_CEJA = 0.9


def _tramos_borde_ojo(mapa, lado, puntos):
    """El borde del ojo de ese lado (``zonas.Mapa.ojos``) como tramos ``(a, b)`` de vértices: el arco de arriba y el
    de abajo, cada uno con las esquinas en sus puntas."""
    arriba, abajo, esquinas = mapa.ojos[lado]
    tramos = []
    for arco in (arriba, abajo):
        if not arco:
            continue
        ini = min(esquinas, key=lambda e: math.dist(puntos[e], puntos[arco[0]]))
        fin = esquinas[1] if ini == esquinas[0] else esquinas[0]
        cadena = [ini] + list(arco) + [fin]
        tramos.extend(zip(cadena, cadena[1:]))
    return tramos


def _al_borde(p, tramos, puntos):
    """Distancia de ``p`` al borde (los tramos de ``_tramos_borde_ojo``)."""
    mejor = math.inf
    for a, b in tramos:
        pa, pb = puntos[a], puntos[b]
        ab = (pb[0] - pa[0], pb[1] - pa[1], pb[2] - pa[2])
        ap = (p[0] - pa[0], p[1] - pa[1], p[2] - pa[2])
        l2 = ab[0] * ab[0] + ab[1] * ab[1] + ab[2] * ab[2]
        t = 0.0
        if l2 > 0.0:
            t = min(max((ap[0] * ab[0] + ap[1] * ab[1] + ap[2] * ab[2]) / l2, 0.0), 1.0)
        d = math.dist(p, (pa[0] + t * ab[0], pa[1] + t * ab[1], pa[2] + t * ab[2]))
        if d < mejor:
            mejor = d
    return mejor


def _mascara_parpado(lado, puntos, pos, med, zonas=None):
    """``{vértice: m}``: lo que dejan mover las componentes de la ceja de ese lado a la piel de junto al ojo, de 0 en
    su borde a 1 (solo los vértices que se quedan por debajo de 1). La distancia, en el espacio al borde del ojo (el
    ``zonas.Mapa`` de ``zonas``); sin ese borde, a la esfera de los párpados (al centro del ojo, menos
    ``pesos.radio_parpado``). Vacío sin las guías del ojo o de la ceja de ese lado."""
    claves = [nombres.con_lado(lado, k) for k in ("ojo", "parpado_sup", "parpado_inf") + CEJA_TRAMOS]
    if any(k not in pos for k in claves):
        return {}
    cache = getattr(zonas, "_mascaras_parpado", None) if zonas is not None else None
    if cache is not None and lado in cache and cache[lado][0] is puntos:
        return cache[lado][1]
    D = med["D"]
    largo, minimo = CEJA_PARPADO * D, CEJA_PARPADO_MIN * D
    mapa = zonas.lados.mapa if zonas is not None else None
    if mapa is not None and lado in mapa.ojos:
        tramos = _tramos_borde_ojo(mapa, lado, puntos)
        borde = [puntos[v] for ab in tramos for v in ab]
        caja = [(min(q[k] for q in borde) - largo, max(q[k] for q in borde) + largo) for k in range(3)]

        def distancia(p):
            if any(p[k] < caja[k][0] or p[k] > caja[k][1] for k in range(3)):
                return math.inf
            return _al_borde(p, tramos, puntos)
    else:
        centro, r = pos[nombres.con_lado(lado, "ojo")], pesos.radio_parpado(pos, lado)

        def distancia(p):
            return max(math.dist(p, centro) - r, 0.0)
    s = nombres.SIGNO[lado] or 1.0
    guias = [pos[nombres.con_lado(lado, c)] for c in CEJA_TRAMOS]
    hasta_ceja = [min(distancia(g), largo) for g in guias]
    ts = [s * g[0] for g in guias]
    en_orden = ts[0] < ts[1] < ts[2]
    salida = {}
    for i, p in enumerate(puntos):
        d = distancia(p)
        if d >= largo:
            continue
        t = s * p[0]
        if en_orden:
            ceja = sum(reparto_ceja(ts, k, t, PASO_CEJA * D) * hasta_ceja[k] for k in range(3))
        else:
            ceja = hasta_ceja[min(range(3), key=lambda k: abs(ts[k] - t))]
        hasta = min(largo, max(CEJA_PARPADO_CEJA * ceja, minimo))
        m = _suave(0.0, hasta, d)
        if m < 1.0:
            salida[i] = m
    if zonas is not None:
        if cache is None:
            cache = zonas._mascaras_parpado = {}
        cache[lado] = (puntos, salida)
    return salida


def _ceja_sin_parpado(comp, lado, puntos, normales, pos, med, salida, zonas=None, parejas=None):
    """Una componente de la ceja (centro en una de sus guías): suma a ``salida`` lo que mueve, menos junto al párpado
    de arriba (``_mascara_parpado``)."""
    propia = {}
    _componente(comp, lado, puntos, normales, pos, med, propia, zonas, parejas)
    mascara = _mascara_parpado(lado, puntos, pos, med, zonas)
    for i, d in propia.items():
        m = mascara.get(i, 1.0)
        if m <= 0.0:
            continue
        t = salida.get(i)
        if t is None:
            t = salida[i] = [0.0, 0.0, 0.0]
        t[0] += d[0] * m
        t[1] += d[1] * m
        t[2] += d[2] * m


# El globo del ojo: las formas que cierran el ojo no llevan hacia su centro la piel que está pegada a él. La del
# borde de los párpados se metía en el globo (O4 con el ojo apretado: la esquina de fuera, que ojo_apretar lleva
# hacia la nariz, 1,7 % del radio del ojo; O2 en la risa, ojo_apretar y entrecerrar juntos, 2,4 %, y cada una
# sola nada). El vértice que una de ellas acercaría al centro se lleva a la esfera en la que estaba (alrededor del
# centro, hacia donde iba): desliza por encima del globo sin meterse ni despegarse. Del todo hasta GLOBO[0] veces r
# del centro del ojo (r: la distancia de las guías de los párpados al centro, ``pesos.radio_parpado``; el globo
# llega a 0,86-0,94 r) y nada desde GLOBO[1]. Quitar solo lo que iba hacia el centro (lo de antes) dejaba el resto
# en línea recta, por la tangente, y el párpado de abajo se despegaba del globo: en la risa, 1,06 % de D en N1 y
# 0,7-0,8 % en N2, N3 y O3; ojo_apretar sola, 0,36 % en N1. Sumadas, las dos aún se despegan algo (lo que suben
# juntas, de segundo orden: 0,58 % de D en la risa de N1), pero no se meten. Más lejos no: la mejilla que sube con
# la risa se juntaba debajo del ojo (O4, hasta 1,4 r: 9 → 21 aristas encogidas en la mejilla con la alegría); y
# las cejas y la mejilla solas no meten nada.
GLOBO = (1.0, 1.2)
FORMAS_GLOBO = ("entrecerrar", "ojo_apretar")


def _con_globo(forma):
    return forma.lateral and forma.base in FORMAS_GLOBO


def _apartar_del_ojo(salida, puntos, pos, lado):
    """Cambia en ``salida`` (``{i: [dx, dy, dz]}``) lo que acerca cada vértice al centro del ojo de ``lado``, junto
    al ojo (``GLOBO``): acaba a la misma distancia del centro que en reposo, hacia donde iba."""
    try:
        c, r = pos[lado + "_ojo"], pesos.radio_parpado(pos, lado)
    except KeyError:
        return
    hasta = GLOBO[1] * r
    for i, d in salida.items():
        p = puntos[i]
        v = (p[0] - c[0], p[1] - c[1], p[2] - c[2])
        rho = math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])
        if rho >= hasta or rho < 1e-9:
            continue
        q = (v[0] + d[0], v[1] + d[1], v[2] + d[2])  # donde acaba, desde el centro
        rq = math.sqrt(q[0] * q[0] + q[1] * q[1] + q[2] * q[2])
        if rq >= rho or rq < 1e-9:  # no se acerca al centro
            continue
        f = (1.0 - _suave(GLOBO[0] * r, hasta, rho)) * (rho / rq - 1.0)
        salida[i] = [d[0] + f * q[0], d[1] + f * q[1], d[2] + f * q[2]]


def _componente(comp, lado, puntos, normales, pos, med, salida, zonas=None, parejas=None):
    """Suma a ``salida`` lo que mueve la componente. ``parejas``: ver :func:`_parejas`; las componentes de los dos
    labios a la vez (sin máscara) igualan junto al borde cada punto con su pareja del otro labio."""
    if comp.mascara is not None:
        parejas = None  # las de un labio solo mueven cada labio por su lado
    if comp.encoger:  # solo mueve en X (hacia el eje): no cruza los labios, cada punto con lo suyo
        _encoger(comp, puntos, pos, med, salida, zonas, lado, parejas)
        return
    if comp.mascara == "tramo":
        if _tramo_ceja(comp, lado, puntos, pos, med, salida):
            return
        comp = comp._replace(mascara=None)  # guías de la ceja desordenadas: la elipse de siempre
    D = med["D"]
    cx, cy, cz = _centro(comp, lado, pos, med)
    rx, ry, rz = (r * D for r in comp.radios)
    s = nombres.SIGNO[lado] or 1.0
    dx, dy, dz = comp.delta[0] * D * s, comp.delta[1] * D, comp.delta[2] * D
    empuje = comp.normal * D if normales is not None else 0.0
    y_boca = med["y_boca"]
    mapa = zonas.lados.mapa if comp.apretar and zonas is not None and zonas.con_boca() else None
    banda = BANDA_APRETAR * D
    fuera = _fuera_de_la_boca(comp.fuera_boca * D, s, pos) if comp.fuera_boca else None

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
            t, otro = par[0], par[1]
            partes[i] = [peso(par[2] if len(par) > 2 else p) * (1.0 - t / 2.0), peso(otro) * t / 2.0]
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
        if fuera:  # (la pareja está en la misma X: lo mismo para las dos partes)
            f = fuera(p)
            if f <= 0.0:
                partes.pop(i, None)
                continue
            w *= f
            if i in partes:
                partes[i] = [partes[i][0] * f, partes[i][1] * f]
        pesos_.append((i, w))
    if comp.arrugas:
        _arrugas(comp, lado, puntos, normales, pos, med, pesos_, salida, (cx, cy, cz))
        return
    suaves = suaves_par = {}
    if empuje:
        hacia = _hacia_fuera(normales, pesos_)
        donde = None  # lo suyo, donde se mide (``propio`` de la pareja, si lo hay)
        if any(len(parejas[i]) > 2 for i in partes):
            donde = {i: (parejas[i][2] if i in partes and len(parejas[i]) > 2 else puntos[i]) for i, _ in pesos_}
        suaves = _normales_suaves(puntos, normales, [i for i, _ in pesos_], RADIO_NORMALES * D, hacia, donde)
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


def _separacion(puntos, indices):
    """Lo que hay de un vértice al más cercano, en la mediana, entre ``indices`` (cuánto detalle tiene la malla)."""
    if len(indices) < 2:
        return float("inf")
    caja = [min(puntos[i][k] for i in indices) for k in range(3)] + [max(puntos[i][k] for i in indices)
                                                                       for k in range(3)]
    lado = max(max(caja[k + 3] - caja[k] for k in range(3)) / max(len(indices) ** (1.0 / 2.0), 1.0), 1e-9)
    rejilla = {}
    for i in indices:
        q = puntos[i]
        rejilla.setdefault(tuple(int(math.floor(q[k] / lado)) for k in range(3)), []).append(i)
    cercanos = []
    for i in indices[::max(len(indices) // 400, 1)]:  # basta una muestra
        p = puntos[i]
        c = tuple(int(math.floor(p[k] / lado)) for k in range(3))
        mejor = float("inf")
        for a in (c[0] - 1, c[0], c[0] + 1):
            for b in (c[1] - 1, c[1], c[1] + 1):
                for z in (c[2] - 1, c[2], c[2] + 1):
                    for j in rejilla.get((a, b, z), ()):
                        if j != i:
                            q = puntos[j]
                            mejor = min(mejor, (p[0] - q[0]) ** 2 + (p[1] - q[1]) ** 2 + (p[2] - q[2]) ** 2)
        if mejor < float("inf"):
            cercanos.append(math.sqrt(mejor))
    cercanos.sort()
    return cercanos[len(cercanos) // 2] if cercanos else float("inf")


# arrugas: con menos de FINURA[0] vértices por onda no se hacen (saldrían dientes de sierra); del todo desde FINURA[1]
FINURA = (2.5, 5.0)


def _finura(onda, separacion):
    return _suave(FINURA[0], FINURA[1], onda / max(separacion, 1e-9))


def _arrugas(comp, lado, puntos, normales, pos, med, pesos_, salida, centro):
    """Las arrugas de una componente (``Componente.arrugas``) sobre su zona ``pesos_`` [(i, w)]."""
    if normales is None or not pesos_:
        return
    modo, onda, hondo = comp.arrugas
    D = med["D"]
    s = nombres.SIGNO[lado] or 1.0
    cx, cy, cz = centro
    hondo *= D
    if modo == "abanico":
        paso = 2.0 * math.pi * 360.0 / onda / (2.0 * math.pi)  # vueltas de la onda por radián
        largo_onda = math.radians(onda) * 0.25 * D  # a un cuarto de D del centro, lo que hay entre arrugas
    else:
        paso = 1.0 / (onda * D)
        largo_onda = onda * D
    # en una malla con pocos vértices para la onda, en vez de arrugas, la piel encogida se abulta (sin dientes)
    fino = _finura(largo_onda, _separacion(puntos, [i for i, _ in pesos_]))
    if modo == "surco":
        a = pos[nombres.con_lado(lado, "aleta")]
        b = pos[nombres.con_lado(lado, "comisura")]
        ancho = onda * D
    hacia = _hacia_fuera(normales, pesos_)
    suaves = _normales_suaves(puntos, normales, [i for i, _ in pesos_], RADIO_NORMALES * D, hacia)
    for i, w in pesos_:
        p = puntos[i]
        if modo == "h":
            v = math.sin(2.0 * math.pi * (p[1] - cy) * paso)
        elif modo == "v":
            v = math.sin(2.0 * math.pi * (p[0] - cx) * s * paso)
        elif modo == "hoyuelos":
            v = math.sin(2.0 * math.pi * (p[0] - cx) * paso) * math.sin(2.0 * math.pi * (p[1] - cy) * paso)
        elif modo == "abanico":
            v = math.sin(math.atan2(p[1] - cy, (p[0] - cx) * s) * paso)
        else:  # surco: hundido sobre la línea de la aleta a la comisura (algo por fuera), abultado por fuera
            ux, uy = b[0] - a[0], b[1] - a[1]
            largo2 = ux * ux + uy * uy or 1e-12
            t = min(max(((p[0] - a[0]) * ux + (p[1] - a[1]) * uy) / largo2, 0.0), 1.0)
            qx, qy = a[0] + t * ux, a[1] + t * uy
            d = math.hypot(p[0] - qx, p[1] - qy)
            fuera = (p[0] - qx) * s >= 0.0
            d = d if fuera else -d
            d -= 0.3 * ancho
            v = -math.exp(-(d / ancho) ** 2) + (0.6 * math.exp(-((d - 1.6 * ancho) / ancho) ** 2) if fuera else 0.0)
            v = -v  # «hondo» positivo hunde: más abajo se multiplica por -hondo
        if modo != "surco":
            v = v * 0.7 if v > 0.0 else v  # crestas anchas y surcos marcados
            v = fino * v - (1.0 - fino) * 0.5
        n = suaves.get(i)
        if not n:
            continue
        k = -hondo * v * w * ((0.4 + 0.6 * fino) if modo == "surco" else 1.0)
        d_ = salida.get(i)
        if d_ is None:
            d_ = salida[i] = [0.0, 0.0, 0.0]
        d_[0] += n[0] * k
        d_[1] += n[1] * k
        d_[2] += n[2] * k


def _fuera_de_la_boca(banda, s, pos):
    """Función de un punto: cuánto le toca de lo que mueve una componente del lado de signo ``s`` (ver
    ``fuera_boca``): 0 entre las comisuras y en ellas, 1 a ``banda`` por fuera de la de ese lado, con una curva suave
    (3t² - 2t³: sin escalón al empezar ni al acabar)."""
    izq, der = pos["L_comisura"], pos["R_comisura"]
    x0 = (izq[0] + der[0]) / 2.0
    media = abs(izq[0] - der[0]) / 2.0

    def f(p):
        t = min(max((s * (p[0] - x0) - media) / banda, 0.0), 1.0)
        return t * t * (3.0 - 2.0 * t)
    return f


# junto al borde de los labios (hasta aquí, en D, por la piel), lo que mueven las componentes de los dos labios a
# la vez se iguala con lo que moverían en la pareja del punto en el otro labio (del todo donde se tocan)
BANDA_PAREJA = 0.12
# en reposo, el borde de un labio que queda por delante del borde del otro más de esto (en D) no se apoya en ese
# borde sino en la piel del otro labio: lo que corta su vertical, si queda a menos de ALTO_APOYO (en D)
DELANTE_APOYO = 0.005
ALTO_APOYO = 0.05


def _parejas(puntos, med, zonas=None):
    """``{i: (t, pareja)}`` de los puntos de junto al borde de los labios: ``pareja`` es el punto que le toca
    en el otro labio y ``t`` cuánto se iguala con ella (1 donde se tocan, 0 a ``BANDA_PAREJA`` de ahí por la piel).
    Los que quedan escondidos detrás del otro labio llevan además dónde se mide lo suyo: ``(t, pareja, propio)``.
    Vacío sin el borde de la boca.

    Las componentes que mueven los dos labios a la vez (la comisura, la boca entera, la mejilla, el mentón)
    caen con la distancia a su guía. Si el modelo tiene la boca entreabierta, el borde de arriba y el de abajo
    quedan a distinta distancia de la guía (y aun con la boca cerrada, junto a las comisuras el de arriba suele
    quedar más adelante), así que se moverían distinto; en reposo «Cerrar labios» los junta, y uno pasaría por
    encima del otro. Con la media de lo que hace la componente en el punto y en su pareja, los dos labios se mueven
    igual donde se tocan y siguen juntos; un poco más allá, cada punto vuelve a lo suyo.

    Dónde se tocan (:func:`_contactos`): si en reposo el borde de un labio queda por delante del borde del otro (lo
    normal es que el de arriba tape el borde del de abajo), se apoya en la piel del otro labio, no en su borde. La
    pareja del borde de delante es ese apoyo, y lo que queda escondido detrás en el otro labio (de su borde hasta el
    apoyo) se mueve entero como el contacto; desde el apoyo, poco a poco, vuelve a lo suyo. Igualando con el borde
    escondido, el de delante se separaba de la piel en la que se apoya y se abría una rendija (con los dientes
    detrás) al bajar la boca, subir las comisuras o sonreír con la boca cerrada."""
    mapa = zonas.lados.mapa if zonas is not None and zonas.con_boca() else None
    if mapa is None or not mapa.boca:
        return {}
    guardado = getattr(zonas, "_parejas", None)
    if guardado is not None and guardado[0] is puntos and guardado[1] == med["D"]:
        return guardado[2]
    banda = BANDA_PAREJA * med["D"]
    cerca = {}
    for i in range(len(puntos)):
        d = mapa.borde_boca(i)
        lado = mapa.lado_boca(i) if d is not None and d < banda else None
        if lado:  # (lejos del borde, sin lado o justo en la línea, como las comisuras: nada)
            cerca[i] = (d, lado)
    contactos = _contactos(puntos, med, zonas, cerca)
    salida = {}
    for i, (d, lado) in cerca.items():
        p = puntos[i]
        ys, zs, ds, yi, zi, di = _en_x(contactos, p[0])
        (ym, zm, dm), (yo, zo) = ((ys, zs, ds), (yi, zi)) if lado < 0.0 else ((yi, zi, di), (ys, zs))
        if d < dm:  # escondido detrás del borde del otro labio: como el contacto
            salida[i] = (1.0, (p[0], yo, zo), (p[0], ym, zm))
        else:
            salida[i] = (1.0 - _suave(0.0, banda, d - dm), (p[0], p[1] + yo - ym, p[2] + zo - zm))
    zonas._parejas = (puntos, med["D"], salida)
    return salida


def _contactos(puntos, med, zonas, cerca):
    """``[(x, ys, zs, ds, yi, zi, di)]`` ordenado por x (en las X de los vértices de los dos bordes de la boca):
    dónde se tocan en reposo los dos labios, en el sitio del modelo, ``(ys, zs)`` en el de arriba y ``(yi, zi)``
    en el de abajo, y a qué distancia por la piel de su borde queda cada uno (0 en el borde).

    Normalmente, los dos bordes (en reposo «Cerrar labios» los lleva a la misma altura). Si uno queda por delante
    del otro más de ``DELANTE_APOYO``, en su lugar el del otro labio es donde se apoya el de delante: con los labios
    juntos, lo que corta en la piel de ese labio la vertical por su (x, z), a menos de ``ALTO_APOYO``. ``cerca``:
    ``{i: (distancia al borde, lado)}`` de los vértices de junto al borde (ver :func:`_parejas`)."""
    mapa = zonas.lados.mapa
    arriba, abajo, esquinas = mapa.boca
    D = med["D"]
    cerrar = {}
    _cerrar_labios(puntos, med, cerrar, zonas)

    def junto(v):  # el vértice con los labios juntos
        c = cerrar.get(v)
        p = puntos[v]
        return (p[0], p[1] + c[1], p[2] + c[2]) if c is not None else tuple(p)

    # (x, y, z, y con los labios juntos) de cada borde
    bordes = [sorted(tuple(puntos[v][:3]) + (junto(v)[1],) for v in list(arco) + list(esquinas))
              for arco in (arriba, abajo)]
    tris = ([], [])  # los triángulos de la piel de junto al borde de cada labio (arriba, abajo)
    for cara in mapa.caras_piel:
        lados = [cerca[v][1] if v in cerca else 0.0 for v in cara]
        if all(s < 0.0 for s in lados) or all(s > 0.0 for s in lados):
            tris[lados[0] > 0.0].extend((cara[0], cara[k], cara[k + 1]) for k in range(1, len(cara) - 1))
    juntos = {v: junto(v) for t in tris[0] + tris[1] for v in t}
    salida = []
    for x in sorted({puntos[v][0] for v in list(arriba) + list(abajo) + list(esquinas)}):
        (ys, zs, js), (yi, zi, ji) = _en_x(bordes[0], x), _en_x(bordes[1], x)
        fila = [x, ys, zs, 0.0, yi, zi, 0.0]
        if zs - zi > DELANTE_APOYO * D:  # el de arriba por delante: se apoya en la piel del de abajo
            apoyo = _apoyo((x, js, zs), tris[1], juntos, puntos, cerca, ALTO_APOYO * D)
            if apoyo is not None:
                fila[4:7] = apoyo
        elif zi - zs > DELANTE_APOYO * D:  # el de abajo por delante: en la del de arriba
            apoyo = _apoyo((x, ji, zi), tris[0], juntos, puntos, cerca, ALTO_APOYO * D)
            if apoyo is not None:
                fila[1:4] = apoyo
        salida.append(tuple(fila))
    return salida


def _apoyo(r, tris, juntos, puntos, cerca, alto):
    """``(y, z, d)`` en el sitio del modelo del punto de los triángulos ``tris`` que, con los labios juntos
    (``juntos``: ``{v: punto}``), corta la vertical por el (x, z) de ``r``, el más cercano en altura a ``r`` (a
    menos de ``alto``), y su distancia por la piel al borde de su labio (``cerca``); None si no hay."""
    mejor = None
    for tri in tris:
        A, B, C = (juntos[v] for v in tri)
        det = (B[0] - A[0]) * (C[2] - A[2]) - (C[0] - A[0]) * (B[2] - A[2])
        if abs(det) < 1e-12:
            continue
        u = ((r[0] - A[0]) * (C[2] - A[2]) - (C[0] - A[0]) * (r[2] - A[2])) / det
        v = ((B[0] - A[0]) * (r[2] - A[2]) - (r[0] - A[0]) * (B[2] - A[2])) / det
        if u < -1e-6 or v < -1e-6 or u + v > 1.0 + 1e-6:
            continue
        w = (1.0 - u - v, u, v)
        dy = abs(w[0] * A[1] + w[1] * B[1] + w[2] * C[1] - r[1])
        if dy < alto and (mejor is None or dy < mejor[0]):
            mejor = (dy, tri, w)
    if mejor is None:
        return None
    _, tri, w = mejor
    return tuple(sum(w[k] * valor(tri[k]) for k in range(3))
                 for valor in (lambda v: puntos[v][1], lambda v: puntos[v][2], lambda v: cerca[v][0]))


def _en_x(tabla, x):
    """Los valores de una tabla ``[(x, ...)]`` ordenada por x, en ``x``, interpolados (más allá de sus puntas, los
    de la punta): de un borde ``[(x, y, z)]``, ``(y, z)``."""
    if x <= tabla[0][0]:
        return tuple(tabla[0][1:])
    if x >= tabla[-1][0]:
        return tuple(tabla[-1][1:])
    lo, hi = 0, len(tabla) - 1
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if tabla[mid][0] <= x:
            lo = mid
        else:
            hi = mid
    a, b = tabla[lo], tabla[hi]
    t = (x - a[0]) / (b[0] - a[0]) if b[0] > a[0] else 0.0
    return tuple(a[k] + t * (b[k] - a[k]) for k in range(1, len(a)))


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

    def de_arriba(self, y_corte):
        """Solo los dientes de arriba (los que no se mueven con la mandíbula): las celdas cuyo centro queda por
        encima de ``y_corte(x)``. De frente, con la boca cerrada, en cada celda se ve el diente de delante, así que
        el corte va algo por debajo de la línea de la boca (los de arriba tapan el borde de los de abajo)."""
        arriba = copy.copy(self)
        c = self.celda
        arriba.tabla = {k: z for k, z in self.tabla.items() if (k[1] + 0.5) * c >= y_corte((k[0] + 0.5) * c)}
        return arriba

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

    def apartar(self, salida, puntos, suave=0.12, suelo=True, tambien=None):
        """Corrige los deltas de ``salida`` para que la piel que estaba delante de los dientes no acabe
        detrás: la adelanta lo justo (:meth:`falta`, con su ``suelo``), y a los vecinos (hasta ``suave`` D) un
        poco menos, para que no quede un escalón. ``tambien``: los puntos en otro sitio desde el que se mueven a
        veces (con los labios juntos, :func:`_labios_juntos`); se adelanta lo que haga falta en el peor de los
        dos."""
        falta = {}
        for i, d in salida.items():
            if i in self.interiores:
                continue
            f = self.falta(puntos[i], d, suelo)
            if tambien is not None and tambien[i] is not puntos[i]:
                f = max(f, self.falta(tambien[i], d, suelo))
            if f > 0.0:
                falta[i] = f
        if not falta:
            return
        radio = suave * self.margen / MARGEN_DIENTES
        r2max = radio * radio
        rejilla = {}  # los que se adelantan, por celdas del radio: cada vértice solo mira las 27 de alrededor
        for j, f in falta.items():
            q = puntos[j]
            clave = (math.floor(q[0] / radio), math.floor(q[1] / radio), math.floor(q[2] / radio))
            rejilla.setdefault(clave, []).append((q, f))
        for i, d in salida.items():
            if i in self.interiores:
                continue
            p = puntos[i]
            mas = falta.get(i, 0.0)
            cx, cy, cz = math.floor(p[0] / radio), math.floor(p[1] / radio), math.floor(p[2] / radio)
            for a in (cx - 1, cx, cx + 1):
                for b in (cy - 1, cy, cy + 1):
                    for c in (cz - 1, cz, cz + 1):
                        for q, f in rejilla.get((a, b, c), ()):
                            if f <= mas:
                                continue
                            r2 = ((p[0] - q[0]) ** 2 + (p[1] - q[1]) ** 2 + (p[2] - q[2]) ** 2) / r2max
                            if r2 < 1.0:
                                mas = max(mas, f * (1.0 - r2) ** 2)
            d[2] += mas


def _labios_juntos(puntos, med, zonas=None, dientes=None):
    """Los puntos como quedan en reposo en el rig, con «Cerrar labios» puesta (y apartada de los dientes como la
    forma): una lista como ``puntos`` en la que los que no mueve son los mismos objetos. ``puntos`` tal cual si el
    modelo tiene la boca cerrada. Con ``zonas``, se guarda en ella para las demás formas."""
    guardado = getattr(zonas, "_labios_juntos", None) if zonas is not None else None
    if guardado is not None and guardado[0] is puntos and guardado[1] is dientes and guardado[2] == med["D"]:
        return guardado[3]
    cerrar = {}
    _cerrar_labios(puntos, med, cerrar, zonas)
    if dientes is not None and cerrar:
        dientes.apartar(cerrar, puntos, suelo=False)
    salida = puntos
    if cerrar:
        salida = list(puntos)
        for i, d in cerrar.items():
            p = puntos[i]
            salida[i] = (p[0] + d[0], p[1] + d[1], p[2] + d[2])
    if zonas is not None:
        zonas._labios_juntos = (puntos, dientes, med["D"], salida)
    return salida


def _iguala_labios(forma):
    """Las formas de la boca, las mejillas y el mentón igualan los dos labios junto al borde (:func:`_parejas`).
    Los correctivos de la mandíbula no: actúan con la boca abierta, cuando «Cerrar labios» ya no los junta."""
    return forma.zona in ("boca", "mejillas", "mandibula") and not forma.base.endswith("_corr")


# las formas especiales que salen de lo que sigue cada vértice a la mandíbula (``Zonas.mandibula``, de los pesos): el
# cierre de más (``_boca_cerrada``) y los correctivos de la mandíbula atrás y de lado (``_mandibula_movida``)
DE_LOS_PESOS = ("boca_cerrada_corr", "mandibula_atras_corr", "mandibula_atras_cerrada_corr", "mandibula_lado_corr",
                "mandibula_lado_labios_corr")


def sale_de_los_pesos(forma):
    """¿Cambia la forma de partida (una :class:`Forma`) cuando cambian los pesos de la cabeza? Las especiales de
    ``DE_LOS_PESOS`` y las que solo mueven lo que no va con la mandíbula (``fuera_mandibula``, como la garganta de
    ``boca_abierta_corr``)."""
    return forma.base in DE_LOS_PESOS or any(c.fuera_mandibula for c in forma.componentes)


def generar(nombre, puntos, pos, normales=None, med=None, dientes=None, zonas=None):
    """Forma de partida: ``(indices, deltas)`` solo de los vértices que se mueven.

    Con ``dientes`` (un :class:`Dientes`), las formas de la boca no dejan la piel por detrás de ellos. Con
    ``zonas`` (un :class:`Zonas`), las que son solo de un labio lo saben por la piel, no por la altura.
    """
    forma, lado = buscar(nombre)
    med = dict(med or plantillas.medidas(pos))
    salida = {}
    if forma.base.startswith("comb_"):
        a, b = combinacion(nombre)
        return solapar(generar(a, puntos, pos, normales, med, dientes, zonas),
                       generar(b, puntos, pos, normales, med, dientes, zonas),
                       mascara=mascara_combinacion(puntos, pos, med, zonas))
    if forma.base == "cerrar_labios":
        _cerrar_labios(puntos, med, salida, zonas)
    elif forma.base == "boca_cerrada_corr":
        _boca_cerrada(puntos, pos, med, salida, zonas)
    elif forma.base == "mandibula_atras_corr":
        _mandibula_movida(puntos, pos, med, salida, zonas, dientes, tz=-1.0)
    elif forma.base == "mandibula_atras_cerrada_corr":
        _mandibula_movida(puntos, pos, med, salida, zonas, dientes, tz=-1.0, cierre=controles.CIERRE_MANDIBULA)
    elif forma.base == "mandibula_lado_corr":
        _mandibula_movida(puntos, pos, med, salida, zonas, dientes, tx=nombres.SIGNO[lado],
                          partes=("arrastre", "adelante"))
    elif forma.base == "mandibula_lado_labios_corr":
        _mandibula_movida(puntos, pos, med, salida, zonas, dientes, tx=nombres.SIGNO[lado], partes=("baja", "labio"))
    else:
        lados = (lado,) if forma.lateral else None
        parejas = _parejas(puntos, med, zonas) if _iguala_labios(forma) else None
        for comp in forma.componentes:
            if lados is not None:
                lado_comp = nombres.espejo("x_" + lado)[-1] if comp.centro.startswith("O:") else lado
                if comp.centro in CEJA_TRAMOS:  # la ceja no mueve el filo del párpado de arriba
                    _ceja_sin_parpado(comp, lado_comp, puntos, normales, pos, med, salida, zonas, parejas)
                    continue
                _componente(comp, lado_comp, puntos, normales, pos, med, salida, zonas, parejas)
            elif comp.centro.startswith("C:"):
                _componente(comp, "C", puntos, normales, pos, med, salida, zonas, parejas)
            else:  # componente lateral de una forma de centro: a los dos lados
                for l in nombres.LADOS:
                    _componente(comp, l, puntos, normales, pos, med, salida, zonas, parejas)
    if _con_globo(forma):
        _apartar_del_ojo(salida, puntos, pos, lado)
    if dientes is not None and forma.zona == "boca" and forma.modulo != "mandibula":
        if forma.base == "cerrar_labios":
            # está puesta en reposo: su empuje es la cara en reposo, y se queda con la holgura de alrededor tal cual
            # (con el suelo de los dientes de detrás cambia el reposo, y con él todas las poses)
            dientes.apartar(salida, puntos, suelo=False)
        else:
            # las demás se suman a los labios juntos (con la boca cerrada) o separados (al abrirla «Cerrar labios» se
            # suelta): que no metan la piel en los dientes desde ninguno de los dos sitios (el labio de abajo, que
            # sube al juntarlos, queda delante de los dientes de arriba)
            dientes.apartar(salida, puntos, tambien=_labios_juntos(puntos, med, zonas, dientes))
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


# «Cerrar labios» se suelta al abrir la mandíbula a lo largo de esta apertura como poco (rig_maya._conectar_forma):
# con la de ``apertura_suelta`` (0,165 en las cabezas de hueco pequeño) se soltaba en 4 pasos de 24 y el labio de
# arriba subía de golpe y se paraba en seco (tirón de 0,009 D al abrir la boca, en el grito, el terror, la sorpresa...)
SUELTA_MINIMA = 0.4
# ...pero con la ventana estirada no arranca despacio (``curva_suelta``): con la curva suave en toda la ventana, con
# la mandíbula a 0,05 (la F) «Cerrar labios» seguía casi entero (0,96; antes 0,78) y el labio de abajo, que la F
# sube, se metía por encima del de arriba en N3, O1, O2 y O4. Estirada el doble o más, la curva es (1 - t)²
SUELTA_ESTIRADA = 2.0
PUNTOS_SUELTA = 9  # puntos de la curva estirada en el remapValue (en spline)


def apertura_suelta(pos, med):
    """Apertura de la mandíbula (en unidades del control, 0 a 1) a la que «Cerrar labios» ya no hace falta:
    cuando la mandíbula ha bajado el labio de abajo lo que medía el hueco entre los labios. None sin hueco. (El rig
    la suelta a lo largo de ``max(apertura_suelta, SUELTA_MINIMA)``, con ``curva_suelta``.)"""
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


def curva_suelta(suelta):
    """Cómo suelta el rig «Cerrar labios» al abrir la mandíbula: ``(ancho, puntos)``. ``ancho`` = max(suelta,
    SUELTA_MINIMA), la apertura a la que ya está suelto del todo; ``puntos``, la curva de lo que queda puesto (de 1 a
    0) a lo largo de t = apertura / ancho: ``[(t, queda, interpolación)]``, para los puntos del remapValue (2 = suave,
    3 = spline). Sin estirar (``suelta`` de SUELTA_MINIMA o más), la suave de dos puntos de siempre. Estirada, una
    mezcla de la suave con (1 - t)², del todo con SUELTA_ESTIRADA veces o más: arranca soltando (con la boca apenas
    abierta queda lo que quedaba con la suave en [0, suelta], o algo menos) y acaba sin frenazo."""
    suelta = float(suelta)
    ancho = max(suelta, SUELTA_MINIMA)
    mezcla = min(max((ancho / suelta - 1.0) / (SUELTA_ESTIRADA - 1.0), 0.0), 1.0) if suelta > 0.0 else 1.0
    if mezcla <= 0.0:
        return ancho, [(0.0, 1.0, 2), (1.0, 0.0, 2)]
    puntos = []
    for k in range(PUNTOS_SUELTA):
        t = k / (PUNTOS_SUELTA - 1.0)
        suave_ = 1.0 - t * t * (3.0 - 2.0 * t)
        puntos.append((t, (1.0 - mezcla) * suave_ + mezcla * (1.0 - t) ** 2, 3))
    return ancho, puntos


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


# correctivos de la mandíbula atrás y de lado (en D)
REPARTO_DIENTES = 0.35   # lo que se adelanta un vértice para no meterse en los dientes llega a los vecinos hasta aquí
REPARTO_LABIOS = 0.3     # lo que baja el borde del labio de abajo llega hacia dentro del labio hasta aquí...
REPARTO_BORDE = 0.05     # ... y a lo largo del borde, hasta aquí (más bajaría lo que ya queda por debajo del de arriba)
MARGEN_LABIOS = 0.003    # el borde de abajo se queda así por debajo del de arriba (o tan cruzado como en reposo)
CORTE_ARCADAS = 0.03     # dientes de arriba: los que quedan por encima de la línea de la boca menos esto
ARRASTRE_COMISURA = 0.7  # de lado, la comisura hacia la que va la mandíbula la sigue al menos esto...
RADIO_ARRASTRE = 0.45    # ... y lo de alrededor, menos, hasta aquí...
ARRASTRE_ARRIBA = 0.5    # ... y lo de encima de la línea de la boca, esta parte (la arrastra el labio de abajo)
ANCLA_COMISURA = 0.6     # la otra comisura deshace esto de lo que la mueve la mandíbula...
RADIO_ANCLA = 0.25       # ... y lo de alrededor, menos, hasta aquí
ARRASTRE_LABIO = 1.0     # de lado, lo de junto a la línea de la boca sigue a la mandíbula al menos esto (juntos)...
ALTO_ARRASTRE = 0.3      # ... menos cuanto más lejos de la línea, hasta aquí (y nunca hasta la aleta de la nariz)...
CAIDA_DENTRO = 0.15      # ... y hacia la comisura que arrastra, menos desde aquí por dentro de ella...
CAIDA_FUERA = 0.45       # ... hasta aquí por fuera (si se apaga antes, se apelotona contra la comisura)
DIENTES_SUPUESTOS = 0.1  # sin malla de dientes, los de arriba están así por detrás de la piel del labio de abajo
PASOS_LABIOS = 2         # de lado, los labios se miran en tantos puntos del camino de la mandíbula (a medio y al final)


def _dientes_supuestos(pos, med, y_corte, cx):
    """Sin malla de dientes, los de arriba que se suponen: de comisura a comisura, del borde (algo por debajo de la
    línea de la boca, ``y_corte``) hacia arriba, a DIENTES_SUPUESTOS por detrás de la piel del labio de abajo
    (un arco por el centro del labio y las comisuras)."""
    D = med["D"]
    li, com = pos["C_labio_inf"], pos["L_comisura"]
    paso = 0.015 * D
    n = int(cx / paso)
    puntos = []
    for i in range(-n, n):  # a medio paso del centro: simétricos, sin caer en el borde de una celda
        x = (i + 0.5) * paso
        z = li[2] + (com[2] - li[2]) * (x / cx) ** 2 - DIENTES_SUPUESTOS * D
        y0 = y_corte(x)
        puntos.extend((x, y0 + j * paso, z) for j in range(int(0.25 * D / paso) + 1))
    return Dientes(puntos, D)


def _repartir(fuente, indices, puntos, radio, tope):
    """``{i: cantidad}`` de ``fuente`` llevada a los vecinos (de ``indices``, hasta ``radio``, con caída suave): a
    cada uno, lo más que le llega; nunca más de ``tope(i)``."""
    salida = {}
    if not fuente:
        return salida
    fuentes = sorted(fuente.items(), key=lambda e: -e[1])
    r2 = radio * radio
    for j in indices:
        p = puntos[j]
        mejor = fuente.get(j, 0.0)
        for i, f in fuentes:
            if f <= mejor:
                break
            q = puntos[i]
            u = ((p[0] - q[0]) ** 2 + (p[1] - q[1]) ** 2 + (p[2] - q[2]) ** 2) / r2
            if u < 1.0:
                mejor = max(mejor, f * (1.0 - u) ** 2)
        if mejor > 0.0:
            salida[j] = min(mejor, tope(j))
    return salida


def _tramo(lista, x):
    """``(k, t)``: ``x`` cae entre ``lista[k - 1]`` y ``lista[k]`` (``[(x, ...)]`` ordenada por x), a t de la primera;
    None si se sale (las puntas cuentan, las dos igual: si no, un lado y su espejo no darían lo mismo)."""
    if len(lista) < 2 or not lista[0][0] <= x <= lista[-1][0]:
        return None
    k = min(max(bisect.bisect_left(lista, (x,)), 1), len(lista) - 1)
    x0, x1 = lista[k - 1][0], lista[k][0]
    return k, ((x - x0) / (x1 - x0) if x1 > x0 else 0.5)


def _y_en_x(borde, x):
    """``(y, a, b)`` del borde (``[(x, y, vértice)]`` ordenado por x) en ``x``, entre sus vértices ``a`` y ``b``, o
    None si ``x`` se sale. Justo en un vértice, ``a`` y ``b`` son ese (si no, también el de un lado, y un lado y su
    espejo no darían lo mismo)."""
    tramo = _tramo(borde, x)
    if tramo is None:
        return None
    k, t = tramo
    (_, y0, a), (_, y1, b) = borde[k - 1], borde[k]
    return y0 + t * (y1 - y0), (a if t < 1.0 else b), (b if t > 0.0 else a)


def _perfil_labio(reposo, total, lleva, mapa, cx, D):
    """De lado: lo que baja cada vértice del borde del labio de abajo para no pasar por encima del de arriba (más de lo
    que ya lo hacía en reposo), con MARGEN_LABIOS: ``[(x, cantidad, y, z, vértice)]`` ordenado por x.

    Con la mandíbula a t del todo, cada vértice va t de camino de ``reposo`` a donde lo deja la mandíbula (lo que la
    sigue, ``total``, por lo que la mandíbula lo lleva, ``lleva``) y el correctivo pesa t: cada vértice del borde de
    abajo baja lo más que le falte por unidad de t en PASOS_LABIOS puntos del camino (si solo se mira al final, los
    labios se cruzan por el camino). Se mira dónde cae cada vértice de un borde en el otro (entre las comisuras).
    A lo largo del borde llega poco (REPARTO_BORDE): más bajaría lo que ya queda por debajo del de arriba y
    abriría la boca."""
    b_sup, b_inf, _ = mapa.boca
    b_sup = [v for v in b_sup if v in total]
    b_inf = [v for v in b_inf if v in total]
    if not b_sup or not b_inf:
        return []

    def x_en(v, t):
        return reposo[v][0] + t * total[v] * lleva[v][0]

    def cruces(t):
        """``(vértice, signo)``, los vértices de abajo que le tocan y lo que el borde de abajo queda por encima del
        de arriba en él, a t de camino (de lado la mandíbula gira alrededor del eje vertical: y no cambia)."""
        sup = sorted((x_en(v, t), reposo[v][1], v) for v in b_sup)
        inf = sorted((x_en(v, t), reposo[v][1], v) for v in b_inf)
        for v, otro, signo in [(v, sup, 1.0) for v in b_inf] + [(v, inf, -1.0) for v in b_sup]:
            if abs(reposo[v][0]) >= 0.85 * cx:
                continue
            e = _y_en_x(otro, x_en(v, t))
            if e is not None:
                yield (v, signo), ((v,) if signo > 0.0 else e[1:]), signo * (reposo[v][1] - e[0])

    ya = {clave: max(c, 0.0) for clave, _, c in cruces(0.0)}
    falta = dict.fromkeys(b_inf, 0.0)
    margen = MARGEN_LABIOS * D
    for paso in range(1, PASOS_LABIOS + 1):
        t = paso / float(PASOS_LABIOS)
        for clave, abajo, c in cruces(t):
            f = (c - ya.get(clave, 0.0)) / t + margen
            for v in abajo:
                falta[v] = max(falta[v], f)
    radio = REPARTO_BORDE * D
    perfil = []
    for v in b_inf:
        f = falta[v]
        for u in b_inf:
            q = ((reposo[v][0] - reposo[u][0]) / radio) ** 2
            if falta[u] > f and q < 1.0:
                f = max(f, falta[u] * (1.0 - q) ** 2)
        perfil.append((reposo[v][0], f, reposo[v][1], reposo[v][2], v))
    return sorted(perfil)


def _labio_de_abajo(reposo, total, lleva, mapa, cx, D, indices, de_abajo, tope, linea=()):
    """De lado: lo que baja cada vértice (``{i: cantidad}``) para que el borde del labio de abajo no pase por encima
    del de arriba: el borde, lo que le falta (``_perfil_labio``); hacia dentro del labio de abajo, lo del borde en su
    x (más allá de una punta, lo de la punta), menos cuanto más lejos (REPARTO_LABIOS); nunca más de ``tope(i)``.

    Sin mapa de la boca, los dos bordes se suponen en la línea de la boca (``linea``: sus puntos ``(x, y, z)`` de
    comisura a comisura): de lado no se cruzan, y el de abajo solo baja el margen."""
    if mapa is None:
        margen = MARGEN_LABIOS * D
        perfil = sorted((x, margen if abs(x) < 0.85 * cx else 0.0, y, z, None) for x, y, z in linea)
    else:
        perfil = _perfil_labio(reposo, total, lleva, mapa, cx, D)
    if not perfil:
        return {}
    borde = {e[4]: e[1] for e in perfil if e[4] is not None}
    r2 = (REPARTO_LABIOS * D) ** 2
    salida = {}
    for i in indices:
        if i in borde:
            f = borde[i]
        else:
            p = reposo[i]
            tramo = _tramo(perfil, p[0])
            if tramo is None:
                a = perfil[0] if p[0] < perfil[0][0] else perfil[-1]
                f, y, z, lejos = a[1], a[2], a[3], (p[0] - a[0]) ** 2
            else:
                k, t = tramo
                a, b = perfil[k - 1], perfil[k]
                f, y, z = (a[n] + t * (b[n] - a[n]) for n in (1, 2, 3))
                lejos = 0.0
            u = (lejos + (p[1] - y) ** 2 + (p[2] - z) ** 2) / r2
            if f <= 0.0 or u >= 1.0:
                continue
            f *= (1.0 - u) ** 2 * de_abajo(i)
        if f > 0.0:
            salida[i] = min(f, tope(i))
    return salida


def _mandibula_movida(puntos, pos, med, salida, zonas=None, dientes=None, tx=0.0, tz=0.0,
                      partes=("arrastre", "adelante", "baja", "labio"), cierre=0.0):
    """Correctivo de la mandíbula atrás (translateZ = ``tz`` < 0) o de lado (translateX = ``tx``), del todo: de sus
    ``partes``, lo que sigue la comisura («arrastre»), lo que se adelanta el labio («adelante»), lo que baja
    («baja») y, de lado, lo que va el labio de arriba con el de abajo (con lo que se adelanta por eso: «labio»); se
    suman.

    La mandíbula se lleva el labio de abajo y los dientes de arriba se quedan: atrás, el labio se mete en ellos;
    de lado, se mete por la comisura hacia la que va la mandíbula y su borde pasa por encima del de arriba. Cada
    vértice de cerca de la boca (con los labios juntos, como en reposo: «Cerrar labios») va donde lo deja la
    mandíbula con lo que la sigue (``_sigue_mandibula``); de lado, además, la comisura hacia la que va la
    mandíbula la sigue (al menos ARRASTRE_COMISURA; lo de encima de la línea de la boca, menos: la arrastra el
    labio de abajo), si no, el labio de abajo se le mete por encima y se dobla; y la otra se queda (deshace
    ANCLA_COMISURA de lo que la mueve), así lo de dentro de la comisura, que apenas sigue a la mandíbula, no se
    dobla contra los dientes. De lado, también, los labios van juntos: lo de junto a la línea de la boca la sigue
    al menos ARRASTRE_LABIO (el labio de arriba con el de abajo); si no, el de abajo se desliza bajo el de arriba
    y, como sus bordes no son rectos, se separan (una rendija larga con los dientes detrás) o se cruzan. Desde
    donde queda así:

    - se adelanta lo justo para quedar delante de los dientes de arriba (:meth:`Dientes.de_arriba`) con la
      holgura que tenía con los dientes, hasta el margen (como :meth:`Dientes.falta`), y nunca más de lo que la
      mandíbula lo mueve; lo que ya estaba por detrás de los dientes (el saco de la boca) no cuenta;
    - de lado, el borde del labio de abajo baja lo que pasaría por encima del de arriba por el camino de la
      mandíbula (``_labio_de_abajo``).

    Lo que se adelanta llega también a los vecinos (``_repartir``), sin escalones; lo que baja, al labio de abajo.
    Sin malla de dientes, se suponen los de arriba (``_dientes_supuestos``). Los deltas van antes del skin: se
    corrigen con el giro. Con ``cierre`` (translateY de la mandíbula cerrada más allá del reposo; sin ``tx``), en
    vez del correctivo, lo que le falta para dejar lo mismo con la mandíbula también girada para cerrar: si no, el
    giro inclina hacia arriba lo que adelanta el labio de abajo y se le sube al de arriba."""
    D = med["D"]
    y_boca, z_boca = med["y_boca"], med["z_boca"]
    lados = zonas.lados if zonas is not None else None
    mapa = lados.mapa if zonas is not None and zonas.con_boca() else None
    cx = lados.cx if lados is not None else max(med["ancho_boca"] / 2.0, 1e-3)
    # la cara en reposo del rig, con los labios juntos («Cerrar labios» está puesta en reposo)
    reposo = [tuple(p) for p in puntos]
    junta = {}
    _cerrar_labios(puntos, med, junta, zonas)
    for i, d in junta.items():
        p = reposo[i]
        reposo[i] = (p[0] + d[0], p[1] + d[1], p[2] + d[2])
    # los vértices de cerca de la boca: la caja llega hasta donde llega cada caída alrededor de las comisuras (lo
    # que arrastra una, lo que ancla la otra y lo que se reparte desde los labios); si no, en las bocas estrechas
    # (media boca de menos de 0,56 D) la forma se cortaba de golpe en el borde de la caja, en la mejilla
    alcance = max(RADIO_ARRASTRE, RADIO_ANCLA, REPARTO_DIENTES, REPARTO_LABIOS) * D
    comisuras = [pos[nombres.con_lado(lado, "comisura")] for lado in nombres.LADOS]
    x_max = max([1.8 * cx] + [abs(c[0]) + alcance for c in comisuras])
    y_max = max([0.7 * D] + [abs(c[1] - y_boca) + alcance for c in comisuras])
    z_min = min([z_boca - 0.6 * D] + [c[2] - alcance for c in comisuras])
    indices = [i for i, p in enumerate(reposo) if p[2] > z_min and abs(p[1] - y_boca) < y_max and abs(p[0]) < x_max]
    sigue = _sigue_mandibula(puntos, indices, pos, med, zonas.mandibula if zonas is not None else None, lados)
    w = {i: min(max(sigue[i], 0.0), 1.0) for i in indices}
    # la mandíbula: giro alrededor del eje vertical por su pivote y hacia atrás
    pz = pos["L_mandibula"][2]
    ang = math.radians(controles.ANGULO_LATERAL * tx)
    co, se = math.cos(ang), math.sin(ang)
    avance = controles.ADELANTE_MANDIBULA * D * tz
    lleva, largo = {}, {}
    for i in indices:
        x, y, z = reposo[i]
        d = (x * co + (z - pz) * se - x, 0.0, -x * se + (z - pz) * co + pz + avance - z)
        lleva[i] = d
        largo[i] = math.sqrt(d[0] * d[0] + d[2] * d[2])

    # de lado: la comisura hacia la que va la mandíbula la sigue y la otra se queda (en parte de lo que la mueve)
    def de_abajo(i):
        if zonas is not None:
            return zonas.abajo[i]
        return 1.0 - _suave(-0.05 * D, 0.05 * D, reposo[i][1] - y_boca)

    arrastre = {}
    if tx != 0.0:
        hacia = "L" if tx > 0.0 else "R"
        otra = "R" if hacia == "L" else "L"
        for lado, k, radio in ((hacia, ARRASTRE_COMISURA, RADIO_ARRASTRE), (otra, -ANCLA_COMISURA, RADIO_ANCLA)):
            c = pos[nombres.con_lado(lado, "comisura")]
            r2 = (radio * D) ** 2
            for i in indices:
                p = reposo[i]
                u = ((p[0] - c[0]) ** 2 + (p[1] - c[1]) ** 2 + (p[2] - c[2]) ** 2) / r2
                if u >= 1.0:
                    continue
                if k > 0.0:  # la sigue hasta k·(1 - u)², lo de arriba menos (lo que ya la sigue, se queda)
                    sube = ARRASTRE_ARRIBA + (1.0 - ARRASTRE_ARRIBA) * de_abajo(i)
                    m = max(k * (1.0 - u) ** 2 * sube - w[i], 0.0)
                else:  # se queda: deshace parte de lo que la mueve
                    m = k * (1.0 - u) ** 2 * w[i]
                if m:
                    arrastre[i] = arrastre.get(i, 0.0) + m
    # de lado, los labios van juntos: lo de junto a la línea de la boca sigue a la mandíbula al menos ARRASTRE_LABIO (el
    # labio de arriba, que no va con ella, con el de abajo), menos cuanto más lejos de la línea (ALTO_ARRASTRE, sin
    # llegar a la nariz), de las comisuras (hacia la que arrastra, CAIDA_DENTRO y CAIDA_FUERA; hacia la otra,
    # RADIO_ANCLA) y de la boca hacia dentro; junto a la otra comisura, lo que la ancla
    junto = {}
    if tx != 0.0:
        c_otra = pos[nombres.con_lado(otra, "comisura")]
        r2_ancla = (RADIO_ANCLA * D) ** 2
        li, com = pos["C_labio_inf"], pos["L_comisura"]
        hasta = max(min(ALTO_ARRASTRE * D, 0.8 * (pos["L_aleta"][1] - y_boca)), 0.05 * D)
        for i in indices:
            x, y, z = reposo[i]
            dy = y - (mapa.y_linea(x) if mapa is not None else y_boca)
            alto = 1.0 - _suave(0.0, hasta, abs(dy))
            if x * tx > 0.0:
                ancho = 1.0 - _suave(max(cx - CAIDA_DENTRO * D, 0.0), cx + CAIDA_FUERA * D, abs(x))
            else:
                ancho = 1.0 - _suave(cx, cx + RADIO_ANCLA * D, abs(x))
            frente = li[2] + (com[2] - li[2]) * min((x / cx) ** 2, 1.0)
            hondo = 1.0 - _suave(0.1 * D, 0.3 * D, frente - z)
            if alto * ancho * hondo <= 0.0:
                continue
            u = sum((reposo[i][k] - c_otra[k]) ** 2 for k in range(3)) / r2_ancla
            ancla = 1.0 - ANCLA_COMISURA * (1.0 - u) ** 2 if u < 1.0 else 1.0
            m = ARRASTRE_LABIO * alto * ancho * hondo * ancla - w[i] - arrastre.get(i, 0.0)
            if m > 0.0:
                junto[i] = m

    # lo que sigue cada vértice a la mandíbula (con el arrastre y los labios juntos) y dónde queda: de ahí se mide lo
    # demás
    sin_junto = {i: w[i] + arrastre.get(i, 0.0) for i in indices}
    total = {i: sin_junto[i] + junto.get(i, 0.0) for i in indices}

    # dientes de arriba: no se mueven
    def y_corte(x):
        return (mapa.y_linea(x) if mapa is not None else y_boca) - CORTE_ARCADAS * D

    if dientes is None:
        dientes = _dientes_supuestos(pos, med, y_corte, cx)
        arriba = dientes
    else:
        arriba = dientes.de_arriba(y_corte)

    def delante(sigue_):
        """Lo que se adelanta cada vértice si sigue a la mandíbula ``sigue_`` (repartido a los vecinos)."""
        salida_ = {}
        for i in indices:
            if sigue_[i] <= 1e-4 or i in dientes.interiores:
                continue
            r, d = reposo[i], lleva[i]
            q = (r[0] + sigue_[i] * d[0], r[1], r[2] + sigue_[i] * d[2])
            antes = dientes.z(r[0], r[1])
            if antes is not None and r[2] < antes - dientes.margen:  # ya estaba detrás (dentro de la boca)
                continue
            cerca = dientes.z(r[0], r[1], alrededor=3)
            if cerca is not None and r[2] < cerca - 0.05 * D:  # detrás de los de al lado (junto a un canto)
                continue
            za = arriba.z(q[0], q[1])
            if za is None:
                continue
            hueco = dientes.margen if antes is None else min(dientes.margen, r[2] - antes)
            f = za + hueco - q[2]
            if f > 0.0:
                salida_[i] = min(f, sigue_[i] * largo[i])
        return _repartir(salida_, indices, reposo, REPARTO_DIENTES * D, lambda i: sigue_[i] * largo[i])

    def tope(i):
        return total[i] * largo[i]

    # lo que se adelanta con lo demás («adelante») y lo que se adelanta de más con los labios juntos («labio»)
    adelante = {}
    if "adelante" in partes or ("labio" in partes and junto):
        sin = delante(sin_junto)
        con = delante(total) if "labio" in partes and junto else sin
        for i in set(sin) | set(con):
            a = sin.get(i, 0.0) if "adelante" in partes else 0.0
            if "labio" in partes:
                a += con.get(i, 0.0) - sin.get(i, 0.0)
            if a:
                adelante[i] = a
    # de lado: el borde de abajo no pasa por encima del de arriba (más de lo que ya lo hacía en reposo)
    baja = {}
    if tx != 0.0 and "baja" in partes:
        linea = ()
        if mapa is None:  # sin mapa de la boca, la línea de la boca por las guías (como los dientes supuestos)
            li, com = pos["C_labio_inf"], pos["L_comisura"]
            linea = [(x, y_boca, li[2] + (com[2] - li[2]) * (x / cx) ** 2)
                     for x in (cx * (k / 20.0 - 1.0) for k in range(41))]
        baja = _labio_de_abajo(reposo, total, lleva, mapa, cx, D, indices, de_abajo, tope, linea)

    # lo que no es de esta forma sigue contando para dónde queda cada vértice, pero no se mueve con ella
    if "arrastre" not in partes:
        arrastre = {}
    if "labio" not in partes:
        junto = {}
    # cerrada más allá del reposo, el giro de la mandíbula alrededor de X (positivo baja el mentón)
    ang_x = math.radians(-controles.ANGULO_MANDIBULA * cierre)
    co_x, se_x = math.cos(ang_x), math.sin(ang_x)
    for i in set(adelante) | set(baja) | set(arrastre) | set(junto):
        m = arrastre.get(i, 0.0) + junto.get(i, 0.0)
        d = lleva[i]
        t = (m * d[0], -baja.get(i, 0.0), m * d[2] + adelante.get(i, 0.0))
        # antes del skin: (1 - w)·d + w·giro(d) = t
        a, b = 1.0 - w[i] + w[i] * co, w[i] * se
        det = a * a + b * b
        salida[i] = [(a * t[0] - b * t[2]) / det, t[1], (b * t[0] + a * t[2]) / det]
        if cierre:  # lo que le falta para que también con el giro de cerrar quede t (el giro no toca la x)
            a, b = 1.0 - w[i] + w[i] * co_x, w[i] * se_x
            det = a * a + b * b
            d = salida[i]
            salida[i] = [0.0, (a * t[1] + b * t[2]) / det - d[1], (a * t[2] - b * t[1]) / det - d[2]]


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

