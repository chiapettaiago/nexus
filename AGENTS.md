# AGENTS.md

Nexus CLI (`nexus-agent-cli`): CLI multiprovedor em Python (>=3.12) para conversa, roteamento de modelos e um agente nativo com loop de ferramentas (estilo opencode). Projeto em fase inicial; o progresso está em `IMPLEMENTATION_PLAN.md` e o uso em `README.md`. Documentação e mensagens ao usuário são em português do Brasil; mantenha esse idioma.

## Comandos

```bash
uv sync --extra dev --extra openai --extra anthropic   # ambiente
uv run pytest                                          # testes (todos mockados)
uv run ruff check .                                    # lint (line-length 100)
uv run mypy src                                        # tipos (check_untyped_defs)
uv run nexus ...                                       # ou: python -m nexus
```

Rode pytest, ruff e mypy após qualquer alteração; hoje os três passam limpos.

## Estrutura

- `src/nexus/cli.py`: app Typer (`run`, `route`, `chat`, `develop`, `agent`, `models`, `providers`, `sessions`, `auth`, `config`, `update`, `doctor`, `version`). `nexus` sem argumentos abre `chat(agent="nexus")`. Também contém o catálogo de modelos (`catalog()` lê `$XDG_CONFIG_HOME/nexus/models.toml`; sem arquivo, só o modelo `mock`), o loop interativo com comandos `/` e o modo `multi`.
- `src/nexus/core.py`: `classify` (heurística por regex), `route` (pontuação ponderada por modo `auto|eco|fast|max` usando `quality`/`latency`/`cost` declarados), modelos Pydantic (`Model`, `Decision`, `Usage`, `Step`, `ToolCall`), protocolo `Provider` (`complete` para texto, `step` para o agente), `MockProvider`, `OpenAIProvider` (Responses API), `AnthropicProvider` (Messages) e `Store` (SQLite).
- `src/nexus/agent.py`: `run_agent` (loop modelo → ferramentas → resultados, limite de 40 passos), `Permissions` (modos `ask|edits|all` e escolha "sempre" por tipo), `build_system` (prompt de sistema + ambiente + primeiro arquivo existente entre `AGENTS.md`, `NEXUS.md`, `CLAUDE.md`, limitado a 20 000 caracteres).
- `src/nexus/tools.py`: ferramentas `read`, `list`, `glob`, `grep` (livres) e `edit`, `write`, `bash` (exigem aprovação), confinadas ao workspace. `resolve()` bloqueia fuga do workspace e arquivos sensíveis; `walk()` respeita `.gitignore`/`.nexusignore`.
- `src/nexus/development.py`: fluxo de `nexus develop` (lista explícita de arquivos, proposta JSON validada, diff, aplicação com checagem de hash e `O_NOFOLLOW`). Define `BLOCKED_DIRS`, reutilizado em `tools.py`.
- `src/nexus/credentials.py`: chaves via `keyring`; só aceita backends de cofre do sistema (SecretService, macOS, Windows). A variável de ambiente (`OPENAI_API_KEY`, `ANTHROPIC_API_KEY`) tem prioridade sobre o cofre.
- `tests/`: pytest, um arquivo por área. `scripts/install.sh`: instalador POSIX em venv isolado.

## Convenções

- `from __future__ import annotations` no topo de cada módulo; type hints em todo o código (mypy roda sobre `src`).
- SDKs `openai`/`anthropic` são dependências opcionais: importe-os dentro dos métodos dos adaptadores, nunca no topo do módulo.
- Mensagens do agente são neutras (`{"role": "user|assistant|tool", ...}`, ver comentário em `core.py`) e convertidas por provedor dentro de `step()`. Novo provedor: implementar `complete` e `step`, incluir em `Model.provider` e nos dicionários `adapters` de `cli.py` (existem dois: em `complete` e em `multi_task`).
- Nova ferramenta: adicionar um `Tool` em `default_tools()`; use `permission="edit"` ou `"bash"` para ações que alteram estado e forneça `preview` quando houver diff. Erros esperados devem levantar `ToolError`, que volta ao modelo como resultado com `error=True`.
- Todo caminho vindo do modelo passa por `tools.resolve()`; não acesse o sistema de arquivos com caminhos crus.
- Erros de provedor podem conter dados de requisição ou credenciais: exiba apenas `type(exc).__name__` (ver `fail()` e o `except` em `chat`). Nunca imprima, registre ou persista chaves; não crie fallback em arquivo de texto para credenciais.
- Persistência de um pedido do agente só ocorre em caso de sucesso; Ctrl+C descarta o pedido.
- Custo é estimado só com preços informados em `models.toml` (`estimate_cost`); sem preço ou sem métricas é `None` ("indisponível"), nunca zero, e nenhum preço é embutido no código. `usage=None` também significa indisponível.
- Chaves nunca entram como argumento de linha de comando (`auth login` usa prompt, `--stdin` ou `--from-env`). `config.py` regrava `models.toml` de forma atômica (sem comentários); use-o em vez de editar o arquivo no código.
- `update.py`: autoatualização por commit do Git de origem (`direct_url.json`); a versão do pacote não muda entre commits, então a instalação exige `--force-reinstall`.
- Estilo de código: linhas até 100 colunas pelo ruff; texto de interface, docstrings e comentários em português (alguns comentários em inglês já existem; não é necessário reescrevê-los).

## Testes

- Nunca chame APIs reais nos testes (geram cobrança); use `MockProvider` ou stubs/monkeypatch dos SDKs, como em `tests/test_streaming.py` e `tests/test_native_agent.py`.
- Testes que tocam configuração ou banco devem isolar `XDG_CONFIG_HOME`/`XDG_DATA_HOME` com `tmp_path` para não afetar o ambiente do usuário.
- Ao mudar comportamento do agente, ferramentas ou roteamento, adicione/ajuste o teste correspondente em `tests/test_native_agent.py`, `tests/test_core.py` ou `tests/test_development.py`.

## Cuidados

- Não há sandbox: `bash` roda com os privilégios do usuário (`sudo`/`su`/`doas` são recusados). Não enfraqueça as proteções de `resolve()`, `safe_path()`, `BLOCKED_DIRS`, aprovação de edições/comandos ou recusa de links simbólicos.
- Não adicione dependências sem necessidade; as atuais estão em `pyproject.toml` (typer, rich, pydantic, prompt-toolkit, keyring, pathspec) e `uv.lock` deve ser atualizado via `uv`.
- Não afirme em README/plano que algo foi validado contra serviços reais: integrações foram testadas apenas com mocks. Atualize `IMPLEMENTATION_PLAN.md` e `README.md` quando mudar o escopo real do projeto.
- O repositório é `github.com/chiapettaiago/nexus` (branch `main`); commits usam identidade noreply, nunca e-mail pessoal ou corporativo. Não faça push sem pedido.
