"""Run and record four fresh FireRed opening episodes in mGBA."""

from argparse import ArgumentParser
import csv
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image

from agente.inicial import StarterAgent
from agente.mgba import MGBA
from agente.rom import STARTERS, pikachu_variant, validate_base
from observador import Observer

STAGES = {
    "quarto": (4, 1),
    "terreo": (4, 0),
    "pallet": (3, 0),
    "carvalho": (3, 0),
    "laboratorio": (4, 3),
    "bola": (4, 3),
    "recebido": (4, 3),
}

SUMMARY = (
    "inicial", "variante", "resultado", "especie_observada", "especie_id", "nivel",
    "quarto", "terreo", "pallet", "carvalho", "laboratorio", "bola", "recebido",
    "botoes_desde_quarto", "passos_confirmados", "bloqueios_e_replanejamentos", "erro",
)


def write_csv(path, columns, rows):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)


def run_episode(name, core, rom, output):
    species_id, column = STARTERS[name]
    output.mkdir(parents=True, exist_ok=True)
    events, buttons, milestones = [], [], {}
    result = {"inicial": name, "variante": "pikachu" if name == "pikachu" else "original"}
    observer = None

    with MGBA(core, rom) as emu:
        def press(key, duration):
            buttons.append({"quadro_inicial": emu.frames, "botao": key or "", "duracao": duration})
            emu.step(key, duration)

        def snapshot():
            nonlocal observer
            if observer is None:
                observer = Observer(emu.ram_banks)
            return observer.snapshot()

        def record(event, details):
            measurement = snapshot() if event != "falha" or observer is not None else (None,) * 4
            pos, count, species, level = measurement
            x, y, group, number = pos if pos else (None,) * 4
            events.append(dict(evento=event, quadro=emu.frames, x=x, y=y, grupo=group, mapa=number,
                               tamanho_equipe=count, especie_id=species, nivel=level, detalhe=details))
            if event in STAGES or event in ("falha", "mensagem_entrega"):
                Image.fromarray(emu.screenshot()).save(output / f"{event}.png")
            if event in STAGES:
                milestones[event] = emu.frames

        try:
            agent = StarterAgent(press, emu.screenshot, record, column)
            agent.run_to_lab()
            for _ in agent.choose_starter():
                if snapshot()[1] != 0:
                    record("recebido", f"coluna {column}")
                    break
            else:
                raise RuntimeError("O evento de entrega não adicionou um Pokémon à equipe.")

            stages = {row["evento"]: row for row in events if row["evento"] in STAGES}
            for event, coords in STAGES.items():
                stage = stages[event]
                if (stage["grupo"], stage["mapa"]) != coords:
                    raise RuntimeError(f"Mapa divergente em {event}.")
                if stage["tamanho_equipe"] != int(event == "recebido"):
                    raise RuntimeError(f"Equipe divergente em {event}.")
            end = stages["recebido"]
            if (end["especie_id"], end["nivel"]) != (species_id, 5):
                raise RuntimeError(f"Esperado {name} no nível 5, observado {end['especie_id']} no nível {end['nivel']}.")
            observed_start = stages["quarto"]
            if (observed_start["x"], observed_start["y"]) != (6, 6):
                raise RuntimeError("A execução iniciou fora do ponto de partida previsto.")
            result.update(resultado="ok", especie_observada=name, especie_id=species_id, nivel=end["nivel"])
            press(None, 120)
            record("mensagem_entrega", "Aguardou a impressão do texto sem apertar botões.")
        except RuntimeError as exc:
            result.update(resultado="falha", erro=str(exc))
            record("falha", str(exc))

    result.update(milestones)
    result["botoes_desde_quarto"] = sum(bool(row["botao"]) and row["quadro_inicial"] >= milestones.get("quarto", 0)
                                       for row in buttons)
    result["passos_confirmados"] = sum(row["evento"] == "passo" and " andou " in row["detalhe"]
                                       for row in events)
    result["bloqueios_e_replanejamentos"] = sum(row["evento"] == "replanejamento" for row in events)
    write_csv(output / "eventos.csv", tuple(events[0]), events)
    write_csv(output / "controle.csv", ("quadro_inicial", "botao", "duracao"), buttons)
    return result


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--rom", type=Path, default=Path("local/firered.gba"))
    parser.add_argument("--core", type=Path, default=Path("local/mgba_libretro.dll"))
    parser.add_argument("--saida", type=Path, default=Path("evidencias/sprint-1"))
    parser.add_argument("--inicial", choices=(*STARTERS, "todos"), default="todos")
    args = parser.parse_args()
    try:
        validate_base(args.rom)
        if not args.core.is_file():
            raise ValueError(f"Núcleo mGBA não encontrado em {args.core}.")
    except (OSError, ValueError) as exc:
        parser.error(str(exc))

    args.saida.mkdir(parents=True, exist_ok=True)
    if any(args.saida.iterdir()):
        parser.error("Informe uma pasta de saída vazia para preservar a rodada anterior.")
    names = tuple(STARTERS) if args.inicial == "todos" else (args.inicial,)
    rows = []
    with TemporaryDirectory(prefix="firered-sprint1-") as temporary:
        variant = Path(temporary) / "pikachu.gba"
        if "pikachu" in names:
            pikachu_variant(args.rom, variant)
        files = {"original": args.rom, "mgba_libretro": args.core}
        if variant.exists():
            files["pikachu"] = variant
        hashes = {item: sha256(path.read_bytes()).hexdigest() for item, path in files.items()}
        (args.saida / "versoes.json").write_text(json.dumps(
            {"sha256": hashes, "episodios": list(names), "inicializacao": "partida_nova_sem_save"},
            indent=2) + "\n", encoding="utf-8")

        for name in names:
            row = run_episode(name, args.core, variant if name == "pikachu" else args.rom, args.saida / name)
            rows.append(row)
            write_csv(args.saida / "resumo.csv", SUMMARY, rows)
            print(f"{name}: {row['resultado']} | quadro {row.get('recebido', '-')} | {row.get('erro', '')}",
                  flush=True)

    return int(any(row["resultado"] != "ok" for row in rows))


if __name__ == "__main__":
    raise SystemExit(main())
