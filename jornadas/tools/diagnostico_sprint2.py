"""Validate Sprint 2 observations at the end of the recorded Sprint 1 opening."""
import csv
from pathlib import Path
from tempfile import TemporaryDirectory

from agente.exploracao import MAPS, boundary, toward
from agente.mgba import MGBA
from agente.rom import STARTERS, pikachu_variant, validate_base
from agente.sinais import Signals


def diagnose():
    target = Path("evidencias/sprint-2/diagnostico_inicial.csv")
    target.parent.mkdir(parents=True, exist_ok=True)
    base = Path("local/firered.gba")
    validate_base(base)
    options = boundary("Route1", "UP", "ViridianCity", MAPS["Route1"]["ligacoes"][0]["offset"])
    assert options
    with TemporaryDirectory() as directory, target.open("w", encoding="utf-8", newline="") as output:
        variant = Path(directory) / "pikachu.gba"
        pikachu_variant(base, variant)
        writer = csv.writer(output)
        writer.writerow(("inicial", "tipo_teste", "quadro", "especie_id", "hp", "hp_maximo",
                         "nivel", "dinheiro", "pokebolas", "em_batalha", "primeiro_passo_no_lab"))
        for name, (species, x) in STARTERS.items():
            controller = Path("evidencias/sprint-1") / name / "controle.csv"
            with MGBA(Path("local/mgba_libretro.dll"), variant if name == "pikachu" else base) as emu:
                with controller.open(encoding="utf-8") as commands:
                    for row in csv.DictReader(commands):
                        emu.step(row["botao"] or None, int(row["duracao"]))
                signals = Signals(emu.ram_banks)
                member, = signals.party()
                money, bag = signals.inventory()
                assert member.species == species and member.level == 5
                pos, *_ = signals.snapshot()
                assert pos == (x, 5, 4, 3)
                _, first = toward("PalletTown_ProfessorOaksLab", pos[:2], {(6, 12)}, set())
                writer.writerow((name, "reproducao_da_abertura", emu.frames, species, member.hp,
                                 member.max_hp, member.level, money, bag.get(4, 0),
                                 int(signals.in_battle()), first))
                output.flush()
                print(f"{name}: leitura de equipe e inventário confirmada", flush=True)


if __name__ == "__main__":
    diagnose()
