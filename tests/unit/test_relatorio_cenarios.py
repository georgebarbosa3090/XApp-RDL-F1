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


def test_mesma_porta_exige_sobreposicao_e_porta_igual(tmp_path):
    a = _execucao(tmp_path, "cl_x_S2_B0_seed1", "2026-12-14T21:00:00", "2026-12-14T21:30:00", 4560)
    _execucao(tmp_path, "cl_x_S2_B0_seed2", "2026-12-14T21:20:00", "2026-12-14T21:50:00", 4560)
    _execucao(tmp_path, "cl_x_S2_B3_seed1", "2026-12-14T21:30:00", "2026-12-14T22:00:00", 4560)
    _execucao(tmp_path, "cl_x_S2_B3_seed2", "2026-12-14T21:10:00", "2026-12-14T21:40:00", 4561)
    assert rc.mesma_porta(a) == ["cl_x_S2_B0_seed2"]


def test_sem_traffic_steering_nao_ha_aviso(tmp_path):
    d = tmp_path / "cl_x_S1_B0_seed1"
    d.mkdir()
    assert rc.mesma_porta(d) == []


def test_todo_cenario_do_catalogo_com_janela_tem_explicacao():
    cat = json.loads((rc.ROOT / "simulations/ns3/conflicts/catalog.json").read_text(encoding="utf-8"))["scenarios"]
    assert {s for s, v in cat.items() if v.get("conflict_window_s")} <= set(rc.HISTORIA)
