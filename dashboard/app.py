"""Dashboard Streamlit — Benchmark de LLMs nas provas do TJDFT.

Executar a partir da raiz do repositório:
    streamlit run dashboard/app.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent))

from core import charts as C  # noqa: E402
from core import data as D  # noqa: E402
from core import metrics as M  # noqa: E402
from core import theme as T  # noqa: E402

st.set_page_config(page_title="Benchmark LLM · TJDFT", page_icon="⚖️", layout="wide",
                   initial_sidebar_state="expanded")
st.markdown(T.CSS, unsafe_allow_html=True)

PLOTLY_CFG = {"displaylogo": False, "responsive": True,
              "toImageButtonOptions": {"format": "png", "scale": 2}}


# ==========================================================================
# Dados (cache invalidado quando algum arquivo de resultados muda)
# ==========================================================================
def _assinatura() -> tuple:
    arquivos = [D.QUESTOES_CSV, *sorted(D.RESULTADOS_DIR.glob("*/*.csv")),
                *sorted(D.RESULTADOS_DIR.glob("*/*.json"))]
    return tuple((str(p), p.stat().st_mtime_ns) for p in arquivos if p.exists())


@st.cache_data(show_spinner="Carregando resultados do benchmark…")
def carregar(_assin: tuple):
    b = D.carregar()
    return b.questoes, b.respostas, b.modelos, b.familia, D.notas_qualidade(b)


QUESTOES, RESP, MODELOS_META, FAMILIA, NOTAS = carregar(_assinatura())

TODOS_MODELOS = sorted(RESP["nome"].unique(), key=lambda n: ("OpenRouter" in n, n))
CORES = T.cores_modelos(TODOS_MODELOS)
PROVAS = sorted(QUESTOES["id_prova"].unique(), key=D.chave_prova)
ROTULO = dict(zip(QUESTOES["id_prova"], QUESTOES["prova"]))
NUMEROS = {p: sorted(QUESTOES.loc[QUESTOES["id_prova"] == p, "Nquestao"].astype(int).tolist()) for p in PROVAS}


# ==========================================================================
# Estado dos filtros
# ==========================================================================
# Restaurar = recriar o widget com nova chave (evita alterar via Session State um widget com valor padrão).
st.session_state.setdefault("_v", 0)                      # versão global (botão "Restaurar todos")
st.session_state.setdefault("_vp", {p: 0 for p in PROVAS})  # versão por prova (botão "Tudo")


def _rk(p: str) -> str:
    return f"rng_{p}_{st.session_state['_v']}_{st.session_state['_vp'][p]}"


def _reset_intervalo(p: str) -> None:
    st.session_state["_vp"][p] += 1


def _reset_tudo() -> None:
    st.session_state["_v"] += 1


def _lacunas(nums: list[int]) -> list[int]:
    return sorted(set(range(nums[0], nums[-1] + 1)) - set(nums))


# ==========================================================================
# Barra lateral
# ==========================================================================
with st.sidebar:
    st.markdown("""<div class="brand"><div class="brand-mark">TJ</div><div>
        <div class="brand-name">Benchmark LLM</div><div class="brand-sub">Provas do TJDFT</div></div></div>""",
                unsafe_allow_html=True)

    st.markdown('<div class="side-label">Modelos</div>', unsafe_allow_html=True)
    modelos_sel = st.multiselect("Modelos", TODOS_MODELOS, default=TODOS_MODELOS, key=f"f_modelos_{st.session_state['_v']}",
                                 label_visibility="collapsed", placeholder="Selecione um ou mais modelos")

    st.markdown('<div class="side-label">Provas</div>', unsafe_allow_html=True)
    rotulos = [ROTULO[p] for p in PROVAS]
    provas_rot = st.multiselect("Provas", rotulos, default=rotulos, key=f"f_provas_{st.session_state['_v']}",
                                label_visibility="collapsed", placeholder="Selecione uma ou mais provas")
    provas_sel = [p for p in PROVAS if ROTULO[p] in provas_rot]

    intervalos: dict[str, tuple[int, int]] = {}
    if provas_sel:
        st.markdown('<div class="side-label">Intervalo de questões por prova</div>', unsafe_allow_html=True)
    for p in provas_sel:
        nums = NUMEROS[p]
        ini, fim = st.select_slider(
            f"Prova {ROTULO[p]}", options=nums, value=(nums[0], nums[-1]), key=_rk(p),
            help=f"Nº oficial da questão (cabeçalho \"QUESTÃO N\" da prova). "
                 f"Disponíveis: {nums[0]}–{nums[-1]} ({len(nums)} questões).")
        q = QUESTOES[(QUESTOES["id_prova"] == p) & QUESTOES["Nquestao"].between(ini, fim)]
        val, anul = int(q["avaliavel"].sum()), int((~q["avaliavel"]).sum())
        c1, c2 = st.columns([3, 1.25], vertical_alignment="center")
        c1.markdown(f'<div class="range-meta">Q{ini}–Q{fim} · <b>{len(q)}</b> questões '
                    f'({val} válidas, {anul} anuladas)</div>', unsafe_allow_html=True)
        c2.button("Tudo", key=f"rst_{p}", on_click=_reset_intervalo, args=(p,),
                  disabled=(ini, fim) == (nums[0], nums[-1]), width="stretch",
                  help="Restaurar todas as questões desta prova")
        if _lacunas(nums):
            st.caption(f"Numeração com lacunas nesta prova: {_lacunas(nums)}")
        intervalos[p] = (ini, fim)

    st.markdown('<div style="height:.6rem"></div>', unsafe_allow_html=True)
    st.button("Restaurar todos os filtros", on_click=_reset_tudo, width="stretch")


# ==========================================================================
# Recorte único usado por TODA a página
# ==========================================================================
DF = M.filtrar(RESP, modelos_sel, intervalos)
MODS = [m for m in TODOS_MODELOS if m in modelos_sel]
RES = M.resumo_modelos(DF)
ORDEM_RANK = RES["nome"].tolist() if not RES.empty else MODS


def secao(num: str, titulo: str, nota: str = "") -> None:
    st.markdown(f'<div class="sec"><div class="sec-title"><span class="sec-num">{num}</span>{titulo}</div>'
                f'<div class="sec-note">{nota}</div></div>', unsafe_allow_html=True)


def nota(texto: str) -> None:
    st.markdown(f'<div class="note">{texto}</div>', unsafe_allow_html=True)


def vazio(texto: str) -> None:
    st.markdown(f'<div class="empty">{texto}</div>', unsafe_allow_html=True)


def dot(nome: str) -> str:
    return f'<span class="dot" style="background:{CORES[nome]}"></span>'


def grafico(fig) -> None:
    st.plotly_chart(fig, width="stretch", config=PLOTLY_CFG)


# ---- Cabeçalho -----------------------------------------------------------
st.markdown('<div class="eyebrow">Benchmark de modelos de linguagem</div>'
            '<div class="page-title">Desempenho de LLMs nas provas do TJDFT</div>'
            f'<div class="page-sub">Comparação entre modelos{" da família <b>" + FAMILIA + "</b>" if FAMILIA else ""}, '
            'com base exclusivamente nos resultados registrados em <code>resultados/</code> do repositório.</div>',
            unsafe_allow_html=True)

chips = [f'<span class="chip"><b>{len(MODS)}</b> de {len(TODOS_MODELOS)} modelos</span>']
for p in provas_sel:
    a, b = intervalos[p]
    full = (a, b) == (NUMEROS[p][0], NUMEROS[p][-1])
    chips.append(f'<span class="chip"><b>{ROTULO[p]}</b> · Q{a}–Q{b}{"" if full else " (recorte)"}</span>')
st.markdown(f'<div class="chips">{"".join(chips)}</div>', unsafe_allow_html=True)

if DF.empty:
    vazio("Selecione ao menos um modelo e uma prova na barra lateral para iniciar a análise.")
    st.stop()

EV = M.avaliaveis(DF)
QUESTOES_REC = DF.drop_duplicates(["id_prova", "Nquestao"])
n_validas = int(QUESTOES_REC["avaliavel"].sum())
n_anuladas = int((~QUESTOES_REC["avaliavel"]).sum())
denominadores = RES.set_index("nome")["avaliadas"]
mesmo_universo = denominadores.nunique() <= 1


# ==========================================================================
# 1 · Visão geral
# ==========================================================================
def kpi(label: str, valor: str, rodape: str = "", small: bool = False) -> str:
    return (f'<div class="kpi"><div class="kpi-label">{label}</div>'
            f'<div class="kpi-value{" small" if small else ""}">{valor}</div>'
            f'<div class="kpi-foot">{rodape}</div></div>')


if n_validas == 0:
    melhor_html = kpi("Melhor modelo", "n/d", "sem questões válidas no recorte")
    media_html = kpi("Acurácia média", "n/d", "sem questões válidas no recorte")
else:
    topo = RES.iloc[0]
    empatados = RES[RES["acuracia"] == topo["acuracia"]]["nome"].tolist()
    if len(empatados) > 1:
        melhor_html = kpi("Melhor modelo", f"Empate ({len(empatados)})",
                          f"{T.pct(topo['acuracia'])} · " + ", ".join(empatados), small=True)
    else:
        melhor_html = kpi("Melhor modelo", f"{dot(topo['nome'])}{topo['nome']}",
                          f"{T.pct(topo['acuracia'])} · IC 95% {T.pct(topo['ic_inf'], 0)}–{T.pct(topo['ic_sup'], 0)}",
                          small=True)
    media = RES["acuracia"].mean()
    media_html = kpi("Acurácia média", T.pct(media),
                     f"média simples de {len(RES)} modelo(s)" + ("" if mesmo_universo else " · denominadores diferem"))

tempo_med = DF["tempo_s"].median()
rapido = RES.dropna(subset=["tempo_mediano"]).sort_values("tempo_mediano")
html = "".join([
    melhor_html, media_html,
    kpi("Questões avaliadas", T.num(n_validas), f"de {len(QUESTOES_REC)} no recorte · {n_anuladas} anuladas excluídas"),
    kpi("Provas", str(len(provas_sel)), " · ".join(ROTULO[p] for p in provas_sel)),
    kpi("Tempo mediano", T.seg(tempo_med),
        f"mais rápido: {rapido.iloc[0]['nome']} ({T.seg(rapido.iloc[0]['tempo_mediano'])})" if len(rapido) else ""),
])
st.markdown(f'<div class="kpis">{html}</div>', unsafe_allow_html=True)

if not mesmo_universo:
    nota("Atenção: os modelos selecionados têm números diferentes de questões avaliadas no recorte "
         f"({', '.join(f'{n}: {v}' for n, v in denominadores.items())}). As acurácias não são diretamente comparáveis.")


# ==========================================================================
# 2 · Ranking + comparação direta
# ==========================================================================
secao("01", "Ranking de acurácia", "acertos ÷ questões válidas do recorte · IC 95% de Wilson")
col_rank, col_duel = st.columns([1.65, 1], gap="medium")
with col_rank:
    if n_validas == 0:
        vazio("O recorte selecionado contém apenas questões anuladas; a acurácia não pode ser calculada.")
    else:
        grafico(C.ranking(RES, CORES))

with col_duel:
    if len(MODS) < 2 or n_validas == 0:
        vazio("Selecione dois ou mais modelos para a comparação direta pareada.")
    else:
        chave = "|".join(MODS)
        a = st.selectbox("Modelo A", ORDEM_RANK, index=0, key=f"duelA_{chave}")
        b = st.selectbox("Modelo B", [m for m in ORDEM_RANK if m != a], index=0, key=f"duelB_{chave}_{a}")
        cp = M.comparacao_pareada(DF, a, b)
        if not cp:
            vazio("Não há questões válidas em comum entre os dois modelos no recorte.")
        else:
            sig = cp["p_valor"] < 0.05
            st.markdown(f"""<div class="duel">
              <div style="font-size:.78rem;color:{T.INK_3};text-transform:uppercase;letter-spacing:.07em;font-weight:600">
              Diferença de acurácia (A − B)</div>
              <div class="duel-big">{T.pp(cp['diferenca'])}</div>
              <div style="font-size:.8rem;color:{T.INK_2};margin-bottom:.5rem">
              {"Diferença estatisticamente significativa" if sig else "Diferença não significativa"} ao nível de 5%
              · McNemar exato {"p = " + T.num(cp['p_valor'], 4) if cp['p_valor'] >= 1e-4 else "p < 0,0001"}</div>
              <div class="duel-row"><span>{dot(a)}{a}</span><b>{T.pct(cp['acc_a'])}</b></div>
              <div class="duel-row"><span>{dot(b)}{b}</span><b>{T.pct(cp['acc_b'])}</b></div>
              <div class="duel-row"><span>Questões pareadas</span><b>{cp['n']}</b></div>
              <div class="duel-row"><span>Só A acertou</span><b>{cp['so_a']}</b></div>
              <div class="duel-row"><span>Só B acertou</span><b>{cp['so_b']}</b></div>
              <div class="duel-row"><span>Ambos acertaram · nenhum acertou</span><b>{cp['ambos']} · {cp['nenhum']}</b></div>
            </div>""", unsafe_allow_html=True)


# ==========================================================================
# 3 · Evolução por prova
# ==========================================================================
secao("02", "Desempenho por prova", "acurácia calculada separadamente em cada prova")
PP = M.por_prova(DF)
if PP.empty:
    vazio("Sem questões válidas no recorte para calcular a acurácia por prova.")
else:
    ordem_rot = [ROTULO[p] for p in provas_sel]
    c1, c2 = st.columns([1.45, 1], gap="medium")
    with c1:
        grafico(C.evolucao(PP, ordem_rot, CORES, MODS))
    with c2:
        tab = PP.pivot_table(index="nome", columns="prova", values="acuracia").reindex(columns=ordem_rot)
        cons = M.consistencia(PP).set_index("nome")
        if len(ordem_rot) > 1:
            tab["Amplitude"] = cons["amplitude"]
        tab = tab.reindex([m for m in ORDEM_RANK if m in tab.index])
        tab.index.name = "Modelo"
        tab = tab.reset_index()
        sty = tab.style.format(lambda v: T.pct(v) if v == v else "n/d", subset=ordem_rot)
        if "Amplitude" in tab:
            sty = sty.format(lambda v: T.pp(v).replace("+", ""), subset=["Amplitude"])
        st.dataframe(sty, width="stretch", hide_index=True, height=min(420, 35 * (len(tab) + 1) + 3),
                     column_config={"Modelo": st.column_config.TextColumn(width="medium")})
        st.caption("Amplitude = maior − menor acurácia entre as provas selecionadas (menor = mais estável). "
                   "Cada prova usa seu próprio denominador; as provas estão em ordem cronológica, "
                   "sem espaçamento temporal proporcional.")


# ==========================================================================
# Análises detalhadas
# ==========================================================================
secao("03", "Análises detalhadas")
abas = st.tabs(["Ao longo da prova", "Questões", "Concordância", "Tempo e eficiência",
                "Distribuição das respostas", "Tabelas", "Metodologia e dados"])

# ---- Acumulada -----------------------------------------------------------
with abas[0]:
    AC = M.acumulada(DF)
    if AC.empty:
        vazio("Sem questões válidas no recorte.")
    else:
        provas_ac = [(p, ROTULO[p]) for p in provas_sel if p in AC["id_prova"].unique()]
        grafico(C.acumulada(AC, provas_ac, CORES, MODS))
        nota("Cada prova tem seu próprio painel e a acurácia acumulada recomeça em cada uma: as sequências "
             "não são concatenadas. O eixo horizontal é o número oficial da questão; questões anuladas "
             "não entram no cálculo. As oscilações iniciais refletem poucos itens acumulados.")

# ---- Questões ------------------------------------------------------------
with abas[1]:
    PQ = M.por_questao(DF)
    if PQ.empty:
        vazio("Sem questões válidas no recorte.")
    else:
        nm = len(MODS)
        grupos = PQ["grupo"].value_counts()
        cards = "".join([
            kpi("Todos acertaram", T.num(grupos.get("Todos acertaram", 0)), f"{nm} de {nm} modelos"),
            kpi("Maioria acertou", T.num(grupos.get("Maioria acertou", 0)), "mais da metade, não todos"),
            kpi("Minoria acertou", T.num(grupos.get("Minoria acertou", 0)), "pelo menos um, até a metade"),
            kpi("Nenhum acertou", T.num(grupos.get("Nenhum acertou", 0)), "zero acertos"),
            kpi("Respostas divergentes", T.num(int(PQ["divergente"].sum())),
                "modelos deram respostas diferentes" if nm > 1 else "requer 2+ modelos"),
        ])
        st.markdown(f'<div class="kpis">{cards}</div>', unsafe_allow_html=True)
        c1, c2 = st.columns([1, 1.6], gap="medium")
        with c1:
            st.markdown("**Distribuição: quantos modelos acertaram cada questão**")
            grafico(C.distribuicao_acertos(PQ, nm))
        with c2:
            st.markdown("**Mapa de respostas por questão**")
            prova_mapa = st.radio("Prova do mapa", [ROTULO[p] for p in provas_sel], horizontal=True,
                                  label_visibility="collapsed", key="mapa_prova")
            grafico(C.mapa_questoes(DF, prova_mapa, MODS))
            n_anul_mapa = int(((QUESTOES_REC["prova"] == prova_mapa) & ~QUESTOES_REC["avaliavel"]).sum())
            if n_anul_mapa:
                st.caption(f"{n_anul_mapa} questão(ões) anulada(s) desta prova omitida(s) do mapa.")
            leg = " ".join(f'<span class="chip"><span class="dot" style="background:{c};border-radius:2px"></span>{k}</span>'
                           for k, c in T.SIT_CORES.items())
            st.markdown(f'<div class="chips">{leg}</div>', unsafe_allow_html=True)
        st.caption("Grupos definidos apenas pela contagem de acertos entre os modelos selecionados — sem "
                   "classificação subjetiva de dificuldade. Divergente = nem todos os modelos deram a mesma "
                   "resposta (sem letra conta como resposta diferente).")


# ---- Concordância ----------------------------------------------------------
with abas[2]:
    if len(MODS) < 2:
        vazio("Selecione dois ou mais modelos para calcular a concordância.")
    elif EV.empty:
        vazio("Sem questões válidas no recorte.")
    else:
        modo = st.segmented_control(
            "Métrica", ["Mesma letra", "Mesma letra errada"], default="Mesma letra", key="conc_modo",
            label_visibility="collapsed")
        modo = modo or "Mesma letra"
        prop, den = M.concordancia(DF, ORDEM_RANK, "erro" if modo == "Mesma letra errada" else "letra")
        c1, c2 = st.columns([1.6, 1], gap="medium")
        with c1:
            grafico(C.matriz_concordancia(prop, den, modo))
        with c2:
            nota("<b>Concordância não é acerto.</b> “Mesma letra” mede quantas vezes dois modelos escolheram "
                 "a mesma alternativa, certa ou errada. “Mesma letra errada” isola os erros em comum: "
                 "valores altos indicam que os modelos tendem a cair nas mesmas alternativas incorretas.")
            pares = []
            for i, x in enumerate(prop.index):
                for y in prop.columns[i + 1:]:
                    pares.append((x, y, prop.loc[x, y], den.loc[x, y]))
            pares = sorted(pares, key=lambda t: -t[2])[:5]
            linhas = "".join(f'<div class="duel-row"><span>{dot(x)}{x}<br>{dot(y)}{y}</span><b>{T.pct(v)}</b></div>'
                             for x, y, v, _ in pares)
            st.markdown(f'<div class="duel"><div style="font-weight:600;color:{T.INK};margin-bottom:.3rem">'
                        f'Pares mais semelhantes</div>{linhas}</div>', unsafe_allow_html=True)
            st.caption("Base de cada par: questões válidas em que ambos deram letra válida.")


# ---- Tempo ---------------------------------------------------------------
with abas[3]:
    if DF["tempo_s"].notna().sum() == 0:
        vazio("Não há tempos registrados para o recorte.")
    else:
        c1, c2 = st.columns(2, gap="medium")
        with c1:
            st.markdown("**Velocidade × acurácia**")
            grafico(C.velocidade_acuracia(RES, CORES))
        with c2:
            st.markdown("**Distribuição do tempo por questão**")
            grafico(C.tempo_distribuicao(DF, CORES, ORDEM_RANK))
        nota("Tempo = <code>tempo_s</code> gravado pelo benchmark para cada chamada, em todas as questões do "
             "recorte (inclusive anuladas, que também foram respondidas). Os arquivos de progresso mostram que "
             "as execuções foram feitas em máquinas diferentes e o hardware não é registrado; o modelo via "
             "OpenRouter inclui latência de rede. Compare tempos com cautela. "
             "<b>O repositório não contém dados de custo</b>, por isso nenhuma relação de custo é apresentada.")


# ---- Distribuição das respostas -------------------------------------------
with abas[4]:
    DL = M.distribuicao_letras(DF)
    if DL.empty:
        vazio("Sem questões válidas no recorte.")
    else:
        gab = DL[DL["serie"] == "Gabarito oficial"].set_index("letra")
        chips_g = "".join(f'<span class="chip">Gabarito <b>{l}</b> · {T.pct(gab.loc[l, "pct"])} '
                          f'({gab.loc[l, "n"]})</span>' for l in "ABCDE")
        st.markdown(f'<div class="chips">{chips_g}</div>', unsafe_allow_html=True)
        c1, c2 = st.columns([1.6, 1], gap="medium")
        with c1:
            grafico(C.desvio_letras(DL, ORDEM_RANK))
        with c2:
            nota("Cada célula mostra quanto a frequência de uma letra nas respostas do modelo se afasta da "
                 "frequência dessa letra no gabarito oficial, nas mesmas questões válidas (em pontos "
                 "percentuais). Azul = o modelo escolhe a letra mais do que o gabarito; laranja = menos. "
                 "Questões anuladas ficam fora.")
            sl = DL[(DL["letra"] == "Sem letra") & (DL["n"] > 0)]
            if len(sl):
                st.caption("Respostas sem letra válida no recorte (fora do cálculo das letras): " +
                           "; ".join(f"{r.serie}: {r.n}" for r in sl.itertuples()))


# ---- Tabelas ---------------------------------------------------------------
def _fmt_int(v):
    return T.num(v) if v == v else "n/d"


with abas[5]:
    visao = st.segmented_control("Visão", ["Agregado", "Por prova"], default="Agregado", key="tab_visao",
                                 label_visibility="collapsed") or "Agregado"
    if visao == "Agregado":
        t = RES.copy()
        t["Provas · intervalo"] = " · ".join(f"{ROTULO[p]} Q{intervalos[p][0]}–{intervalos[p][1]}" for p in provas_sel)
    else:
        linhas = []
        for p in provas_sel:
            sub = DF[DF["id_prova"] == p]
            if sub.empty:
                continue
            r = M.resumo_modelos(sub)
            r["Provas · intervalo"] = f"{ROTULO[p]} Q{intervalos[p][0]}–{intervalos[p][1]}"
            linhas.append(r)
        t = pd.concat(linhas, ignore_index=True) if linhas else RES.iloc[0:0]
    t = t.rename(columns={"nome": "Modelo", "avaliadas": "Avaliadas", "acertos": "Acertos", "acuracia": "Acurácia",
                          "erros": "Erros", "sem_letra": "Sem letra", "falhas": "Falhas", "anuladas": "Anuladas",
                          "tempo_mediano": "Tempo med. (s)", "tokens_entrada_med": "Tokens entrada (med.)",
                          "tokens_saida_med": "Tokens saída (med.)"})
    t["IC 95%"] = [f"{T.pct(a, 1)} – {T.pct(b, 1)}" if a == a else "n/d" for a, b in zip(t["ic_inf"], t["ic_sup"])]
    cols = ["Modelo", *(["Provas · intervalo"] if visao == "Por prova" else []), "Avaliadas", "Acertos", "Acurácia", "IC 95%", "Erros", "Sem letra",
            "Falhas", "Anuladas", "Tempo med. (s)", "Tokens entrada (med.)", "Tokens saída (med.)"]
    t = t[cols]
    sty = (t.style
           .format({"Acurácia": lambda v: T.pct(v) if v == v else "n/d",
                    "Tempo med. (s)": lambda v: T.num(v, 1) if v == v else "n/d",
                    "Tokens entrada (med.)": _fmt_int, "Tokens saída (med.)": _fmt_int})
           .bar(subset=["Acurácia"], color="#cfe0f6", vmin=0, vmax=1))
    st.dataframe(sty, width="stretch", hide_index=True,
                 height=min(560, 36 * (len(t) + 1) + 4))
    if visao == "Agregado":
        st.caption("Recorte: " + " · ".join(f"{ROTULO[p]} Q{intervalos[p][0]}–{intervalos[p][1]}" for p in provas_sel))
    st.caption("Clique no cabeçalho para ordenar. Erros = letra válida diferente do gabarito. Sem letra e falhas "
               "contam como não acerto (regra original) e são mostradas à parte. Tokens de saída do modelo via "
               "OpenRouter não incluem raciocínio e não são comparáveis aos locais.")

    st.markdown("**Respostas por questão**")
    PQ2 = M.por_questao(DF)
    filtro = st.segmented_control("Mostrar", ["Todas", "Nenhum acertou", "Minoria acertou", "Divergentes",
                                              "Todos acertaram", "Anuladas"], default="Todas",
                                  key="tab_q_filtro", label_visibility="collapsed") or "Todas"
    wide = DF.pivot_table(index=["id_prova", "prova", "Nquestao"], columns="nome", values="letra",
                          aggfunc="first").reindex(columns=ORDEM_RANK)
    sit = DF.pivot_table(index=["id_prova", "prova", "Nquestao"], columns="nome", values="situacao",
                         aggfunc="first").reindex(columns=ORDEM_RANK)
    base = (QUESTOES_REC[["id_prova", "prova", "Nquestao", "gabarito"]]
            .merge(QUESTOES[["id_prova", "Nquestao", "enunciado"]], on=["id_prova", "Nquestao"])
            .set_index(["id_prova", "prova", "Nquestao"]))
    if not PQ2.empty:
        base = base.join(PQ2.set_index(["id_prova", "prova", "Nquestao"])[["acertos", "modelos", "grupo", "divergente"]])
    else:
        base = base.assign(acertos=pd.NA, modelos=pd.NA, grupo=pd.NA, divergente=False)
    base = base.join(wide.fillna("—"))
    base = base.reset_index().sort_values(["id_prova", "Nquestao"], key=lambda s: s.map(D.chave_prova)
                                          if s.name == "id_prova" else s)
    if filtro == "Divergentes":
        base = base[base["divergente"] == True]  # noqa: E712
    elif filtro == "Anuladas":
        base = base[base["gabarito"] == "X"]
    elif filtro != "Todas":
        base = base[base["grupo"] == filtro]
    base["Acertos"] = [f"{int(a)}/{int(n)}" if pd.notna(a) else "anulada" for a, n in zip(base["acertos"], base["modelos"])]
    base["Enunciado"] = base["enunciado"].astype(str).str.replace(r"\s+", " ", regex=True).str.slice(0, 110) + "…"
    show = base.rename(columns={"prova": "Prova", "Nquestao": "Questão", "gabarito": "Gabarito"})[
        ["Prova", "Questão", "Gabarito", "Acertos", *[m for m in ORDEM_RANK if m in base.columns], "Enunciado"]]
    sit_map = sit.reset_index().set_index(["prova", "Nquestao"])
    cor_sit = {"Acerto": "background-color:#dbe8f8;color:#0d366b;font-weight:600",
               "Erro": "background-color:#fbe7dd;color:#8a2c0b",
               "Sem letra válida": "background-color:#fbefd2;color:#6b4a00",
               "Falha de inferência": "background-color:#ecebe6;color:#56554f",
               "Anulada": "color:#8a8983"}

    def _estilo(row):
        out = [""] * len(row)
        for i, c in enumerate(row.index):
            if c in sit_map.columns:
                s = sit_map.loc[(row["Prova"], row["Questão"]), c] if (row["Prova"], row["Questão"]) in sit_map.index else None
                out[i] = cor_sit.get(s, "")
        return out

    st.dataframe(show.style.apply(_estilo, axis=1), width="stretch", hide_index=True, height=440,
                 column_config={"Enunciado": st.column_config.TextColumn(width="large"),
                                "Questão": st.column_config.NumberColumn(format="%d")})
    st.caption(f"{len(show)} questões. Azul = acerto · laranja-claro = erro · amarelo = sem letra válida · "
               "cinza = falha de inferência. “—” = sem resposta registrada.")
    st.download_button("Baixar tabela por questão (CSV)", show.to_csv(index=False).encode("utf-8-sig"),
                       file_name="respostas_por_questao.csv", mime="text/csv")


# ---- Metodologia -----------------------------------------------------------
with abas[6]:
    c1, c2 = st.columns([1.2, 1], gap="large")
    with c1:
        st.markdown("""
**Como os indicadores são calculados**

- **Questão válida (avaliável):** gabarito oficial entre A e E. Questões com gabarito **X** (anuladas) ficam
  fora de todos os denominadores — não contam como acerto nem como erro.
- **Acerto:** letra extraída pelo benchmark igual ao gabarito e sem erro de inferência (regra de
  `merge_results` em `src/teste_modelo_aut.py`, reproduzida sem alteração).
- **Sem letra válida / falha de inferência:** pela regra original, entram no denominador como **não acerto**.
  O dashboard as mantém nessa condição, mas sempre as contabiliza em colunas próprias, separadas dos erros.
- **Acurácia agregada:** total de acertos ÷ total de questões válidas do recorte (razão global). **Não** é a
  média das acurácias por prova. A acurácia **por prova** usa o denominador de cada prova.
- **Acurácia média (indicador):** média simples das acurácias agregadas dos modelos selecionados. Só é
  comparável porque todos têm o mesmo denominador — se isso mudar, o painel avisa.
- **IC 95%:** intervalo de Wilson para proporção binomial, tratando cada questão como um ensaio. Reflete
  só a variação amostral das questões; não captura variação entre execuções (cada modelo rodou uma vez,
  com temperatura 0 e seed 42).
- **Comparação direta:** pareada nas mesmas questões; teste exato de McNemar sobre as questões em que só
  um dos modelos acertou.
- **Intervalo de questões:** usa o número oficial (`Nquestao`), extraído do cabeçalho “QUESTÃO N” de cada
  prova pelo parser. Em todas as provas atuais a numeração é contínua de 1 a 100, e as linhas do dataset
  estão na mesma ordem. Todos os indicadores, gráficos e tabelas usam o mesmo recorte.
""")
    with c2:
        st.markdown("**Notas de qualidade dos dados**")
        if NOTAS:
            st.markdown("\n".join(f"- {n}" for n in NOTAS))
        else:
            st.caption("Nenhuma inconsistência encontrada.")
        st.markdown("**Execuções carregadas**")
        meta = MODELOS_META.copy()
        meta["Modelo"] = meta["nome"]
        meta = meta.set_index("Modelo").reindex(TODOS_MODELOS).reset_index()
        meta = meta.rename(columns={"modelo": "Identificador", "execucao": "Pasta", "execucao_tipo": "Execução",
                                    "temperatura": "Temp.", "seed": "Seed", "num_ctx": "Contexto"})
        st.dataframe(meta[["Modelo", "Identificador", "Execução", "Pasta", "Temp.", "Seed", "Contexto"]],
                     width="stretch", hide_index=True,
                     column_config={"Contexto": st.column_config.NumberColumn(format="%d")})
        st.caption("Não incluídos: `resultados/invalidos/` (merge antigo incorreto, conforme o README da pasta). "
                   "O repositório não traz classificação das questões por área do Direito, por isso ela não "
                   "é apresentada.")
