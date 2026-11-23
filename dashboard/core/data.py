"""Carregamento e validação dos dados do benchmark.

Fontes (somente leitura, nenhum arquivo original é alterado):
- data/processed/provas_tjdft_com_gabarito.csv  -> questões e gabarito oficial
- resultados/<execucao>/*.csv                    -> uma linha por (modelo, prova, questão)
- resultados/<execucao>/*.progresso.json         -> configuração de cada execução

A pasta resultados/invalidos/ é ignorada, conforme o README dessa pasta.

Regras de avaliação reproduzidas de src/teste_modelo_aut.py (merge_results):
- questão avaliável  = gabarito em A–E (gabarito "X" = anulada, fica fora);
- acerto             = letra extraída == gabarito e sem erro de inferência;
- sem letra válida e falha de inferência contam como NÃO acerto na acurácia.
O campo `acertou` gravado no CSV é conferido contra essa regra na validação.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

REPO = Path(__file__).resolve().parents[2]
QUESTOES_CSV = REPO / "data" / "processed" / "provas_tjdft_com_gabarito.csv"
RESULTADOS_DIR = REPO / "resultados"
PASTAS_IGNORADAS = {"invalidos"}
LETRAS = list("ABCDE")

# Situação de cada resposta (categorias mutuamente exclusivas)
ACERTO, ERRO, SEM_LETRA, FALHA, ANULADA = (
    "Acerto", "Erro", "Sem letra válida", "Falha de inferência", "Anulada")


@dataclass
class Benchmark:
    questoes: pd.DataFrame          # uma linha por (id_prova, Nquestao)
    respostas: pd.DataFrame         # uma linha por (modelo, id_prova, Nquestao)
    modelos: pd.DataFrame           # metadados por modelo
    familia: str | None = None      # família comum a todos os modelos, se houver
    alertas: list[str] = field(default_factory=list)


# --------------------------------------------------------------------------
# Nomes
# --------------------------------------------------------------------------
def rotulo_prova(id_prova: str) -> str:
    """'2015_1' -> '2015/1'; '2014' -> '2014' (nomenclatura dos arquivos originais)."""
    return id_prova.replace("_", "/")


def chave_prova(id_prova: str) -> tuple:
    return tuple(int(p) for p in re.findall(r"\d+", id_prova))


def nome_modelo(modelo: str, provedor: str) -> str:
    """Nome curto e estável a partir do identificador gravado no CSV."""
    base = modelo.split("/")[-1].lower()
    familia = "Gemma 4" if re.search(r"gemma-?4", base) else modelo.split(":")[0]
    tam = re.search(r"\b(e\d+b|\d+b-a\d+b|\d+b)\b", base.replace(":", " ").replace("-it", " "))
    tam = tam.group(1).upper() if tam else ""
    if "mlx" in base:
        quant = "MLX BF16"
    elif "q4_k_m" in base:
        quant = "Q4_K_M"
    elif "q8_0" in base:
        quant = "Q8_0"
    elif "bf16" in base:
        quant = "BF16"
    else:
        quant = ""
    partes = [f"{familia} {tam}".strip()]
    if quant:
        partes.append(quant)
    partes.append("OpenRouter" if provedor == "openrouter" else "local")
    return " · ".join(partes)


# --------------------------------------------------------------------------
# Leitura
# --------------------------------------------------------------------------
def _bool(s: pd.Series) -> pd.Series:
    return s.map({True: True, False: False, "True": True, "False": False}).astype("boolean")


def carregar_questoes(caminho: Path = QUESTOES_CSV) -> pd.DataFrame:
    q = pd.read_csv(caminho, dtype={"id_prova": str})
    q["gabarito"] = q["gabarito"].astype(str).str.strip().str.upper()
    q["avaliavel"] = q["gabarito"].isin(LETRAS)
    q["prova"] = q["id_prova"].map(rotulo_prova)
    q["alternativas_ausentes"] = q[LETRAS].isna().sum(axis=1)
    return q[["id_prova", "prova", "Nquestao", "enunciado", *LETRAS, "gabarito",
              "avaliavel", "alternativas_ausentes"]]


def _config_execucao(csv: Path) -> dict:
    js = csv.with_name(csv.name.replace(".csv", ".progresso.json"))
    if not js.exists():
        return {}
    with open(js, encoding="utf-8") as fh:
        cfg = json.load(fh).get("configuracao", {})
    return {
        "provedor": cfg.get("provedor", "ollama"),
        "temperatura": cfg.get("opcoes", {}).get("temperature"),
        "seed": cfg.get("opcoes", {}).get("seed"),
        "num_ctx": cfg.get("opcoes", {}).get("num_ctx"),
        "entrada_sha256": cfg.get("entrada_sha256"),
        "prompts_sha256": cfg.get("prompts_sha256"),
    }


def carregar(resultados_dir: Path = RESULTADOS_DIR, questoes_csv: Path = QUESTOES_CSV) -> Benchmark:
    questoes = carregar_questoes(questoes_csv)
    alertas: list[str] = []
    frames, metas = [], []

    for csv in sorted(resultados_dir.glob("*/*.csv")):
        if csv.parent.name in PASTAS_IGNORADAS:
            continue
        r = pd.read_csv(csv, dtype={"id_prova": str, "letra": str})
        cfg = _config_execucao(csv)
        provedor = cfg.get("provedor") or ("openrouter" if (r["carregamento"] == "openrouter").all() else "ollama")
        for modelo, g in r.groupby("modelo"):
            nome = nome_modelo(modelo, provedor)
            frames.append(g.assign(execucao=csv.parent.name, nome=nome))
            metas.append({"nome": nome, "modelo": modelo, "execucao": csv.parent.name,
                          "execucao_tipo": "Nuvem (OpenRouter)" if provedor == "openrouter" else "Local (Ollama)",
                          **cfg})

    if not frames:
        raise FileNotFoundError(f"Nenhum CSV de resultados encontrado em {resultados_dir}")

    r = pd.concat(frames, ignore_index=True)
    modelos = pd.DataFrame(metas).drop_duplicates("nome")

    # Se todos os modelos são da mesma família, o prefixo é retirado dos nomes
    # (a família é informada uma única vez no cabeçalho do dashboard).
    familias = {n.split(" · ")[0].rsplit(" ", 1)[0] for n in modelos["nome"]}
    familia_unica = familias.pop() if len(familias) == 1 else None
    if familia_unica:
        tira = lambda n: n[len(familia_unica) + 1:] if n.startswith(familia_unica + " ") else n  # noqa: E731
        r["nome"] = r["nome"].map(tira)
        modelos["nome"] = modelos["nome"].map(tira)
    modelos["familia"] = familia_unica
    if r.groupby("nome")["execucao"].nunique().gt(1).any():
        alertas.append("Há modelos com mais de uma execução; as respostas foram empilhadas.")

    # ---- validação contra o gabarito oficial ------------------------------------
    r = r.rename(columns={"gabarito": "gabarito_execucao", "acertou": "acertou_gravado",
                          "avaliavel": "avaliavel_execucao"})
    r = r.drop(columns=[c for c in ("prova",) if c in r.columns])
    r = r.merge(questoes[["id_prova", "Nquestao", "gabarito", "avaliavel", "prova"]],
                on=["id_prova", "Nquestao"], how="left", validate="many_to_one", indicator=True)
    sem_par = (r["_merge"] != "both").sum()
    if sem_par:
        alertas.append(f"{sem_par} respostas sem questão correspondente no gabarito oficial foram descartadas.")
        r = r[r["_merge"] == "both"]
    r = r.drop(columns="_merge")
    div = (r["gabarito_execucao"].astype(str).str.strip().str.upper() != r["gabarito"]).sum()
    if div:
        alertas.append(f"{div} respostas foram gravadas com gabarito diferente do gabarito oficial atual.")

    # ---- situação de cada resposta (regra original) -----------------------------
    r["letra"] = r["letra"].where(r["letra"].isin(LETRAS))
    r["processada"] = _bool(r["processada"]).fillna(False).astype(bool)
    falha = r["erro"].notna()
    sem_letra = r["letra"].isna() & ~falha
    acerto = (r["letra"] == r["gabarito"]) & ~falha
    r["situacao"] = ERRO
    r.loc[sem_letra, "situacao"] = SEM_LETRA
    r.loc[falha, "situacao"] = FALHA
    r.loc[acerto, "situacao"] = ACERTO
    r.loc[~r["avaliavel"], "situacao"] = ANULADA
    r["acertou"] = (r["situacao"] == ACERTO).astype(int)

    gravado = _bool(r["acertou_gravado"])
    aval = r["avaliavel"] & r["processada"]
    inconsist = (gravado[aval].astype(int) != r.loc[aval, "acertou"]).sum()
    if inconsist:
        alertas.append(f"{inconsist} respostas têm `acertou` gravado diferente da regra original recalculada.")
    nao_proc = (~r["processada"]).sum()
    if nao_proc:
        alertas.append(f"{nao_proc} questões não foram processadas em alguma execução (execução parcial).")

    for c in ["tempo_s", "tokens_prompt", "tokens_saida"]:
        r[c] = pd.to_numeric(r[c], errors="coerce")

    cols = ["nome", "modelo", "execucao", "id_prova", "prova", "Nquestao", "gabarito", "avaliavel",
            "processada", "letra", "situacao", "acertou", "resposta_bruta", "erro", "tempo_s",
            "tokens_prompt", "tokens_saida", "possivel_truncamento", "carregamento"]
    r = r[cols].reset_index(drop=True)
    return Benchmark(questoes=questoes, respostas=r, modelos=modelos.reset_index(drop=True),
                     familia=familia_unica, alertas=alertas)


def notas_qualidade(b: Benchmark) -> list[str]:
    """Inconsistências observadas nos dados — documentadas, não corrigidas."""
    notas = list(b.alertas)
    r, q, m = b.respostas, b.questoes, b.modelos

    # questões com alternativa ausente no dataset
    for _, row in q[q["alternativas_ausentes"] > 0].iterrows():
        falt = [l for l in LETRAS if pd.isna(row[l])]
        notas.append(f"Prova {row['prova']}, questão {row['Nquestao']}: alternativa(s) {', '.join(falt)} "
                     "ausente(s) no dataset processado; o modelo recebeu a questão sem essa(s) alternativa(s).")

    # falhas de inferência
    for _, row in r[r["situacao"] == FALHA].iterrows():
        notas.append(f"{row['nome']}: falha de inferência na prova {row['prova']}, questão {row['Nquestao']} "
                     f"(\"{str(row['erro'])[:90]}\"). Pela regra original, conta como não acerto.")

    # respostas sem letra válida
    sl = r[r["situacao"] == SEM_LETRA]
    for nome, g in sl.groupby("nome"):
        vazias = g["resposta_bruta"].isna().sum()
        itens = ", ".join(f"{p} Q{n}" for p, n in zip(g["prova"], g["Nquestao"]))
        extra = f" ({vazias} com resposta vazia)" if vazias else " (texto fora do formato \"Resposta: <letra>\")"
        notas.append(f"{nome}: {len(g)} resposta(s) sem letra válida{extra}: {itens}. Contam como não acerto.")

    # base de entrada diferente
    if "entrada_sha256" in m and m["entrada_sha256"].nunique() > 1:
        ref = m["entrada_sha256"].mode().iat[0]
        for _, row in m[m["entrada_sha256"] != ref].iterrows():
            notas.append(f"{row['nome']}: o hash da base de entrada (entrada_sha256) difere das demais "
                         "execuções. A causa não está documentada no repositório; os enunciados e "
                         "gabaritos gravados no CSV dessa execução são idênticos aos atuais.")

    # tokens de saída na nuvem
    for nome in m.loc[m["execucao_tipo"].str.startswith("Nuvem"), "nome"]:
        med = r.loc[r["nome"] == nome, "tokens_saida"].median()
        notas.append(f"{nome}: tokens de saída com mediana {med:.0f}; o provedor não informa tokens de "
                     "raciocínio, então essa contagem não é comparável à dos modelos locais. "
                     "`possivel_truncamento` não é medido nessa execução.")
    return notas
