import time
from dataclasses import dataclass, field

import pandas as pd

from comum import DEPOSITO, TURNOS, matriz_tempos, tempo_servico_min


@dataclass
class ResultadoGuloso:
    pedidos_totais: int
    pedidos_atendidos: int
    penalidade: float
    custo_rotas: float
    turnos_utilizados: int
    tempo_s: float
    indices_atendidos: list[int] = field(default_factory=list)

    @property
    def valor_objetivo(self) -> float:
        return self.penalidade + self.custo_rotas


def _custo(rota: list[int], tau: list[list[int]]) -> int:
    nos = [0] + rota + [0]
    return sum(tau[a][b] for a, b in zip(nos, nos[1:]))


def resolver_dia_guloso(pedidos: pd.DataFrame, frota: pd.DataFrame, dist: pd.DataFrame) -> ResultadoGuloso:
    inicio = time.perf_counter()
    pedidos = pedidos.reset_index(drop=True)
    tau = matriz_tempos([DEPOSITO] + pedidos["cliente"].tolist(), dist)
    demanda = pedidos["peso_kg"].astype(int).tolist()
    servico = [tempo_servico_min(s) for s in pedidos["sacos"]]
    prioridade = pedidos["prioridade"].astype(float).tolist()

    turnos = [{"Q": int(c["capacidade_kg"]), "T": dur, "rota": [], "carga": 0, "servico": 0}
              for _, c in frota.iterrows() for _, dur in TURNOS]

    ordem = sorted(range(len(pedidos)), key=lambda i: (-prioridade[i], -demanda[i], i))
    atendidos = []
    for i in ordem:
        no, melhor = i + 1, None
        for k, t in enumerate(turnos):
            if t["carga"] + demanda[i] > t["Q"]:
                continue
            nos = [0] + t["rota"] + [0]
            viagem = _custo(t["rota"], tau)
            for pos in range(len(t["rota"]) + 1):
                a, b = nos[pos], nos[pos + 1]
                delta = tau[a][no] + tau[no][b] - tau[a][b]
                if viagem + delta + t["servico"] + servico[i] > t["T"]:
                    continue
                chave = (t["Q"] - t["carga"] - demanda[i], delta, k, pos)
                if melhor is None or chave < melhor:
                    melhor = chave
        if melhor is None:
            continue
        _, _, k, pos = melhor
        turnos[k]["rota"].insert(pos, no)
        turnos[k]["carga"] += demanda[i]
        turnos[k]["servico"] += servico[i]
        atendidos.append(i)

    fora = set(range(len(pedidos))) - set(atendidos)
    return ResultadoGuloso(
        pedidos_totais=len(pedidos), pedidos_atendidos=len(atendidos),
        penalidade=float(sum(prioridade[i] for i in fora)),
        custo_rotas=float(sum(_custo(t["rota"], tau) for t in turnos if t["rota"])),
        turnos_utilizados=sum(1 for t in turnos if t["rota"]),
        tempo_s=time.perf_counter() - inicio, indices_atendidos=sorted(atendidos))
