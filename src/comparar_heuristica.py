import pandas as pd

from comum import (INSTANCIAS, RESULTADOS, TABELAS, calcular_prioridade, carregar_distancias, carregar_frota)
from heuristica_gulosa import resolver_dia_guloso

TITULO_BACKLOG = "Backlog ao final do dia (vai para o dia seguinte)"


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
    linhas = []
    for dia, df in pendentes_do_bcp(instancias).items():
        b = bcp.loc[dia]
        if len(df) != int(b["pedidos_pendentes_totais"]):
            raise ValueError(f"dia {dia}: {len(df)} pendentes reconstruidos, BCP teve "
                             f"{int(b['pedidos_pendentes_totais'])}")
        g = resolver_dia_guloso(df, frota, dist)
        z_bcp, lb = float(b["valor_objetivo"]), float(b["lower_bound_final"])
        linhas.append({
            "dia": dia, "categoria_chegada": b["categoria_chegada"], "pendentes": len(df),
            "atendidos_bapcod": int(b["pedidos_atendidos"]), "atendidos_guloso": g.pedidos_atendidos,
            "objetivo_bapcod": round(z_bcp, 1), "limite_inferior_bapcod": round(lb, 1),
            "objetivo_guloso": g.valor_objetivo, "penalidade_guloso": g.penalidade,
            "custo_rotas_guloso": g.custo_rotas,
            "desvio_guloso_vs_bapcod_pct": round((g.valor_objetivo - z_bcp) / z_bcp * 100.0, 2),
            "gap_guloso_vs_limite_inferior_pct": round((g.valor_objetivo - lb) / g.valor_objetivo * 100.0, 2),
            "tempo_guloso_s": round(g.tempo_s, 3),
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


def tabela_latex(df_a: pd.DataFrame, df_b: pd.DataFrame, df_bcp: pd.DataFrame) -> str:
    sim, bcp = df_b.set_index("dia"), df_bcp.set_index("dia")
    milhar = lambda v: f"{v:,.0f}".replace(",", r"\,")
    linhas = [
        r"\begin{table}[H]", r"\centering",
        r"\caption{Comparação entre o \textit{branch-cut-and-price} (BCP) e a heurística gulosa}",
        r"\label{tab:heuristica}", r"\resizebox{\textwidth}{!}{%",
        r"\begin{tabular}{@{}rrrrrrrrrrr@{}}", r"\toprule",
        r" & & \multicolumn{5}{c}{\textbf{Mesmas instâncias}} & \multicolumn{4}{c}{\textbf{Simulação completa}} \\",
        r"\cmidrule(lr){3-7}\cmidrule(lr){8-11}",
        r"\textbf{Dia} & \textbf{Pend.} & \textbf{Atend.\ BCP} & \textbf{Atend.\ gul.} & "
        r"\textbf{$z$ BCP} & \textbf{$z$ gul.} & \textbf{Desvio (\%)} & "
        r"\textbf{Adiados BCP} & \textbf{Adiados gul.} & \textbf{Idade BCP} & \textbf{Idade gul.} \\",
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
            f"{milhar(r['objetivo_bapcod'])}{marca} & {milhar(r['objetivo_guloso'])} & {desvio} & "
            f"{int(bcp.loc[d, 'tamanho_backlog_final'])} & {int(sim.loc[d, 'tamanho_backlog_final'])} & "
            f"{int(bcp.loc[d, 'idade_maxima_backlog_final'])} & {int(sim.loc[d, 'idade_maxima_backlog_final'])} \\\\")
    notas = [r"Idade: idade máxima dos pedidos adiados ao final do dia, igual a zero quando não há pedidos adiados."]
    if sem_prova:
        notas.insert(0, rf"$^{{a}}$ Dia {', '.join(sem_prova)}: o BaPCod atingiu o limite de 30 minutos sem "
                        r"comprovar a otimalidade; o valor de $z$ BCP é a melhor solução viável encontrada "
                        r"(incumbente), e não um ótimo comprovado (Seção~\ref{sec:eficiencia_computacional}).")
    linhas += [r"\bottomrule", r"\end{tabular}%", r"}", r"\par\vspace{4pt}",
               r"\begin{minipage}{\textwidth}\footnotesize", r" \\ ".join(notas), r"\end{minipage}",
               r"\end{table}"]
    return "\n".join(linhas)


def main() -> None:
    instancias = pd.read_csv(INSTANCIAS / "resumo_instancias.csv").sort_values("dia")
    frota, dist = carregar_frota(), carregar_distancias()
    df_a = comparar_mesmas_instancias(instancias, frota, dist)
    df_b = simular_com_heuristica(instancias, frota, dist)
    df_a.to_csv(RESULTADOS / "comparacao_heuristica_mesmas_instancias.csv", index=False)
    df_b.to_csv(RESULTADOS / "simulacao_heuristica.csv", index=False)
    TABELAS.mkdir(exist_ok=True)
    (TABELAS / "tabela_heuristica.tex").write_text(
        tabela_latex(df_a, df_b, pd.read_csv(RESULTADOS / "resumo_execucao.csv")), encoding="utf-8")
    pd.set_option("display.width", 200)
    print(df_a.to_string(index=False))
    print()
    print(df_b.to_string(index=False))


if __name__ == "__main__":
    main()
