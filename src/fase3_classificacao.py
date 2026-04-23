"""
Fase 3 — Classificação por tema + score + bônus.

Pesos e bônus seguem EXATAMENTE a tabela do enunciado (seção 7).
Justificativas e ajustes opcionais estão no RACIOCINIO.md.
"""
from __future__ import annotations
import json, re
from pathlib import Path

import pandas as pd

from src.config import ARQ_LIMPO, ARQ_SAIDA_XLSX


# ---------------------------------------------------------------------------
# Regras de classificação (texto JÁ NORMALIZADO: lowercase + sem acentos).
# Ordem dos temas reflete a tabela do enunciado.
# ---------------------------------------------------------------------------
TEMAS: dict[str, dict] = {
    "Homologação": {
        "peso": 30,
        # cobre homologa, homologo, homologado, homologação, homologar, etc.
        "padroes": [r"\bhomolog\w*\b"],
    },
    "Rateio / Pagamento": {
        "peso": 30,
        "padroes": [
            r"\brateio\b", r"\bpagamento\b", r"\bpagar\b",
            r"\balvara\b", r"\blevantamento\b",
        ],
    },
    "Credor Silente": {
        "peso": 25,
        "padroes": [r"\bcredor(?:es)? silente(?:s)?\b", r"\bsilenci\w+\b"],
    },
    "Conta Judicial / Saldo": {
        "peso": 20,
        "padroes": [
            r"\bconta judicial\b", r"\bconta unificada\b",
            r"\bsaldo\b", r"\bdeposito judicial\b",
        ],
    },
    "Prazo": {
        "peso": 18,
        "padroes": [
            r"\bprazo de \d+\b", r"\bno prazo\b", r"\bprazo\b",
            r"\bintima\w+\b", r"\bcita\w+\b",
        ],
    },
    "Decisão": {
        "peso": 15,
        "padroes": [
            r"\bdecisao\b", r"\bdecide\w*\b",
            r"\bsentenca\b", r"\bjulgo\b",
        ],
    },
    "Edital": {
        "peso": 12,
        "padroes": [r"\bedital\b"],
    },
    "Cessão de Crédito": {
        "peso": 12,
        "padroes": [r"\bcessao de credito\b", r"\bcession\w+\b", r"\bcedente\b"],
    },
    "Despacho": {
        "peso": 8,
        "padroes": [r"\bdespacho\b"],
    },
    "Petição": {
        "peso": 5,
        "padroes": [r"\bpetic\w+\b"],
    },
}

# Temas auxiliares (não pontuam sozinhos, mas habilitam bônus)
AUX = {
    "QGC": [r"\bquadro geral de credores\b", r"\bq\.?g\.?c\.?\b",
            r"\bquadro de credores\b"],
    "Credores": [r"\bcredor(?:es)?\b"],
    "Perda de Valor": [r"\bperda de valor\b", r"\bperda do valor\b",
                       r"\bperder?\w* o direito\b", r"\bperda do direito\b"],
}

# Bônus por combinações (tabela do enunciado)
BONUS = [
    ({"Homologação", "Rateio / Pagamento"}, 40,
     "Homologação + Rateio/Pagamento"),
    ({"Homologação", "QGC"}, 40,
     "Homologação + QGC"),
    ({"Decisão", "Prazo"}, 15,
     "Decisão + Prazo"),
    ({"Conta Judicial / Saldo", "Saldo"}, 10,
     "Conta Judicial + Saldo"),
    ({"Edital", "Credores"}, 10,
     "Edital + Credores"),
    ({"Credor Silente", "Prazo"}, 15,
     "Credor Silente + Prazo"),
    ({"Credor Silente", "Perda de Valor"}, 15,
     "Credor Silente + Perda de Valor"),
]

JANELA_EVIDENCIA = 80  # caracteres antes/depois do match


def _detectar(texto: str, padroes: list[str]) -> tuple[bool, str | None]:
    for padrao in padroes:
        m = re.search(padrao, texto)
        if m:
            ini = max(0, m.start() - JANELA_EVIDENCIA)
            fim = min(len(texto), m.end() + JANELA_EVIDENCIA)
            return True, texto[ini:fim].strip()
    return False, None


def _classificar_uma(texto: str) -> dict:
    temas_encontrados: list[str] = []
    evidencias: list[str] = []
    score = 0

    for nome, regra in TEMAS.items():
        achou, trecho = _detectar(texto, regra["padroes"])
        if achou:
            temas_encontrados.append(nome)
            score += regra["peso"]
            evidencias.append(f"[{nome}] …{trecho}…")

    # Auxiliares (apenas para combos)
    aux_set: set[str] = set()
    for nome, padroes in AUX.items():
        achou, _ = _detectar(texto, padroes)
        if achou:
            aux_set.add(nome)
    # "Saldo" como auxiliar isolado (já cai dentro de "Conta Judicial / Saldo",
    # mas o bônus precisa do tema "Saldo" puro)
    if re.search(r"\bsaldo\b", texto):
        aux_set.add("Saldo")

    universo = set(temas_encontrados) | aux_set

    bonus_aplicados: list[str] = []
    for combo, valor, descricao in BONUS:
        if combo.issubset(universo):
            score += valor
            bonus_aplicados.append(f"+{valor} ({descricao})")

    return {
        "temas":   temas_encontrados,
        "qtd_temas": len(temas_encontrados),
        "score":   score,
        "bonus_aplicados": bonus_aplicados,
        "evidencias": evidencias,
    }


# Mapeamento de nomes internos -> rótulos finais com ESPAÇO (sem underscore)
COLUNAS_COMUNICACOES = {
    "processo":              "Processo",
    "data_disponibilizacao": "Data Disponibilização",
    "tipo_comunicacao":      "Tipo de Comunicação",
    "tribunal":              "Tribunal",
    "orgao":                 "Órgão",
    "classe":                "Classe",
    "texto_higienizado":     "Texto Higienizado",
    "temas":                 "Temas",
    "qtd_temas":             "Qtd. Temas",
    "score":                 "Score",
    "bonus_aplicados":       "Bônus Aplicados",
    "evidencias":            "Evidências",
    "link":                  "Link",
}

COLUNAS_RESUMO = {
    "processo":              "Processo",
    "qtd_comunicacoes":      "Qtd. Comunicações",
    "score_total":           "Score Total",
    "score_maximo":          "Score Máximo",
    "principais_temas":      "Principais Temas",
    "data_ultima_relevante": "Data da Última Relevante",
    "observacao":            "Observação",
}

COLUNAS_ALERTAS = {
    "processo": "Processo",
    "tipo":     "Tipo",
    "detalhe":  "Detalhe",
}


def classificar_e_exportar(entrada: str = ARQ_LIMPO,
                           saida_xlsx: str = ARQ_SAIDA_XLSX,
                           lista_processos: list[str] | None = None) -> dict:
    p = Path(entrada)
    if not p.exists():
        raise FileNotFoundError(
            f"Arquivo limpo não encontrado: {entrada}. Rode a Fase 2 primeiro.")

    base = json.loads(p.read_text(encoding="utf-8"))
    meta = base.get("meta", {})
    comunicacoes = base.get("comunicacoes", [])

    linhas = []
    for c in comunicacoes:
        cls = _classificar_uma(c["texto_higienizado"])
        linhas.append({
            "processo": c["processo"],
            "data_disponibilizacao": c["data_disponibilizacao"],
            "tipo_comunicacao": c["tipo_comunicacao"],
            "tribunal": c["tribunal"],
            "orgao":    c["orgao"],
            "classe":   c["classe"],
            "texto_higienizado": c["texto_higienizado"][:500],
            "temas":   ", ".join(cls["temas"]),
            "qtd_temas": cls["qtd_temas"],
            "score":   cls["score"],
            "bonus_aplicados": " | ".join(cls["bonus_aplicados"]),
            "evidencias": " || ".join(cls["evidencias"])[:1000],
            "link":    c.get("link", ""),
        })

    df = pd.DataFrame(linhas)

    # Resumo por processo
    if not df.empty:
        resumo = df.groupby("processo").agg(
            qtd_comunicacoes=("score", "count"),
            score_total=("score", "sum"),
            score_maximo=("score", "max"),
            data_ultima_relevante=("data_disponibilizacao", "max"),
        ).reset_index()

        principais = (df[df["temas"] != ""]
                      .groupby("processo")["temas"]
                      .apply(lambda s: ", ".join(
                          sorted(set(", ".join(s).split(", "))))[:300])
                      .reset_index()
                      .rename(columns={"temas": "principais_temas"}))
        resumo = resumo.merge(principais, on="processo", how="left")
        resumo["principais_temas"] = resumo["principais_temas"].fillna("")
        resumo["observacao"] = ""
    else:
        resumo = pd.DataFrame(columns=list(COLUNAS_RESUMO.keys()))

    # Inconsistências
    alertas = []
    consultados = set(lista_processos or [])
    encontrados = set(df["processo"].unique()) if not df.empty else set()
    for p_num in sorted(consultados - encontrados):
        alertas.append({
            "processo": p_num,
            "tipo": "sem_comunicacoes_no_periodo",
            "detalhe": (f"Nenhuma comunicação no DJEN entre "
                        f"{meta.get('data_inicio')} e {meta.get('data_fim')}. "
                        f"Processo pode ser anterior à adesão do tribunal "
                        f"ao DJEN (~2022)."),
        })
    if not df.empty:
        sem_temas = df[df["qtd_temas"] == 0]
        for _, r in sem_temas.iterrows():
            alertas.append({
                "processo": r["processo"],
                "tipo": "comunicacao_sem_tema_classificado",
                "detalhe": (f"Data {r['data_disponibilizacao']} — texto "
                            f"não casou com nenhum padrão."),
            })
    df_alertas = pd.DataFrame(alertas) if alertas else pd.DataFrame(
        columns=list(COLUNAS_ALERTAS.keys()))

    # Ordena por relevância
    if not df.empty:
        df = df.sort_values(["score", "processo", "data_disponibilizacao"],
                            ascending=[False, True, False]).reset_index(drop=True)
    if not resumo.empty:
        resumo = resumo.sort_values(
            "score_total", ascending=False).reset_index(drop=True)

    # Renomeia colunas para o rótulo final (com espaços, acentos)
    df         = df.rename(columns=COLUNAS_COMUNICACOES)
    resumo     = resumo.rename(columns=COLUNAS_RESUMO)
    df_alertas = df_alertas.rename(columns=COLUNAS_ALERTAS)

    Path(saida_xlsx).parent.mkdir(parents=True, exist_ok=True)
    with pd.ExcelWriter(saida_xlsx, engine="openpyxl") as w:
        # Nomes curtos, cabem nas abas (Excel limita a 31 chars,
        # mas tabs estreitos cortam visualmente bem antes)
        df.to_excel(w,         sheet_name="Comunicações", index=False)
        resumo.to_excel(w,     sheet_name="Resumo",       index=False)
        df_alertas.to_excel(w, sheet_name="Alertas",      index=False)

    _formatar_planilha(saida_xlsx)

    print(f"📊 Classificação concluída: {len(df)} linhas | "
          f"{len(resumo)} processos | {len(df_alertas)} alertas")
    print(f"   salvo em {saida_xlsx}")
    return {"linhas": len(df),
            "processos": len(resumo),
            "alertas": len(df_alertas)}


# ---------------------------------------------------------------------------
# Formatação visual
# ---------------------------------------------------------------------------
def _formatar_planilha(caminho: str) -> None:
    from openpyxl import load_workbook
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from openpyxl.formatting.rule import ColorScaleRule
    from openpyxl.utils import get_column_letter

    HEADER_FILL = PatternFill("solid", start_color="1F4E78")
    HEADER_FONT = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    ZEBRA_FILL  = PatternFill("solid", start_color="F2F6FA")
    THIN        = Side(style="thin", color="D9D9D9")
    BORDER      = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
    BODY_FONT   = Font(name="Calibri", size=10)
    WRAP        = Alignment(vertical="top", wrap_text=True)
    CENTER      = Alignment(vertical="center", horizontal="center",
                            wrap_text=True)

    LARGURAS = {
        # Comunicações
        "Processo": 24, "Data Disponibilização": 16,
        "Tipo de Comunicação": 18, "Tribunal": 10, "Órgão": 32,
        "Classe": 28, "Texto Higienizado": 60, "Temas": 32,
        "Qtd. Temas": 11, "Score": 10, "Bônus Aplicados": 32,
        "Evidências": 60, "Link": 36,
        # Resumo
        "Qtd. Comunicações": 16, "Score Total": 13, "Score Máximo": 13,
        "Principais Temas": 42, "Data da Última Relevante": 22,
        "Observação": 26,
        # Alertas
        "Tipo": 32, "Detalhe": 70,
    }

    SCORE_COLS = {"Score", "Score Total", "Score Máximo"}

    wb = load_workbook(caminho)
    for ws in wb.worksheets:
        if ws.max_row < 1:
            continue
        headers = [c.value for c in ws[1]]
        ws.row_dimensions[1].height = 30
        for col_idx, header in enumerate(headers, 1):
            cell = ws.cell(row=1, column=col_idx)
            cell.fill = HEADER_FILL
            cell.font = HEADER_FONT
            cell.alignment = CENTER
            cell.border = BORDER
            ws.column_dimensions[get_column_letter(col_idx)].width = (
                LARGURAS.get(str(header), 18))

        for row_idx in range(2, ws.max_row + 1):
            for col_idx in range(1, ws.max_column + 1):
                cell = ws.cell(row=row_idx, column=col_idx)
                cell.font = BODY_FONT
                cell.alignment = WRAP
                cell.border = BORDER
                if row_idx % 2 == 0:
                    cell.fill = ZEBRA_FILL
            ws.row_dimensions[row_idx].height = 44

        ws.freeze_panes = "A2"
        ws.auto_filter.ref = ws.dimensions

        # Color scale + destaque para colunas de score
        for col_idx, header in enumerate(headers, 1):
            if header in SCORE_COLS:
                letra = get_column_letter(col_idx)
                rng = f"{letra}2:{letra}{ws.max_row}"
                rule = ColorScaleRule(
                    start_type="min",        start_color="FFF5E6",
                    mid_type="percentile",   mid_value=50, mid_color="FFB266",
                    end_type="max",          end_color="C0392B",
                )
                ws.conditional_formatting.add(rng, rule)
                bold = Font(name="Calibri", size=10, bold=True)
                for row_idx in range(2, ws.max_row + 1):
                    c = ws.cell(row=row_idx, column=col_idx)
                    c.alignment = CENTER
                    c.font = bold

    wb.save(caminho)


if __name__ == "__main__":
    classificar_e_exportar()
