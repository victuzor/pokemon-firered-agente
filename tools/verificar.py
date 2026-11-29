"""Executa a ROM sem enviar teclas e coleta evidência diretamente do núcleo mGBA."""
import argparse
import csv
from pathlib import Path
import re
import struct

from libretro import ArrayVideoDriver, Session
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
MAPAS = {(4, 1): "quarto", (4, 0): "terreo", (3, 0): "pallet", (4, 3): "laboratorio",
         (3, 19): "rota1", (3, 1): "viridian", (5, 3): "loja", (3, 20): "rota2", (1, 0): "floresta",
         (15, 0): "entrada_sul", (15, 3): "entrada_norte", (5, 4): "centro", (3, 2): "pewter", (6, 2): "ginasio", (6, 5): "centro_pewter"}


def verificar(core, jogo, saida):
    rom = jogo / "pallet-agente.gba"
    tabela = (jogo / "pallet-agente.map").read_text(encoding="utf-8")
    simbolo = re.search(r"^\s*(0x[0-9a-fA-F]+)\s+gSaveBlock1Ptr\b", tabela, re.M)
    if not simbolo:
        raise ValueError("Símbolo da posição ausente no mapa do linker.")
    offset = int(simbolo[1], 16) - 0x03000000
    def endereco(nome):
        match = re.search(rf"^\s*(0x[0-9a-fA-F]+)\s+{nome}\b", tabela, re.M)
        if not match:
            raise ValueError(f"Símbolo ausente: {nome}")
        return int(match[1], 16) - 0x02000000

    especie, nivel = map(endereco, ("gAgentStarterSpecies", "gAgentStarterLevel"))
    pacote, dex, rival, desfecho, golpe = map(endereco, (
        "gAgentParcel", "gAgentPokedex", "gAgentRivalDone", "gAgentBattleOutcome", "gAgentBattleMove"))
    bubble, treino, cura, hp, hp_max = map(endereco, (
        "gAgentBubble", "gAgentTraining", "gAgentHealing", "gAgentHp", "gAgentMaxHp"))
    insignia, agua, turno, alvo, utilidade = map(endereco, (
        "gAgentBadge", "gAgentWaterGun", "gAgentBrockTurn", "gAgentBrockTarget", "gAgentBrockScore"))
    decisoes = []
    eventos = {}
    registros, imagens, mapas_visitados = [], [], []
    chegada = None
    with Session(core.resolve(), rom.resolve(), video=ArrayVideoDriver, log=None) as emu:
        emu.run()  # O núcleo publica os bancos de memória no primeiro quadro.
        bancos = {d.start: d.view for d in emu.memory_maps if d.start in (0x02000000, 0x03000000)}
        ewram, iwram = bancos[0x02000000], bancos[0x03000000]
        if not 0 <= offset <= len(iwram) - 4:
            raise ValueError("Endereço do ponteiro fora da IWRAM.")
        for quadro in range(2, 600001):
            emu.run()
            base = struct.unpack_from("<I", iwram, offset)[0] - 0x02000000
            if not 0 <= base <= len(ewram) - 6:
                continue
            x, y, grupo, numero = struct.unpack_from("<hhBB", ewram, base)
            mapa = MAPAS.get((grupo, numero))
            if not mapa:
                continue
            mon = struct.unpack_from("<H", ewram, especie)[0]
            if mapa == "quarto" and mon == 0:
                eventos.setdefault("quarto_sem_pokemon", quadro)
            if mapa == "laboratorio" and mon == 0:
                eventos.setdefault("laboratorio_sem_pokemon", quadro)
            if mapa == "laboratorio" and mon == 7 and ewram[nivel] == 5:
                eventos.setdefault("squirtle_nivel_5", quadro)
            if mapa == "laboratorio" and struct.unpack_from("<H", ewram, golpe)[0] == 33:
                eventos.setdefault("rival_tackle", quadro)
            if mapa == "laboratorio" and not ewram[rival] and ewram[desfecho]:
                eventos.setdefault(f"rival_desfecho_{ewram[desfecho]}", quadro)
            if ewram[rival]:
                eventos.setdefault("rival_encerrado", quadro)
            if mapa == "loja" and ewram[pacote]:
                eventos.setdefault("encomenda_recebida", quadro)
            if mapa == "laboratorio" and "encomenda_recebida" in eventos and not ewram[pacote]:
                eventos.setdefault("encomenda_entregue", quadro)
            if ewram[dex] and not ewram[pacote]:
                eventos.setdefault("pokedex_recebida", quadro)
            if ewram[treino]:
                eventos.setdefault("treino_iniciado", quadro)
            if ewram[bubble]:
                eventos.setdefault("bubble_aprendido", quadro)
            if ewram[cura]:
                eventos.setdefault("cura_solicitada", quadro)
            if mapa == "centro" and "cura_solicitada" in eventos and not ewram[cura] and ewram[hp] == ewram[hp_max] > 0:
                eventos.setdefault("hp_restaurado", quadro)
            if mapa == "floresta":
                eventos.setdefault("floresta_alcancada", quadro)
            if mapa == "pewter" and y < 40 and ewram[bubble]:
                eventos.setdefault("pewter_alcancada", quadro)
            if ewram[agua]:
                eventos.setdefault("water_gun_aprendido", quadro)
            if mapa == "centro_pewter" and not ewram[cura] and ewram[hp] == ewram[hp_max] > 0:
                eventos.setdefault("preparacao_centro_pewter", quadro)
            if mapa == "ginasio":
                eventos.setdefault("ginasio_alcancado", quadro)
            numero_turno = struct.unpack_from("<H", ewram, turno)[0]
            if numero_turno > len(decisoes):
                decisoes.append((quadro, numero_turno, struct.unpack_from("<H", ewram, alvo)[0],
                                 struct.unpack_from("<H", ewram, golpe)[0],
                                 struct.unpack_from("<I", ewram, utilidade)[0]))
                eventos.setdefault("brock_primeira_decisao", quadro)
            estado = (mapa, x, y)
            if not registros or estado != registros[-1][1:]:
                registros.append((quadro, *estado))
                if not mapas_visitados or mapa != mapas_visitados[-1]:
                    mapas_visitados.append(mapa)
                    print(f"{quadro}: {mapa} ({x}, {y})", flush=True)
            if quadro - registros[-1][0] > 22000 and chegada is None:
                raise RuntimeError(f"Sem progresso: {registros[-8:]} | {eventos}")
            if quadro % 256 == 0:
                tela = emu.video.screenshot()
                imagens.append(Image.frombytes("RGBA", (tela.width, tela.height), tela.data).convert("RGB"))
            if mapa == "ginasio" and ewram[insignia]:
                if chegada is None:
                    chegada = quadro
                    eventos["insignia_recebida"] = quadro
                if quadro - chegada >= 700:
                    break
        else:
            raise RuntimeError(f"Tempo esgotado: {registros[-8:]} | {eventos}")
    if mapas_visitados[:4] != ["quarto", "terreo", "pallet", "laboratorio"] or registros[0][1:] != ("quarto", 6, 6):
        raise RuntimeError(f"Inicio inesperado: {mapas_visitados}, {registros[0]}")
    for marco in (("quarto", 10, 2), ("terreo", 4, 8), ("pallet", 12, 1), ("laboratorio", 9, 5)):
        if not any(linha[1:] == marco for linha in registros):
            raise RuntimeError(f"Marco não observado: {marco}")
    esperados = ["quarto_sem_pokemon", "laboratorio_sem_pokemon", "squirtle_nivel_5",
                 "rival_tackle", "rival_encerrado", "encomenda_recebida", "encomenda_entregue", "pokedex_recebida"]
    if [evento for evento in eventos if evento in esperados] != esperados:
        raise RuntimeError(f"Sequencia inicial inesperada: {eventos}")
    obrigatorios = ("treino_iniciado", "bubble_aprendido", "cura_solicitada", "hp_restaurado",
                    "floresta_alcancada", "pewter_alcancada", "water_gun_aprendido",
                    "ginasio_alcancado", "brock_primeira_decisao", "insignia_recebida")
    if any(evento not in eventos for evento in obrigatorios):
        raise RuntimeError(f"Sequência de escolha inesperada: {eventos}")
    if not {74, 95}.issubset({linha[2] for linha in decisoes if linha[3] in (55, 145) and linha[4] > 0}):
        raise RuntimeError(f"Golpes de agua nao observados contra ambos os Pokemon de Brock: {decisoes}")
    saida.mkdir(parents=True, exist_ok=True)
    with (saida / "brock.csv").open("w", newline="", encoding="utf-8") as arquivo:
        writer = csv.writer(arquivo)
        writer.writerow(("quadro", "decisao", "especie_alvo", "golpe", "utilidade_escalada"))
        writer.writerows(decisoes)
    with (saida / "eventos.csv").open("w", newline="", encoding="utf-8") as arquivo:
        writer = csv.writer(arquivo)
        writer.writerow(("evento", "quadro"))
        writer.writerows(eventos.items())
    with (saida / "trajeto.csv").open("w", newline="", encoding="utf-8") as arquivo:
        writer = csv.writer(arquivo)
        writer.writerow(("quadro", "mapa", "x", "y"))
        writer.writerows(registros)
    imagens[0].save(saida / "jornada-insignia.gif", save_all=True, append_images=imagens[1:],
                    duration=4200, loop=0, optimize=False)
    print(f"Trajeto verificado em {chegada} quadros desde o boot. Evidências em {saida}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--core", required=True, type=Path, help="Biblioteca mGBA Libretro")
    parser.add_argument("--jogo", default=ROOT / "build/jogo", type=Path)
    parser.add_argument("--saida", default=ROOT / "build/verificacao", type=Path)
    args = parser.parse_args()
    verificar(args.core, args.jogo, args.saida)

