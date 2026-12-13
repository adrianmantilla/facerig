"""Compara dos tandas de ``medir_deformaciones.py`` (antes y después de un cambio), cabeza a cabeza y pose a pose.

    python3 herramientas/comparar_medidas.py --antes a.json [b.json ...] --despues c.json [d.json ...] [--poses 8]

No necesita Maya. Empareja las cabezas por nombre (sin ``_facerig`` ni ``_preparada``) y, dentro de cada cabeza,
las poses que salen en las dos tandas. Por cabeza da la nota media (0 = perfecta), la media de las 10 peores, la
peor pose, las caras dadas la vuelta y los picos sumados en todas las poses comunes, lo más hondo que se mete la
piel en los ojos, los dientes y entre los labios, los saltos de peso y las poses que más empeoran y más mejoran.
Un número más bajo siempre es mejor. Termina con una fila de totales.

Medidas de la ronda 3 (si las dos tandas las tienen; si no, «-» y no suman): lo más que se despega un párpado del
ojo (``despegado``, en D), la rendija más abierta entre los labios con la boca cerrada (``rendija``, en D), cuántas
poses con la boca cerrada la abren más de 0,005 D (``poses_rendija``) o dejan ver los dientes de frente
(``poses_dientes``), lo más que la raíz de un accesorio se mueve respecto a la piel (``acc_deriva``, en D) y sus
caras dadas la vuelta, sumadas en todas las poses (``acc_vueltas``); «-» también si el FaceRig de una tanda no une
accesorios (``"accesorios": None``: no se midieron).

Medidas de la ronda 4 (versión 4 de la herramienta; si las dos tandas las tienen; si no, «-»): lo más alto que se ve
el ojo de frente en una pose que lo cierra (``ojo_sin_cerrar``, en D) y cuántas poses lo dejan ver más de 0,0025 D
(``poses_sin_cerrar``), el ángulo más abierto del lagrimal con el ojo cerrado (``lagrimal``, grados), cuántas poses
con la boca abierta tapan los dientes de abajo en el centro y los dejan ver a los lados (``poses_huecos``) y en
cuántas la punta de la lengua pasa por encima de los incisivos de abajo (``poses_lengua``). Estas no van en la nota.

La nota: se compara en la versión de la herramienta más vieja de las dos tandas. Si una es de antes de la ronda 3
(sus poses no tienen ``nota_v2``), su ``nota`` con la ``nota_v2`` de la otra (sin el párpado despegado ni la
rendija; el ojo sí se mide ya con el ojo deformado); si una es de la ronda 3 y la otra de la 4 (``nota_v3``), su
``nota`` con la ``nota_v3`` de la otra (y el párpado despegado de la versión 3, ``max_v3_D``); si las dos son de la
misma versión, la ``nota`` entera. ``--nivel 3`` (o 2) compara en esa versión aunque las dos sean más nuevas. Lo
dice al principio de cada cabeza.
"""

import json
import sys

CAMPOS_PEN = (("ojo", ("ojo_L", "ojo_R")), ("dientes", ("dientes",)), ("labios", ("labios",)))
TOL_RENDIJA = 0.005
TOL_CIERRE = 0.0025


def clave(nombre):
    n = nombre or ""
    for sufijo in ("_facerig", "_preparada"):
        while n.endswith(sufijo):
            n = n[: -len(sufijo)]
    return n


def cargar(rutas):
    salida = {}
    for ruta in rutas:
        with open(ruta, encoding="utf-8") as f:
            datos = json.load(f)
        for info in datos if isinstance(datos, list) else [datos]:
            if "error" in info:
                print("  (sin medidas: {} en {}: {})".format(info.get("nombre"), ruta, info["error"]))
                continue
            salida[clave(info.get("nombre"))] = info
    return salida


def pen_max(m, nombres):
    pen = m.get("penetracion", {})
    return max([pen.get(n, {}).get("max_D") or 0.0 for n in nombres] + [0.0])


def es_nueva(info):
    """¿Es una tanda de la ronda 3 o después (sus poses tienen ``nota_v2``)?"""
    return any("nota_v2" in m for m in (info.get("poses") or {}).values())


def version_de(info):
    """La versión de la herramienta de una tanda: 4 (sus poses tienen ``nota_v3``), 3 (``nota_v2``) o 2."""
    poses = (info.get("poses") or {}).values()
    if any("nota_v3" in m for m in poses):
        return 4
    return 3 if es_nueva(info) else 2


def campo_de(version, nivel):
    """El campo de la nota de una tanda de ``version`` comparada en ``nivel``: la ``nota`` en su versión y, en una
    más vieja, la de esa versión (``nota_v3``, ``nota_v2``)."""
    if nivel >= version:
        return "nota"
    return "nota_v3" if nivel == 3 else "nota_v2"


def campos_nota(antes, despues, nivel=None):
    """Qué nota se compara de cada tanda: la de la versión más vieja de las dos (``version_de``; o ``nivel``, si es
    más vieja): ``("nota", "nota")`` si las dos son de esa versión; si no, la ``nota_v3`` o la ``nota_v2`` de la más
    nueva."""
    va, vb = version_de(antes), version_de(despues)
    n = min(va, vb) if nivel is None else min(va, vb, nivel)
    return campo_de(va, n), campo_de(vb, n)


def _max(valores):
    valores = [v for v in valores if v is not None]
    return max(valores) if valores else None


def resumen(info, poses, campo="nota", nivel=None):
    """Lo que se compara de una tanda en las ``poses`` (ver el principio). ``nivel``: la versión en la que se compara
    (None: la suya); por debajo de la 4, el párpado despegado de la versión 3 (``max_v3_D``) y sin las medidas de la 4
    (en la 2 el despegado no se compara: la otra tanda no lo tiene; sale el de la 3, como antes)."""
    ps = info["poses"]
    version = version_de(info)
    nivel = version if nivel is None else min(nivel, version)

    def nota(p):
        m = ps[p]
        return m.get(campo, m.get("nota")) or 0.0

    notas = sorted((nota(p) for p in poses), reverse=True)
    peor = max(poses, key=nota) if poses else ""
    nueva = es_nueva(info)
    acc = nueva and info.get("accesorios") is not None  # None: el FaceRig de la escena no une accesorios
    cerradas = [ps[p]["rendija_labios"] for p in poses if (ps[p].get("rendija_labios") or {}).get("cerrada")]
    desp = "max_v3_D" if nivel < 4 else "max_D"
    v4 = nivel >= 4
    cierres = [c for p in poses for c in (ps[p].get("cierre_ojo") or {}).values()]
    r = {
        "D": info.get("D"),
        "nota": sum(notas) / len(notas) if notas else 0.0,
        "peores10": sum(notas[:10]) / max(min(len(notas), 10), 1),
        "peor": (peor, nota(peor) if peor else 0.0),
        "despegado": _max([d.get(desp, d.get("max_D")) or 0.0 for p in poses
                           for d in (ps[p].get("parpado_despegado") or {}).values()] + ([0.0] if nueva else [])),
        "ojo_sin_cerrar": _max([c.get("alto_D") or 0.0 for c in cierres] + [0.0]) if v4 else None,
        "poses_sin_cerrar": sum(1 for p in poses if any((c.get("alto_D") or 0.0) > TOL_CIERRE
                                                        for c in (ps[p].get("cierre_ojo") or {}).values()))
        if v4 else None,
        "lagrimal": _max([c.get("angulo") or 0.0 for p in poses for c in (ps[p].get("lagrimal") or {}).values()]
                         + [0.0]) if v4 else None,
        "poses_huecos": sum(1 for p in poses if (ps[p].get("dientes_inf") or {}).get("huecos")) if v4 else None,
        "poses_lengua": sum(1 for p in poses if (ps[p].get("lengua") or {}).get("pasa")) if v4 else None,
        "rendija": _max([c.get("max_D") or 0.0 for c in cerradas] + ([0.0] if nueva else [])),
        "poses_rendija": sum(1 for c in cerradas if (c.get("max_D") or 0.0) > TOL_RENDIJA) if nueva else None,
        "poses_dientes": sum(1 for c in cerradas if c.get("dientes_visibles")) if nueva else None,
        "acc_deriva": _max([a.get("deriva_D") or 0.0 for p in poses for a in (ps[p].get("accesorios") or {}).values()]
                           + [0.0]) if acc else None,
        "acc_vueltas": sum(a.get("vueltas") or 0 for p in poses for a in (ps[p].get("accesorios") or {}).values())
        if acc else None,
        "vueltas": sum(ps[p]["vueltas"]["n"] for p in poses),
        "poses_con_vueltas": sum(1 for p in poses if ps[p]["vueltas"]["n"] > 0),
        "picos": sum(ps[p]["picos"]["n"] for p in poses),
        "dobleces": sum(ps[p]["dobleces"]["n"] for p in poses),
    }
    for nombre, campos in CAMPOS_PEN:
        r["pen_" + nombre] = max([pen_max(ps[p], campos) for p in poses] + [0.0])
    pesos = info.get("pesos") or {}
    r["calientes"] = pesos.get("calientes", 0)
    r["mas_de_4"] = pesos.get("vertices_mas_de_4", 0)
    reposo = info.get("reposo_frente_al_modelo") or {}
    r["reposo"] = reposo.get("nota", 0.0) if isinstance(reposo, dict) else 0.0
    return r


def fmt(v, n=3):
    if v is None:
        return "-"
    if isinstance(v, float):
        return ("{:." + str(n) + "g}").format(v)
    return str(v)


def main(argv):
    if "--antes" not in argv or "--despues" not in argv:
        print(__doc__)
        return 2
    n_poses = 8
    if "--poses" in argv:
        k = argv.index("--poses")
        n_poses = int(argv[k + 1])
        del argv[k:k + 2]
    nivel = None
    if "--nivel" in argv:
        k = argv.index("--nivel")
        nivel = int(argv[k + 1])
        del argv[k:k + 2]
    a, d = argv.index("--antes"), argv.index("--despues")
    antes = cargar(argv[a + 1:d] if a < d else argv[a + 1:])
    despues = cargar(argv[d + 1:] if d > a else argv[d + 1:a])
    comunes = [k for k in antes if k in despues]
    solo = sorted(set(antes) ^ set(despues))
    if solo:
        print("Solo en una de las dos tandas:", ", ".join(solo))
    totales = {"antes": {}, "despues": {}}
    filas = ("nota", "peores10", "vueltas", "poses_con_vueltas", "picos", "dobleces", "pen_ojo", "pen_dientes",
             "pen_labios", "despegado", "rendija", "poses_rendija", "poses_dientes", "ojo_sin_cerrar",
             "poses_sin_cerrar", "lagrimal", "poses_huecos", "poses_lengua", "acc_deriva", "acc_vueltas",
             "calientes", "mas_de_4", "reposo")
    for k in comunes:
        A, B = antes[k], despues[k]
        poses = [p for p in A["poses"] if p in B["poses"]]
        ca, cb = campos_nota(A, B, nivel)
        n = min(version_de(A), version_de(B), nivel or 4)
        ra, rb = resumen(A, poses, ca, n), resumen(B, poses, cb, n)
        print("\n== {}  ({} poses comunes; D {} → {}; nota {} → {}{})".format(
            k, len(poses), fmt(ra["D"], 4), fmt(rb["D"], 4), ca, cb,
            "; plantilla {} → {}".format(A.get("plantilla") or "?", B.get("plantilla") or "?")
            if A.get("plantilla") or B.get("plantilla") else ""))
        print("  {:<20} {:>10} {:>10} {:>9}".format("medida", "antes", "después", "cambio"))
        for f in filas:
            va, vb = ra[f], rb[f]
            if va is None or vb is None:
                print("  {:<20} {:>10} {:>10} {:>9}".format(f, fmt(va), fmt(vb), "-"))
                totales["antes"][f] = totales["despues"][f] = None
                continue
            cambio = vb - va
            print("  {:<20} {:>10} {:>10} {:>9}".format(f, fmt(va), fmt(vb), ("+" if cambio > 0 else "") + fmt(cambio)))
            if f in totales["antes"] and totales["antes"][f] is None:
                continue
            totales["antes"][f] = totales["antes"].get(f, 0) + va
            totales["despues"][f] = totales["despues"].get(f, 0) + vb
        print("  peor pose: {} ({}) → {} ({})".format(ra["peor"][0], fmt(ra["peor"][1]), rb["peor"][0],
                                                      fmt(rb["peor"][1])))

        def nota(info, p, campo):
            m = info["poses"][p]
            return m.get(campo, m.get("nota")) or 0.0

        deltas = sorted((nota(B, p, cb) - nota(A, p, ca), p) for p in poses)
        peores = [x for x in reversed(deltas) if x[0] > 1e-9][:n_poses]
        mejores = [x for x in deltas if x[0] < -1e-9][:n_poses]
        if peores:
            print("  empeoran: " + "; ".join("{} {}→{} (vueltas {}→{})".format(
                p, fmt(nota(A, p, ca)), fmt(nota(B, p, cb)), A["poses"][p]["vueltas"]["n"],
                B["poses"][p]["vueltas"]["n"]) for _, p in peores))
        if mejores:
            print("  mejoran:  " + "; ".join("{} {}→{} (vueltas {}→{})".format(
                p, fmt(nota(A, p, ca)), fmt(nota(B, p, cb)), A["poses"][p]["vueltas"]["n"],
                B["poses"][p]["vueltas"]["n"]) for _, p in mejores))
    if len(comunes) > 1:
        print("\n== TOTAL ({} cabezas; nota = suma de las notas medias)".format(len(comunes)))
        for f in filas:
            va, vb = totales["antes"].get(f), totales["despues"].get(f)
            if va is None or vb is None:
                print("  {:<20} {:>10} {:>10} {:>9}".format(f, "-", "-", "-"))
                continue
            print("  {:<20} {:>10} {:>10} {:>9}".format(f, fmt(va), fmt(vb), ("+" if vb - va > 0 else "") + fmt(vb - va)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
