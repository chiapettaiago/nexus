#!/bin/sh
# Instala o Nexus em um ambiente virtual isolado e cria um link para o executável.
set -eu

usage() {
    cat <<'HELP'
Uso: ./scripts/install.sh [--prefix DIRETÓRIO] [--python EXECUTÁVEL]
                         [--repo DONO/REPOSITÓRIO [--ref TAG|BRANCH|COMMIT]] [--help]

Com --repo (ou NEXUS_REPO), instala direto do GitHub, sem copiar o projeto:
  curl -fsSL https://raw.githubusercontent.com/chiapettaiago/nexus/main/scripts/install.sh | sh -s -- --repo chiapettaiago/nexus
Requer git no PATH. Para repositório privado, use credenciais git configuradas.

Por padrão instala em ~/.local/share/nexus-cli e cria ~/.local/bin/nexus.
Com --prefix, instala em PREFIX/lib/nexus-cli e cria PREFIX/bin/nexus.
As dependências incluem os SDKs OpenAI e Anthropic. É necessário acesso ao
índice Python ou a um repositório de pacotes configurado no pip.
HELP
}

prefix=
repo=${NEXUS_REPO:-}
ref=${NEXUS_REF:-}
python_cmd=${PYTHON:-}
while [ "$#" -gt 0 ]; do
    case "$1" in
        --prefix|--python|--repo|--ref)
            [ "$#" -ge 2 ] || { echo "Falta o valor de $1." >&2; exit 2; }
            case "$1" in --prefix) prefix=$2 ;; --python) python_cmd=$2 ;; --repo) repo=$2 ;; --ref) ref=$2 ;; esac
            shift 2 ;;
        --help|-h) usage; exit 0 ;;
        *) echo "Opção desconhecida: $1" >&2; usage >&2; exit 2 ;;
    esac
done

if [ -n "$repo" ]; then
    case "$repo" in
        */*) ;; *) echo "Use --repo no formato DONO/REPOSITÓRIO." >&2; exit 2 ;;
    esac
    case "$repo$ref" in
        *[!A-Za-z0-9._/@-]*) echo "Valores inválidos em --repo/--ref." >&2; exit 2 ;;
    esac
    command -v git >/dev/null 2>&1 || { echo "git é necessário para instalar do GitHub." >&2; exit 1; }
    source_spec="nexus-agent-cli[openai,anthropic] @ git+https://github.com/$repo.git${ref:+@$ref}"
else
    script_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
    project_dir=$(CDPATH= cd -- "$script_dir/.." && pwd)
    [ -f "$project_dir/pyproject.toml" ] || { echo "Projeto não encontrado: $project_dir. Use --repo DONO/REPOSITÓRIO." >&2; exit 1; }
    source_spec="$project_dir[openai,anthropic]"
fi
ok_python() {
    command -v "$1" >/dev/null 2>&1 && "$1" -c 'import sys, venv; sys.exit(0 if sys.version_info >= (3, 12) else 1)' >/dev/null 2>&1
}
if [ -n "$python_cmd" ]; then
    ok_python "$python_cmd" || { echo "$python_cmd não existe ou não é Python 3.12+ com venv." >&2; exit 1; }
else
    # Usa o primeiro Python adequado já instalado, do mais novo ao mais antigo.
    for candidate in python3.15 python3.14 python3.13 python3.12 python3 python; do
        if ok_python "$candidate"; then python_cmd=$candidate; break; fi
    done
    if [ -z "$python_cmd" ]; then
        echo "Nenhum Python 3.12+ com suporte a venv foi encontrado no PATH (procurado: python3.15 a python3.12, python3, python)." >&2
        echo "Instale um pelo gerenciador de pacotes ou informe o caminho com --python." >&2
        exit 1
    fi
    echo "Usando $python_cmd ($("$python_cmd" -c 'import sys; print(sys.version.split()[0])'))."
fi

if [ -n "$prefix" ]; then
    case "$prefix" in /*) ;; *) echo "O prefixo precisa ser um caminho absoluto." >&2; exit 2 ;; esac
    venv_dir=$prefix/lib/nexus-cli
    bin_dir=$prefix/bin
else
    : "${HOME:?HOME deve estar definido}"
    venv_dir=${XDG_DATA_HOME:-$HOME/.local/share}/nexus-cli
    bin_dir=$HOME/.local/bin
fi
mkdir -p "$bin_dir" "$(dirname -- "$venv_dir")"
# Não sobrescrever um executável alheio ou outro link.
link=$bin_dir/nexus
if [ -e "$link" ] || [ -L "$link" ]; then
    if [ ! -L "$link" ] || [ "$(readlink "$link")" != "$venv_dir/bin/nexus" ]; then
        echo "Já existe outro arquivo em $link; escolha outro prefixo." >&2
        exit 1
    fi
fi
if [ ! -f "$venv_dir/pyvenv.cfg" ]; then
    if [ -e "$venv_dir" ]; then
        echo "O destino já existe e não é um ambiente virtual: $venv_dir" >&2
        exit 1
    fi
    "$python_cmd" -m venv "$venv_dir" || {
        echo "Não foi possível criar o ambiente virtual. Instale o suporte a venv do Python." >&2
        exit 1
    }
fi
"$venv_dir/bin/python" -m pip install --upgrade "$source_spec"
[ -x "$venv_dir/bin/nexus" ] || { echo "O executável não foi criado." >&2; exit 1; }
[ -L "$link" ] || ln -s "$venv_dir/bin/nexus" "$link"
printf '\nNexus instalado em %s\n' "$link"
case ":$PATH:" in
    *":$bin_dir:"*) echo "O diretório já está no PATH desta sessão." ;;
    *) printf 'Adicione ao PATH da sua sessão:\n  export PATH="%s:$PATH"\n' "$bin_dir"
       printf 'Para persistir, adicione essa linha ao arquivo de inicialização do seu shell.\n' ;;
esac
printf 'Verifique com: "%s" version\n' "$link"
