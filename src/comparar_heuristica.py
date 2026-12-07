import pandas as pd

from comum import (INSTANCIAS, RESULTADOS, TABELAS, calcular_prioridade, carregar_distancias, carregar_frota)
from heuristica_gulosa import resolver_dia_guloso

TITULO_BACKLOG = "Backlog ao final do dia (vai para o dia seguinte)"
TITULO_ROTAS = "Rotas do dia"


def ler_chegadas(dia: int, arquivo: str) -> pd.DataFrame:
    return pd.read_csv(INSTANCIAS / arquivo).assign(dia_chegada=dia, dias_esperando=0)


def backlog_da_planilha(abas: dict[str, pd.DataFrame], dia: int) -> pd.DataFrame:
    aba = abas[f"Dia {dia}"]
    inicio = aba.index[aba[0] == TITULO_BACKLOG]
    linhas = []
    if len(inicio):
        for i in range(int(inicio[0]) + 2, len(aba)):
            if pd.isna(aba.iat[i, 0]):
                break
            linhas.append({"cliente": str(aba.iat[i, 0]).strip(), "peso_kg": float(aba.iat[i, 1]),
                           "dia_chegada": int(aba.iat[i, 2]), "dias_esperando": int(aba.iat[i, 3])})
    return pd.DataFrame(linhas, columns=["cliente", "peso_kg", "dia_chegada", "dias_esperando"])


def custo_rotas_da_planilha(abas: dict[str, pd.DataFrame], dia: int) -> float:
    aba = abas[f"Dia {dia}"]
    total = 0.0
    for i in range(int(aba.index[aba[0] == TITULO_ROTAS][0]) + 2, len(aba)):
        if pd.isna(aba.iat[i, 0]):
            break
        total += float(aba.iat[i, 7])
    return total


def penalidade_e_viagem_do_bcp(abas: dict[str, pd.DataFrame], dia: int, escore: float) -> tuple[float, float]:
    penalidade = float(sum(calcular_prioridade(int(a) - 1)
                           for a in backlog_da_planilha(abas, dia)["dias_esperando"]))
    viagem = custo_rotas_da_planilha(abas, dia)
    if abs(penalidade + viagem - escore) > 1e-3:
        raise ValueError(f"dia {dia}: {penalidade} + {viagem} difere do escore {escore}")
    return penalidade, viagem


def pendentes_do_bcp(instancias: pd.DataFrame) -> dict[int, pd.DataFrame]:
    abas = pd.read_excel(RESULTADOS / "Resultados_TCC.xlsx", sheet_name=None, header=None)
    pendentes: dict[int, pd.DataFrame] = {}
    for _, inst in instancias.iterrows():
        dia = int(inst["dia"])
        partes = []
        if dia > 1:
            anterior, usados = pendentes[dia - 1], set()
            for _, b in backlog_da_planilha(abas, dia - 1).iterrows():
                cand = anterior[(anterior["cliente"] == b["cliente"])
                                & (anterior["peso_kg"].astype(float) == b["peso_kg"])
                                & (anterior["dia_chegada"] == b["dia_chegada"])
                                & ~anterior.index.isin(usados)]
                if cand.empty:
                    raise ValueError(f"pedido adiado do dia {dia - 1} nao encontrado: {b.to_dict()}")
                usados.add(cand.index[0])
                partes.append(anterior.loc[[cand.index[0]]].assign(dias_esperando=b["dias_esperando"]))
        partes.append(ler_chegadas(dia, inst["arquivo"]))
        df = pd.concat(partes, ignore_index=True)
        df["prioridade"] = df["dias_esperando"].apply(calcular_prioridade)
        pendentes[dia] = df
    return pendentes


def comparar_mesmas_instancias(instancias, frota, dist) -> pd.DataFrame:
    bcp = pd.read_csv(RESULTADOS / "resumo_execucao.csv").set_index("dia")
    abas = pd.read_excel(RESULTADOS / "Resultados_TCC.xlsx", sheet_name=None, header=None)
    linhas = []
    for dia, df in pendentes_do_bcp(instancias).items():
        b = bcp.loc[dia]
        if len(df) != int(b["pedidos_pendentes_totais"]):
            raise ValueError(f"dia {dia}: {len(df)} pendentes reconstruidos, BCP teve "
                             f"{int(b['pedidos_pendentes_totais'])}")
        g = resolver_dia_guloso(df, frota, dist)
        z_bcp, lb = round(float(b["valor_objetivo"])), float(b["lower_bound_final"])
        pen_bcp, via_bcp = penalidade_e_viagem_do_bcp(abas, dia, z_bcp)
        linhas.append({
            "dia": dia, "categoria_chegada": b["categoria_chegada"], "pendentes": len(df),
            "atendidos_bapcod": int(b["pedidos_atendidos"]), "atendidos_guloso": g.pedidos_atendidos,
            "penalidade_bapcod": pen_bcp, "custo_rotas_bapcod": via_bcp, "objetivo_bapcod": float(z_bcp),
            "limite_inferior_bapcod": round(lb, 1),
            "penalidade_guloso": g.penalidade, "custo_rotas_guloso": g.custo_rotas,
            "objetivo_guloso": g.valor_objetivo,
            "desvio_guloso_vs_bapcod_pct": round((g.valor_objetivo - z_bcp) / z_bcp * 100.0, 2),
            "desvio_viagem_guloso_vs_bapcod_pct": round((g.custo_rotas - via_bcp) / via_bcp * 100.0, 2),
            "reducao_viagem_bapcod_vs_guloso_pct": round((g.custo_rotas - via_bcp) / g.custo_rotas * 100.0, 2),
            "gap_guloso_vs_limite_inferior_pct": round((g.valor_objetivo - lb) / g.valor_objetivo * 100.0, 2),
            "tempo_guloso_s": round(g.tempo_s, 4),
        })
    return pd.DataFrame(linhas)


def simular_com_heuristica(instancias, frota, dist) -> pd.DataFrame:
    backlog, linhas = pd.DataFrame(), []
    for _, inst in instancias.iterrows():
        dia = int(inst["dia"])
        novos = ler_chegadas(dia, inst["arquivo"])
        pend = pd.concat([backlog, novos], ignore_index=True) if not backlog.empty else novos
        pend["prioridade"] = pend["dias_esperando"].apply(calcular_prioridade)
        g = resolver_dia_guloso(pend, frota, dist)
        backlog = pend[~pend.index.isin(g.indices_atendidos)].copy()
        backlog["dias_esperando"] += 1
        backlog = backlog.reset_index(drop=True)
        linhas.append({
            "dia": dia, "categoria_chegada": inst["categoria_chegada"], "pendentes": len(pend),
            "atendidos": g.pedidos_atendidos, "tamanho_backlog_final": len(backlog),
            "idade_maxima_backlog_final": int(backlog["dias_esperando"].max()) if len(backlog) else 0,
            "objetivo": g.valor_objetivo,
        })
    return pd.DataFrame(linhas)


def milhar(v: float) -> str:
    return f"{v:,.0f}".replace(",", r"\,")


def tabela_mesmas_instancias(df_a: pd.DataFrame, df_bcp: pd.DataFrame) -> str:
    bcp = df_bcp.set_index("dia")
    linhas = [
        r"\begin{table}[htbp]", r"\centering",
        r"\caption{Comparação entre o \textit{branch-cut-and-price} (BCP) e a heurística gulosa nas mesmas instâncias diárias}",
        r"\label{tab:heuristica}", r"\resizebox{\textwidth}{!}{%",
        r"\begin{tabular}{@{}rrrrrrrrrrr@{}}", r"\toprule",
        r" & & \multicolumn{2}{c}{\textbf{Atendidos}} & \multicolumn{2}{c}{\textbf{Penalização}} & "
        r"\multicolumn{2}{c}{\textbf{Viagem (min)}} & \multicolumn{2}{c}{\textbf{Escore $z$}} & \\",
        r"\cmidrule(lr){3-4}\cmidrule(lr){5-6}\cmidrule(lr){7-8}\cmidrule(lr){9-10}",
        r"\textbf{Dia} & \textbf{Pend.} & \textbf{BCP} & \textbf{Gul.} & \textbf{BCP} & \textbf{Gul.} & "
        r"\textbf{BCP} & \textbf{Gul.} & \textbf{BCP} & \textbf{Gul.} & \textbf{\shortstack{Desvio\\de $z$ (\%)}} \\",
        r"\midrule",
    ]
    sem_prova = []
    for _, r in df_a.iterrows():
        d = int(r["dia"])
        marca = ""
        if float(bcp.loc[d, "gap_otimalidade_pct"]) >= 0.01:  # parou no limite de tempo
            marca = "$^{a}$"
            sem_prova.append(str(d))
        desvio = f"{r['desvio_guloso_vs_bapcod_pct']:.1f}".replace(".", "{,}")
        linhas.append(
            f"{d} & {int(r['pendentes'])} & {int(r['atendidos_bapcod'])} & {int(r['atendidos_guloso'])} & "
            f"{milhar(r['penalidade_bapcod'])} & {milhar(r['penalidade_guloso'])} & "
            f"{milhar(r['custo_rotas_bapcod'])} & {milhar(r['custo_rotas_guloso'])} & "
            f"{milhar(r['objetivo_bapcod'])}{marca} & {milhar(r['objetivo_guloso'])} & {desvio} \\\\")
    notas = [r"Penalização: soma das prioridades dos pedidos não atendidos. Viagem: tempo total de viagem das rotas. "
             r"Escore: $z = $ penalização $+\ \alpha \cdot$ viagem, com $\alpha = 1$ (equação~\eqref{eq:obj_compacta}). "
             r"Desvio de $z$: $(z_{\text{gul.}} - z_{\text{BCP}})/z_{\text{BCP}}$."]
    if sem_prova:
        notas.insert(0, rf"$^{{a}}$ Dia {', '.join(sem_prova)}: o BaPCod atingiu o limite de 30 minutos sem "
                        r"comprovar a otimalidade; o valor de $z$ BCP é a melhor solução viável encontrada "
                        r"(incumbente), e não um ótimo comprovado (Seção~\ref{sec:eficiencia_computacional}).")
    linhas += [r"\bottomrule", r"\end{tabular}%", r"}", r"\par\vspace{4pt}",
               r"\begin{minipage}{\textwidth}\footnotesize", r" \\ ".join(notas), r"\end{minipage}",
               r"\end{table}"]
    return "\n".join(linhas)


def tabela_simulacao(df_b: pd.DataFrame, df_bcp: pd.DataFrame) -> str:
    sim, bcp = df_b.set_index("dia"), df_bcp.set_index("dia")
    linhas = [
        r"\begin{table}[!ht]", r"\centering",
        r"\caption{Simulações independentes de 15 dias conduzidas pelo \textit{branch-cut-and-price} (BCP) e pela heurística gulosa}",
        r"\label{tab:heuristica_simulacao}",
        r"\begin{tabular}{@{}rrrrrrrrr@{}}", r"\toprule",
        r" & \multicolumn{2}{c}{\textbf{Pendentes}} & \multicolumn{2}{c}{\textbf{Atendidos}} & "
        r"\multicolumn{2}{c}{\textbf{\shortstack{Adiados\\ao final}}} & "
        r"\multicolumn{2}{c}{\textbf{\shortstack{Idade\\máxima}}} \\",
        r"\cmidrule(lr){2-3}\cmidrule(lr){4-5}\cmidrule(lr){6-7}\cmidrule(lr){8-9}",
        r"\textbf{Dia} & \textbf{BCP} & \textbf{Gul.} & \textbf{BCP} & \textbf{Gul.} & "
        r"\textbf{BCP} & \textbf{Gul.} & \textbf{BCP} & \textbf{Gul.} \\",
        r"\midrule",
    ]
    for d in bcp.index:
        linhas.append(
            f"{d} & {int(bcp.loc[d, 'pedidos_pendentes_totais'])} & {int(sim.loc[d, 'pendentes'])} & "
            f"{int(bcp.loc[d, 'pedidos_atendidos'])} & {int(sim.loc[d, 'atendidos'])} & "
            f"{int(bcp.loc[d, 'tamanho_backlog_final'])} & {int(sim.loc[d, 'tamanho_backlog_final'])} & "
            f"{int(bcp.loc[d, 'idade_maxima_backlog_final'])} & {int(sim.loc[d, 'idade_maxima_backlog_final'])} \\\\")
    linhas += [
        r"\midrule",
        f"Total & -- & -- & {int(bcp['pedidos_atendidos'].sum())} & {int(sim['atendidos'].sum())} & "
        f"{int(bcp['tamanho_backlog_final'].sum())} & {int(sim['tamanho_backlog_final'].sum())} & -- & -- \\\\",
        f"Máximo & -- & -- & -- & -- & "
        f"{int(bcp['tamanho_backlog_final'].max())} & {int(sim['tamanho_backlog_final'].max())} & "
        f"{int(bcp['idade_maxima_backlog_final'].max())} & {int(sim['idade_maxima_backlog_final'].max())} \\\\",
        r"\bottomrule", r"\end{tabular}",
        r"\par\vspace{4pt}", r"\begin{minipage}{\textwidth}\footnotesize",
        r"Cada método conduz a sua própria simulação, de modo que os conjuntos de pedidos pendentes de um mesmo dia "
        r"não são, em geral, iguais. Total de adiados: soma, ao longo dos 15 dias, do número de pedidos adiados ao "
        r"final de cada dia (pedidos-dia). Idade máxima: igual a zero quando não há pedidos adiados (equação~\eqref{eq:idade_maxima}).",
        r"\end{minipage}", r"\end{table}",
    ]
    return "\n".join(linhas)


def main() -> None:
    instancias = pd.read_csv(INSTANCIAS / "resumo_instancias.csv").sort_values("dia")
    frota, dist = carregar_frota(), carregar_distancias()
    df_a = comparar_mesmas_instancias(instancias, frota, dist)
    df_b = simular_com_heuristica(instancias, frota, dist)
    df_a.to_csv(RESULTADOS / "comparacao_heuristica_mesmas_instancias.csv", index=False)
    df_b.to_csv(RESULTADOS / "simulacao_heuristica.csv", index=False)
    df_bcp = pd.read_csv(RESULTADOS / "resumo_execucao.csv")
    TABELAS.mkdir(exist_ok=True)
    (TABELAS / "tabela_heuristica.tex").write_text(tabela_mesmas_instancias(df_a, df_bcp), encoding="utf-8")
    (TABELAS / "tabela_heuristica_simulacao.tex").write_text(tabela_simulacao(df_b, df_bcp), encoding="utf-8")
    pd.set_option("display.width", 200)
    print(df_a.to_string(index=False))
    print()
    print(df_b.to_string(index=False))


if __name__ == "__main__":
    main()
