"""Alarme de ACK desviado da certificação (docs/01 §B.6.1, scripts/certification/e2_pcap_dissect.py)."""

import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("e2_pcap_dissect_ack", ROOT / "scripts/certification/e2_pcap_dissect.py")
dis = importlib.util.module_from_spec(_spec)
sys.modules["e2_pcap_dissect_ack"] = dis
_spec.loader.exec_module(dis)


def test_ack_by_own_subscription_has_no_alarm():
    r = dis.ack_routing([{"sub_id_matches_own": True}, {"sub_id_matches_own": True}], [])
    assert r["with_own_subid"] == 2 and not r["alarm"]


def test_ack_with_other_subid_relayed_or_foreign_raises_alarm():
    assert dis.ack_routing([{"sub_id_matches_own": False}], [])["alarm"]
    assert dis.ack_routing([{"relayed_by": "nori-proponentes"}], [])["alarm"]
    r = dis.ack_routing([{"sub_id_matches_own": True}], [{"ric_instance_id": 1}, {"ric_instance_id": 2}])
    assert r["alarm"] and r["foreign_received"] == 2 and r["foreign_ric_instance_ids"] == [1, 2]


def test_runs_before_the_fix_count_as_unchecked():
    r = dis.ack_routing([{"outcome": "ACK"}], [])
    assert r["unchecked"] == 1 and not r["alarm"]
