import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import pandas as pd

from comum import FIGURAS, RESULTADOS, TABELAS

CORES = {"real": "#8878C3", "leve": "#5DC4BC", "normal": "#F3BC64", "sobrecarga": "#F36C6C"}


def salvar(fig, nome: str) -> None:
    fig.tight_layout()
    fig.savefig(FIGURAS / nome, dpi=200, bbox_inches="tight")
    plt.close(fig)


def legenda_abaixo(ax, *eixos, ncol=2) -> None:
    linhas, rotulos = [], []
    for e in (ax, *eixos):
        l, r = e.get_legend_handles_labels()
        linhas += l
        rotulos += r
    ax.legend(linhas, rotulos, loc="upper center", bbox_to_anchor=(0.5, -0.15), ncol=ncol)


def grafico_atendimento(df: pd.DataFrame) -> None:
    fig, ax = plt.subplots(figsize=(8, 4.2))
    ax.bar(df["dia"].astype(str), df["pct_atendimento"],
           color=[CORES.get(c, "#999999") for c in df["categoria_chegada"]])
    ax.set(xlabel="Dia", ylabel="Pedidos pendentes atendidos (%)", ylim=(0, 105),
           title="Percentual de pedidos pendentes atendidos por dia (novos + adiados)")
    ax.yaxis.set_major_formatter(mticker.PercentFormatter())
    for i, v in enumerate(df["pct_atendimento"]):
        ax.text(i, v + 1.5, f"{v:.0f}%", ha="center", fontsize=8)
    ax.legend([plt.Rectangle((0, 0), 1, 1, color=c) for c in CORES.values()], CORES.keys(),
              title="Chegada do dia", loc="upper center", bbox_to_anchor=(0.5, -0.15), ncol=4)
    salvar(fig, "grafico_atendimento.png")


def grafico_peso(df: pd.DataFrame) -> None:
    fig, ax = plt.subplots(figsize=(8, 4.2))
    x = range(len(df))
    ax.bar([i - 0.2 for i in x], df["peso_pendente_kg"] / 1000, width=0.4,
           label="Peso pendente (t)", color="#B0B0B0")
    ax.bar([i + 0.2 for i in x], df["peso_entregue_kg"] / 1000, width=0.4,
           label="Peso entregue (t)", color="#2071C1")
    ax.set_xticks(list(x), df["dia"].astype(str))
    ax.set(xlabel="Dia", ylabel="Peso (toneladas)", title="Peso pendente vs. peso entregue por dia")
    legenda_abaixo(ax)
    salvar(fig, "grafico_peso.png")


def grafico_tempo_gap(df: pd.DataFrame) -> None:
    gap = df["gap_otimalidade_pct"].where(df["gap_otimalidade_pct"] >= 1e-4, 0.0)
    fig, ax1 = plt.subplots(figsize=(8, 4.2))
    ax1.bar(df["dia"].astype(str), df["tempo_solver_s"], color="#8878C3", alpha=0.85,
            label="Tempo de resolução (s)")
    ax1.set(xlabel="Dia", ylabel="Tempo de resolução (s)",
            title="Tempo de resolução e lacuna de otimalidade por dia")
    ax2 = ax1.twinx()
    ax2.plot(df["dia"].astype(str), gap, color="#D33131", marker="o", label="Lacuna de otimalidade (%)")
    ax2.set(ylabel="Lacuna de otimalidade (%)", ylim=(-0.5, max(1.0, gap.max() * 1.2)))
    legenda_abaixo(ax1, ax2)
    salvar(fig, "grafico_tempo_gap.png")


def grafico_backlog(df: pd.DataFrame) -> None:
    fig, ax1 = plt.subplots(figsize=(8, 4.2))
    ax1.bar(df["dia"].astype(str), df["tamanho_backlog_final"], color="#F36C6C", alpha=0.85,
            label="Pedidos adiados ao final do dia")
    ax1.set(xlabel="Dia", ylabel="Pedidos adiados", ylim=(0, max(df["tamanho_backlog_final"].max(), 1) * 1.15),
            title="Evolução dos pedidos adiados ao longo da simulação")
    ax2 = ax1.twinx()
    ax2.plot(df["dia"].astype(str), df["idade_maxima_backlog_final"], color="#2071C1", marker="o",
             label="Idade máxima dos pedidos adiados (dias)")
    ax2.set(ylabel="Idade máxima dos pedidos adiados (dias)",
            ylim=(-0.1, df["idade_maxima_backlog_final"].max() + 0.5))
    ax2.yaxis.set_major_locator(mticker.MaxNLocator(integer=True))
    legenda_abaixo(ax1, ax2)
    salvar(fig, "grafico_backlog.png")


STATUS_SOLUCIONADOR = {
    "The solution found is optimal.": "Ótimo",
    "The solution is feasible and better than the cut-off value.": "Viável (limite de tempo)",
}


def tabela_limites(df: pd.DataFrame) -> str:
    """Limites primal e dual, lacuna, nos, tempo e status informados pelo solucionador."""
    abas = pd.read_excel(RESULTADOS / "Resultados_TCC.xlsx", sheet_name=None, header=None)
    indicador = lambda aba, nome: aba.loc[aba[0] == nome, 1].iloc[0]
    milhar = lambda v: f"{v:,.0f}".replace(",", r"\,")
    linhas = [r"\begin{table}[htbp]", r"\centering",
              r"\caption{Limites primal e dual informados pelo solucionador em cada dia}",
              r"\label{tab:limites}", r"\begin{tabular}{@{}rrrrrrrl@{}}", r"\toprule",
              r"\textbf{Dia} & \textbf{\shortstack{Primal\\$\bar z$}} & \textbf{\shortstack{Dual\\na raiz}} & "
              r"\textbf{\shortstack{Dual\\final $\underline{z}$}} & \textbf{\shortstack{Lacuna\\(\%)}} & \textbf{Nós} & "
              r"\textbf{\shortstack{Tempo\\(s)}} & \textbf{\shortstack[l]{Status\\informado}} \\", r"\midrule"]
    for _, r in df.iterrows():
        aba = abas[f"Dia {int(r['dia'])}"]
        raiz = float(indicador(aba, "Limite inferior (dual bound) na raiz"))
        mensagem = str(indicador(aba, "Mensagem do solver")).split(" [")[0].strip()
        linhas.append(
            f"{int(r['dia'])} & {milhar(r['valor_objetivo'])} & {milhar(raiz)} & "
            f"{milhar(r['lower_bound_final'])} & {r['gap_otimalidade_pct']:.2f} & "
            f"{milhar(r['num_nos_bb'])} & {r['tempo_solver_s']:.1f} & {STATUS_SOLUCIONADOR[mensagem]} \\\\"
            .replace(".", "{,}"))
    linhas += [r"\bottomrule", r"\end{tabular}", r"\par\vspace{4pt}", r"\begin{minipage}{\textwidth}\footnotesize",
               r"Valores na convenção de minimização da equação~\eqref{eq:obj_mestre}, arredondados para inteiros "
               r"(o escore de toda solução é inteiro). Lacuna: $(\bar z - \underline{z})/\bar z$, calculada com os valores "
               r"não arredondados. Status: mensagem final do solucionador (``The solution found is optimal'' ou "
               r"``The solution is feasible and better than the cut-off value'').",
               r"\end{minipage}", r"\end{table}"]
    return "\n".join(linhas)


def tabela_resumo(df: pd.DataFrame) -> str:
    virgula = lambda v, casas: f"{v:.{casas}f}".replace(".", "{,}")
    linhas = [r"\begin{table}[htbp]", r"\centering",
              r"\caption{Resumo da simulação de múltiplos dias, dia a dia}",
              r"\label{tab:resumo_resultados}", r"\resizebox{\textwidth}{!}{%",
              r"\begin{tabular}{@{}rlrrrrrrrrl@{}}", r"\toprule",
              r"\textbf{Dia} & \textbf{Chegada} & \textbf{Novos} & \textbf{\shortstack{Adiados\\(entrada)}} & "
              r"\textbf{Pendentes} & \textbf{Atendidos} & \textbf{\%} & \textbf{\shortstack{Adiados\\(saída)}} & "
              r"\textbf{\shortstack{Lacuna\\(\%)}} & \textbf{\shortstack{Tempo\\(s)}} & \textbf{Status} \\", r"\midrule"]
    for _, r in df.iterrows():
        gap = r["gap_otimalidade_pct"]
        status = "Ótimo" if gap < 0.01 else "Limite de tempo"
        linhas.append(
            f"{int(r['dia'])} & {r['categoria_chegada']} & {int(r['pedidos_novos'])} & "
            f"{int(r['pedidos_do_backlog'])} & {int(r['pedidos_pendentes_totais'])} & "
            f"{int(r['pedidos_atendidos'])} & {virgula(r['pct_atendimento'], 1)} & "
            f"{int(r['tamanho_backlog_final'])} & {virgula(gap, 2)} & "
            f"{virgula(r['tempo_solver_s'], 1)} & {status} \\\\")
    linhas += [r"\bottomrule", r"\end{tabular}%", r"}", r"\end{table}"]
    return "\n".join(linhas)


def main() -> None:
    FIGURAS.mkdir(exist_ok=True)
    TABELAS.mkdir(exist_ok=True)
    df = pd.read_csv(RESULTADOS / "resumo_execucao.csv").sort_values("dia").reset_index(drop=True)
    grafico_atendimento(df)
    grafico_peso(df)
    grafico_tempo_gap(df)
    grafico_backlog(df)
    (TABELAS / "tabela_resumo.tex").write_text(tabela_resumo(df), encoding="utf-8")
    (TABELAS / "tabela_limites.tex").write_text(tabela_limites(df), encoding="utf-8")


if __name__ == "__main__":
    main()
