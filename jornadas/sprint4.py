"""Compare a política com e sem memória de derrotas em 12 pares no mGBA."""

from argparse import ArgumentParser
from concurrent.futures import ProcessPoolExecutor, as_completed
from csv import DictReader
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from agente.rom import STARTERS, pikachu_variant, validate_base
from sprint1 import write_csv
from sprint2 import run

VARIATIONS = {"v1": 0, "v2": 113, "v3": 271}
MODES = {"com": True, "sem": False}


def case(core, rom, output, starter, variation, mode):
    destination = output / starter / variation / mode
    delay = VARIATIONS[variation]
    result = run(starter, core, rom, destination, None, False, full=True,
                 room_delay=delay, remember_losses=MODES[mode])
    with (destination / "eventos.csv").open(encoding="utf-8", newline="") as log:
        events = list(DictReader(log))
    opening = {}
    for event in events:
        opening.setdefault(event["evento"], event)
    rng = opening.get("variacao_inicial", {}).get("detalhe", "").partition("RNG=")[2]
    return {"inicial": starter, "variacao": variation, "memoria": mode,
            "espera_quarto": delay, "rng_quarto": rng,
            "quarto": opening.get("quarto", {}).get("quadro", ""),
            "inicial_recebido": opening.get("recebido", {}).get("quadro", ""),
            "pokedex_recebida": opening.get("pokedex_recebida", {}).get("quadro", ""),
            **result}


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--rom", type=Path, default=Path("local/firered.gba"))
    parser.add_argument("--core", type=Path, default=Path("local/mgba_libretro.dll"))
    parser.add_argument("--saida", type=Path, default=Path("evidencias/sprint-4/jornadas"))
    parser.add_argument("--processos", type=int, choices=range(1, 17), default=8)
    options = parser.parse_args()
    try:
        validate_base(options.rom)
        if not options.core.is_file():
            raise ValueError(f"Núcleo mGBA não encontrado em {options.core}.")
    except (OSError, ValueError) as exc:
        parser.error(str(exc))

    output = options.saida
    output.mkdir(parents=True, exist_ok=True)
    if any(output.iterdir()):
        parser.error("Use um diretório de saída vazio.")
    keys = [(starter, variation, mode) for variation in VARIATIONS for starter in STARTERS for mode in MODES]
    for starter in STARTERS:
        for variation in VARIATIONS:
            (output / starter / variation).mkdir(parents=True)
    rows = {}
    with TemporaryDirectory(prefix="firered-sprint4-") as directory:
        variant = Path(directory) / "pikachu.gba"
        pikachu_variant(options.rom, variant)
        binaries = {"original": options.rom, "mgba_libretro": options.core, "pikachu": variant}
        (output / "versoes.json").write_text(json.dumps({
            "sha256": {label: sha256(path.read_bytes()).hexdigest() for label, path in binaries.items()},
            "origem": "jogo_novo", "limite_quadros": 2_200_000,
            "variacoes_espera_quarto": VARIATIONS, "memoria": MODES,
            "iniciais": list(STARTERS), "partidas_planejadas": len(keys),
        }, indent=2) + "\n", encoding="utf-8")
        with ProcessPoolExecutor(max_workers=options.processos, max_tasks_per_child=1) as pool:
            pending = {pool.submit(case, options.core, variant if key[0] == "pikachu" else options.rom,
                                   output, *key): key for key in keys}
            for job in as_completed(pending):
                key = pending[job]
                result = job.result()
                rows[key] = result
                staged = output / "resumo.tmp"
                write_csv(staged, tuple(result), [rows[k] for k in sorted(rows)])
                staged.replace(output / "resumo.csv")
                print(f"{len(rows):02d}/{len(keys)} {' '.join(key)} | {result['resultado']} | "
                      f"{result['quadros']} quadros | {result['erro']}", flush=True)


if __name__ == "__main__":
    main()
