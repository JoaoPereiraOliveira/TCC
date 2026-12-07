import sys
from collections import Counter

import pandas as pd

from comum import (DEPOSITO, INSTANCIAS, RESULTADOS, TURNOS, calcular_prioridade, carregar_distancias,
                   carregar_frota, tempo_servico_min, tempo_viagem_min)
from comparar_heuristica import backlog_da_planilha, pendentes_do_bcp

TITULO_ROTAS = "Rotas do dia"
TITULO_BACKLOG = "Backlog ao final do dia (vai para o dia seguinte)"
DEPOSITO_NA_ROTA = "Centro_Distribuicao"
DURACAO_TURNO = dict(TURNOS)


def rotas_da_planilha(aba: pd.DataFrame) -> list[dict]:
    rotas = []
    for i in range(int(aba.index[aba[0] == TITULO_ROTAS][0]) + 2, len(aba)):
        if pd.isna(aba.iat[i, 0]):
            break
        seq = [s.strip() for s in str(aba.iat[i, 8]).split("->")]
        rotas.append({"caminhao": str(aba.iat[i, 0]), "turno": str(aba.iat[i, 1]),
                      "capacidade": float(aba.iat[i, 2]), "carga": float(aba.iat[i, 3]),
                      "duracao": float(aba.iat[i, 5]), "paradas": int(aba.iat[i, 6]),
                      "custo": float(aba.iat[i, 7]), "sequencia": seq})
    return rotas


def prioridades_do_backlog(aba: pd.DataFrame) -> list[tuple[int, float]]:
    inicio = aba.index[aba[0] == TITULO_BACKLOG]
    saida = []
    for i in range(int(inicio[0]) + 2, len(aba)):
        if pd.isna(aba.iat[i, 0]):
            break
        saida.append((int(aba.iat[i, 3]), float(aba.iat[i, 4])))
    return saida


def viagem(clientes: list[str], dist: pd.DataFrame) -> int:
    nos = [DEPOSITO] + clientes + [DEPOSITO]
    return sum(tempo_viagem_min(dist.at[a, b]) if a != b else 0 for a, b in zip(nos, nos[1:]))


def submulticonjuntos(tipos: Counter, tamanho: int):
    itens = sorted(tipos.items())

    def gerar(k: int, restante: int):
        if restante == 0:
            yield Counter()
            return
        if k == len(itens):
            return
        tipo, qtd = itens[k]
        for usar in range(min(qtd, restante), -1, -1):
            for resto in gerar(k + 1, restante - usar):
                if usar:
                    resto = resto.copy()
                    resto[tipo] += usar
                yield resto

    yield from gerar(0, tamanho)


def existe_atribuicao(rotas: list[dict], disponiveis: dict[str, Counter]) -> bool:
    if not rotas:
        return all(sum(c.values()) == 0 for c in disponiveis.values())
    rota, demais = rotas[0], rotas[1:]
    visitas = Counter(rota["clientes"])
    clientes = sorted(visitas)

    def escolher(j: int, carga: float, servico: int, escolhidos: list):
        if j == len(clientes):
            if carga == rota["carga"] and servico == rota["servico"]:
                restantes = {c: v.copy() for c, v in disponiveis.items()}
                for c, sub in escolhidos:
                    restantes[c] -= sub
                return existe_atribuicao(demais, restantes)
            return False
        c = clientes[j]
        for sub in submulticonjuntos(disponiveis.get(c, Counter()), visitas[c]):
            peso = sum(p * q for (p, _), q in sub.items())
            serv = sum(tempo_servico_min(s) * q for (_, s), q in sub.items())
            if carga + peso > rota["carga"]:
                continue
            if escolher(j + 1, carga + peso, servico + serv, escolhidos + [(c, sub)]):
                return True
        return False

    return escolher(0, 0.0, 0, [])


def verificar_dia(dia: int, pend: pd.DataFrame, aba: pd.DataFrame, abas: dict, escore: float,
                  frota: pd.DataFrame, dist: pd.DataFrame) -> tuple[dict, Counter]:
    capacidade = dict(zip(frota["caminhao"], frota["capacidade_kg"].astype(float)))
    rotas = rotas_da_planilha(aba)
    backlog = backlog_da_planilha(abas, dia)

    # nao atendidos = pedidos adiados registrados (multiconjunto cliente/peso/chegada)
    restante = Counter(zip(backlog["cliente"], backlog["peso_kg"], backlog["dia_chegada"]))
    atendidos, nao_atendidos = [], []
    for _, p in pend.iterrows():
        chave = (p["cliente"], float(p["peso_kg"]), int(p["dia_chegada"]))
        if restante[chave] > 0:
            restante[chave] -= 1
            nao_atendidos.append(p)
        else:
            atendidos.append(p)
    adiados_encontrados = sum(restante.values()) == 0

    ok_rota = True
    for r in rotas:
        seq = r["sequencia"]
        r["clientes"] = seq[1:-1]
        r["viagem"] = viagem(r["clientes"], dist)
        r["servico"] = int(round(r["duracao"])) - r["viagem"]
        ok_rota &= (seq[0] == seq[-1] == DEPOSITO_NA_ROTA and r["paradas"] == len(r["clientes"])
                    and r["capacidade"] == capacidade[r["caminhao"]])

    visitas = Counter(c for r in rotas for c in r["clientes"])
    por_cliente = Counter(p["cliente"] for p in atendidos)
    unico = adiados_encontrados and ok_rota and visitas == por_cliente

    disponiveis: dict[str, Counter] = {}
    for p in atendidos:
        disponiveis.setdefault(p["cliente"], Counter())[(int(p["peso_kg"]), int(p["sacos"]))] += 1
    atribuicao = unico and existe_atribuicao(sorted(rotas, key=lambda r: -len(r["clientes"])), disponiveis)

    capacidade_ok = atribuicao and all(r["carga"] <= r["capacidade"] for r in rotas)
    duracao_ok = atribuicao and all(r["duracao"] <= DURACAO_TURNO[r["turno"]] and r["servico"] >= 0 for r in rotas)
    custo_ok = all(abs(r["custo"] - r["viagem"]) < 1e-6 for r in rotas)

    idades_ok = all(int(p["dias_esperando"]) == dia - int(p["dia_chegada"])
                    and float(p["prioridade"]) == calcular_prioridade(dia - int(p["dia_chegada"])) for _, p in pend.iterrows())
    idades_ok &= all(int(b["dias_esperando"]) == dia - int(b["dia_chegada"]) + 1 for _, b in backlog.iterrows())
    idades_ok &= all(prio == calcular_prioridade(idade) for idade, prio in prioridades_do_backlog(aba))

    recomposto = sum(float(p["prioridade"]) for p in nao_atendidos) + sum(r["viagem"] for r in rotas)
    escore_ok = abs(recomposto - escore) < 1e-3

    idades_atendimento = Counter(dia - int(p["dia_chegada"]) for p in atendidos)
    linha = {"dia": dia, "rotas": len(rotas), "atendidos": len(atendidos), "nao_atendidos": len(nao_atendidos),
             "atendimento_unico": unico, "capacidade": capacidade_ok, "duracao_servico_retorno": duracao_ok,
             "custo_rotas": custo_ok, "atualizacao_idade": idades_ok, "recomposicao_escore": escore_ok,
             "escore_recomposto": recomposto, "escore_solucionador": round(escore, 6)}
    return linha, idades_atendimento


def main() -> int:
    instancias = pd.read_csv(INSTANCIAS / "resumo_instancias.csv").sort_values("dia")
    frota, dist = carregar_frota(), carregar_distancias()
    abas = pd.read_excel(RESULTADOS / "Resultados_TCC.xlsx", sheet_name=None, header=None)
    resumo = pd.read_csv(RESULTADOS / "resumo_execucao.csv").set_index("dia")

    linhas, idades = [], []
    for dia, pend in pendentes_do_bcp(instancias).items():
        linha, cont = verificar_dia(dia, pend, abas[f"Dia {dia}"], abas,
                                    float(resumo.loc[dia, "valor_objetivo"]), frota, dist)
        linhas.append(linha)
        idades += [{"dia": dia, "idade": a, "pedidos": n} for a, n in sorted(cont.items())]

    df = pd.DataFrame(linhas)
    df.to_csv(RESULTADOS / "verificacao_solucoes.csv", index=False)
    df_idades = pd.DataFrame(idades)
    df_idades.to_csv(RESULTADOS / "idade_no_atendimento.csv", index=False)

    pd.set_option("display.width", 200)
    print(df.to_string(index=False))
    print("\nIdade no momento do atendimento (pedidos):")
    print(df_idades.groupby("idade")["pedidos"].sum().to_string())
    colunas = ["atendimento_unico", "capacidade", "duracao_servico_retorno", "custo_rotas",
               "atualizacao_idade", "recomposicao_escore"]
    falhas = int((~df[colunas]).to_numpy().sum())
    print(f"\nVerificacoes com falha: {falhas}")
    return 1 if falhas else 0


if __name__ == "__main__":
    sys.exit(main())
