import numpy as np
import pandas as pd

from comum import (DEPOSITO, INSTANCIAS, capacidade_diaria_frota_kg, carregar_distancias, carregar_frota, carregar_pedidos_reais)

SEMENTE = 2025

MATERIAIS = (("M1", 25), ("M2", 25), ("M3", 25), ("M4", 50))

SACOS_LEVE = [64, 70, 105, 120]
SACOS_NORMAL = [140, 175, 210, 245]
SACOS_SOBRECARGA = [280, 315, 350]

CATEGORIAS = {
    "leve": (SACOS_LEVE, 4, 16, (12_000, 25_000)),
    "normal": (SACOS_NORMAL, 6, 16, (40_000, 65_000)),
    "sobrecarga": (SACOS_SOBRECARGA, 18, 28, (230_000, 270_000)),
}

SEQUENCIA = ["leve", "sobrecarga", "sobrecarga", "normal", "leve", "normal",
             "sobrecarga", "sobrecarga", "sobrecarga", "normal", "leve", "normal", "leve"]
PRIMEIRO_DIA_SINTETICO = 3


def novo_pedido(rng: np.random.Generator, clientes: list[str], sacos_possiveis: list[int]) -> dict:
    cliente = rng.choice(clientes)
    sacos = int(rng.choice(sacos_possiveis))
    material, kg_saco = MATERIAIS[rng.integers(0, len(MATERIAIS))]
    return {"cliente": cliente, "sacos": sacos, "material": material, "peso_kg": sacos * kg_saco}


def gerar_dia(rng: np.random.Generator, clientes: list[str], categoria: str) -> tuple[pd.DataFrame, dict]:
    sacos_possiveis, minimo, maximo, faixa = CATEGORIAS[categoria]
    alvo = float(rng.uniform(*faixa))
    pedidos, peso = [], 0.0
    while peso < alvo and len(pedidos) < maximo:
        pedidos.append(novo_pedido(rng, clientes, sacos_possiveis))
        peso += pedidos[-1]["peso_kg"]
    motivo = "alvo" if peso >= alvo else "maximo"
    antes_do_minimo = len(pedidos)
    while len(pedidos) < minimo:
        pedidos.append(novo_pedido(rng, clientes, sacos_possiveis))
    info = {"peso_alvo_kg": round(alvo, 1), "motivo_parada": motivo,
            "pedidos_complementares": len(pedidos) - antes_do_minimo}
    return pd.DataFrame(pedidos), info


def gerar_todas() -> pd.DataFrame:
    INSTANCIAS.mkdir(parents=True, exist_ok=True)
    capacidade = capacidade_diaria_frota_kg(carregar_frota())
    clientes = sorted(c for c in carregar_distancias().index if c != DEPOSITO)
    reais = carregar_pedidos_reais()
    rng = np.random.default_rng(SEMENTE)

    dias = [(d, "real", reais[reais["dia"] == d].drop(columns="dia"), {}) for d in (1, 2)]
    for dia, categoria in enumerate(SEQUENCIA, start=PRIMEIRO_DIA_SINTETICO):
        df, info = gerar_dia(rng, clientes, categoria)
        # A categoria e definida pelo peso-alvo; se a geracao parar no maximo de
        # pedidos, o peso realizado pode ficar abaixo da capacidade diaria.
        if categoria == "sobrecarga" and df["peso_kg"].sum() <= capacidade:
            raise ValueError(f"dia {dia}: sobrecarga com {df['peso_kg'].sum():.0f} kg, "
                             f"abaixo da capacidade diaria ({capacidade:.0f} kg)")
        dias.append((dia, categoria, df, info))

    resumo = []
    for dia, categoria, df, info in dias:
        arquivo = f"dia_{dia:02d}_pedidos.csv"
        df.to_csv(INSTANCIAS / arquivo, index=False)
        resumo.append({"dia": dia, "categoria_chegada": categoria, "arquivo": arquivo,
                       "num_pedidos_novos": len(df), "peso_novo_kg": df["peso_kg"].sum(),
                       "capacidade_frota_kg": capacidade, **info})
    df_resumo = pd.DataFrame(resumo)
    df_resumo.to_csv(INSTANCIAS / "resumo_instancias.csv", index=False)
    return df_resumo


if __name__ == "__main__":
    print(gerar_todas().to_string(index=False))
