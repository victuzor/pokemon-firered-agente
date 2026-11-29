# Pokémon FireRed · Agente da primeira insígnia

O agente começa no quarto, escolhe Squirtle, leva a encomenda a Carvalho, treina, atravessa a Floresta de Viridian e enfrenta Brock. Ele calcula os passos com A* e usa uma função de utilidade para escolher os golpes no ginásio.

## 1. Preparar o Windows

- Use **Windows x64** e instale o [Docker Desktop](https://docs.docker.com/desktop/setup/install/windows-install/). Abra-o e aguarde o motor Linux iniciar. No PowerShell, `docker info --format '{{.OSType}}'` deve imprimir `linux`.
- Instale o [Git para Windows](https://git-scm.com/install/windows) se quiser clonar e atualizar pelo terminal. Também dá para usar **Code → Download ZIP** no GitHub e extrair o conteúdo.
- Para os testes automáticos, instale também o [Python 3.14 x64](https://www.python.org/downloads/windows/) e confirme a instalação com `py -3.14 --version`.

## 2. Baixar e abrir o projeto

Aceite o convite do GitHub na sua conta. Abra o PowerShell na pasta extraída do ZIP ou execute:

```powershell
git clone https://github.com/victuzor/pokemon-firered-agente.git
cd pokemon-firered-agente
```

## 3. Compilar e assistir no mGBA

```powershell
.\executar.ps1
```

Na primeira execução, o script baixa as revisões fixadas do [FireRed](https://github.com/pret/pokefirered) e do compilador, confere os arquivos, compila no Docker, baixa o mGBA 0.10.5 e abre o jogo. A primeira compilação pode levar vários minutos. A ROM gerada fica em `build/jogo/pallet-agente.gba`.

Deixe o controle neutro. A janela abre com o agente no quarto. O treino leva tempo em velocidade normal. Para assistir mais rápido, use o avanço rápido do mGBA. Para repetir, reinicie a emulação. Depois de editar o agente, rode `.\compilar.ps1` e abra a ROM novamente.

Se o PowerShell bloquear o script, abra a pasta do projeto e use `powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\executar.ps1`. Essa opção vale para aquele processo.

## 4. Reproduzir os testes

O mGBA de janela permite assistir. Os scripts Python usam também o **núcleo mGBA Libretro x64** para avançar quadros e ler os eventos do jogo. Baixe o [ZIP do núcleo para Windows x64](https://buildbot.libretro.com/nightly/windows/x86_64/latest/mgba_libretro.dll.zip) e extraia `mgba_libretro.dll` em `build/emulador/`. Para resultados reproduzíveis quadro a quadro, o núcleo usado na avaliação tem SHA-256 `ac616205c797cb7e43f7de6ee708a00593b3c1568989c04bb0dea95e724d0306`. O link distribui uma versão atualizada periodicamente.

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe tools/verificar.py --core build/emulador/mgba_libretro.dll
.\.venv\Scripts\python.exe tools/comparar.py --core build/emulador/mgba_libretro.dll
```

- **Jornada completa** — `build/verificacao/` recebe o trajeto, os marcos, as decisões contra Brock e uma gravação amostrada. O teste termina quando o jogo concede a insígnia.
- **Comparação** — `build/comparacao/` recebe os CSVs com cinco pares de batalhas, usando as políticas de utilidade e maior potência. Cada par começa do mesmo estado contra Brock.

Os testes levam alguns minutos cada. Se o script informar que a ROM está ausente, rode `.\compilar.ps1`. Se a DLL estiver ausente, confira o nome e a pasta usados em `--core`. Se o Docker apontar erro de conexão, abra o Docker Desktop e confirme que o motor Linux está rodando.
