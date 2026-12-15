# Autor: George Barbosa
"""Relatório por cenário: aviso de Traffic Steering na mesma porta em execuções simultâneas."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "observe"))
import relatorio_cenarios as rc  # noqa: E402


def _execucao(raiz: Path, nome: str, inicio: str, fim: str, porta: int) -> Path:
    d = raiz / nome
    (d / "logs").mkdir(parents=True)
    (d / "logs" / "xapp_traffic_steering.log").write_text(f"[INFO] listening on port {porta}\n", encoding="utf-8")
    (d / "execution_manifest.json").write_text(json.dumps({"started_at_utc": inicio, "finished_at_utc": fim}), encoding="utf-8")
    return d


def test_mesma_porta_exige_sobreposicao(tmp_path):
    # horários reais da cl_pr11 (execution_manifest.json), truncados no minuto
    a = _execucao(tmp_path, "cl_pr11_S2_B0_completo_seed17001", "2026-12-14T21:23:00", "2026-12-14T21:49:00", 4560)
    _execucao(tmp_path, "cl_pr11_S2_B0_completo_seed17002", "2026-12-14T21:18:00", "2026-12-14T21:36:00", 4560)
    _execucao(tmp_path, "cl_pr11_S2_B3_completo_seed17002", "2026-12-14T21:36:00", "2026-12-14T21:57:00", 4560)
    _execucao(tmp_path, "cl_pr11_S2_N12_completo_seed17001", "2026-12-14T22:14:00", "2026-12-14T22:37:00", 4560)
    assert rc.mesma_porta(a) == ["cl_pr11_S2_B0_completo_seed17002", "cl_pr11_S2_B3_completo_seed17002"]


def test_porta_trocada_no_bind_tira_o_aviso(tmp_path):
    # portas reais da verificação de 2026-12-15, com duas simulações S2 simultâneas
    runs = [_execucao(tmp_path, n, "2026-12-15T22:02:00", "2026-12-15T22:30:00", 4560)
            for n in ("val_porta_S2_B0_completo_seed17902", "val_porta_S2_B3_completo_seed17901")]
    assert rc.mesma_porta(runs[0]) == [runs[1].name]
    for d, porta in zip(runs, (38271, 56519)):
        (d / "logs" / "xapp_traffic_steering.log").write_text(
            f"[INFO] listening on port 4560\n[RDL] porta RMR em uso: {porta} (no lugar de 4560)\n", encoding="utf-8")
    assert rc.mesma_porta(runs[0]) == []


def test_sem_traffic_steering_nao_ha_aviso(tmp_path):
    d = tmp_path / "cl_x_S1_B0_seed1"
    d.mkdir()
    assert rc.mesma_porta(d) == []


def test_todo_cenario_do_catalogo_com_janela_tem_explicacao():
    cat = json.loads((rc.ROOT / "simulations/ns3/conflicts/catalog.json").read_text(encoding="utf-8"))["scenarios"]
    assert {s for s, v in cat.items() if v.get("conflict_window_s")} <= set(rc.HISTORIA)
