from pathlib import Path
import pandas as pd

RAIZ = Path(__file__).resolve().parents[1]
DADOS = RAIZ / "dados"
INSTANCIAS = DADOS / "instancias"
RESULTADOS = RAIZ / "resultados"
FIGURAS = RAIZ / "figuras"
TABELAS = RAIZ / "tabelas"

DEPOSITO = "CD"
TURNOS = (("Manha", 240), ("Tarde", 300))
VELOCIDADE_KMH = 35.0
TORTUOSIDADE = 1.3
SACOS_POR_MINUTO = 7.0
PRIORIDADE_BASE = 10_000
INCREMENTO_PRIORIDADE = 8_000


def calcular_prioridade(dias_esperando: int) -> float:
    return PRIORIDADE_BASE + INCREMENTO_PRIORIDADE * dias_esperando


def tempo_viagem_min(dist_km: float) -> int:
    return int(round(((dist_km * TORTUOSIDADE) / VELOCIDADE_KMH) * 60.0))


def tempo_servico_min(sacos: int) -> int:
    return int(round(sacos / SACOS_POR_MINUTO))


def carregar_frota() -> pd.DataFrame:
    return pd.read_csv(DADOS / "frota.csv")


def carregar_distancias() -> pd.DataFrame:
    return pd.read_csv(DADOS / "distancias_km.csv", index_col="local")


def carregar_pedidos_reais() -> pd.DataFrame:
    return pd.read_csv(DADOS / "pedidos_reais.csv")


def capacidade_diaria_frota_kg(frota: pd.DataFrame) -> float:
    return float(frota["capacidade_kg"].sum()) * len(TURNOS)


def matriz_tempos(locais: list[str], dist: pd.DataFrame) -> list[list[int]]:
    return [[tempo_viagem_min(dist.at[a, b]) if i != j else 0
             for j, b in enumerate(locais)] for i, a in enumerate(locais)]
