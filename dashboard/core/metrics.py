"""Métricas do dashboard. Funções puras: recebem DataFrames, devolvem DataFrames.

Convenções (iguais às do benchmark original):
- Denominador da acurácia = questões AVALIÁVEIS (gabarito A–E) e processadas.
- Anuladas nunca entram como acerto nem como erro.
- Sem letra válida e falha de inferência entram no denominador como NÃO acerto
  (regra de src/teste_modelo_aut.py), mas são sempre contadas à parte.
- Acurácia agregada = total de acertos / total de questões avaliáveis (razão
  global, "micro"). Nunca é a média das acurácias das provas.
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

from .data import ACERTO, ANULADA, ERRO, FALHA, LETRAS, SEM_LETRA


# --------------------------------------------------------------------------
# Filtro único usado por toda a aplicação
# --------------------------------------------------------------------------
def filtrar(respostas: pd.DataFrame, modelos: list[str],
            intervalos: dict[str, tuple[int, int]]) -> pd.DataFrame:
    """Recorta por modelos e, para cada prova, pelo intervalo [ini, fim] de Nquestao.

    Provas ausentes de `intervalos` ficam fora do recorte.
    """
    if not modelos or not intervalos:
        return respostas.iloc[0:0]
    mask = respostas["nome"].isin(modelos)
    por_prova = pd.Series(False, index=respostas.index)
    for id_prova, (ini, fim) in intervalos.items():
        por_prova |= (respostas["id_prova"] == id_prova) & respostas["Nquestao"].between(ini, fim)
    return respostas[mask & por_prova]


def avaliaveis(df: pd.DataFrame) -> pd.DataFrame:
    return df[df["avaliavel"] & df["processada"]]


# --------------------------------------------------------------------------
# Estatística
# --------------------------------------------------------------------------
def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """IC de Wilson para proporção binomial. Retorna (nan, nan) se n == 0."""
    if n == 0:
        return (math.nan, math.nan)
    p = k / n
    den = 1 + z * z / n
    centro = (p + z * z / (2 * n)) / den
    meia = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return max(0.0, centro - meia), min(1.0, centro + meia)


def mcnemar_exato(b: int, c: int) -> float:
    """p-valor bilateral do teste exato de McNemar (binomial nos pares discordantes)."""
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    cauda = sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n
    return min(1.0, 2 * cauda)


# --------------------------------------------------------------------------
# Agregados por modelo
# --------------------------------------------------------------------------
def resumo_modelos(df: pd.DataFrame) -> pd.DataFrame:
    """Uma linha por modelo, ordenada pela acurácia (maior primeiro)."""
    if df.empty:
        return pd.DataFrame()
    linhas = []
    for nome, g in df.groupby("nome"):
        ev = avaliaveis(g)
        n, k = len(ev), int(ev["acertou"].sum())
        lo, hi = wilson(k, n)
        linhas.append({
            "nome": nome,
            "questoes_recorte": len(g),
            "anuladas": int((g["situacao"] == ANULADA).sum()),
            "avaliadas": n,
            "acertos": k,
            "erros": int((ev["situacao"] == ERRO).sum()),
            "sem_letra": int((ev["situacao"] == SEM_LETRA).sum()),
            "falhas": int((ev["situacao"] == FALHA).sum()),
            "acuracia": k / n if n else math.nan,
            "ic_inf": lo, "ic_sup": hi,
            "tempo_mediano": g["tempo_s"].median(),
            "tempo_p25": g["tempo_s"].quantile(0.25),
            "tempo_p75": g["tempo_s"].quantile(0.75),
            "tokens_entrada_med": g["tokens_prompt"].median(),
            "tokens_saida_med": g["tokens_saida"].median(),
        })
    out = pd.DataFrame(linhas)
    return out.sort_values(["acuracia", "nome"], ascending=[False, True], na_position="last").reset_index(drop=True)


def por_prova(df: pd.DataFrame) -> pd.DataFrame:
    """Acurácia por modelo × prova (cada prova com seu próprio denominador)."""
    ev = avaliaveis(df)
    if ev.empty:
        return pd.DataFrame(columns=["nome", "id_prova", "prova", "avaliadas", "acertos", "acuracia"])
    g = ev.groupby(["nome", "id_prova", "prova"], as_index=False).agg(
        avaliadas=("acertou", "size"), acertos=("acertou", "sum"),
        q_ini=("Nquestao", "min"), q_fim=("Nquestao", "max"))
    g["acuracia"] = g["acertos"] / g["avaliadas"]
    ic = g.apply(lambda r: wilson(int(r["acertos"]), int(r["avaliadas"])), axis=1)
    g["ic_inf"] = [a for a, _ in ic]
    g["ic_sup"] = [b for _, b in ic]
    return g


def consistencia(pp: pd.DataFrame) -> pd.DataFrame:
    """Amplitude (máx − mín) e desvio-padrão das acurácias por prova de cada modelo."""
    if pp.empty:
        return pd.DataFrame(columns=["nome", "provas", "amplitude", "desvio"])
    g = pp.groupby("nome")["acuracia"].agg(provas="size", maximo="max", minimo="min", desvio="std")
    g["amplitude"] = g["maximo"] - g["minimo"]
    return g.reset_index()


def comparacao_pareada(df: pd.DataFrame, a: str, b: str) -> dict:
    """Compara dois modelos nas MESMAS questões avaliáveis (pareamento por prova+questão)."""
    ev = avaliaveis(df)
    w = ev[ev["nome"].isin([a, b])].pivot_table(index=["id_prova", "Nquestao"], columns="nome",
                                                 values="acertou", aggfunc="first")
    if a not in w or b not in w:
        return {}
    w = w.dropna()
    n = len(w)
    if n == 0:
        return {}
    so_a = int(((w[a] == 1) & (w[b] == 0)).sum())
    so_b = int(((w[a] == 0) & (w[b] == 1)).sum())
    ambos = int(((w[a] == 1) & (w[b] == 1)).sum())
    nenhum = n - so_a - so_b - ambos
    return {"n": n, "acc_a": w[a].mean(), "acc_b": w[b].mean(), "diferenca": w[a].mean() - w[b].mean(),
            "so_a": so_a, "so_b": so_b, "ambos": ambos, "nenhum": nenhum,
            "p_valor": mcnemar_exato(so_a, so_b)}


# --------------------------------------------------------------------------
# Questões
# --------------------------------------------------------------------------
def por_questao(df: pd.DataFrame) -> pd.DataFrame:
    """Uma linha por questão avaliável: nº de modelos, acertos e letras distintas."""
    ev = avaliaveis(df)
    if ev.empty:
        return pd.DataFrame()
    g = ev.groupby(["id_prova", "prova", "Nquestao", "gabarito"], as_index=False).agg(
        modelos=("nome", "nunique"), acertos=("acertou", "sum"),
        letras_distintas=("letra", lambda s: s.dropna().nunique()),
        sem_letra=("letra", lambda s: int(s.isna().sum())))
    g["divergente"] = (g["letras_distintas"] + (g["sem_letra"] > 0)) > 1
    g["grupo"] = np.select(
        [g["acertos"] == 0, g["acertos"] == g["modelos"], g["acertos"] > g["modelos"] / 2],
        ["Nenhum acertou", "Todos acertaram", "Maioria acertou"], default="Minoria acertou")
    return g


def acumulada(df: pd.DataFrame) -> pd.DataFrame:
    """Acurácia acumulada por modelo, separada por prova, na ordem de Nquestao."""
    ev = avaliaveis(df).sort_values(["nome", "id_prova", "Nquestao"]).copy()
    if ev.empty:
        return ev
    grp = ev.groupby(["nome", "id_prova"])["acertou"]
    ev["n_acum"] = grp.cumcount() + 1
    ev["acc_acum"] = grp.cumsum() / ev["n_acum"]
    return ev


# --------------------------------------------------------------------------
# Concordância
# --------------------------------------------------------------------------
def concordancia(df: pd.DataFrame, modelos: list[str], modo: str = "letra") -> tuple[pd.DataFrame, pd.DataFrame]:
    """Matriz par a par sobre as questões avaliáveis em que AMBOS deram letra válida.

    modo="letra": % de questões com a mesma letra.
    modo="erro" : % de questões com a mesma letra E essa letra errada.
    Retorna (matriz de proporções, matriz de denominadores).
    """
    ev = avaliaveis(df)
    w = ev.pivot_table(index=["id_prova", "Nquestao"], columns="nome", values="letra", aggfunc="first")
    gab = ev.drop_duplicates(["id_prova", "Nquestao"]).set_index(["id_prova", "Nquestao"])["gabarito"]
    ms = [m for m in modelos if m in w.columns]
    prop = pd.DataFrame(np.nan, index=ms, columns=ms)
    den = pd.DataFrame(0, index=ms, columns=ms)
    for a in ms:
        for b in ms:
            par = w[[a, b]].dropna() if a != b else w[[a]].dropna().assign(_b=w[a])
            x, y = par.iloc[:, 0], par.iloc[:, 1]
            n = len(par)
            if not n:
                continue
            igual = x == y
            if modo == "erro":
                igual &= x != gab.reindex(par.index)
            prop.loc[a, b] = igual.mean()
            den.loc[a, b] = n
    return prop, den


# --------------------------------------------------------------------------
# Distribuição de letras
# --------------------------------------------------------------------------
def distribuicao_letras(df: pd.DataFrame) -> pd.DataFrame:
    """% de cada letra por modelo e no gabarito, sobre as mesmas questões avaliáveis."""
    ev = avaliaveis(df)
    if ev.empty:
        return pd.DataFrame()
    cats = LETRAS + ["Sem letra"]
    linhas = []
    gab = ev.drop_duplicates(["id_prova", "Nquestao"])["gabarito"]
    for l in cats:
        linhas.append({"serie": "Gabarito oficial", "letra": l, "n": int((gab == l).sum()), "total": len(gab)})
    for nome, g in ev.groupby("nome"):
        letra = g["letra"].fillna("Sem letra")
        for l in cats:
            linhas.append({"serie": nome, "letra": l, "n": int((letra == l).sum()), "total": len(g)})
    out = pd.DataFrame(linhas)
    out["pct"] = out["n"] / out["total"]
    return out
