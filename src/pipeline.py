"""
Orquestrador do pipeline. Uso:

    python -m src.pipeline                       # roda tudo (TODO histórico, padrão)
    python -m src.pipeline --skip-extracao       # só re-higieniza/re-classifica
    python -m src.pipeline --com-filtro-data --inicio 2024-01-01 --fim 2025-01-01
    python -m src.pipeline --verbose             # mostra URL de cada request
    python -m src.pipeline --diagnostico         # testa variações de parâmetros
"""
from __future__ import annotations
import argparse
from datetime import date

from src.config import (
    ARQ_PROCESSOS, DATA_INICIO_PADRAO, DATA_FIM_PADRAO,
)
from src.fase1_extracao import extrair, diagnostico, _ler_processos
from src.fase2_higienizacao import higienizar
from src.fase3_classificacao import classificar_e_exportar


def _parse_data(s: str | None, padrao: date) -> date:
    if not s:
        return padrao
    try:
        return date.fromisoformat(s)
    except ValueError:
        print(f"!! data inválida '{s}', usando padrão {padrao}")
        return padrao


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--skip-extracao", action="store_true",
                    help="Pula a Fase 1 (usa data/raw existente)")
    ap.add_argument("--inicio", type=str, default=None,
                    help="Data inicial YYYY-MM-DD (só com --com-filtro-data)")
    ap.add_argument("--fim", type=str, default=None,
                    help="Data final YYYY-MM-DD (só com --com-filtro-data)")
    ap.add_argument("--com-filtro-data", action="store_true",
                    help="Restringe a um período (padrão é buscar TODO o histórico)")
    ap.add_argument("--verbose", action="store_true",
                    help="Loga a URL completa de cada request")
    ap.add_argument("--diagnostico", action="store_true",
                    help="Testa variações de parâmetros no 1º processo da lista e sai")
    ap.add_argument("--processos", type=str, default=ARQ_PROCESSOS,
                    help=f"Caminho da lista de processos (padrão {ARQ_PROCESSOS})")
    args = ap.parse_args()

    dt_ini = _parse_data(args.inicio, DATA_INICIO_PADRAO)
    dt_fim = _parse_data(args.fim,    DATA_FIM_PADRAO)
    lista  = _ler_processos(args.processos)

    if args.diagnostico:
        if not lista:
            print("Lista vazia.")
            return
        diagnostico(lista[0], dt_ini, dt_fim)
        return

    sem_filtro = not args.com_filtro_data
    print(f"\n=== Pipeline DJEN/CNJ | {len(lista)} processos ===\n")

    if not args.skip_extracao:
        res = extrair(
            processos=lista, dt_ini=dt_ini, dt_fim=dt_fim,
            verbose=args.verbose, sem_filtro_data=sem_filtro,
        )
        if res.get("bloqueio_geo"):
            print("Pipeline interrompido por geo-bloqueio.")
            return
    else:
        print("⏭  pulando Fase 1 (--skip-extracao)\n")

    higienizar()
    classificar_e_exportar(lista_processos=lista)
    print("\n✅ Pipeline concluído. Confira output/comunicacoes_pje_classificadas.xlsx\n")


if __name__ == "__main__":
    main()
