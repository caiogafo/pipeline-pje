# Desafio Pipeline PJe — Comunicações Processuais

Pipeline em **3 fases** que consulta a API pública de Comunicações Processuais
do CNJ (DJEN), higieniza o conteúdo e classifica cada comunicação por tema e
relevância, exportando uma planilha Excel formatada.

> Endpoint usado: `https://comunicaapi.pje.jus.br/api/v1/comunicacao`

---

## 1. Setup

```bash
python -m venv .venv
# Windows
.venv\Scripts\activate
# Linux/macOS
source .venv/bin/activate

pip install -r requirements.txt
```

A lista de processos a consultar fica em `data/processos.txt`

---

## 2. Como rodar

```bash
# Padrão recomendado: busca TODO o histórico de cada processo
python -m src.pipeline

# Restringir a um período específico
python -m src.pipeline --com-filtro-data --inicio 2024-01-01 --fim 2025-01-01

# Re-rodar só higienização + classificação (sem chamar a API de novo)
python -m src.pipeline --skip-extracao

# Diagnóstico: testa 4 variações de parâmetros no 1º processo da lista
python -m src.pipeline --diagnostico

# Verbose: mostra a URL completa de cada request
python -m src.pipeline --verbose
```

Saída final: `output/comunicacoes_pje_classificadas.xlsx`

---

## 3. Estrutura

```
src/
  config.py              # constantes (URL, paths, datas padrão)
  fase1_extracao.py      # chamadas HTTP + retries + diagnóstico
  fase2_higienizacao.py  # limpa HTML, normaliza texto, deduplica
  fase3_classificacao.py # regex temáticos, score, formatação Excel
  pipeline.py            # CLI / orquestrador
data/
  processos.txt          # lista de processos (1 por linha)
  raw/                   # JSON bruto da API (gerado)
  clean/                 # JSON higienizado (gerado)
output/
  comunicacoes_pje_classificadas.xlsx   # entrega final
```

---

## 4. Saída — abas da planilha

| Aba | Conteúdo |
|---|---|
| **Comunicações** | uma linha por comunicação (Processo, Data, Tribunal, Órgão, Classe, Texto Higienizado, Temas, Qtd. Temas, Score, Bônus Aplicados, Evidências, Link). |
| **Resumo** | agregação por número de processo (Qtd. Comunicações, Score Total, Score Máximo, Principais Temas, Data da Última Relevante). |
| **Alertas** | inconsistências (processos sem retorno, comunicações sem tema classificado, etc.). |

Formatação: cabeçalho azul com texto branco, zebra striping, painel
congelado na linha 1, auto-filtro em todas as abas e escala de cor
(amarelo → laranja → vermelho) nas colunas de Score para destaque visual
imediato dos itens mais relevantes.

---


Para mais detalhes sobre as decisões técnicas, ver `RACIOCINIO.md`.
