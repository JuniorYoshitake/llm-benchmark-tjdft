"""Gráficos Plotly com um único estilo. Recebem DataFrames já filtrados/agregados."""
from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from . import theme as T

ACASO = 0.20  # acerto esperado ao acaso em questões com 5 alternativas


def _base(fig: go.Figure, h: int = 360, legenda: bool = True) -> go.Figure:
    fig.update_layout(
        height=h, margin=dict(l=8, r=16, t=12, b=8),
        paper_bgcolor=T.SURFACE, plot_bgcolor=T.SURFACE,
        font=dict(family=T.FONT, size=12.5, color=T.INK_2),
        separators=",.",
        showlegend=legenda,
        legend=dict(orientation="h", yanchor="top", y=-0.16, x=0, title=None,
                    font=dict(size=12, color=T.INK_2), itemclick="toggleothers"),
        hoverlabel=dict(bgcolor=T.SURFACE, bordercolor=T.BORDER, font=dict(family=T.FONT, color=T.INK, size=12.5)),
        modebar=dict(remove=["lasso2d", "select2d", "autoScale2d", "toggleSpikelines"]),
    )
    fig.update_xaxes(showgrid=False, linecolor=T.BORDER, tickcolor=T.BORDER, ticks="", zeroline=False,
                     title_font=dict(size=12, color=T.INK_3))
    fig.update_yaxes(gridcolor=T.GRID, zeroline=False, linecolor=T.BORDER, ticks="",
                     title_font=dict(size=12, color=T.INK_3))
    return fig


def _linha_acaso(fig: go.Figure, eixo: str = "y", **kw) -> None:
    common = dict(line=dict(color=T.INK_3, width=1, dash="dot"), layer="below")
    if eixo == "y":
        fig.add_hline(ACASO, **common, **kw)
    else:
        fig.add_vline(ACASO, **common, **kw)


# --------------------------------------------------------------------------
# Ranking
# --------------------------------------------------------------------------
def ranking(res: pd.DataFrame, cores: dict[str, str]) -> go.Figure:
    d = res.dropna(subset=["acuracia"]).iloc[::-1]  # maior no topo
    fig = go.Figure()
    fig.add_trace(go.Bar(
        x=d["acuracia"], y=d["nome"], orientation="h",
        marker=dict(color=[cores[n] for n in d["nome"]], cornerradius=4), width=0.56,
        customdata=np.stack([d["acertos"], d["avaliadas"], d["ic_inf"], d["ic_sup"],
                             d["sem_letra"] + d["falhas"]], axis=-1),
        hovertemplate="<b>%{y}</b><br>Acurácia: %{x:.1%}<br>Acertos: %{customdata[0]:.0f} de "
                      "%{customdata[1]:.0f}<br>IC 95% (Wilson): %{customdata[2]:.1%} – %{customdata[3]:.1%}"
                      "<br>Sem letra / falha: %{customdata[4]:.0f}<extra></extra>",
    ))
    for _, r in d.iterrows():  # intervalo de confiança como traço fino sobre a barra
        fig.add_shape(type="line", x0=r["ic_inf"], x1=r["ic_sup"], y0=r["nome"], y1=r["nome"],
                      line=dict(color=T.INK, width=1.4))
        fig.add_annotation(x=r["ic_sup"], y=r["nome"], text=f"<b>{T.pct(r['acuracia'])}</b>", showarrow=False,
                           xanchor="left", xshift=7, font=dict(size=12.5, color=T.INK))
    _linha_acaso(fig, "x")
    fig.add_annotation(x=ACASO, y=1, yref="paper", text="acaso 20%", showarrow=False, yanchor="bottom",
                       font=dict(size=10.5, color=T.INK_3))
    _base(fig, h=max(220, 46 * len(d) + 50), legenda=False)
    fig.update_xaxes(range=[0, min(1, max(0.6, d["ic_sup"].max() + 0.12))], tickformat=".0%",
                     showgrid=True, gridcolor=T.GRID)
    fig.update_yaxes(showgrid=False, tickfont=dict(size=12.5, color=T.INK))
    fig.update_layout(margin=dict(l=8, r=64, t=24, b=8))
    for a in fig.layout.annotations:
        a.update(xref="x", clicktoshow=False) if a.text and a.text.startswith("<b>") else None
    return fig


# --------------------------------------------------------------------------
# Evolução por prova
# --------------------------------------------------------------------------
def evolucao(pp: pd.DataFrame, ordem_provas: list[str], cores: dict[str, str], modelos: list[str]) -> go.Figure:
    fig = go.Figure()
    for m in modelos:
        s = pp[pp["nome"] == m].set_index("prova").reindex(ordem_provas).dropna(subset=["acuracia"])
        if s.empty:
            continue
        fig.add_trace(go.Scatter(
            x=s.index, y=s["acuracia"], name=m, mode="lines+markers",
            line=dict(color=cores[m], width=2), marker=dict(size=9, line=dict(color=T.SURFACE, width=2)),
            customdata=np.stack([s["acertos"], s["avaliadas"], s["q_ini"], s["q_fim"]], axis=-1),
            hovertemplate=f"<b>{m}</b><br>%{{x}} (Q%{{customdata[2]:.0f}}–%{{customdata[3]:.0f}}): "
                          "%{y:.1%}<br>%{customdata[0]:.0f} acertos de %{customdata[1]:.0f}<extra></extra>",
        ))
    _linha_acaso(fig)
    _base(fig, h=400)
    fig.update_xaxes(type="category", categoryorder="array", categoryarray=ordem_provas)
    fig.update_yaxes(range=[0, 1], tickformat=".0%", title="Acurácia na prova")
    return fig


# --------------------------------------------------------------------------
# Acumulada (um painel por prova — sequências não são concatenadas)
# --------------------------------------------------------------------------
def acumulada(ac: pd.DataFrame, provas: list[tuple[str, str]], cores: dict[str, str], modelos: list[str]) -> go.Figure:
    n = len(provas)
    fig = make_subplots(rows=1, cols=n, shared_yaxes=True, horizontal_spacing=0.035,
                        subplot_titles=[rot for _, rot in provas])
    for j, (pid, _) in enumerate(provas, start=1):
        for m in modelos:
            s = ac[(ac["nome"] == m) & (ac["id_prova"] == pid)]
            if s.empty:
                continue
            fig.add_trace(go.Scatter(
                x=s["Nquestao"], y=s["acc_acum"], name=m, legendgroup=m, showlegend=(j == 1),
                mode="lines", line=dict(color=cores[m], width=1.8, shape="hv"),
                customdata=np.stack([s["prova"], s["n_acum"]], axis=-1),
                hovertemplate=f"<b>{m}</b><br>%{{customdata[0]}} · até a Q%{{x}}<br>"
                              "Acurácia acumulada: %{y:.1%} (%{customdata[1]} questões válidas)<extra></extra>",
            ), row=1, col=j)
        fig.add_hline(ACASO, line=dict(color=T.INK_3, width=1, dash="dot"), row=1, col=j)
    _base(fig, h=420)
    fig.update_layout(margin=dict(l=8, r=16, t=34, b=8), legend=dict(y=-0.2))
    fig.update_yaxes(range=[0, 1.02], tickformat=".0%")
    fig.update_yaxes(title_text="Acurácia acumulada", row=1, col=1)
    fig.update_xaxes(title_text="Nº da questão", showgrid=True, gridcolor=T.GRID)
    fig.update_annotations(font=dict(size=12.5, color=T.INK))
    return fig


# --------------------------------------------------------------------------
# Questões
# --------------------------------------------------------------------------
def distribuicao_acertos(pq: pd.DataFrame, n_modelos: int) -> go.Figure:
    cont = pq["acertos"].value_counts().reindex(range(n_modelos + 1), fill_value=0)
    cor = [T.SEQ[6] if k == n_modelos else ("#c2410c" if k == 0 else T.SEQ[4]) for k in cont.index]
    fig = go.Figure(go.Bar(
        x=cont.index, y=cont.values, marker=dict(color=cor, cornerradius=4), width=0.62,
        text=cont.values, textposition="outside", textfont=dict(color=T.INK_2, size=11.5),
        hovertemplate="%{x} de " + str(n_modelos) + " modelos acertaram: <b>%{y} questões</b><extra></extra>",
    ))
    _base(fig, h=320, legenda=False)
    fig.update_xaxes(title="Modelos que acertaram a questão", dtick=1, tickmode="linear")
    fig.update_yaxes(title="Questões", rangemode="tozero")
    fig.update_layout(margin=dict(l=8, r=16, t=20, b=8))
    return fig


def mapa_questoes(df: pd.DataFrame, prova: str, modelos: list[str]) -> go.Figure:
    """Matriz modelo × questão com a situação de cada resposta (anuladas omitidas)."""
    d = df[(df["prova"] == prova) & (df["situacao"] != "Anulada")]
    cats = list(T.SIT_CORES)
    code = {c: i for i, c in enumerate(cats)}
    w = d.pivot_table(index="nome", columns="Nquestao", values="situacao", aggfunc="first")
    w = w.reindex([m for m in modelos if m in w.index])
    letras = d.pivot_table(index="nome", columns="Nquestao", values="letra", aggfunc="first").reindex_like(w)
    gab = d.drop_duplicates("Nquestao").set_index("Nquestao")["gabarito"].reindex(w.columns)
    z = w.apply(lambda c: c.map(code)).values.astype(float)
    k = len(cats)
    escala = []
    for i, c in enumerate(cats):
        escala += [[i / k, T.SIT_CORES[c]], [(i + 1) / k, T.SIT_CORES[c]]]
    hover = [[f"<b>{m}</b><br>{prova} · Q{q}<br>Resposta: {letras.loc[m, q] if pd.notna(letras.loc[m, q]) else '—'}"
              f" · Gabarito: {gab[q]}<br>{w.loc[m, q]}" for q in w.columns] for m in w.index]
    fig = go.Figure(go.Heatmap(z=z, x=[str(c) for c in w.columns], y=list(w.index), zmin=-0.5, zmax=k - 0.5,
                               colorscale=escala, showscale=False, xgap=1.5, ygap=1.5,
                               hovertext=hover, hovertemplate="%{hovertext}<extra></extra>"))
    _base(fig, h=max(170, 30 * len(w.index) + 70), legenda=False)
    fig.update_xaxes(type="category", title="Nº da questão", tickfont=dict(size=10),
                     nticks=min(len(w.columns), 25))
    fig.update_yaxes(autorange="reversed", showgrid=False, tickfont=dict(size=12, color=T.INK))
    return fig


# --------------------------------------------------------------------------
# Concordância
# --------------------------------------------------------------------------
def matriz_concordancia(prop: pd.DataFrame, den: pd.DataFrame, rotulo: str) -> go.Figure:
    z = prop.values.copy()
    n = len(prop)
    txt = [[("" if np.isnan(z[i, j]) else T.pct(z[i, j], 0)) for j in range(n)] for i in range(n)]
    hov = [[f"<b>{prop.index[i]}</b><br>× {prop.columns[j]}<br>{rotulo}: "
            f"{T.pct(z[i, j])}<br>Base: {den.iat[i, j]} questões com letra válida nos dois" for j in range(n)]
           for i in range(n)]
    fig = go.Figure(go.Heatmap(
        z=z, x=list(prop.columns), y=list(prop.index), zmin=0, zmax=1,
        colorscale=[[i / (len(T.SEQ) - 1), c] for i, c in enumerate(T.SEQ)],
        text=txt, texttemplate="%{text}", textfont=dict(size=11.5), xgap=2, ygap=2,
        hovertext=hov, hovertemplate="%{hovertext}<extra></extra>",
        colorbar=dict(tickformat=".0%", thickness=8, outlinewidth=0, len=0.8),
    ))
    _base(fig, h=max(300, 52 * n + 130), legenda=False)
    fig.update_yaxes(autorange="reversed", showgrid=False, tickfont=dict(color=T.INK))
    fig.update_xaxes(tickangle=-28, tickfont=dict(color=T.INK))
    return fig


# --------------------------------------------------------------------------
# Tempo
# --------------------------------------------------------------------------
def _ticks_log(valores: pd.Series) -> dict:
    """Marcas legíveis (1–2–5) para eixos logarítmicos de tempo."""
    v = valores.dropna()
    v = v[v > 0]
    if v.empty:
        return {}
    base = [0.1, 0.2, 0.5, 1, 2, 5, 10, 20, 50, 100, 200, 500, 1000]
    vals = [t for t in base if v.min() / 1.5 <= t <= v.max() * 1.5] or base
    return dict(tickvals=vals, ticktext=[T.num(t, 1 if t < 1 else 0) for t in vals])
def tempo_distribuicao(df: pd.DataFrame, cores: dict[str, str], modelos: list[str]) -> go.Figure:
    fig = go.Figure()
    for m in modelos[::-1]:
        s = df.loc[df["nome"] == m, "tempo_s"].dropna()
        if s.empty:
            continue
        fig.add_trace(go.Box(x=s, name=m, orientation="h", marker=dict(color=cores[m], size=3),
                             line=dict(width=1.4, color=cores[m]), fillcolor="rgba(0,0,0,0)",
                             boxpoints="outliers", hoverinfo="x"))
    _base(fig, h=max(260, 44 * len(modelos) + 80), legenda=False)
    fig.update_xaxes(type="log", title="Segundos por questão (escala log)", showgrid=True, gridcolor=T.GRID,
                     **_ticks_log(df["tempo_s"]))
    fig.update_yaxes(showgrid=False, tickfont=dict(color=T.INK))
    return fig


def velocidade_acuracia(res: pd.DataFrame, cores: dict[str, str]) -> go.Figure:
    fig = go.Figure()
    d = res.dropna(subset=["tempo_mediano", "acuracia"])
    for _, r in d.iterrows():
        fig.add_trace(go.Scatter(
            x=[r["tempo_mediano"]], y=[r["acuracia"]], name=r["nome"], mode="markers",
            marker=dict(size=13, color=cores[r["nome"]], line=dict(color=T.SURFACE, width=2)),
            error_y=dict(type="data", symmetric=False, array=[r["ic_sup"] - r["acuracia"]],
                         arrayminus=[r["acuracia"] - r["ic_inf"]], color=cores[r["nome"]], thickness=1, width=0),
            hovertemplate=f"<b>{r['nome']}</b><br>Tempo mediano: {T.seg(r['tempo_mediano'])}"
                          f"<br>Acurácia: {T.pct(r['acuracia'])} (IC {T.pct(r['ic_inf'])} – {T.pct(r['ic_sup'])})"
                          "<extra></extra>",
        ))
    _linha_acaso(fig)
    _base(fig, h=420)
    fig.update_layout(legend=dict(y=-0.22))
    fig.update_xaxes(type="log", title="Tempo mediano por questão (s, escala log)", showgrid=True,
                     gridcolor=T.GRID, **_ticks_log(d["tempo_mediano"]))
    fig.update_yaxes(range=[0, 1], tickformat=".0%", title="Acurácia")
    return fig


# --------------------------------------------------------------------------
# Distribuição das respostas
# --------------------------------------------------------------------------
def desvio_letras(dl: pd.DataFrame, modelos: list[str]) -> go.Figure:
    """Diferença (p.p.) entre a frequência de cada letra no modelo e no gabarito."""
    letras = list("ABCDE")
    gab = dl[dl["serie"] == "Gabarito oficial"].set_index("letra")["pct"]
    linhas = [m for m in modelos if m in dl["serie"].unique()]
    z, txt, hov = [], [], []
    for m in linhas:
        s = dl[dl["serie"] == m].set_index("letra")
        row = [s.loc[l, "pct"] - gab[l] for l in letras]
        z.append(row)
        txt.append([("0" if round(v * 100) == 0 else T.pp(v, 0).replace(" p.p.", "")) for v in row])
        hov.append([f"<b>{m}</b><br>Letra {l}: {T.pct(s.loc[l, 'pct'])} das respostas "
                    f"({s.loc[l, 'n']} de {s.loc[l, 'total']})<br>Gabarito: {T.pct(gab[l])}<br>"
                    f"Diferença: {T.pp(s.loc[l, 'pct'] - gab[l])}" for l in letras])
    lim = max(0.05, float(np.nanmax(np.abs(z)))) if z else 0.1
    fig = go.Figure(go.Heatmap(
        z=z, x=[f"Letra {l}" for l in letras], y=linhas, zmin=-lim, zmax=lim, colorscale=T.DIV,
        text=txt, texttemplate="%{text}", textfont=dict(size=12), xgap=2, ygap=2,
        hovertext=hov, hovertemplate="%{hovertext}<extra></extra>",
        colorbar=dict(title=dict(text="p.p.", font=dict(size=11)), thickness=8, outlinewidth=0, len=0.8,
                      tickvals=[-lim, 0, lim], ticktext=[T.pp(-lim, 0), "0", T.pp(lim, 0)]),
    ))
    _base(fig, h=max(240, 44 * len(linhas) + 90), legenda=False)
    fig.update_yaxes(autorange="reversed", showgrid=False, tickfont=dict(color=T.INK))
    fig.update_xaxes(side="top", tickfont=dict(color=T.INK))
    return fig
