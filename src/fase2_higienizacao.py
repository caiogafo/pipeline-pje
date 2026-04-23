"""
Fase 2 — Higienização e deduplicação.

- Remove HTML / entidades
- Normaliza texto (lowercase, sem acentos, espaços colapsados)
- Deduplica por (processo, data, hash do texto)
"""
from __future__ import annotations
import json, hashlib, re, unicodedata
from pathlib import Path
from typing import Any

from bs4 import BeautifulSoup

from src.config import ARQ_RAW, ARQ_LIMPO


_RE_ESPACOS = re.compile(r"\s+")


def _strip_html(s: str) -> str:
    if not s:
        return ""
    if "<" in s and ">" in s:
        return BeautifulSoup(s, "lxml").get_text(" ", strip=True)
    return s


def _normalizar(s: str) -> str:
    s = _strip_html(s).lower()
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = _RE_ESPACOS.sub(" ", s).strip()
    return s


def _hash_texto(s: str) -> str:
    return hashlib.sha1(s.encode("utf-8")).hexdigest()[:16]


def _extrair_texto(item: dict) -> str:
    # A API expõe o conteúdo em campos variados; tentamos os principais
    for chave in ("texto", "ementa", "descricao", "conteudo"):
        v = item.get(chave)
        if v:
            return str(v)
    return ""


def _extrair_data(item: dict) -> str:
    for chave in ("data_disponibilizacao", "dataDisponibilizacao", "datadisponibilizacao"):
        v = item.get(chave)
        if v:
            return str(v)[:10]
    return ""


def higienizar(entrada: str = ARQ_RAW, saida: str = ARQ_LIMPO) -> dict:
    p = Path(entrada)
    if not p.exists():
        raise FileNotFoundError(f"Arquivo bruto não encontrado: {entrada}. Rode a Fase 1 primeiro.")

    bruto = json.loads(p.read_text(encoding="utf-8"))
    por_processo: dict[str, list[dict]] = bruto.get("comunicacoes_por_processo", {})

    limpas: list[dict] = []
    vistos: set[tuple[str, str, str]] = set()
    duplicadas = 0
    sem_texto = 0

    for processo, itens in por_processo.items():
        for it in itens:
            texto_raw = _extrair_texto(it)
            texto_norm = _normalizar(texto_raw)
            data = _extrair_data(it)
            if not texto_norm:
                sem_texto += 1
                continue
            chave = (processo, data, _hash_texto(texto_norm))
            if chave in vistos:
                duplicadas += 1
                continue
            vistos.add(chave)
            limpas.append({
                "processo": processo,
                "data_disponibilizacao": data,
                "tipo_comunicacao": it.get("tipoComunicacao") or it.get("tipo_comunicacao") or "",
                "tribunal": it.get("siglaTribunal") or it.get("tribunal") or "",
                "orgao":    it.get("nomeOrgao") or it.get("orgao") or "",
                "classe":   it.get("nomeClasse") or it.get("classe") or "",
                "texto_higienizado": texto_norm,
                "texto_original": _strip_html(texto_raw),
                "link": it.get("link") or it.get("hash") or "",
            })

    Path(saida).parent.mkdir(parents=True, exist_ok=True)
    Path(saida).write_text(
        json.dumps({
            "meta": {**bruto.get("meta", {}),
                     "limpas": len(limpas),
                     "duplicadas_removidas": duplicadas,
                     "sem_texto_descartadas": sem_texto},
            "comunicacoes": limpas,
        }, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"🧹 Higienização: {len(limpas)} limpas | {duplicadas} dup | {sem_texto} sem texto")
    return {"limpas": len(limpas), "duplicadas": duplicadas, "sem_texto": sem_texto}


if __name__ == "__main__":
    higienizar()
