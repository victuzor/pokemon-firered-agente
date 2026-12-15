# IA para Jogos I | Pokémon FireRed

O agente sai do quarto em Pallet e tenta derrotar o rival na entrada da Ponte Nugget, em Cerulean. Testamos se adaptar o preparo depois de uma derrota ajuda a completar a jornada.

**[Assistir à apresentação no YouTube](https://youtu.be/cXZ4pZ3Amws)** · **[Relatório final em PDF](jornadas/Relatorio.pdf)** · [Código do agente](jornadas/agente) · [Como executar](jornadas/README.md) · [Resultados das 24 partidas](jornadas/evidencias/sprint-4/jornadas/resumo.csv)

## Experimento final

Combinamos quatro iniciais, três tempos de espera no quarto e dois modos da política. Cada par usa o mesmo inicial e a mesma espera. Pikachu ocupa a vaga de Charmander em uma variante gerada localmente.

| Política | Insígnias de Brock | Vitórias na ponte | Derrotas de equipe |
|---|---:|---:|---:|
| Sem memória de derrotas | 12/12 | 12/12 | 79 |
| Com memória de derrotas | 11/12 | 9/12 | 58 |

A política com memória sofreu menos derrotas de equipe, mas completou menos jornadas. Nos nove pares em que ambas venceram, o tempo até a vitória com memória aumentou em mediana 93.751 quadros emulados. A comparação vale para as condições testadas.

- [Execução do experimento](jornadas/sprint4.py) e [análise pareada](jornadas/tools/analisar_sprint4.py)
- [Comparação dos 12 pares](jornadas/evidencias/sprint-4/jornadas/pares.csv) e [resultados por inicial](jornadas/evidencias/sprint-4/jornadas/por_inicial.csv)

## Reprodução

Abra o PowerShell na raiz do repositório e execute `cd jornadas`. Siga o [guia de instalação](jornadas/README.md) e os comandos da Sprint 4 com Python 3.11 ou posterior. Para recalcular as tabelas com os registros fornecidos, dentro de jornadas execute:

```powershell
python tools/analisar_sprint4.py evidencias/sprint-4/jornadas
```

A ROM e o núcleo do emulador ficam fora do repositório. O [protótipo da primeira insígnia](Brock.md) permanece na raiz e tem instruções próprias.
