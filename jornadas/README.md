# Pokémon FireRed — Jornadas autônomas

Experimento independente de IA para Jogos I. O objetivo de longo prazo é iniciar uma partida em Pallet e derrotar o rival na entrada da Ponte Nugget, em Cerulean, usando uma política comum em quatro condições de inicial.

## Sprint 1

O piloto inicia um jogo novo no núcleo mGBA, reconhece o quarto, caminha até o encontro com Carvalho e confirma o inicial atribuído pela interface do laboratório. O agente usa o vídeo de 240 × 160 pixels e o controle de GBA. O percurso local usa A* com pontos de interesse e mapas de colisão de Pallet previamente conhecidos. Os quadros de vídeo confirmam movimentos e permitem replanejar depois de um bloqueio. A avaliação usa um observador separado, de somente leitura, para conferir mapa, espécie e nível.

Bulbasaur, Charmander e Squirtle usam a imagem original. A condição Pikachu gera uma variante temporária que substitui Charmander na terceira Pokébola, atualiza o diálogo e preserva a identificação da vaga do inicial usada pelo rival. O jogo entrega Pikachu no nível 5 pelo mesmo evento. A imagem base e a variante ficam fora do Git.

## Reprodução no Windows x64

1. Use Python de 64 bits. Crie o ambiente com `python -m venv .venv` e instale com `.\.venv\Scripts\python.exe -m pip install -r requirements.txt`.
2. Coloque a sua cópia de FireRed em inglês, revisão 1.0, em `local/firered.gba`. O SHA-1 exigido é `41cb23d8dccc8ebd7c649cd8fbb58eeace6e2fdc`.
3. Coloque o núcleo **mGBA Libretro** de 64 bits em `local/mgba_libretro.dll`. É a DLL do núcleo, disponível pelo [índice oficial do Libretro](https://buildbot.libretro.com/nightly/windows/x86_64/latest/). O SHA-256 do núcleo usado no teste está em [versoes.json](evidencias/sprint-1/versoes.json).
4. No PowerShell, dentro do repositório, rode:

   ```powershell
   .\.venv\Scripts\python.exe sprint1.py --saida local/reproducao-sprint-1
   ```

O comando executa as quatro partidas reais no mGBA sem janela, sem importar saves e sem interação humana. Use `--inicial pikachu` para rodar só a condição extra. `--rom` e `--core` permitem indicar outros caminhos. Use uma saída vazia em cada rodada.

## Evidências

O [resumo em CSV](evidencias/sprint-1/resumo.csv) informa os números de quadro desde o início da emulação. Cada condição guarda os comandos em `controle.csv`, as coordenadas observadas e os marcos em `eventos.csv`, além de imagens do quarto, do trajeto e da entrega. `passos_confirmados` conta os movimentos verificados pelo vídeo nas chamadas ao A*. As transições direcionais e os deslocamentos da cena do jogo ficam fora dessa contagem.

O piloto mede a chegada ao laboratório e a escolha atribuída.

## Sprint 2

Cada partida começa no quarto. O agente segue os eventos da encomenda até receber a Pokédex, administra HP e suprimentos e escolhe onde explorar na região de Viridian. A avaliação usa como alvo doze encontros selvagens após a Pokédex, contados junto com as batalhas incidentais em deslocamentos. O episódio tem limite de 220.000 quadros.

O agente conhece a geometria local e os balcões de serviço. A busca recalcula cada caminho a partir da posição atual e considera colisões, desníveis e custo de passar pelo capim. As visitas às áreas e às células influenciam as próximas escolhas de exploração. A espécie candidata à captura depende dos encontros, da cobertura de tipos da equipe e da situação da batalha. As trocas voluntárias são registradas separadamente das substituições após desmaio.

A abertura usa reconhecimento visual. Depois do laboratório, o agente lê informações de campo, equipe, mochila e menus em modo somente leitura. Toda movimentação, compra, cura e decisão de combate passa por botões do controle. A ROM original e a variante com Pikachu seguem o mesmo protocolo da Sprint 1.

Com a preparação do Windows x64 descrita acima, rode:

```powershell
.\.venv\Scripts\python.exe sprint2.py --processos 4 --saida local/reproducao-sprint-2
```

`--inicial` executa uma condição. `--processos 1` executa em série. `--verbose` mostra os marcos à medida que acontecem. Use uma saída vazia em cada execução.

O [CSV consolidado](evidencias/sprint-2/jornadas/resumo.csv) registra o desfecho e as ações verificadas por partida. As subpastas guardam eventos com quadro e posição, comandos do controle e imagens de marcos. `tentativas_captura` conta Pokébolas efetivamente consumidas. O diagnóstico da abertura em `evidencias/sprint-2/diagnostico_inicial.csv` usa reprodução dos comandos da Sprint 1 e serve para verificar as leituras da equipe e da mochila.

## Sprint 3

O agente inicia no quarto, obtém a Insígnia da Rocha, atravessa o Monte Lua e busca a vitória contra o rival na entrada da Ponte Nugget. Ele conhece os pontos de interesse da história. O grafo calcula o caminho a partir da posição atual e permite rever o percurso quando o jogo impede um movimento. Os encontros ao longo do caminho determinam as oportunidades de captura.

Uma derrota de equipe aumenta o custo de risco da área. Na próxima preparação, a política prioriza a recuperação e reavalia o Pokémon que deve liderar. Cada derrota para Brock ou para o rival em Cerulean também eleva em três níveis a meta de preparação para a revanche. Esse histórico vale para a partida em andamento.

```powershell
.\.venv\Scripts\python.exe sprint3.py --processos 4 --saida local/reproducao-sprint-3
```

O [CSV consolidado](evidencias/sprint-3/jornadas/resumo.csv) usa quadros emulados desde o início da partida. Os campos de marcos são preenchidos quando o jogo confirma cada evento. A vitória na Ponte Nugget exige o resultado do combate e a atualização da variável de história de Cerulean. O limite global é de 2.200.000 quadros por condição. Use `--inicial` para executar uma só condição e `--verbose` para acompanhar os eventos.

## Sprint 4

A avaliação compara a mesma política com a memória de derrotas ativada e desativada. Cada inicial tem três pares de jogos novos, com esperas de 0, 113 e 271 quadros no quarto. As duas partidas de um par recebem a mesma espera. A versão sem memória mantém cura e preparo pelo estado atual, além de detectar a derrota para interromper o caminho ou a sessão de treino. Ela desativa a recuperação prioritária motivada pela derrota, o aumento do risco registrado na área, o ajuste da cobertura conhecida e o aumento da meta de nível para a revanche.

Use Python 3.11 ou mais recente para executar este ensaio.

```powershell
.\.venv\Scripts\python.exe sprint4.py --processos 8 --saida local/reproducao-sprint-4
.\.venv\Scripts\python.exe tools/analisar_sprint4.py local/reproducao-sprint-4
```

O [resumo das 24 partidas](evidencias/sprint-4/jornadas/resumo.csv) mantém os marcos ausentes em branco. A [comparação pareada](evidencias/sprint-4/jornadas/pares.csv) verifica o estado inicial do gerador aleatório e a igualdade dos comandos até a primeira derrota. Os deltas correspondem a **com memória menos sem memória** e só são calculados se ambos os modos atingirem o marco. A [tabela por inicial](evidencias/sprint-4/jornadas/por_inicial.csv) inclui a quantidade de pares válidos para cada mediana. Cada subpasta mantém o registro de comandos, os eventos e as imagens da partida.
