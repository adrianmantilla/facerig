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

La nota: si una de las dos tandas es de antes de la ronda 3 (sus poses no tienen ``nota_v2``), se compara su ``nota``
con la ``nota_v2`` de la otra (la nota de antes, sin el párpado despegado ni la rendija; el ojo sí se mide ya con el
ojo deformado); si las dos son nuevas, la ``nota`` entera. Lo dice al principio de cada cabeza.
"""

import json
import sys

CAMPOS_PEN = (("ojo", ("ojo_L", "ojo_R")), ("dientes", ("dientes",)), ("labios", ("labios",)))
TOL_RENDIJA = 0.005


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


def campos_nota(antes, despues):
    """Qué nota se compara de cada tanda: ``("nota", "nota")`` si las dos son nuevas o las dos de antes; si una es de
    antes, la ``nota_v2`` de la nueva (``es_nueva``)."""
    a, b = es_nueva(antes), es_nueva(despues)
    if a == b:
        return "nota", "nota"
    return ("nota_v2", "nota") if a else ("nota", "nota_v2")


def _max(valores):
    valores = [v for v in valores if v is not None]
    return max(valores) if valores else None


def resumen(info, poses, campo="nota"):
    ps = info["poses"]

    def nota(p):
        m = ps[p]
        return m.get(campo, m.get("nota")) or 0.0

    notas = sorted((nota(p) for p in poses), reverse=True)
    peor = max(poses, key=nota) if poses else ""
    nueva = es_nueva(info)
    acc = nueva and info.get("accesorios") is not None  # None: el FaceRig de la escena no une accesorios
    cerradas = [ps[p]["rendija_labios"] for p in poses if (ps[p].get("rendija_labios") or {}).get("cerrada")]
    r = {
        "D": info.get("D"),
        "nota": sum(notas) / len(notas) if notas else 0.0,
        "peores10": sum(notas[:10]) / max(min(len(notas), 10), 1),
        "peor": (peor, nota(peor) if peor else 0.0),
        "despegado": _max([d.get("max_D") or 0.0 for p in poses
                           for d in (ps[p].get("parpado_despegado") or {}).values()] + ([0.0] if nueva else [])),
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
    a, d = argv.index("--antes"), argv.index("--despues")
    antes = cargar(argv[a + 1:d] if a < d else argv[a + 1:])
    despues = cargar(argv[d + 1:] if d > a else argv[d + 1:a])
    comunes = [k for k in antes if k in despues]
    solo = sorted(set(antes) ^ set(despues))
    if solo:
        print("Solo en una de las dos tandas:", ", ".join(solo))
    totales = {"antes": {}, "despues": {}}
    filas = ("nota", "peores10", "vueltas", "poses_con_vueltas", "picos", "dobleces", "pen_ojo", "pen_dientes",
             "pen_labios", "despegado", "rendija", "poses_rendija", "poses_dientes", "acc_deriva", "acc_vueltas",
             "calientes", "mas_de_4", "reposo")
    for k in comunes:
        A, B = antes[k], despues[k]
        poses = [p for p in A["poses"] if p in B["poses"]]
        ca, cb = campos_nota(A, B)
        ra, rb = resumen(A, poses, ca), resumen(B, poses, cb)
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
