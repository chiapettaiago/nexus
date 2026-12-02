# Nexus CLI

CLI multiprovedor (OpenAI e Anthropic) com agente de programação nativo no terminal, no estilo opencode: lê e busca no projeto, edita arquivos e executa comandos mediante aprovação, e escolhe o modelo por tarefa e complexidade. Também pode delegar ao Codex ou Claude Code. Não faz controle de custos nem usa sandbox. Veja [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md) para progresso e pendências.

## Instalação

### A partir do GitHub (recomendado)

Repositório: <https://github.com/chiapettaiago/nexus>

**Pré-requisitos** (em cada máquina): Linux ou macOS, `git`, `curl` e algum Python 3.12 ou superior com suporte a `venv` já instalado (o instalador procura sozinho `python3.15` a `python3.12`, `python3` e `python`, e usa o primeiro adequado; se não houver nenhum, o instalador baixa sozinho um Python 3.12 gerenciado pelo `uv` em `~/.local/share/nexus-cli-python`, só para o seu usuário, sem root e sem alterar o Python do sistema; exige `curl` e acesso à internet para `astral.sh` e `github.com`) (no Debian/Ubuntu: `sudo apt install python3-venv git curl`). Não exige privilégios administrativos.

**1. Instalar**

```bash
curl -fsSL https://raw.githubusercontent.com/chiapettaiago/nexus/main/scripts/install.sh | sh -s -- --repo chiapettaiago/nexus
```

O script cria um ambiente isolado em `~/.local/share/nexus-cli`, instala o Nexus com os SDKs OpenAI e Anthropic e cria o comando `~/.local/bin/nexus`. Se esse diretório não estiver no PATH, o script mostra a linha `export PATH=...` para a sessão e para o `~/.profile`. Prefira revisar o script antes de executá-lo: baixe-o (`curl -fsSLO <url>`), leia e rode com `sh install.sh --repo chiapettaiago/nexus`.

**2. Verificar**

```bash
nexus version
nexus doctor
```

**3. Configurar (por máquina)**

A instalação não leva chaves nem configuração. Em cada máquina:

```bash
nexus auth login openai       # e/ou anthropic; a chave vai para o cofre do sistema
nexus models list             # exige ~/.config/nexus/models.toml (veja "Configuração e autenticação")
```

Sem `models.toml`, o Nexus usa apenas o provedor `mock`, que repete o texto.

**Opções do instalador**

| Opção | Efeito |
|---|---|
| `--ref v0.1.0` | Instala uma tag, branch ou commit específico (padrão: branch principal) |
| `--prefix /opt/nexus` | Instalação compartilhada em `/opt/nexus/{bin,lib}` |
| `--python /caminho/python` | Força um interpretador específico (por padrão é detectado) |
| `NEXUS_REPO`, `NEXUS_REF` | Variáveis de ambiente equivalentes a `--repo` e `--ref` |

**Alternativas sem o script**

```bash
pipx install 'nexus-agent-cli[openai,anthropic] @ git+https://github.com/chiapettaiago/nexus.git'
uv tool install 'nexus-agent-cli[openai,anthropic] @ git+https://github.com/chiapettaiago/nexus.git'
```

**Atualizações automáticas**: instalações feitas do GitHub se atualizam sozinhas. Ao abrir o chat em um terminal interativo, no máximo uma vez a cada 24 h, o Nexus consulta o `HEAD` do repositório de origem (`git ls-remote`, sem baixar nada); havendo commit novo, instala exatamente esse commit no próprio ambiente (`pip`, ou `uv pip` se o ambiente não tiver `pip`) e reinicia mantendo os mesmos argumentos. Falhas de rede, credenciais ou instalação nunca impedem o uso: ele avisa e segue com a versão atual.
- Comandos: `nexus update` (verifica e instala) e `nexus update --check` (só verifica).
- Modo: `auto` (padrão), `notify` (apenas avisa) ou `off`, em `models.toml` (`[update]` com `mode = "notify"`) ou pela variável `NEXUS_UPDATE`.
- Não atualizam: instalações com `--ref` (versão fixada), cópias locais e `pip install -e`; também não rodam em comandos não interativos (`run`, `--json`, scripts).
- Segurança: o código novo vem do repositório registrado na instalação e é executado sem revisão. Quem controla o repositório controla as máquinas que o seguem; proteja a branch principal e use `notify` ou `off` onde isso não for aceitável. Não há verificação de assinatura dos commits.

**Atualizar manualmente**: repita o comando de instalação (o script usa `pip install --upgrade`; com pipx, `pipx reinstall nexus-agent-cli`). As sessões e configurações são preservadas.

**Desinstalar**: `rm ~/.local/bin/nexus && rm -rf ~/.local/share/nexus-cli`. Sessões (`~/.local/share/nexus`), configuração (`~/.config/nexus`) e chaves no cofre não são removidas; use `nexus auth logout openai|anthropic` antes, se desejar.

**Repositório privado**: o `curl` anônimo não consegue baixar o script. Clone com suas credenciais (por exemplo, `git clone git@github.com:chiapettaiago/nexus.git`) e rode `./scripts/install.sh --repo chiapettaiago/nexus`; o `pip` usará HTTPS, então configure um credential helper ou um token do GitHub no git da máquina. Se o repositório for público, nada disso é necessário.

**Problemas comuns**: `ensurepip`/`venv` ausente → instale `python3-venv`; falha ao obter o Python gerenciado (rede/proxy bloqueando `astral.sh`) → instale um Python 3.12+ pelo gerenciador de pacotes (por exemplo, `dnf install python3.12`) ou aponte-o com `--python`; `nexus: command not found` → adicione `~/.local/bin` ao PATH.

### A partir de uma cópia local

Requer Linux ou macOS, Python 3.12 ou superior com suporte a `venv`, e acesso ao índice de pacotes Python. Copie o diretório completo do projeto para o servidor e execute nele:

```bash
./scripts/install.sh
```

O instalador cria um ambiente isolado em `${XDG_DATA_HOME:-~/.local/share}/nexus-cli` e o comando `~/.local/bin/nexus`, incluindo os SDKs OpenAI e Anthropic. Não precisa de privilégios administrativos. Para selecionar uma instalação específica do Python, use `./scripts/install.sh --python python3.12`.

Se `~/.local/bin` ainda não estiver no PATH, execute na sessão atual:

```bash
export PATH="$HOME/.local/bin:$PATH"
nexus version
```

Para manter o PATH nas próximas sessões, adicione a linha `export` a `~/.profile` (ou ao arquivo de inicialização do shell usado no servidor) e inicie uma nova sessão. O script informa o caminho exato e não altera arquivos de configuração do shell.

Para disponibilizar o comando a todos os usuários, um administrador pode escolher um prefixo compartilhado, por exemplo:

```bash
sudo ./scripts/install.sh --prefix /opt/nexus
# Adicione /opt/nexus/bin ao PATH dos usuários por meio da configuração do servidor.
```

O diretório de instalação deve ser gravável pelo usuário que executa o instalador; para instalação compartilhada, restrinja a gravação aos administradores. Atualize repetindo o mesmo comando com o código novo. Para remover, exclua o link `bin/nexus` e o ambiente `lib/nexus-cli` do prefixo; na instalação por usuário, remova `~/.local/bin/nexus` e `${XDG_DATA_HOME:-$HOME/.local/share}/nexus-cli`. As sessões e configurações em diretórios XDG separados não são removidas.

Alternativamente, instale com `pipx install '.[openai,anthropic]'` ou `uv tool install '.[openai,anthropic]'` e configure no PATH o diretório de executáveis indicado pela ferramenta. Sem configuração de modelo, o CLI usa apenas o provedor `mock`, que devolve o texto recebido e não é uma IA.

## Configuração e autenticação

### Tudo pela linha de comando

```bash
# Chave: nunca como argumento (iria para o histórico do shell e para o `ps`)
nexus auth login anthropic                          # prompt oculto
printf '%s' "$MINHA_CHAVE" | nexus auth login openai --stdin
nexus auth login anthropic --from-env ANTHROPIC_KEY_TMP
nexus auth test openai                              # valida a chave (lista modelos; sem custo de tokens)

# Modelos
nexus models available anthropic                    # o que a sua conta enxerga
nexus models add claude-sonnet-5-5 --provider anthropic --context-window 1000000 \
    --quality 0.8 --latency 0.4 --cost 0.4 --input-price 2 --output-price 10 --cached-input-price 0.1
nexus models list
nexus models remove claude-sonnet-5-5

# Orçamento e atualização
nexus config set budget.session_usd 5
nexus config set budget.request_usd 1
nexus config set update.mode notify                 # auto | notify | off
nexus config unset budget.session_usd
nexus config show
```

Repetir `models add` com o mesmo `id` e provedor substitui o modelo. Os comandos regravam `models.toml` de forma atômica, com permissão `600` e cópia `models.toml.bak` do estado anterior; **comentários do arquivo não são preservados** ao regravar. Os preços (USD por 1M de tokens) devem vir da página oficial de preços do provedor; sem eles o custo não é calculado. O cofre do sistema (Secret Service/Keychain) continua obrigatório para guardar chaves; em servidores sem ele, use a variável `OPENAI_API_KEY`/`ANTHROPIC_API_KEY` no ambiente.

### Arquivo `models.toml`

Crie `~/.config/nexus/models.toml` (ou `$XDG_CONFIG_HOME/nexus/models.toml`):

```toml
[[models]]
id = "IDENTIFICADOR_OFICIAL_DO_MODELO"
provider = "openai" # ou anthropic
context_window = 128000 # informe o valor verificado para o modelo
quality = 0.7 # pontuação local de 0 a 1
latency = 0.5 # pontuação local de 0 a 1
# cost = 0.5 # pontuação relativa de 0 a 1, não preço monetário
# capabilities = ["coding"] # afinidade declarada, aumenta levemente a pontuação em tarefas de código
```

Use identificadores e janelas confirmados na documentação do provedor. Para cadastrar a chave sem exibi-la no terminal:

```bash
nexus auth login openai
nexus auth login anthropic
nexus auth status
nexus auth logout openai
```

O comando solicita a chave com entrada oculta e a guarda no cofre do sistema (Secret Service no Linux, Keychain no macOS ou Windows Credential Locker). A disponibilidade depende de um cofre instalado, desbloqueado e acessível à sessão; em servidores sem interface gráfica talvez seja necessário configurar um serviço Secret Service. O Nexus não recorre a arquivo em texto puro. Alternativamente, configure `OPENAI_API_KEY` ou `ANTHROPIC_API_KEY` no ambiente por um mecanismo seguro; essa variável tem prioridade sobre a chave salva. `logout` remove somente a chave do cofre, não a variável de ambiente. `nexus auth status` indica presença, sem validar credenciais. Assinaturas de produtos não implicam acesso ou créditos à API; consulte as condições do provedor.

## Uso

```bash
nexus doctor
nexus models list
nexus route 'Analise este código' --json
nexus run 'Olá' --json
nexus chat
nexus sessions list
nexus sessions resume ID
nexus sessions delete ID
```

`--provider` e `--model` estão disponíveis em `run`, `route` e `chat`; `--mode` aceita auto, eco, fast e max para ponderação. A seleção usa metadados declarados, não garante disponibilidade ou qualidade. Valores de custo ausentes recebem pontuação neutra e não são tratados como gratuitos. Custos reais não são estimados.

As sessões interativas armazenam mensagens em SQLite sob `$XDG_DATA_HOME/nexus` ou `~/.local/share/nexus`; não insira segredos ou dados que não deseje guardar. A sessão é enviada ao provedor selecionado. O arquivo é criado com permissões restritas em sistemas POSIX. Nenhuma proteção completa contra dados sensíveis ou injeção de prompt está implementada. Não há sandbox nem leitura automática do projeto. O comando `develop` permite leitura e edição restritas aos arquivos informados e mediante aprovação.

## Desenvolvimento

```bash
uv sync --extra dev --extra openai --extra anthropic
uv run pytest
uv run ruff check .
uv run mypy src
```

Os adaptadores usam as interfaces oficiais [Responses API](https://platform.openai.com/docs/api-reference/responses) e [Anthropic Messages SDK](https://platform.claude.com/docs/en/api/sdks/python). Chamadas reais podem gerar cobrança. Testes locais usam mocks.

## Controle de custos

O Nexus calcula o custo estimado de cada resposta a partir dos tokens informados pelo provedor e de **preços que você informa** (ele não embute tabelas de preço, que mudam). Em `models.toml`, por modelo, em USD por 1 milhão de tokens (consulte a página de preços do provedor):

```toml
[[models]]
id = "claude-sonnet-5-5"
provider = "anthropic"
context_window = 1000000
input_price = 3.00         # entrada
output_price = 15.00       # saída
cached_input_price = 0.30  # opcional; sem ele, a entrada em cache usa input_price

[budget]                   # opcional; sem limites por padrão
session_usd = 5.00         # teto por sessão
request_usd = 1.00         # teto por pedido do agente
```

- Após cada resposta aparecem o custo da requisição e o total da sessão; `/usage` e `/budget` mostram o acumulado e os limites, e o custo fica gravado no banco da sessão. A chamada do classificador de modelo também é contada. `nexus run --json` inclui `cost_usd`.
- Limites: `--max-cost` e `--max-request-cost` na linha de comando, ou `/budget session N|off` e `/budget request N|off` durante a conversa (valem só para aquela conversa). Ao atingir o limite do pedido ou da sessão, o agente para ao fim do passo atual, o histórico é salvo e o motivo é informado; com a sessão esgotada, novos pedidos são recusados até você aumentar o limite.
- Limitações: é uma estimativa, não a fatura. Os limites só se aplicam a modelos com preço configurado (o Nexus avisa quando não há), e são checados entre os passos do agente, então um único passo pode ultrapassar o limite. Não incluem sobretaxa de escrita de cache, descontos de lote nem custos do Codex/Claude Code delegados. Requisições sem preço ou sem métricas ficam fora do total e são contadas à parte.

## Consumo de tokens e contexto

Após cada resposta, o Nexus exibe os tokens informados pelo provedor: entrada total, saída e entrada lida do cache quando disponível. O consumo do mock é indisponível. A resposta JSON de `nexus run --json` inclui `usage`; `null` significa indisponível, não zero. Na conversa, `/usage` mostra totais acumulados da sessão apenas para chamadas com métricas disponíveis, inclusive após retomá-la. Custos monetários não são calculados. As respostas de texto são exibidas em streaming; o consumo aparece após a resposta, quando o provedor disponibiliza as métricas. `nexus run --json` aguarda a resposta completa para preservar um único objeto JSON.

Por padrão, todo o histórico da sessão é enviado. Para reduzir chamadas longas, use `nexus chat --history-turns 5` ou `/context 5` durante a conversa para enviar apenas os cinco turnos anteriores. `/context 0` envia apenas a próxima mensagem; `/context all` restaura o histórico completo. As mensagens antigas permanecem salvas e podem ser retomadas. Reduzir contexto pode omitir informações importantes e prejudicar a resposta; ajuste conforme a tarefa. Não há garantia de qualidade ou economia quantificada. As chamadas não usam compactação automática nem solicitam cache adicional.

## Tarefas em vários modelos

Execute `nexus run "Sua tarefa" --mode multi` para gerar, em sequência, um plano, uma elaboração e uma revisão final. Cada etapa seleciona automaticamente um modelo do catálogo: o planejamento usa a ponderação `fast`; a elaboração e a revisão usam `max`. A seleção depende das pontuações declaradas em `models.toml`; não mede qualidade real nem garante que modelos diferentes sejam escolhidos. Cadastre pelo menos dois modelos para permitir escolhas diferentes.

Cada etapa envia o pedido e os resultados anteriores ao modelo escolhido, inclusive entre provedores diferentes. Use esse modo somente quando puder compartilhar o conteúdo com todos os provedores cadastrados. São três chamadas potencialmente cobradas; o consumo é apresentado por etapa quando fornecido. Não há limite de custo automático. `--json` retorna as etapas em um único objeto. O fluxo produz texto: não edita arquivos, não executa testes nem é uma orquestração de agentes autônomos. No momento, `multi` está disponível em `run`, não no chat interativo.

## Desenvolver alterações no projeto

No diretório do projeto, com um modelo real configurado em `models.toml` e autenticado:

```bash
nexus develop "Corrija a validação de entrada" --file src/app.py --file tests/test_app.py --test "pytest -q"
```

Repita `--file` para cada arquivo que autoriza o Nexus a ler e alterar. O comando informa o provedor e pede aprovação antes de enviar o conteúdo, antes de gerar a proposta e antes de aplicar o diff. Pode criar arquivos novos em diretórios existentes. Arquivos sensíveis, links simbólicos e caminhos fora do workspace são bloqueados; as regras de `.gitignore` e `.nexusignore` são aplicadas conservadoramente. Arquivos modificados desde a leitura impedem a aplicação. A opção `--test` é fornecida pelo usuário e exige confirmação própria; o processo roda sem shell, mas tem os privilégios e acesso à rede do usuário. Uma revisão textual opcional do diff é feita pelo mesmo modelo.

Limitações: não há sandbox do sistema operacional, isolamento contra alterações simultâneas, transação entre arquivos ou garantia contra injeção de instruções. Em caso de erro durante a escrita, algumas alterações já podem ter sido aplicadas; confira o estado dos arquivos. O fluxo não descobre arquivos automaticamente, não aplica patches parciais, não faz correções automáticas após testes e não coordena agentes externos. O comando `run --mode multi` continua sendo um fluxo textual separado.

## Agente nativo (padrão, estilo opencode)

`nexus` (ou `nexus chat`) abre um agente com loop de ferramentas: o modelo explora o projeto, edita, roda comandos e continua até concluir, sem que você liste arquivos. Ferramentas: `read`, `list`, `glob`, `grep` (livres, confinadas ao workspace, respeitam `.gitignore`/`.nexusignore` e bloqueiam segredos), `edit`, `write` e `bash` (pedem aprovação mostrando o diff ou o comando). Responda `s` (uma vez), `a` (sempre nesta sessão para aquele tipo) ou `n`. Se negar, o modelo é informado e muda de abordagem.

- `--approve ask|edits|all` (ou `/approve`): `edits` aprova edições automaticamente e ainda pergunta por comandos; `all` aprova tudo, use só em ambiente descartável.
- Escolha do modelo: com dois ou mais modelos reais no catálogo, o mais rápido/barato classifica cada pedido (categoria e complexidade: trivial a very_high) e a complexidade define o peso do roteamento (trivial favorece custo, high/very_high favorecem qualidade). Isso adiciona uma chamada curta por pedido; se falhar, usam-se as regras locais. `--model` fixa o modelo e dispensa a classificação. A escolha depende das pontuações `quality`, `latency` e `cost` que você declara em `models.toml`; não há medição real.
- Instruções do projeto: `AGENTS.md`, `NEXUS.md` ou `CLAUDE.md` na raiz entram no prompt de sistema.
- O histórico (incluindo chamadas de ferramenta) é salvo na sessão e retomado com `nexus sessions resume ID`. Um pedido interrompido com Ctrl+C não é salvo. Limite de 40 passos por pedido.
- Requer modelo OpenAI ou Anthropic com suporte a ferramentas; com `mock` apenas ecoa o texto. `/agent api` volta ao chat de texto, e `/agent codex|claude|auto` delega aos agentes externos descritos abaixo.
- Limitações: sem sandbox do sistema operacional. `bash` roda com seus privilégios e acesso à rede após aprovação, e `sudo` é recusado. Os adaptadores de ferramentas foram testados com mocks, não contra os serviços reais. Chamadas reais geram cobrança.

## Tarefas em linguagem natural com agentes oficiais

No diretório do projeto, execute `nexus` e digite a tarefa, por exemplo: `Implemente autenticação e execute os testes`. O Nexus usa regras simples para encaminhar tarefas de código ao Codex CLI interativo se estiver instalado; caso contrário, tenta o Claude Code. Outras solicitações são enviadas à API configurada. Se uma tarefa exigir ação no projeto e nenhum agente estiver instalado, o Nexus informa a limitação; `/agent api` permite solicitar uma resposta em texto. A seleção automática verifica apenas a presença do executável, não autenticação, qualidade ou disponibilidade do serviço. Não há troca automática em caso de erro, pois a tarefa pode já ter produzido efeitos.

Para escolher explicitamente: `nexus agent "Implemente a funcionalidade" --agent codex` ou `--agent claude`. Também é possível iniciar `nexus chat --agent claude` e digitar a tarefa na sessão. Instale e autentique o CLI oficial escolhido por seus próprios mecanismos (`codex login` ou o fluxo oficial do Claude Code); o Claude Code recebe a chave Anthropic cadastrada, se disponível, pela variável de ambiente do processo e pode pedir aprovação para utilizá-la. O Codex usa sua própria autenticação oficial; execute `nexus auth login codex` para encaminhar a chave OpenAI configurada ao login oficial, após confirmação, ou use uma sessão Codex já autenticada. Uma sessão interativa do agente abre em primeiro plano e cuida das próprias ferramentas, permissões e aprovações; ao sair dela você retorna ao Nexus. O Codex é iniciado com sandbox `workspace-write` e política de aprovação `on-request`, e Claude Code com modo de permissão `default`. Regras e configurações locais do agente ainda se aplicam; não há garantia de aprovação para cada alteração do Codex. As sessões, histórico e uso dos agentes são gerenciados pelos próprios CLIs e não integram `/usage` ou o histórico SQLite do Nexus. O comando exige terminal interativo. Dentro da sessão use `/agent api`, `/agent codex`, `/agent claude` ou `/agent auto` para escolher. `nexus chat` sem `--agent` mantém a conversa por API anterior.

O roteamento de modelos de API usa qualidade, latência e custo relativo definidos no catálogo; a capacidade declarada `coding` acrescenta uma pequena preferência em tarefas de programação. A classificação é baseada em palavras e pode falhar; use `/agent api` para obter código em texto ou `/agent codex` / `/agent claude` para forçar um agente. Não há medição automática de qualidade nem garantia de escolher o melhor modelo. As APIs em `chat` geram texto e não aplicam alterações no projeto.
