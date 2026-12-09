"""Compara dos tandas de ``medir_deformaciones.py`` (antes y después de un cambio), cabeza a cabeza y pose a pose.

    python3 herramientas/comparar_medidas.py --antes a.json [b.json ...] --despues c.json [d.json ...] [--poses 8]

No necesita Maya. Empareja las cabezas por nombre (sin ``_facerig`` ni ``_preparada``) y, dentro de cada cabeza,
las poses que salen en las dos tandas. Por cabeza da la nota media (0 = perfecta), la media de las 10 peores, la
peor pose, las caras dadas la vuelta y los picos sumados en todas las poses comunes, lo más hondo que se mete la
piel en los ojos, los dientes y entre los labios, los saltos de peso y las poses que más empeoran y más mejoran.
Un número más bajo siempre es mejor. Termina con una fila de totales.
"""

import json
import sys

CAMPOS_PEN = (("ojo", ("ojo_L", "ojo_R")), ("dientes", ("dientes",)), ("labios", ("labios",)))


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


def resumen(info, poses):
    ps = info["poses"]
    notas = sorted((ps[p].get("nota") or 0.0 for p in poses), reverse=True)
    peor = max(poses, key=lambda p: ps[p].get("nota") or 0.0) if poses else ""
    r = {
        "D": info.get("D"),
        "nota": sum(notas) / len(notas) if notas else 0.0,
        "peores10": sum(notas[:10]) / max(min(len(notas), 10), 1),
        "peor": (peor, ps[peor].get("nota") if peor else 0.0),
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
             "pen_labios", "calientes", "mas_de_4", "reposo")
    for k in comunes:
        A, B = antes[k], despues[k]
        poses = [p for p in A["poses"] if p in B["poses"]]
        ra, rb = resumen(A, poses), resumen(B, poses)
        print("\n== {}  ({} poses comunes; D {} → {})".format(k, len(poses), fmt(ra["D"], 4), fmt(rb["D"], 4)))
        print("  {:<20} {:>10} {:>10} {:>9}".format("medida", "antes", "después", "cambio"))
        for f in filas:
            va, vb = ra[f], rb[f]
            cambio = vb - va
            print("  {:<20} {:>10} {:>10} {:>9}".format(f, fmt(va), fmt(vb), ("+" if cambio > 0 else "") + fmt(cambio)))
            totales["antes"][f] = totales["antes"].get(f, 0) + va
            totales["despues"][f] = totales["despues"].get(f, 0) + vb
        print("  peor pose: {} ({}) → {} ({})".format(ra["peor"][0], fmt(ra["peor"][1]), rb["peor"][0],
                                                      fmt(rb["peor"][1])))
        deltas = sorted(((B["poses"][p].get("nota") or 0.0) - (A["poses"][p].get("nota") or 0.0), p) for p in poses)
        peores = [x for x in reversed(deltas) if x[0] > 1e-9][:n_poses]
        mejores = [x for x in deltas if x[0] < -1e-9][:n_poses]
        if peores:
            print("  empeoran: " + "; ".join("{} {}→{} (vueltas {}→{})".format(
                p, fmt(A["poses"][p]["nota"]), fmt(B["poses"][p]["nota"]), A["poses"][p]["vueltas"]["n"],
                B["poses"][p]["vueltas"]["n"]) for _, p in peores))
        if mejores:
            print("  mejoran:  " + "; ".join("{} {}→{} (vueltas {}→{})".format(
                p, fmt(A["poses"][p]["nota"]), fmt(B["poses"][p]["nota"]), A["poses"][p]["vueltas"]["n"],
                B["poses"][p]["vueltas"]["n"]) for _, p in mejores))
    if len(comunes) > 1:
        print("\n== TOTAL ({} cabezas; nota = suma de las notas medias)".format(len(comunes)))
        for f in filas:
            va, vb = totales["antes"][f], totales["despues"][f]
            print("  {:<20} {:>10} {:>10} {:>9}".format(f, fmt(va), fmt(vb), ("+" if vb - va > 0 else "") + fmt(vb - va)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
