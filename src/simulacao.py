import sys

import pandas as pd

from comum import (INSTANCIAS, RESULTADOS, calcular_prioridade, capacidade_diaria_frota_kg,
                   carregar_distancias, carregar_frota)
from modelo_ctop import ResultadoDia, resolver_dia


TEMPO_LIMITE_S = 1800.0

COLUNAS_ROTAS = ["Motorista", "Turno", "Capacidade do Caminhao (kg)", "Carga Utilizada (kg)",
                 "Ocupacao (%)", "Duracao (min)", "Numero de Paradas", "Custo da Rota",
                 "Sequencia da Rota"]
COLUNAS_BACKLOG = ["Nome do Cliente", "Peso Total Pedido (kg)", "Dia de Chegada",
                   "Dias Esperando", "Prioridade Atual"]


def tabela_rotas(res: ResultadoDia) -> pd.DataFrame:
    return pd.DataFrame(
        [[r.caminhao, r.turno, r.capacidade_kg, round(r.carga_kg, 1), round(r.ocupacao_pct, 1),
          round(r.duracao_min, 1), r.paradas, round(r.custo, 2), r.sequencia] for r in res.rotas],
        columns=COLUNAS_ROTAS)


def tabela_backlog(backlog: pd.DataFrame) -> pd.DataFrame:
    if backlog.empty:
        return pd.DataFrame(columns=COLUNAS_BACKLOG)
    df = backlog[["cliente", "peso_kg", "dia_chegada", "dias_esperando", "prioridade"]].copy()
    df.columns = COLUNAS_BACKLOG
    return df.sort_values("Dias Esperando", ascending=False)


def tabela_resumo(res: ResultadoDia, categoria: str, novos: int, vindos_backlog: int,
                  atend_novos: int, atend_backlog: int, idade_max: int, backlog_final: int) -> pd.DataFrame:
    def nd(v, casas=2):
        return round(v, casas) if pd.notna(v) else "N/D"

    pct = 100.0 * res.pedidos_atendidos / res.pedidos_totais if res.pedidos_totais else 0.0
    pct_peso = 100.0 * res.peso_entregue_kg / res.peso_pendente_kg if res.peso_pendente_kg else 0.0
    linhas = [
        ("Categoria da chegada do dia", categoria),
        ("Solucao encontrada", "Sim" if res.solucao_encontrada else "Nao"),
        ("Mensagem do solver", res.mensagem),
        ("Pedidos novos chegados hoje", novos),
        ("Pedidos vindos do backlog (dias anteriores)", vindos_backlog),
        ("Pedidos pendentes totais (novos + backlog)", res.pedidos_totais),
        ("Pedidos atendidos (total)", res.pedidos_atendidos),
        ("  dos quais: novos de hoje", atend_novos),
        ("  dos quais: vindos do backlog", atend_backlog),
        ("Pedidos nao atendidos (vao para o backlog de amanha)", res.pedidos_totais - res.pedidos_atendidos),
        ("Percentual de pedidos atendidos (%)", round(pct, 1)),
        ("Peso total pendente (kg)", round(res.peso_pendente_kg, 1)),
        ("Peso total entregue (kg)", round(res.peso_entregue_kg, 1)),
        ("Percentual do peso entregue (%)", round(pct_peso, 1)),
        ("Tamanho do backlog ao final do dia", backlog_final),
        ("Idade maxima no backlog ao final do dia (dias esperando)", idade_max),
        ("Turnos utilizados", len(res.rotas)),
        ("Turnos disponiveis", res.turnos_disponiveis),
        ("Valor da funcao objetivo", nd(res.valor_objetivo)),
        ("Limite inferior (dual bound) na raiz", nd(res.limite_inferior_raiz)),
        ("Limite inferior (dual bound) final", nd(res.limite_inferior)),
        ("Gap de otimalidade (%)", nd(res.gap_pct, 3)),
        ("Numero de nos de branch-and-bound", res.nos_bb),
        ("Tempo de resolucao do solver (s)", nd(res.tempo_solver_s)),
        ("Tempo total de execucao em Python (s)", round(res.tempo_total_s, 2)),
    ]
    return pd.DataFrame(linhas, columns=["Parametro", "Valor"])


def ajustar_colunas(aba, *tabelas: pd.DataFrame) -> None:
    larguras: dict[int, int] = {}
    for df in tabelas:
        for i, col in enumerate(df.columns):
            maior = max([len(str(col))] + [len(str(v)) for v in df[col]])
            larguras[i] = max(larguras.get(i, 0), min(maior + 2, 60))
    for i, largura in larguras.items():
        letra = chr(ord("A") + i) if i < 26 else "A" + chr(ord("A") + i - 26)
        aba.column_dimensions[letra].width = largura


def executar(dias: list[int] | None = None, verbose: bool = False) -> pd.DataFrame:
    instancias = pd.read_csv(INSTANCIAS / "resumo_instancias.csv").sort_values("dia")
    if dias is not None:
        instancias = instancias[instancias["dia"].isin(dias)]
    frota, dist = carregar_frota(), carregar_distancias()
    RESULTADOS.mkdir(parents=True, exist_ok=True)

    backlog = pd.DataFrame()
    resumo = []
    with pd.ExcelWriter(RESULTADOS / "Resultados_TCC.xlsx", engine="openpyxl") as writer:
        for _, inst in instancias.iterrows():
            dia, categoria = int(inst["dia"]), inst["categoria_chegada"]
            novos = pd.read_csv(INSTANCIAS / inst["arquivo"]).assign(dias_esperando=0, dia_chegada=dia)
            vindos_backlog = len(backlog)
            pendentes = pd.concat([backlog, novos], ignore_index=True) if not backlog.empty else novos
            pendentes["prioridade"] = pendentes["dias_esperando"].apply(calcular_prioridade)

            print(f"Dia {dia} ({categoria}): {len(novos)} novos + {vindos_backlog} adiados", flush=True)
            res = resolver_dia(dia, pendentes, frota, dist, TEMPO_LIMITE_S, verbose)

            atendido = pendentes.index.isin(res.indices_atendidos)
            atend_novos = int((pendentes[atendido]["dia_chegada"] == dia).sum())
            backlog = pendentes[~atendido].copy()
            backlog["dias_esperando"] += 1
            backlog["prioridade"] = backlog["dias_esperando"].apply(calcular_prioridade)
            backlog = backlog.reset_index(drop=True)
            idade_max = int(backlog["dias_esperando"].max()) if not backlog.empty else 0

            print(f"  {res.pedidos_atendidos}/{res.pedidos_totais} atendidos em {res.tempo_total_s:.1f}s; "
                  f"{len(backlog)} adiados", flush=True)

            aba = f"Dia {dia}"
            df_resumo = tabela_resumo(res, categoria, len(novos), vindos_backlog, atend_novos,
                                      res.pedidos_atendidos - atend_novos, idade_max, len(backlog))
            df_rotas, df_backlog = tabela_rotas(res), tabela_backlog(backlog)
            df_resumo.to_excel(writer, sheet_name=aba, index=False)
            linha = len(df_resumo) + 3
            pd.DataFrame([["Rotas do dia"]]).to_excel(writer, sheet_name=aba, index=False,
                                                      header=False, startrow=linha - 1)
            df_rotas.to_excel(writer, sheet_name=aba, index=False, startrow=linha)
            linha += len(df_rotas) + 3
            pd.DataFrame([["Backlog ao final do dia (vai para o dia seguinte)"]]).to_excel(
                writer, sheet_name=aba, index=False, header=False, startrow=linha - 1)
            df_backlog.to_excel(writer, sheet_name=aba, index=False, startrow=linha)
            ajustar_colunas(writer.sheets[aba], df_resumo, df_rotas)

            resumo.append({
                "dia": dia, "categoria_chegada": categoria,
                "pedidos_novos": len(novos), "pedidos_do_backlog": vindos_backlog,
                "pedidos_pendentes_totais": res.pedidos_totais,
                "pedidos_atendidos": res.pedidos_atendidos,
                "pedidos_atendidos_novos": atend_novos,
                "pedidos_atendidos_backlog": res.pedidos_atendidos - atend_novos,
                "pct_atendimento": round(100.0 * res.pedidos_atendidos / res.pedidos_totais, 1),
                "peso_pendente_kg": round(res.peso_pendente_kg, 1),
                "peso_entregue_kg": round(res.peso_entregue_kg, 1),
                "tamanho_backlog_final": len(backlog), "idade_maxima_backlog_final": idade_max,
                "turnos_utilizados": len(res.rotas), "turnos_disponiveis": res.turnos_disponiveis,
                "valor_objetivo": res.valor_objetivo, "lower_bound_final": res.limite_inferior,
                "gap_otimalidade_pct": res.gap_pct, "num_nos_bb": res.nos_bb,
                "tempo_solver_s": res.tempo_solver_s, "tempo_limite_s": TEMPO_LIMITE_S,
            })

        df_resumo_geral = pd.DataFrame(resumo)
        df_resumo_geral.to_excel(writer, sheet_name="Resumo Geral", index=False)
        ajustar_colunas(writer.sheets["Resumo Geral"], df_resumo_geral)
        tabela_backlog(backlog).to_excel(writer, sheet_name="Backlog Final", index=False)

    df_resumo_geral.to_csv(RESULTADOS / "resumo_execucao.csv", index=False)
    tabela_backlog(backlog).to_csv(RESULTADOS / "backlog_final.csv", index=False)
    print(f"Capacidade diaria da frota: {capacidade_diaria_frota_kg(frota):,.0f} kg")
    print(f"Pedidos pendentes ao final: {len(backlog)}")
    return df_resumo_geral


if __name__ == "__main__":
    executar([int(x) for x in sys.argv[1].split(",")] if len(sys.argv) > 1 else None)
