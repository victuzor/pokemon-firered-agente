"""Valide e compare os 12 pares executados por sprint4.py."""

from argparse import ArgumentParser
from csv import DictReader
from hashlib import sha256
from pathlib import Path
from statistics import median
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sprint1 import write_csv
from sprint4 import MODES, STARTERS, VARIATIONS

MILESTONES = ("quarto", "inicial_recebido", "pokedex_recebida", "insignia_brock",
              "fossil_recebido", "chegada_cerulean", "rival_ponte_derrotado")
COUNTERS = ("batalhas", "derrotas", "curas", "capturas", "trocas_voluntarias")


def read(path):
    with path.open(encoding="utf-8", newline="") as source:
        yield from DictReader(source)


def checked(condition, context):
    if not condition:
        raise ValueError(context)


def validate(base, result):
    key = tuple(result[k] for k in ("inicial", "variacao", "memoria"))
    starter, variation, mode = key
    folder = base.joinpath(*key)
    events = list(read(folder / "eventos.csv"))
    end = int(result["quadros"])
    checked(int(events[-1]["quadro"]) == end <= 2_200_000, key)
    checked(all(int(a["quadro"]) <= int(b["quadro"]) for a, b in zip(events, events[1:])), key)
    opening = {}
    for event in events:
        opening.setdefault(event["evento"], event)
    checked(opening["variacao_inicial"]["mapa"] == "PalletTown_PlayersHouse_2F", key)
    expected_delay = VARIATIONS[variation]
    checked(int(opening["variacao_inicial"]["quadro"]) - int(opening["quarto"]["quadro"])
            == int(result["espera_quarto"]) == expected_delay, key)
    checked(result["rng_quarto"] and opening["variacao_inicial"]["detalhe"].endswith(
        f"RNG={result['rng_quarto']}"), key)
    if "recebido" in opening:
        checked(opening["recebido"]["equipe"] == f"{STARTERS[starter][0]}:Nv5", key)
    frames = []
    for milestone in MILESTONES:
        event = opening.get("recebido" if milestone == "inicial_recebido" else milestone)
        checked(result[milestone] == (event["quadro"] if event else ""), (key, milestone))
        if event:
            frames.append(int(event["quadro"]))
    checked(frames == sorted(frames), key)
    first_loss = next((int(e["quadro"]) for e in events if e["evento"] == "batalha_encerrada"
                       and e["detalhe"] == "derrota"), None)
    count = sum(e["evento"] == "batalha_encerrada" and e["detalhe"] == "derrota" for e in events)
    adaptations = sum(e["evento"] == "adaptacao" for e in events)
    checked(count == int(result["derrotas"]), key)
    checked(adaptations == int(result["adaptacoes"]) == (count if MODES[mode] else 0), key)
    checked(bool(result["rival_ponte_derrotado"]) == (result["resultado"] == "ok"), key)
    if result["resultado"] == "ok":
        checked(len(frames) == len(MILESTONES) and events[-1]["evento"] == "fim", key)
        checked(any(e["evento"] == "chefe_vitoria" and e["detalhe"].startswith("rival;")
                    for e in events), key)
    else:
        checked(events[-1]["evento"] == "falha" and result["erro"], key)
    control_frames = 0
    prefix = sha256()
    for control in read(folder / "controle.csv"):
        start = int(control["quadro_inicial"])
        duration = int(control["duracao"])
        checked(start == control_frames and duration > 0, key)
        if first_loss is None or start < first_loss:
            prefix.update(f"{start},{control['botao']},{duration}\n".encode())
        control_frames += duration
    checked(control_frames == end, key)
    return first_loss, prefix.hexdigest()


def paired_results(base):
    episodes = list(read(base / "resumo.csv"))
    expected = {(s, v, m) for s in STARTERS for v in VARIATIONS for m in MODES}
    indexed = {(r["inicial"], r["variacao"], r["memoria"]): r for r in episodes}
    checked(len(episodes) == len(expected) and set(indexed) == expected, "Esperadas 24 partidas completas.")
    traces = {key: validate(base, row) for key, row in indexed.items()}
    pairs = []
    for starter in STARTERS:
        rngs = set()
        for variation in VARIATIONS:
            key = starter, variation
            enabled, disabled = (indexed[*key, mode] for mode in MODES)
            first_loss, control_hash = traces[*key, "com"]
            checked((first_loss, control_hash) == traces[*key, "sem"], (key, "controle até a primeira derrota"))
            checked(enabled["rng_quarto"] == disabled["rng_quarto"], (key, "RNG divergente no par"))
            rngs.add(enabled["rng_quarto"])
            row = dict(inicial=starter, variacao=variation, espera_quarto=enabled["espera_quarto"],
                       rng_quarto=enabled["rng_quarto"],
                       primeira_derrota="" if first_loss is None else first_loss, sha256_controle_prefixo=control_hash,
                       resultado_com=enabled["resultado"], resultado_sem=disabled["resultado"])
            for field in (*MILESTONES, *COUNTERS):
                a, b = enabled[field], disabled[field]
                row[f"{field}_com"], row[f"{field}_sem"] = a, b
                row[f"delta_{field}"] = int(a) - int(b) if a and b else ""
            row.update(equipe_com=enabled["equipe"], equipe_sem=disabled["equipe"],
                       motivo_fim_com=enabled["erro"], motivo_fim_sem=disabled["erro"])
            pairs.append(row)
        checked(len(rngs) == len(VARIATIONS), (starter, "RNG deve variar entre condições"))
    return pairs


def summarize(starter, pairs):
    totals = dict(inicial=starter, pares=len(pairs))
    for milestone in MILESTONES[3:]:
        for mode in MODES:
            totals[f"{milestone}_{mode}"] = sum(bool(r[f"{milestone}_{mode}"]) for r in pairs)
        deltas = [r[f"delta_{milestone}"] for r in pairs if r[f"delta_{milestone}"] != ""]
        totals[f"pares_com_marco_{milestone}"] = len(deltas)
        totals[f"mediana_delta_{milestone}"] = median(deltas) if deltas else ""
    for mode in MODES:
        for counter in COUNTERS:
            totals[f"{counter}_{mode}"] = sum(int(r[f"{counter}_{mode}"]) for r in pairs)
    both = [r for r in pairs if r["delta_rival_ponte_derrotado"] != ""]
    totals["com_mais_rapido"] = sum(r["delta_rival_ponte_derrotado"] < 0 for r in both)
    totals["sem_mais_rapido"] = sum(r["delta_rival_ponte_derrotado"] > 0 for r in both)
    totals["empates_tempo"] = sum(r["delta_rival_ponte_derrotado"] == 0 for r in both)
    totals["vitoria_so_com"] = sum(bool(r["rival_ponte_derrotado_com"]) and not r["rival_ponte_derrotado_sem"]
                                   for r in pairs)
    totals["vitoria_so_sem"] = sum(bool(r["rival_ponte_derrotado_sem"]) and not r["rival_ponte_derrotado_com"]
                                   for r in pairs)
    return totals


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("registros", type=Path)
    base = parser.parse_args().registros
    pairs = paired_results(base)
    summaries = [summarize("todos", pairs)]
    summaries.extend(summarize(s, [r for r in pairs if r["inicial"] == s]) for s in STARTERS)
    write_csv(base / "pares.csv", tuple(pairs[0]), pairs)
    write_csv(base / "por_inicial.csv", tuple(summaries[0]), summaries)
    print(f"{len(pairs)} pares validados. Diferenças em quadros: com memória menos sem memória.")


if __name__ == "__main__":
    main()
