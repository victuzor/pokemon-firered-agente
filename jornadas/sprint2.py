"""Execute the Sprint 2 experiment from fresh games in the mGBA core."""

from argparse import ArgumentParser
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image

from agente.batalhas import BattleData, Battles
from agente.campanha import Campaign
from agente.campo import World
from agente.exploracao import MAP_NAMES
from agente.inicial import StarterAgent
from agente.interface import Interface
from agente.mgba import MGBA
from agente.rom import STARTERS, pikachu_variant, validate_base
from agente.sinais import Signals
from sprint1 import write_csv

EVENTS = ("quadro", "evento", "mapa", "x", "y", "especie", "alvo_nivel",
          "equipe", "hp", "dinheiro", "pokebolas", "pocoes", "detalhe")
CONTROLS = ("quadro_inicial", "botao", "duracao")
SUMMARY = ("inicial", "resultado", "quadros", "mapas_visitados", "batalhas",
           "vitorias", "derrotas", "fugas", "curas", "compras", "tentativas_captura", "capturas",
           "trocas_voluntarias", "substituicoes_obrigatorias", "equipe", "erro")
PHOTOS = {"recebido", "pokedex_recebida", "cura_confirmada", "compra_confirmada", "captura_confirmada",
          "troca_confirmada", "fim", "falha"}


def run(name, core, rom, destination, encounters, verbose, full=False, *,
        room_delay=None, remember_losses=True):
    if full:
        from agente.jornada import Journey
        from agente.jornada_batalha import TacticalData, Tactics
        from agente.jornada_mapa import JourneyWorld

    limit = 2_200_000 if full else 220_000
    destination.mkdir()
    species_id, column = STARTERS[name]
    events, controls = [], []
    error = ""
    party = ()

    with MGBA(core, rom) as emu:
        signals = None

        def press(key, length):
            if emu.frames + length > limit:
                raise RuntimeError(f"Limite global de {limit:,} quadros do episódio.")
            controls.append(dict(quadro_inicial=emu.frames, botao=key or "", duracao=length))
            emu.step(key, length)

        def measure():
            nonlocal signals
            if signals is None:
                signals = Signals(emu.ram_banks)
            return signals

        def record(event, detalhe="", *, especie=None, alvo_nivel=None):
            nonlocal party
            observed = measure()
            x, y, group, number = observed.position()
            party = observed.party()
            money, bag = observed.inventory()
            scene = MAP_NAMES.get((group, number), f"{group}:{number}")
            events.append(dict(quadro=emu.frames, evento=event, mapa=scene, x=x, y=y,
                               especie=especie, alvo_nivel=alvo_nivel,
                               equipe="/".join(f"{mon.species}:Nv{mon.level}" for mon in party),
                               hp="/".join(f"{mon.hp}/{mon.max_hp}" for mon in party),
                               dinheiro=money, pokebolas=bag.get(4, 0), pocoes=bag.get(13, 0),
                               detalhe=detalhe))
            if event in PHOTOS or event in {"insignia_brock", "rival_ponte_derrotado", "chegada_cerulean",
                                            "chefe_vitoria", "adaptacao", "fossil_recebido"}:
                Image.fromarray(emu.screenshot()).save(destination / f"{emu.frames:06}_{event}.png")
            if verbose and event not in ("passo", "passo_campo"):
                print(f"{name:10} {emu.frames:6} {event} {scene} {(x, y)} {detalhe} {especie or ''}",
                      flush=True)

        def vary_room():
            if room_delay:
                press(None, room_delay)
            record("variacao_inicial", f"espera={room_delay}; RNG={measure().rng():08x}")

        try:
            starter = StarterAgent(press, emu.screenshot, record, column)
            starter.run_to_lab(on_room=vary_room if room_delay is not None else None)
            for _ in starter.choose_starter():
                party = measure().party()
                if party:
                    if len(party) != 1 or (party[0].species, party[0].level) != (species_id, 5):
                        raise RuntimeError("O inicial recebido divergiu da condição atribuída.")
                    record("recebido", especie=species_id)
                    break
            else:
                raise RuntimeError("A equipe permaneceu vazia após a escolha.")

            ui = Interface(press, signals)
            if full:
                battle = Tactics(ui, signals, TacticalData(rom), record, remember_losses=remember_losses)
                world = JourneyWorld(ui, signals, emu.screenshot, battle, record)
                Journey(world, ui, signals, record, species_id).run()
            else:
                battle = Battles(ui, signals, BattleData(rom), record)
                world = World(ui, signals, emu.screenshot, battle, record)
                Campaign(world, ui, signals, record).run(encounters)
            record("fim")
        except RuntimeError as exc:
            error = str(exc)
            if signals is not None:
                record("falha", error)
            else:
                print(error, flush=True)
        finally:
            write_csv(destination / "eventos.csv", EVENTS, events)
            write_csv(destination / "controle.csv", CONTROLS, controls)
        last_frame = emu.frames

    counts = Counter(row["evento"] for row in events)
    outcomes = Counter(row["detalhe"] for row in events if row["evento"] == "batalha_encerrada")
    result = dict(inicial=name, resultado="falha" if error else "ok", quadros=last_frame,
                mapas_visitados=len({row["mapa"] for row in events}), batalhas=counts["batalha_encerrada"],
                vitorias=outcomes["vitoria"], derrotas=outcomes["derrota"], fugas=outcomes["fuga"],
                curas=counts["cura_confirmada"],
                compras=counts["compra_confirmada"], tentativas_captura=counts["arremesso_confirmado"],
                capturas=counts["captura_confirmada"], trocas_voluntarias=counts["troca_confirmada"],
                substituicoes_obrigatorias=counts["substituicao_obrigatoria"],
                equipe="/".join(f"{mon.species}:Nv{mon.level}" for mon in party), erro=error)
    if full:
        milestones = {key: next((row["quadro"] for row in events if row["evento"] == key), "")
                      for key in ("insignia_brock", "fossil_recebido", "chegada_cerulean", "rival_ponte_derrotado")}
        result.update(milestones, adaptacoes=counts["adaptacao"], pocao_usada=counts["pocao_usada"])
    return result


def main(full=False):
    args = ArgumentParser(description=__doc__)
    args.add_argument("--rom", type=Path, default=Path("local/firered.gba"))
    args.add_argument("--core", type=Path, default=Path("local/mgba_libretro.dll"))
    args.add_argument("--saida", type=Path, default=Path("evidencias/sprint-3/jornadas" if full else "evidencias/sprint-2/jornadas"))
    args.add_argument("--inicial", choices=(*STARTERS, "todos"), default="todos")
    if not full:
        args.add_argument("--encontros", type=int, choices=range(1, 21), default=12)
    else:
        args.set_defaults(encontros=None)
    args.add_argument("--processos", type=int, choices=range(1, 5), default=1,
                      help="Núcleos mGBA independentes para condições simultâneas.")
    args.add_argument("--verbose", action="store_true")
    options = args.parse_args()
    try:
        validate_base(options.rom)
        if not options.core.is_file():
            raise ValueError(f"Núcleo mGBA não encontrado em {options.core}.")
    except (OSError, ValueError) as exc:
        args.error(str(exc))

    options.saida.mkdir(parents=True, exist_ok=True)
    if any(options.saida.iterdir()):
        args.error("Use um diretório de saída vazio.")
    names = tuple(STARTERS) if options.inicial == "todos" else (options.inicial,)
    rows = []
    with TemporaryDirectory(prefix="firered-sprint2-") as directory:
        variant = Path(directory) / "pikachu.gba"
        binaries = {"original": options.rom, "mgba_libretro": options.core}
        if "pikachu" in names:
            pikachu_variant(options.rom, variant)
            binaries["pikachu"] = variant
        (options.saida / "versoes.json").write_text(json.dumps({
            "sha256": {label: sha256(path.read_bytes()).hexdigest() for label, path in binaries.items()},
            "iniciais": list(names), "encontros_alvo_apos_pokedex": options.encontros,
            "limite_quadros": 2_200_000 if full else 220_000, "origem": "jogo_novo",
        }, indent=2) + "\n", encoding="utf-8")
        with ProcessPoolExecutor(max_workers=min(options.processos, len(names))) as pool:
            pending = [pool.submit(run, name, options.core, variant if name == "pikachu" else options.rom,
                                   options.saida / name, options.encontros, options.verbose, full)
                       for name in names]
            for name, job in zip(names, pending):
                row = job.result()
                rows.append(row)
                write_csv(options.saida / "resumo.csv", tuple(rows[0]) if full else SUMMARY, rows)
                print(f"{name}: {row['resultado']} | {row['quadros']} quadros | {row['erro']}", flush=True)
    return int(any(row["resultado"] != "ok" for row in rows))


if __name__ == "__main__":
    raise SystemExit(main())
