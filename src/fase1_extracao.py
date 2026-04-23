"""
Fase 1 — Extração das comunicações do PJe Comunica (CNJ).

Endpoint público (NÃO requer autenticação para consulta):
    GET https://comunicaapi.pje.jus.br/api/v1/comunicacao

⚠️ Pegadinha do desafio: o Swagger lista vários endpoints, mas só este GET é
   público de consulta. Os POST/DELETE de /comunicacao são exclusivos para
   tribunais (autenticados via SCA/CNJ). O GET /comunicacao/{hash}/certidao
   retorna o PDF da certidão de UMA comunicação específica, não serve para
   listar.

⚠️ A API tem geo-bloqueio (CloudFront): chamadas fora do Brasil voltam HTTP 403.
"""
from __future__ import annotations
import json, time
from pathlib import Path
from datetime import date
from typing import Iterable

import requests

from src.config import (
    API_BASE_URL, DATA_INICIO_PADRAO, DATA_FIM_PADRAO,
    HTTP_TIMEOUT, HTTP_MAX_RETRIES, HTTP_BACKOFF, HTTP_THROTTLE,
    PAGE_SIZE, ARQ_PROCESSOS, ARQ_RAW,
)


# ---------------------------------------------------------------------------
# Utilitários
# ---------------------------------------------------------------------------
def _ler_processos(caminho: str) -> list[str]:
    p = Path(caminho)
    if not p.exists():
        raise FileNotFoundError(f"Lista de processos não encontrada: {caminho}")
    nums = []
    for linha in p.read_text(encoding="utf-8").splitlines():
        n = linha.strip()
        if n and not n.startswith("#"):
            nums.append(n)
    return nums


def _normalizar_numero(num: str) -> str:
    """Mantém só dígitos (a API aceita ambos os formatos, mas dígitos é mais seguro)."""
    return "".join(c for c in num if c.isdigit())


def _request_com_retry(params: dict, verbose: bool = False) -> tuple[int, dict | None]:
    """
    GET com backoff exponencial.
    Retorna (status_code, json_ou_None).
    """
    delay = HTTP_BACKOFF
    for tentativa in range(1, HTTP_MAX_RETRIES + 1):
        try:
            r = requests.get(API_BASE_URL, params=params, timeout=HTTP_TIMEOUT)
            if verbose:
                print(f"      → URL: {r.url}")
            if r.status_code == 200:
                try:
                    return 200, r.json()
                except ValueError:
                    print(f"      ! 200 mas resposta não-JSON: {r.text[:200]}")
                    return 200, None
            if r.status_code == 403:
                print(f"      ! HTTP 403 — provável geo-bloqueio (CloudFront). "
                      f"A API DJEN só responde a IPs brasileiros.")
                return 403, None
            if 400 <= r.status_code < 500 and r.status_code not in (408, 429):
                print(f"      ! HTTP {r.status_code} (não-retryable). "
                      f"Resposta: {r.text[:200]}")
                return r.status_code, None
            print(f"      . HTTP {r.status_code} tentativa {tentativa}/{HTTP_MAX_RETRIES}")
        except requests.RequestException as e:
            print(f"      . erro de rede ({type(e).__name__}) "
                  f"tentativa {tentativa}/{HTTP_MAX_RETRIES}: {e}")
        time.sleep(delay)
        delay *= HTTP_BACKOFF
    return -1, None


# ---------------------------------------------------------------------------
# Modo diagnóstico — descobre o formato correto da API
# ---------------------------------------------------------------------------
def diagnostico(numero: str, dt_ini: date = DATA_INICIO_PADRAO,
                dt_fim: date = DATA_FIM_PADRAO) -> None:
    """
    Testa múltiplas variações de parâmetros para descobrir qual funciona.
    Use quando o pipeline retornar vazio para investigar a causa.
    """
    print(f"\n🔬 DIAGNÓSTICO para processo {numero}")
    print(f"   período: {dt_ini} → {dt_fim}\n")

    num_com_pontos = numero
    num_so_digitos = _normalizar_numero(numero)

    cenarios = [
        ("1. Só número, com pontuação, sem data",
         {"numeroProcesso": num_com_pontos, "itensPorPagina": 5, "pagina": 1}),
        ("2. Só número, sem pontuação, sem data",
         {"numeroProcesso": num_so_digitos, "itensPorPagina": 5, "pagina": 1}),
        ("3. Número com pontuação + datas",
         {"numeroProcesso": num_com_pontos,
          "dataDisponibilizacaoInicio": dt_ini.isoformat(),
          "dataDisponibilizacaoFim":    dt_fim.isoformat(),
          "itensPorPagina": 5, "pagina": 1}),
        ("4. Número sem pontuação + datas",
         {"numeroProcesso": num_so_digitos,
          "dataDisponibilizacaoInicio": dt_ini.isoformat(),
          "dataDisponibilizacaoFim":    dt_fim.isoformat(),
          "itensPorPagina": 5, "pagina": 1}),
    ]

    for descricao, params in cenarios:
        print(f"   {descricao}")
        status, dados = _request_com_retry(params, verbose=True)
        if status == 403:
            print("      → 🚫 BLOQUEIO GEOGRÁFICO. Rode do Brasil.\n")
            return  # se 403, todos vão dar 403
        if status == 200 and dados:
            itens = dados.get("items") or dados.get("data") or []
            total = dados.get("count") or dados.get("total") or len(itens)
            print(f"      ✓ HTTP 200 | itens nesta página: {len(itens)} | total reportado: {total}")
            if itens:
                print(f"      → CHAVES do 1º item: {list(itens[0].keys())}")
                print(f"      → AMOSTRA: {json.dumps(itens[0], ensure_ascii=False)[:300]}...")
        elif status == 200:
            print(f"      ⚠ HTTP 200 mas resposta vazia/sem itens")
        print()


# ---------------------------------------------------------------------------
# Extração principal
# ---------------------------------------------------------------------------
def _buscar_processo(numero: str, dt_ini: date | None, dt_fim: date | None,
                     verbose: bool = False) -> tuple[list[dict], int]:
    """
    Pagina todas as comunicações de um processo.
    Retorna (itens, último_status_code).
    """
    todas: list[dict] = []
    pagina = 1
    ultimo_status = 0
    num = _normalizar_numero(numero)

    while True:
        params: dict = {
            "numeroProcesso": num,
            "pagina":         pagina,
            "itensPorPagina": PAGE_SIZE,
        }
        if dt_ini and dt_fim:
            params["dataDisponibilizacaoInicio"] = dt_ini.isoformat()
            params["dataDisponibilizacaoFim"]    = dt_fim.isoformat()

        ultimo_status, dados = _request_com_retry(params, verbose=verbose and pagina == 1)
        if ultimo_status != 200 or not dados:
            break

        itens = dados.get("items") or dados.get("data") or []
        if not itens:
            break
        todas.extend(itens)
        if len(itens) < PAGE_SIZE:
            break
        pagina += 1
        time.sleep(HTTP_THROTTLE)

    return todas, ultimo_status


def extrair(
    processos: Iterable[str] | None = None,
    dt_ini: date | None = DATA_INICIO_PADRAO,
    dt_fim: date | None = DATA_FIM_PADRAO,
    saida: str = ARQ_RAW,
    verbose: bool = False,
    sem_filtro_data: bool = False,
) -> dict:
    """Roda a extração e salva o JSON bruto. Retorna estatísticas."""
    if sem_filtro_data:
        dt_ini = None
        dt_fim = None
    else:
        # Sanidade: NUNCA cair em 1900-01-01
        if not isinstance(dt_ini, date) or dt_ini.year < 2020:
            print(f"!! data_inicio inválida ({dt_ini}), usando padrão {DATA_INICIO_PADRAO}")
            dt_ini = DATA_INICIO_PADRAO
        if not isinstance(dt_fim, date) or dt_fim <= dt_ini:
            print(f"!! data_fim inválida ({dt_fim}), usando padrão {DATA_FIM_PADRAO}")
            dt_fim = DATA_FIM_PADRAO

    if processos is None:
        processos = _ler_processos(ARQ_PROCESSOS)
    processos = list(processos)

    periodo = "TODO O HISTÓRICO" if sem_filtro_data else f"{dt_ini} → {dt_fim}"
    print(f"📥 Extraindo {len(processos)} processos | período: {periodo}")
    print(f"   fonte: {API_BASE_URL}")

    bruto: dict[str, list[dict]] = {}
    status_por_processo: dict[str, int] = {}
    total = 0
    vazios = 0
    bloqueio_geo = False

    for i, num in enumerate(processos, 1):
        print(f"  [{i}/{len(processos)}] {num}")
        itens, status = _buscar_processo(num, dt_ini, dt_fim, verbose=verbose)
        bruto[num] = itens
        status_por_processo[num] = status
        total += len(itens)
        if not itens:
            vazios += 1
        if status == 403:
            bloqueio_geo = True
            print("\n🚫 Geo-bloqueio detectado — interrompendo. "
                  "Rode este pipeline a partir de uma rede brasileira.\n")
            break
        time.sleep(HTTP_THROTTLE)

    Path(saida).parent.mkdir(parents=True, exist_ok=True)
    Path(saida).write_text(
        json.dumps({
            "meta": {
                "data_inicio": dt_ini.isoformat() if dt_ini else None,
                "data_fim":    dt_fim.isoformat() if dt_fim else None,
                "fonte":       API_BASE_URL,
                "total_comunicacoes": total,
                "processos_consultados": len(processos),
                "processos_sem_resultado": vazios,
                "bloqueio_geografico": bloqueio_geo,
                "status_http_por_processo": status_por_processo,
            },
            "comunicacoes_por_processo": bruto,
        }, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"\n✅ Extração concluída: {total} comunicações | {vazios} processos sem retorno")
    print(f"   salvo em {saida}")
    if vazios == len(processos) and not bloqueio_geo:
        print(f"\n💡 Todos os processos retornaram vazio. Sugestões:")
        print(f"   1. Rode: python -m src.pipeline --diagnostico")
        print(f"   2. Ou rode sem filtro de data: python -m src.pipeline --sem-filtro-data")
        print(f"   3. Verifique se os processos têm comunicações no período no DJEN.")
    return {"total": total, "vazios": vazios, "processos": len(processos),
            "bloqueio_geo": bloqueio_geo}


if __name__ == "__main__":
    extrair()
