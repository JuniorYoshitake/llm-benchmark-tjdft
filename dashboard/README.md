# Dashboard — Benchmark de LLMs nas provas do TJDFT

Aplicação Streamlit para comparar o desempenho dos modelos registrados em `resultados/`.
Ela só lê os arquivos do benchmark e não altera nenhum deles.

---

## 1. Tutorial: como rodar a partir do VS Code

### Pré-requisitos (uma vez só)

| Item | Como verificar | Onde obter |
|---|---|---|
| Python 3.12 ou superior | `python --version` (Windows) ou `python3 --version` (macOS/Linux) | python.org (no Windows, marque **"Add python.exe to PATH"** na instalação) |
| Git | `git --version` | git-scm.com |
| VS Code + extensão **Python** (Microsoft) | Aba Extensões (`Ctrl+Shift+X`), pesquise "Python" | code.visualstudio.com |

### Passo 1: obter o repositório

No VS Code, abra o terminal integrado (`Ctrl+'`, ou menu **Terminal → Novo Terminal**) e rode:

```bash
git clone https://github.com/james-unb/llm-benchmark-tjdft.git
cd llm-benchmark-tjdft
code .
```

Se você já tem o repositório clonado, abra a pasta com **Arquivo → Abrir Pasta…** e rode `git pull`.

### Passo 2: colocar os arquivos do dashboard

Copie para a **raiz do repositório** o conteúdo do pacote entregue, mantendo esta estrutura:

```
llm-benchmark-tjdft/
├── .streamlit/
│   └── config.toml          <- tema visual
└── dashboard/
    ├── app.py
    ├── requirements.txt
    ├── README.md
    ├── core/  (data.py, metrics.py, charts.py, theme.py, __init__.py)
    └── tests/ (test_dashboard.py)
```

A pasta `.streamlit` começa com ponto. No Windows ela fica visível normalmente. No macOS, use `Cmd+Shift+.` no Finder para mostrar arquivos ocultos.

### Passo 3: criar o ambiente virtual e instalar as bibliotecas

No terminal do VS Code, a partir da raiz do repositório:

**Windows (PowerShell):**
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r dashboard\requirements.txt
```

Se o PowerShell bloquear a ativação ("execução de scripts foi desabilitada"), rode uma vez
`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` e tente de novo.

**macOS / Linux:**
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r dashboard/requirements.txt
```

Quando o ambiente está ativo, o prompt começa com `(.venv)`. Depois, no VS Code, pressione `Ctrl+Shift+P`, escolha
**Python: Select Interpreter** e selecione o interpretador `.venv`. Assim o editor e o terminal usam o mesmo ambiente.

> **Alternativa com uv** (o gerenciador que o repositório já usa): `uv sync` e, depois,
> `uv run --with streamlit --with plotly --with jinja2 streamlit run dashboard/app.py`. Esse caminho não altera o `pyproject.toml`.

### Passo 4: executar

Ainda na raiz do repositório e com o `.venv` ativo:

```bash
streamlit run dashboard/app.py
```

O navegador abre em `http://localhost:8501`. Se não abrir sozinho, use **Ctrl+clique** no link que aparece no terminal.
Para encerrar, pressione `Ctrl+C` no terminal.

Rode sempre a partir da **raiz** do repositório, para que o Streamlit encontre o tema em `.streamlit/config.toml`.
Rodando de outra pasta, o dashboard funciona, mas com o tema padrão.

### Passo 5 (opcional): rodar com F5 pelo VS Code

Crie o arquivo `.vscode/launch.json` com:

```json
{
  "version": "0.2.0",
  "configurations": [
    {
      "name": "Dashboard TJDFT",
      "type": "debugpy",
      "request": "launch",
      "module": "streamlit",
      "args": ["run", "dashboard/app.py"],
      "cwd": "${workspaceFolder}",
      "justMyCode": true
    }
  ]
}
```

Depois disso, basta pressionar **F5**. Isso também permite pôr breakpoints no código do dashboard.

### Passo 6 (opcional): rodar os testes

```bash
python -m unittest discover -s dashboard/tests -v
```

São 16 testes. Eles verificam o carregamento dos dados, as métricas comparadas com os números do benchmark, os intervalos por prova, a questão única, o recorte só com anuladas, a seleção de um modelo, a ausência de modelos e os botões de restaurar.

### Problemas comuns

| Sintoma | Solução |
|---|---|
| `streamlit: command not found` / não reconhecido | O `.venv` não está ativo. Repita a ativação do Passo 3 ou use `python -m streamlit run dashboard/app.py`. |
| `ModuleNotFoundError: jinja2` | Rode `pip install -r dashboard/requirements.txt` de novo. |
| `FileNotFoundError ... resultados` | Você não está na raiz do repositório, ou a pasta `dashboard/` foi colocada em outro lugar. |
| Porta 8501 ocupada | Use `streamlit run dashboard/app.py --server.port 8502`. |
| Visual sem o tema | A pasta `.streamlit/` não está na raiz ou o comando não foi executado da raiz. |
| Novos resultados não aparecem | Os dados são recarregados quando algum arquivo em `resultados/` muda. Se isso não acontecer, encerre (`Ctrl+C`) e rode o comando de novo. |

---

## 2. Arquivos criados ou modificados

Nenhum arquivo existente do repositório foi alterado. Foram criados:

| Arquivo | Função |
|---|---|
| `dashboard/app.py` | Interface Streamlit: filtros, seções, gráficos e tabelas |
| `dashboard/core/data.py` | Leitura e validação de `data/processed` e `resultados/`, e classificação de cada resposta |
| `dashboard/core/metrics.py` | Funções puras de métricas: filtro único, acurácia, IC, McNemar, concordância etc. |
| `dashboard/core/charts.py` | Gráficos Plotly com estilo único |
| `dashboard/core/theme.py` | Paleta, tipografia, formatação pt-BR e CSS |
| `dashboard/tests/test_dashboard.py` | Testes de dados, métricas e interface (`streamlit.testing`) |
| `dashboard/requirements.txt` | Dependências |
| `.streamlit/config.toml` | Tema da aplicação |

**Bibliotecas:** streamlit (1.50 ou superior), plotly, pandas, numpy e jinja2 (usada pelo `pandas.Styler` nas tabelas).

---

## 3. Fontes de dados e regras de avaliação

- **Questões e gabarito:** `data/processed/provas_tjdft_com_gabarito.csv` (3 provas, 2014, 2015/1 e 2015/2, com 100 questões cada).
- **Respostas:** `resultados/<pasta>/*.csv`, com uma linha por modelo, prova e questão. A configuração de cada execução vem do `*.progresso.json`.
- **Ignorada:** `resultados/invalidos/`, conforme o README dessa pasta.
- **Vínculo resposta ↔ questão:** é feito pela chave `id_prova` + `Nquestao`, a mesma do benchmark. O `Nquestao` é o **número oficial**, lido pelo parser no cabeçalho "QUESTÃO N" de cada prova. A numeração foi conferida: é contínua de 1 a 100 nas 3 provas, sem lacunas, e as linhas do dataset seguem essa ordem.

As regras de avaliação são as de `merge_results` em `src/teste_modelo_aut.py`, sem alteração:

| Situação | Critério | Na acurácia |
|---|---|---|
| Anulada | gabarito `X` | fora do denominador (não conta como acerto nem como erro) |
| Acerto | letra = gabarito e sem erro | acerto |
| Erro | letra válida diferente do gabarito | não acerto |
| Sem letra válida | resposta fora do formato `Resposta: <letra>` ou vazia | não acerto (regra original), mostrada em coluna própria |
| Falha de inferência | campo `erro` preenchido | não acerto (regra original), mostrada em coluna própria |

Ao carregar, o dashboard recalcula o acerto e confere com o campo `acertou` gravado em cada CSV. Hoje não há nenhuma divergência.

---

## 4. Métricas apresentadas

| Métrica | Definição |
|---|---|
| **Acurácia (agregada)** | total de acertos ÷ total de questões válidas do recorte (razão global). **Não** é a média das acurácias das provas. |
| **Acurácia por prova** | acertos ÷ questões válidas daquela prova no recorte. |
| **Acurácia média (indicador)** | média simples das acurácias agregadas dos modelos selecionados. Todos têm o mesmo denominador; se isso mudar, o painel avisa. |
| **IC 95%** | intervalo de Wilson para proporção binomial (cada questão é um ensaio). Não capta variação entre execuções, porque cada modelo rodou uma única vez. |
| **Comparação direta A × B** | diferença de acurácia nas mesmas questões, com teste exato de McNemar sobre os pares discordantes. |
| **Amplitude** | maior acurácia por prova menos a menor. Indica estabilidade entre provas. |
| **Acurácia acumulada** | calculada por prova, na ordem do número oficial, recomeçando em cada prova. As provas não são concatenadas. |
| **Grupos de questões** | contagem de modelos que acertaram: todos / maioria / minoria / nenhum. Divergente = os modelos não deram todos a mesma resposta. |
| **Concordância** | % de questões em que dois modelos escolheram a mesma letra, ou a mesma letra **errada**. A base são as questões válidas em que ambos deram letra válida. |
| **Tempo** | `tempo_s` de cada chamada: mediana, quartis e distribuição. |
| **Distribuição das respostas** | frequência de cada letra no modelo menos a frequência no gabarito, nas mesmas questões válidas, em pontos percentuais. |

## 5. Filtros

Todos os indicadores, gráficos e tabelas usam **o mesmo recorte**, produzido por uma única função (`metrics.filtrar`).

- **Modelos (multiselect):** um modelo mostra a análise individual; dois ou mais ativam as comparações (ranking, comparação direta e concordância). Para remover um modelo, clique no `×`.
- **Provas (multiselect):** seguem a nomenclatura original (`2015_1` aparece como `2015/1`).
- **Intervalo de questões por prova:** cada prova selecionada tem um seletor de intervalo próprio, que por padrão vai da primeira à última questão.
  - Os limites são os números oficiais existentes no dataset. Qualquer intervalo é aceito, inclusive uma única questão (as duas pontas no mesmo número).
  - Abaixo de cada seletor aparecem o intervalo escolhido e a contagem de questões (válidas e anuladas).
  - O botão **Tudo** restaura todas as questões daquela prova. **Restaurar todos os filtros** volta ao padrão completo.
  - O intervalo afeta todos os indicadores, gráficos e tabelas. Se o recorte tiver só questões anuladas, o painel mostra "n/d" e explica o motivo, em vez de exibir um valor.
  - Se uma prova futura tiver lacunas na numeração, o seletor só oferece os números existentes e o painel lista as lacunas.

## 6. Limitações decorrentes dos dados

- **Área do Direito:** o repositório não traz classificação das questões por área, então ela não é apresentada.
- **Poucas provas:** só 3 provas estão no dataset processado. A evolução por prova tem 3 pontos em ordem cronológica, sem espaçamento temporal proporcional.
- **Uma execução por modelo:** não há repetições, então não é possível medir a variabilidade entre execuções.
- **Tempo:** as execuções foram feitas em máquinas diferentes (os caminhos aparecem nos `.progresso.json`) e o hardware não é registrado. O modelo via OpenRouter inclui latência de rede. Os tempos são indicativos.
- **Custo:** não há dados de custo no repositório, então nenhuma análise de custo é apresentada.
- **Tokens:** no modelo via OpenRouter, os tokens de saída (mediana de 4) não incluem raciocínio e não são comparáveis aos dos modelos locais. Nessa execução, `possivel_truncamento` não é medido.

**Inconsistências documentadas, sem correção.** O painel também as lista na aba *Metodologia e dados*:
- Prova 2015/2, questão 10: a alternativa B está ausente no dataset processado.
- E2B · Q4_K_M: a questão 1 de 2014 foi interrompida pelo usuário (falha de inferência). As questões 15 e 65 de 2015/1 têm resposta vazia.
- 26B-A4B · OpenRouter: 3 respostas fora do formato exigido (2014 Q83, 2015/1 Q31 e 2015/1 Q79).
- E2B · Q8_0: o `entrada_sha256` difere das demais execuções. A causa não está documentada, mas enunciados e gabaritos gravados são idênticos.
