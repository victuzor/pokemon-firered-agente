"""Compara políticas de golpes a partir do mesmo estado antes de Brock."""
import argparse
import csv
from pathlib import Path
import re
import struct

from libretro import ArrayVideoDriver, Session

from verificar import ROOT

SEMENTES = (0x00000001, 0x13579BDF, 0x2468ACE0, 0xA5A5A5A5, 0xDEADBEEF)


def comparar(core, jogo, saida):
    tabela = (jogo / "pallet-agente.map").read_text(encoding="utf-8")
    with Session(core.resolve(), (jogo / "pallet-agente.gba").resolve(),
                 video=ArrayVideoDriver, log=None) as emu:
        emu.run()
        bancos = {d.start: d.view for d in emu.memory_maps if d.start in (0x02000000, 0x03000000)}

        def simbolo(nome, formato):
            match = re.search(rf"^\s*(0x[0-9a-fA-F]+)\s+{nome}\b", tabela, re.M)
            if not match:
                raise ValueError(f"Símbolo ausente: {nome}")
            endereco = int(match[1], 16)
            banco = endereco & 0xFF000000
            deslocamento = endereco - banco
            return bancos[banco], deslocamento, formato

        def ler(ref):
            banco, pos, formato = ref
            return struct.unpack_from(formato, banco, pos)[0]

        def escrever(ref, valor):
            banco, pos, formato = ref
            struct.pack_into(formato, banco, pos, valor)

        treinador = simbolo("gTrainerBattleOpponent_A", "<H")
        rng = simbolo("gRngValue", "<I")
        politica = simbolo("gAgentReachedPewter", "<B")
        turno = simbolo("gAgentBrockTurn", "<H")
        alvo = simbolo("gAgentBrockTarget", "<H")
        golpe = simbolo("gAgentBattleMove", "<H")
        pontuacao = simbolo("gAgentBrockScore", "<I")
        insignia = simbolo("gAgentBadge", "<B")
        resultado = simbolo("gBattleOutcome", "<B")
        principal = simbolo("gMain", "<B")
        banco_main, pos_main, _ = principal
        for quadro in range(2, 600001):
            emu.run()
            if quadro % 25000 == 0:
                print(f"Jornada até Brock: {quadro} quadros", flush=True)
            if ler(treinador) == 414 and banco_main[pos_main + 0x439] & 2 and ler(resultado) == 0:
                if ler(turno) != 0:
                    raise RuntimeError("O ponto inicial precisa anteceder a primeira decisão.")
                break
        else:
            raise RuntimeError("O agente não chegou à batalha de Brock.")

        estado = bytearray(emu.core.serialize_size())
        if not emu.core.serialize(estado):
            raise RuntimeError("Falha ao salvar o estado no mGBA.")
        print(f"Estado inicial comum capturado no quadro {quadro}.", flush=True)
        rodadas, decisoes = [], []
        for semente in SEMENTES:
            for nome, valor in (("utilidade", 1), ("potencia", 0)):
                if not emu.core.unserialize(estado):
                    raise RuntimeError("Falha ao restaurar o estado no mGBA.")
                escrever(rng, semente)
                escrever(politica, valor)
                anterior = 0
                for tempo in range(1, 18001):
                    emu.run()
                    atual = ler(turno)
                    if atual != anterior:
                        decisoes.append((f"0x{semente:08X}", nome, atual, ler(alvo), ler(golpe), ler(pontuacao)))
                        anterior = atual
                    if ler(insignia):
                        desfecho = "vitoria"
                        break
                    if ler(resultado) == 2:
                        desfecho = "derrota"
                        break
                else:
                    desfecho = "limite"
                rodadas.append((f"0x{semente:08X}", nome, desfecho, anterior, tempo, quadro))
                print(rodadas[-1], flush=True)
    saida.mkdir(parents=True, exist_ok=True)
    for arquivo, cabecalho, linhas in (
        ("comparacao.csv", ("semente", "politica", "desfecho", "decisoes", "quadros", "quadro_inicial"), rodadas),
        ("decisoes.csv", ("semente", "politica", "decisao", "especie_alvo", "golpe", "pontuacao"), decisoes),
    ):
        with (saida / arquivo).open("w", newline="", encoding="utf-8") as output:
            writer = csv.writer(output)
            writer.writerow(cabecalho)
            writer.writerows(linhas)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--core", required=True, type=Path)
    parser.add_argument("--jogo", default=ROOT / "build/jogo", type=Path)
    parser.add_argument("--saida", default=ROOT / "build/comparacao", type=Path)
    args = parser.parse_args()
    comparar(args.core, args.jogo, args.saida)
