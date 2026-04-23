# Raciocínio Técnico — Decisões, Erros e Soluções

Documento que explica como o desafio foi entendido, como a solução foi
dividida, quais decisões técnicas foram tomadas, quais dificuldades
surgiram e o que melhoraria com mais tempo.

---

## 1. Entendimento do desafio

A entrada é uma lista de números CNJ (processos de
falência do TJSP dos anos 1990/2000). Para cada um, é preciso:

1. **Coletar** as publicações oficiais (comunicações processuais)
2. **Limpar** o conteúdo
3. **Classificar** por tema e atribuir um **score de relevância**
4. **Entregar** uma planilha auditável e navegável

---

## 2. Arquitetura — 3 fases isoladas, comunicação via disco

```
Fase 1 (Extração)  ── data/raw/*.json   ──▶
Fase 2 (Higienização) ── data/clean/*.json ──▶
Fase 3 (Classificação) ── output/*.xlsx
```

Cada fase é um módulo separado em `src/` e grava sua saída em disco.
Isso permite:

- **Re-rodar só uma fase** (`--skip-extracao` evita bater na API ao
  iterar nas regras de classificação)
- **Auditar** o estado intermediário (raw vs. clean)
- **Trocar a fonte** sem mexer no resto (afetaria só a Fase 1)

---

## 3. Fonte de dados — DJEN/CNJ

Endpoint público escolhido:
`https://comunicaapi.pje.jus.br/api/v1/comunicacao`

- Cobertura **nacional** num único endpoint (não precisa integrar com
  cada tribunal — e-SAJ, eproc, PJe, Projudi…)
- **Sem autenticação** para consultas públicas
- JSON estável, paginação por `pagina` / `itensPorPagina`

### Limitação
O DJEN só passou a concentrar publicações de forma consistente a
partir de **~2022**, à medida que cada tribunal aderiu. Processos
muito antigos podem retornar vazio mesmo estando ativos. Isso é
**explicitado** na aba **Alertas** com a provável causa.

---

## 4. Erros encontrados durante a construção (e como foram resolvidos)

### 4.1. Planilha vinha vazia mesmo com processos válidos
- **Sintoma:** o pipeline rodava sem erro mas a aba de Comunicações
  saía com 0 linhas.
- **Investigação:** criei o comando `--diagnostico` que dispara 4
  variações de URL para o 1º processo da lista (com/sem máscara,
  com/sem datas) e imprime HTTP, total reportado e amostra. Apareceu
  isto:

```
Só número, com pontuação, sem data → 6 itens (data 2026-01-15)
Número com pontuação + datas 2024–2025 → 0 itens
```

- **Causa:** as comunicações dos processos da lista são recentes (≥2025), mas o filtro de data padrão estava limitando a
  2024–2025-01-01.
- **Solução:** mudei o padrão do pipeline para ão enviar filtro de data e trazer o histórico inteiro. O filtro continua
  disponível com `--com-filtro-data --inicio … --fim …`.

---

## 5. Classificação — pesos e bônus

### 5.1. Por que regex e não ML
- **Auditável:** cada match deixa um trecho de texto na coluna
  Evidências. Em ambiente jurídico, "por que esse processo foi
  marcado como prioritário?" precisa ter resposta direta.
- **Sem dependência** de modelo externo, sem custo de inferência.
- O domínio (falência/recuperação) tem vocabulário muito padronizado.

### 5.2. Pesos base (idênticos ao enunciado)

| Tema | Peso |
|---|---|
| Homologação | 30 |
| Rateio / Pagamento | 30 |
| Credor Silente | 25 |
| Conta Judicial / Saldo | 20 |
| Prazo | 18 |
| Decisão | 15 |
| Edital | 12 |
| Cessão de Crédito | 12 |
| Despacho | 8 |
| Petição | 5 |

### 5.3. Bônus por combinação (idênticos ao enunciado)

| Combinação | Bônus |
|---|---|
| Homologação + Rateio/Pagamento | +40 |
| Homologação + QGC | +40 |
| Decisão + Prazo | +15 |
| Conta Judicial + Saldo | +10 |
| Edital + Credores | +10 |
| Credor Silente + Prazo | +15 |
| Credor Silente + Perda de Valor | +15 |

Bônus são **cumulativos**. A coluna **Bônus Aplicados** mostra exatamente
quais combos dispararam.

### 5.4. Detalhe de implementação
- "QGC", "Credores" e "Perda de Valor" funcionam como temas
  **auxiliares** — não pontuam sozinhos, só habilitam bônus. Isso
  evita inflar o score base com palavras genéricas e mantém a tabela
  de pesos exatamente como no enunciado.
- Os padrões regex são escritos sobre o texto **já normalizado**
  (lowercase + sem acentos), simplificando os padrões.

---

## 6. Higienização (Fase 2)

- `BeautifulSoup` + `lxml` para strip de HTML.
- Normalização: lowercase + remoção de acentos (NFKD) + colapso de espaços.
- **Deduplicação por `(processo, data, sha1(texto_normalizado))`**:
  o mesmo ato pode ser republicado; a chave tripla preserva
  re-publicações legítimas mas elimina duplicatas exatas.

---

## 7. Saída em Excel — três abas, três públicos

- **Comunicações** — nível operacional (analista que vai ler cada item).
- **Resumo** — nível gerencial (decisão de priorização por processo).
- **Alertas** — qualidade do dado (o que NÃO pôde ser classificado e por quê)..

---

## 9. O que melhoraria com mais tempo

1. **Fallback por scraping do e-SAJ** para processos do TJSP que não
   estão no DJEN — com clara separação de fonte na planilha.
2. **Cache local** das chamadas à API (SQLite) para iteração mais
   rápida nas regras de classificação.
3. **Testes unitários** das funções de classificação com fixtures de
   texto real anonimizado.
4. **Configuração de pesos via YAML** — separar regras de negócio do
   código, permitindo ao usuário do Excel ajustar pesos sem editar
   Python.
5. **Extração de valores monetários** (R$ X) e datas-limite citadas
   no texto, exibidas como colunas próprias.
