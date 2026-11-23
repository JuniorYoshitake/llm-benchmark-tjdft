"""Testes do dashboard (dados reais do repositório + interface via streamlit.testing).

Executar a partir da raiz do repositório:
    python -m unittest discover -s dashboard/tests -v
"""
from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

DASH = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DASH))

from core import data as D  # noqa: E402
from core import metrics as M  # noqa: E402

B = D.carregar()
R = B.respostas
TODOS = sorted(R["nome"].unique())
PROVAS = sorted(R["id_prova"].unique())
FULL = {p: (1, 100) for p in PROVAS}


class TestDados(unittest.TestCase):
    def test_execucoes_validas(self):
        self.assertEqual(len(TODOS), 7)
        self.assertTrue(R.groupby("nome").size().eq(300).all())
        self.assertNotIn("invalidos", set(R["execucao"]))

    def test_numeracao_real(self):
        for p in PROVAS:
            nums = sorted(B.questoes.loc[B.questoes["id_prova"] == p, "Nquestao"])
            self.assertEqual(nums, list(range(1, 101)))

    def test_regra_original_de_acerto(self):
        # o acerto recalculado coincide com o campo `acertou` gravado pelo benchmark
        self.assertEqual(B.alertas, [])

    def test_anuladas(self):
        self.assertEqual(int((~B.questoes["avaliavel"]).sum()), 22)
        self.assertTrue((R.loc[~R["avaliavel"], "situacao"] == D.ANULADA).all())


class TestMetricas(unittest.TestCase):
    def test_acuracia_global_igual_ao_benchmark(self):
        res = M.resumo_modelos(M.filtrar(R, TODOS, FULL)).set_index("nome")
        esperado = {"26B-A4B · OpenRouter": (171, 278), "E4B · Q8_0 · local": (109, 278),
                    "E2B · Q4_K_M · local": (76, 278)}
        for nome, (k, n) in esperado.items():
            self.assertEqual((res.loc[nome, "acertos"], res.loc[nome, "avaliadas"]), (k, n))
        # sem letra + falha contam como não acerto, mas aparecem separados dos erros
        r = res.loc["E2B · Q4_K_M · local"]
        self.assertEqual(r["erros"] + r["sem_letra"] + r["falhas"] + r["acertos"], r["avaliadas"])
        self.assertEqual((r["sem_letra"], r["falhas"]), (2, 1))

    def test_intervalos_independentes_por_prova(self):
        df = M.filtrar(R, TODOS, {"2014": (1, 25), "2015_1": (40, 80)})
        self.assertEqual(set(df["id_prova"]), {"2014", "2015_1"})
        self.assertEqual(df.loc[df["id_prova"] == "2014", "Nquestao"].agg(["min", "max"]).tolist(), [1, 25])
        self.assertEqual(df.loc[df["id_prova"] == "2015_1", "Nquestao"].agg(["min", "max"]).tolist(), [40, 80])
        self.assertEqual(df.drop_duplicates(["id_prova", "Nquestao"]).shape[0], 25 + 41)

    def test_questao_unica_e_anuladas(self):
        df = M.filtrar(R, TODOS, {"2014": (5, 5)})
        res = M.resumo_modelos(df)
        self.assertTrue(res["avaliadas"].eq(1).all())
        so_anuladas = M.filtrar(R, TODOS, {"2014": (3, 4)})
        res2 = M.resumo_modelos(so_anuladas)
        self.assertTrue(res2["avaliadas"].eq(0).all())
        self.assertTrue(res2["acuracia"].isna().all())

    def test_agregado_e_razao_global(self):
        df = M.filtrar(R, ["E4B · Q8_0 · local"], FULL)
        pp = M.por_prova(df)
        res = M.resumo_modelos(df).iloc[0]
        self.assertAlmostEqual(res["acuracia"], pp["acertos"].sum() / pp["avaliadas"].sum())

    def test_acumulada_recomeca_por_prova(self):
        ac = M.acumulada(M.filtrar(R, ["E4B · Q8_0 · local"], FULL))
        primeiros = ac.groupby("id_prova")["n_acum"].min()
        self.assertTrue(primeiros.eq(1).all())

    def test_mcnemar_e_wilson(self):
        self.assertAlmostEqual(M.mcnemar_exato(0, 5), 0.0625)
        self.assertEqual(M.mcnemar_exato(3, 3), 1.0)
        lo, hi = M.wilson(171, 278)
        self.assertAlmostEqual(lo, 0.5565, places=3)
        self.assertAlmostEqual(hi, 0.6704, places=3)

    def test_concordancia_diagonal(self):
        prop, den = M.concordancia(M.filtrar(R, TODOS, FULL), TODOS, "letra")
        for m in TODOS:
            self.assertAlmostEqual(prop.loc[m, m], 1.0)


class TestInterface(unittest.TestCase):
    def setUp(self):
        from streamlit.testing.v1 import AppTest
        self.at = AppTest.from_file(str(DASH / "app.py"), default_timeout=60)
        self.at.run()

    def _slider(self, prova: str):
        return next(w for w in self.at.select_slider if w.label == f"Prova {prova}")

    def _multi(self, nome: str):
        return next(w for w in self.at.multiselect if w.label == nome)

    def _html(self) -> str:
        return " ".join(m.value for m in self.at.markdown)

    def _kpi(self, rotulo: str) -> str:
        m = re.search(rf'kpi-label">{rotulo}</div><div class="kpi-value[^"]*">(.*?)</div>', self._html())
        return m.group(1) if m else ""

    def test_carrega_sem_erros_com_padrao_completo(self):
        self.assertFalse(self.at.exception)
        self.assertEqual(self._kpi("Questões avaliadas"), "278")
        for p in PROVAS:
            self.assertEqual(self._slider(p.replace("_", "/")).value, (1, 100))

    def test_intervalos_recalculam_indicadores(self):
        self._slider("2014").set_value((1, 25))
        self._slider("2015/1").set_value((40, 80))
        self._multi("Provas").set_value(["2014", "2015/1"])
        self.at.run()
        self.assertFalse(self.at.exception)
        q = B.questoes
        esperado = int(q[((q["id_prova"] == "2014") & q["Nquestao"].between(1, 25)) |
                         ((q["id_prova"] == "2015_1") & q["Nquestao"].between(40, 80))]["avaliavel"].sum())
        self.assertEqual(self._kpi("Questões avaliadas"), str(esperado))
        self.assertIn("Q1–Q25", self._html())

    def test_um_modelo_e_restauracao(self):
        self._multi("Modelos").set_value(["E4B · Q8_0 · local"])
        self._slider("2014").set_value((7, 7))
        self.at.run()
        self.assertFalse(self.at.exception)
        self.assertIn("Selecione dois ou mais modelos", self._html())
        self.at.button(key="rst_2014").click().run()
        self.assertEqual(self._slider("2014").value, (1, 100))
        self.assertIn("Selecione dois ou mais modelos", self._html())  # restaurar prova não mexe nos modelos
        next(b for b in self.at.button if b.label == "Restaurar todos os filtros").click().run()
        self.assertEqual(len(self._multi("Modelos").value), 7)

    def test_recorte_so_com_anuladas(self):
        self._multi("Provas").set_value(["2014"])
        self._slider("2014").set_value((3, 4))
        self.at.run()
        self.assertFalse(self.at.exception)
        self.assertEqual(self._kpi("Questões avaliadas"), "0")
        self.assertIn("apenas questões anuladas", self._html())

    def test_sem_modelos(self):
        self._multi("Modelos").set_value([])
        self.at.run()
        self.assertFalse(self.at.exception)
        self.assertIn("Selecione ao menos um modelo", self._html())


if __name__ == "__main__":
    unittest.main()
