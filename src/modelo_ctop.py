import time
from dataclasses import dataclass, field

import pandas as pd
import VRPSolverEasy as vse

from comum import DEPOSITO, TURNOS, matriz_tempos, tempo_servico_min

STATUS_SOLUCAO_VIAVEL = 4


@dataclass
class Rota:
    caminhao: str
    turno: str
    capacidade_kg: float
    carga_kg: float
    duracao_min: float
    custo: float
    paradas: int
    sequencia: str

    @property
    def ocupacao_pct(self) -> float:
        return 100.0 * self.carga_kg / self.capacidade_kg if self.capacidade_kg else 0.0


@dataclass
class ResultadoDia:
    dia: int
    mensagem: str
    pedidos_totais: int
    pedidos_atendidos: int
    peso_pendente_kg: float
    peso_entregue_kg: float
    valor_objetivo: float
    limite_inferior_raiz: float
    limite_inferior: float
    gap_pct: float
    nos_bb: int
    tempo_solver_s: float
    tempo_total_s: float
    turnos_disponiveis: int
    rotas: list[Rota] = field(default_factory=list)
    indices_atendidos: list[int] = field(default_factory=list)

    @property
    def solucao_encontrada(self) -> bool:
        return bool(self.rotas)


def _montar_modelo(pedidos: pd.DataFrame, frota: pd.DataFrame, dist: pd.DataFrame):
    horizonte = max(d for _, d in TURNOS)
    modelo = vse.Model()
    # Sem janela explicita o VRPSolverEasy usa [0, 0]; o limite real de cada
    # rota vem do fim do turno no tipo de veiculo.
    modelo.add_depot(id=0, name="Centro_Distribuicao", tw_begin=0, tw_end=horizonte)

    turnos = {}
    id_veiculo = 1
    for _, cam in frota.iterrows():
        for nome_turno, duracao in TURNOS:
            modelo.add_vehicle_type(
                id=id_veiculo, name=f"{nome_turno}_{cam['caminhao']}",
                start_point_id=0, end_point_id=0,
                capacity=int(cam["capacidade_kg"]), max_number=1,
                tw_end=duracao, var_cost_dist=1)
            turnos[id_veiculo] = (cam["caminhao"], nome_turno)
            id_veiculo += 1

    for i, p in pedidos.iterrows():
        modelo.add_customer(
            id=i + 1, name=p["cliente"], demand=int(p["peso_kg"]),
            service_time=tempo_servico_min(p["sacos"]),
            penalty=int(round(p["prioridade"])), tw_begin=0, tw_end=horizonte)

    locais = [DEPOSITO] + pedidos["cliente"].tolist()
    tau = matriz_tempos(locais, dist)
    for a in range(len(locais)):
        for b in range(len(locais)):
            if a != b:
                modelo.add_link(start_point_id=a, end_point_id=b,
                                distance=tau[a][b], time=tau[a][b])
    return modelo, turnos


def _rotas_da_solucao(modelo):
    if modelo.solution.is_defined():
        return modelo.solution.routes, modelo.solution.value, False
    if modelo.status == STATUS_SOLUCAO_VIAVEL:
        bloco = modelo.solution.json.get("Solution", {})
        rotas = [vse.Route(r) for r in bloco.get("Routes", [])]
        if rotas:
            return rotas, bloco.get("bestSolutionValue", float("nan")), True
    return [], float("nan"), False


def resolver_dia(dia: int, pedidos: pd.DataFrame, frota: pd.DataFrame, dist: pd.DataFrame,
                 tempo_limite_s: float = 1800.0, verbose: bool = False) -> ResultadoDia:
    """Resolve o dia para os pedidos pendentes informados.

    `pedidos` precisa das colunas cliente, sacos, peso_kg e prioridade.
    """
    pedidos = pedidos.reset_index(drop=True)
    modelo, turnos = _montar_modelo(pedidos, frota, dist)
    modelo.parameters.time_limit = tempo_limite_s
    modelo.parameters.print_level = 0 if verbose else -2
    modelo.parameters.solver_name = "CLP"
    # O cutoff padrao (1e6) pode ficar abaixo do pior valor possivel quando ha
    # muitos pedidos pendentes, o que faria o BaPCod podar todas as solucoes.
    modelo.parameters.upper_bound = int(pedidos["prioridade"].sum() * 1.5) + 1_000_000

    inicio = time.perf_counter()
    modelo.solve()
    tempo_total = time.perf_counter() - inicio

    rotas_brutas, valor, recuperada = _rotas_da_solucao(modelo)
    rotas, atendidos = [], []
    for r in rotas_brutas:
        caminhao, turno = turnos[r.vehicle_type_id]
        tipo = modelo.vehicle_types[r.vehicle_type_id]
        rotas.append(Rota(
            caminhao=caminhao, turno=turno, capacidade_kg=float(tipo.capacity),
            carga_kg=float(r.cap_consumption[-1]) if r.cap_consumption else 0.0,
            duracao_min=float(r.time_consumption[-1]) if r.time_consumption else 0.0,
            custo=float(r.route_cost), paradas=max(len(r.point_names) - 2, 0),
            sequencia=" -> ".join(r.point_names)))
        atendidos.extend(p - 1 for p in r.point_ids if p != 0)

    stats = modelo.statistics
    lb = float(stats.best_lb)
    gap = abs(valor - lb) / abs(valor) * 100.0 if rotas and valor else float("nan")
    mensagem = modelo.message + (" [rotas lidas do JSON do BaPCod]" if recuperada else "")

    return ResultadoDia(
        dia=dia, mensagem=mensagem,
        pedidos_totais=len(pedidos), pedidos_atendidos=len(atendidos),
        peso_pendente_kg=float(pedidos["peso_kg"].sum()),
        peso_entregue_kg=sum(r.carga_kg for r in rotas),
        valor_objetivo=float(valor) if rotas else float("nan"),
        limite_inferior_raiz=float(stats.root_lb), limite_inferior=lb, gap_pct=gap,
        nos_bb=int(stats.nb_branch_and_bound_nodes),
        tempo_solver_s=float(stats.solution_time), tempo_total_s=tempo_total,
        turnos_disponiveis=len(turnos), rotas=rotas, indices_atendidos=sorted(atendidos))
