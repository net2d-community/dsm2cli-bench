# dsm2cli-bench

Suite de benchmark para avaliação semântica reproduzível de tradutores LLM no pipeline do `dsm2cli`.

O `dsm2cli-bench` executa cenários estruturados contra a API `/v2/translate` do `dsm2cli`, persiste artefatos brutos por execução e gera arquivos agregados para análise posterior.

---

## Objetivo

O projeto apoia a execução de benchmarks semânticos multivendor baseados em:

- cenários (`scenarios/`)
- perfis de tradutor + juízes (`profiles/`)
- manifestos de execução (`manifests/`)
- artefatos brutos por run (`outputs/raw/`)
- resumos agregados (`outputs/aggregated/`)

O benchmark foi desenhado para suportar o plano experimental com:

- 3 vendors: Cisco NX-OS, Huawei VRP e Arista EOS
- 5 casos de uso por vendor
- 5 tradutores
- 3 juízes fixos
- execução em rodadas com randomização interna

---

## Estrutura do repositório

```text
.
├── docs/
├── dsm2cli_bench/
│   ├── client.py
│   ├── config.py
│   ├── models.py
│   ├── runner.py
│   ├── storage.py
│   └── summarize.py
├── manifests/
├── outputs/
│   ├── aggregated/
│   ├── raw/
│   └── tables/
├── profiles/
├── scenarios/
├── scripts/
│   └── summarize_runs.py
├── tests/
├── pyproject.toml
└── README.md
```

---

## Pré-requisitos

### 1. Ambiente Python

```bash
python3 -m venv ../env_dsm2cli_bench
source ../env_dsm2cli_bench/bin/activate
pip install --upgrade pip
pip install -e .
```

### 2. API do `dsm2cli` em execução

O benchmark depende do `dsm2cli` acessível via HTTP.

Por padrão, os manifestos usam:

```text
http://127.0.0.1:8000
```

Antes de iniciar qualquer execução, confirme que a API `/v2/translate` está ativa no ambiente do `dsm2cli` e que as credenciais dos provedores já estão configuradas no próprio serviço.

---

## Perfis e cenários

### Perfis (`profiles/`)

Cada profile define:

- 1 tradutor
- 3 juízes fixos

Exemplos:

- `p01_openai.json`
- `p02_anthropic.json`
- `p03_gemini.json`
- `p04_deepseek.json`
- `p05_xai.json`

### Cenários (`scenarios/`)

Os cenários estão organizados por vendor e caso de uso.

Exemplos:

- `cisco_uc1.json` ... `cisco_uc5.json`
- `huawei_uc1.json` ... `huawei_uc5.json`
- `arista_uc1.json` ... `arista_uc5.json`

---

## Manifestos principais

### Piloto

```text
manifests/pilot_75runs.json
```

Executa:

- 15 cenários (3 vendors × 5 UCs)
- 5 perfis
- 1 rodada

Total:

- 75 execuções

### Experimento principal

```text
manifests/main_1500runs.json
```

Executa:

- 15 cenários
- 5 perfis
- 20 rodadas

Total:

- 1500 execuções

---

## Limpeza inicial dos outputs

Antes de iniciar uma coleta limpa, remova os artefatos anteriores.

### Opção 1: remover tudo e recriar a estrutura

```bash
rm -rf outputs/raw outputs/aggregated outputs/tables
mkdir -p outputs/raw outputs/aggregated outputs/tables
```

### Opção 2: remover apenas os conteúdos

```bash
find outputs/raw -mindepth 1 -delete
find outputs/aggregated -mindepth 1 -delete
find outputs/tables -mindepth 1 -delete
```

Se você usa `.gitkeep`, recrie-os ao final da limpeza, se necessário.

---

## Execução do piloto

Rodar o piloto completo de 75 execuções:

```bash
python -m dsm2cli_bench.runner \
  --manifest manifests/pilot_75runs.json \
  --overwrite-global-summary
```

Esse comando:

- executa 1 rodada
- randomiza a ordem interna das combinações cenário × perfil
- grava artefatos em `outputs/raw/`
- sobrescreve `outputs/aggregated/run_summary.csv`

---

## Execução do experimento principal

Rodar a coleta completa de 1500 execuções:

```bash
python -m dsm2cli_bench.runner \
  --manifest manifests/main_1500runs.json \
  --overwrite-global-summary
```

Esse comando:

- executa 20 rodadas
- randomiza a ordem interna em cada rodada
- grava artefatos brutos por run
- gera o CSV agregado do manifesto
- sobrescreve o CSV global agregado

---

## Consolidação dos resultados

Depois de uma execução, consolide os resultados por célula experimental:

```bash
python scripts/summarize_runs.py
```

Saídas esperadas:

- `outputs/aggregated/run_summary.csv`
- `outputs/aggregated/<manifest_id>__run_summary.csv`
- `outputs/aggregated/cell_summary.csv`

Para inspecionar rapidamente:

```bash
cat outputs/aggregated/cell_summary.csv
```

---

## O que o runner gera

Para cada execução, o bench salva um diretório em `outputs/raw/` com um nome como:

```text
2026-03-29T15-46-36Z__cisco_uc1__p01_openai__round01__r01
```

Dentro dele, ficam pelo menos:

- `request.json`
- `response.json`
- `meta.json`
- `cli.txt`

Além disso, o runner gera:

- um CSV específico do manifesto
- um CSV global agregado

---

## Execução seletiva para debug

Rodar apenas um cenário:

```bash
python -m dsm2cli_bench.runner \
  --manifest manifests/pilot_75runs.json \
  --only-scenario cisco_uc1 \
  --overwrite-global-summary
```

Rodar apenas um perfil:

```bash
python -m dsm2cli_bench.runner \
  --manifest manifests/pilot_75runs.json \
  --only-profile p03_gemini \
  --overwrite-global-summary
```

Rodar sem tocar no CSV global:

```bash
python -m dsm2cli_bench.runner \
  --manifest manifests/pilot_75runs.json \
  --no-append-global-summary
```

Fixar a seed de randomização via linha de comando:

```bash
python -m dsm2cli_bench.runner \
  --manifest manifests/pilot_75runs.json \
  --seed 2603 \
  --overwrite-global-summary
```

---

## Interpretação dos outputs

### `run_summary.csv`

Contém 1 linha por execução com informações como:

- `manifest_id`
- `scenario_id`
- `profile_id`
- `round`
- `repetition`
- `translator_model`
- `judge_models`
- `final_outcome`
- `outcome_class`
- `favorable_votes`
- `translator_latency_ms`
- `total_latency_ms`
- `total_tokens`

### `cell_summary.csv`

Contém agregação por célula experimental, por exemplo:

- `manifest_id`
- `scenario_id`
- `profile_id`
- `translator_model`
- `judge_models`
- `n_runs`
- `correct_runs`
- `semantic_incorrect_runs`
- `pipeline_error_runs`
- `accuracy`
- `mean_favorable_votes`
- `sd_favorable_votes`
- `vsi`
- métricas médias de latência e tokens

---

## Fluxo recomendado

### Piloto

```bash
rm -rf outputs/raw outputs/aggregated outputs/tables
mkdir -p outputs/raw outputs/aggregated outputs/tables

python -m dsm2cli_bench.runner \
  --manifest manifests/pilot_75runs.json \
  --overwrite-global-summary

python scripts/summarize_runs.py
cat outputs/aggregated/cell_summary.csv
```

### Coleta principal

```bash
rm -rf outputs/raw outputs/aggregated outputs/tables
mkdir -p outputs/raw outputs/aggregated outputs/tables

python -m dsm2cli_bench.runner \
  --manifest manifests/main_1500runs.json \
  --overwrite-global-summary

python scripts/summarize_runs.py
cat outputs/aggregated/cell_summary.csv
```

---

## Observações importantes

- O benchmark não depende de `.env` próprio no `dsm2cli-bench`; as credenciais e integrações ficam do lado do `dsm2cli`.
- O runner suporta o protocolo em rodadas, alinhado ao plano experimental.
- A ordem das combinações é randomizada dentro de cada rodada.
- Em caso de falha técnica, o benchmark registra `pipeline_error` em vez de derrubar a execução inteira.

---

## Próximos passos sugeridos

- ampliar `scripts/summarize_runs.py` para incluir métricas explícitas por rodada
- gerar tabelas derivadas em `outputs/tables/`
- incluir análises auxiliares para concordância entre juízes