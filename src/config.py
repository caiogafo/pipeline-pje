"""Configurações globais do pipeline."""
from datetime import date

# DJEN - API pública do CNJ (Diário de Justiça Eletrônico Nacional)
API_BASE_URL = "https://comunicaapi.pje.jus.br/api/v1/comunicacao"

# Período de busca padrão (DJEN tem cobertura consolidada a partir de ~2022)
DATA_INICIO_PADRAO = date(2024, 1, 1)
DATA_FIM_PADRAO    = date(2025, 1, 1)

# HTTP
HTTP_TIMEOUT     = 30          # segundos
HTTP_MAX_RETRIES = 4
HTTP_BACKOFF     = 1.8         # exponencial: 1.8, 3.24, 5.83, 10.5
HTTP_THROTTLE    = 0.4         # pausa entre requests p/ não estressar a API
PAGE_SIZE        = 100         # itemsPerPage da API

# Arquivos
ARQ_PROCESSOS    = "data/processos.txt"
ARQ_RAW          = "data/raw/comunicacoes_brutas.json"
ARQ_LIMPO        = "data/processed/comunicacoes_limpas.json"
ARQ_SAIDA_XLSX   = "output/comunicacoes_pje_classificadas.xlsx"
