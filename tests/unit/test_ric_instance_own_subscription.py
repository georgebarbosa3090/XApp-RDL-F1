"""
RICrequestID do Control com o ricInstanceID da subscrição própria da xApp (docs/01 §B.6.1).

O E2Term do O-RAN SC devolve o ACK/Failure com o subid RMR igual ao ricInstanceID do pedido, e o
SubMgr usa esse número como identificador da subscrição. O Control precisa usar o número da
subscrição da própria xApp no nó; o RICrequestID se repete e a correlação é FIFO.
"""

import pytest

from src.conflict_types import RDLDecision, XAppAction
from src.e2.control_dispatcher import ControlDispatcher
from src.e2.e2ap.constants import CRITICALITY_IGNORE
from src.e2.e2ap.control import PROC_RIC_CONTROL, RICcontrolAcknowledge, wrap_successful_outcome
from src.infrastructure.ric_request_id_allocator import RicRequestIdAllocator


class MockRMR:
    def __init__(self):
        self.sent_messages = []

    def rmr_send_with_meid(self, payload, mtype, target):
        self.sent_messages.append({"payload": payload, "mtype": mtype, "target": target})
        return True


class MockSDL:
    def __init__(self):
        self.db = {}

    def save_control_request(self, req_id, info):
        self.db[req_id] = info

    def update_control_result(self, req_id, status):
        if req_id in self.db:
            self.db[req_id]["status"] = status

    def record_rollback(self, control_id, status="ROLLBACK_SENT_UNCONFIRMED", details=None):
        pass


def _decision(node: str, value: float, n: int) -> RDLDecision:
    action = XAppAction(xapp_id="xslice", node_id=node, parameter="PRB_QUOTA", value=value, priority=90)
    d = RDLDecision(decision_id=f"dec_{n}", selected_actions=[action], safety_result={"is_safe": True})
    d.previous_safe_value = 50.0
    return d


def _ack(req_id: int, inst_id: int, fn_id: int) -> bytes:
    ack = RICcontrolAcknowledge()
    ack.set_val({"ricRequestID": {"ricRequestorID": req_id, "ricInstanceID": inst_id},
                 "ranFunctionID": fn_id, "ricControlOutcome": b"OK"})
    return wrap_successful_outcome(PROC_RIC_CONTROL, ack.to_aper(), criticality=CRITICALITY_IGNORE)


def test_allocator_uses_bound_subscription_instance():
    alloc = RicRequestIdAllocator(base_requestor_id=1003)
    alloc.bind_subscription_instance("gnb_a", 5)
    first = alloc.allocate("gnb_a", 300)
    second = alloc.allocate("gnb_a", 300)
    assert (first.requestor_id, first.instance_id) == (1003, 5)
    assert (second.requestor_id, second.instance_id) == (1003, 5)
    # outro nó sem subscrição registrada segue o contador (uso fora do RIC)
    assert alloc.allocate("gnb_b", 300).instance_id == 1


def test_allocator_blocks_node_without_subscription_when_required():
    alloc = RicRequestIdAllocator()
    alloc.require_subscription = True
    assert alloc.allocate("gnb_a", 300) is None
    alloc.bind_subscription_instance("gnb_a", 7)
    assert alloc.allocate("gnb_a", 300).instance_id == 7
    alloc.unbind_subscription_instance("gnb_a")
    assert alloc.allocate("gnb_a", 300) is None


def test_allocator_rejects_out_of_range_instance():
    with pytest.raises(ValueError):
        RicRequestIdAllocator().bind_subscription_instance("gnb_a", 0)


def test_allocator_correlation_is_fifo_for_repeated_request_id():
    alloc = RicRequestIdAllocator(base_requestor_id=1003)
    alloc.bind_subscription_instance("gnb_a", 5)
    alloc.allocate("gnb_a", 300, decision_id="d1")
    alloc.allocate("gnb_a", 300, decision_id="d2")
    assert alloc.lookup_correlation("gnb_a", 300, 1003, 5)["decision_id"] == "d1"
    assert alloc.pop_correlation("gnb_a", 300, 1003, 5)["decision_id"] == "d1"
    assert alloc.pop_correlation("gnb_a", 300, 1003, 5)["decision_id"] == "d2"
    assert alloc.pop_correlation("gnb_a", 300, 1003, 5) is None


def test_dispatcher_blocks_control_without_own_subscription():
    alloc = RicRequestIdAllocator()
    alloc.require_subscription = True
    rmr = MockRMR()
    dispatcher = ControlDispatcher(rmr_client=rmr, sdl_repo=MockSDL(), allocator=alloc)
    assert dispatcher.dispatch_control(_decision("gnb_01", 60.0, 1)) is None
    assert rmr.sent_messages == []
    assert dispatcher.pending_requests == {}


def test_dispatcher_repeated_request_id_acks_close_in_send_order():
    alloc = RicRequestIdAllocator()
    alloc.require_subscription = True
    alloc.bind_subscription_instance("gnb_01", 5)
    rmr = MockRMR()
    dispatcher = ControlDispatcher(rmr_client=rmr, sdl_repo=MockSDL(), allocator=alloc)

    first = dispatcher.dispatch_control(_decision("gnb_01", 60.0, 1))
    second = dispatcher.dispatch_control(_decision("gnb_01", 70.0, 2))
    assert first and second and len(rmr.sent_messages) == 2
    info = dispatcher.pending_requests[first]
    assert info["instance_id"] == dispatcher.pending_requests[second]["instance_id"] == 5
    key = (info["meid"], info["ran_function_id"], info["requestor_id"], 5)
    assert dispatcher.req_key_to_id[key] == [first, second]

    ack = _ack(info["requestor_id"], 5, info["ran_function_id"])
    assert dispatcher.handle_ack(ack, node_id="gnb_01")["control_request_id"] == first
    assert dispatcher.pending_requests[second]["status"] == "SENT"
    assert dispatcher.handle_ack(ack, node_id="gnb_01")["control_request_id"] == second
    assert dispatcher.req_key_to_id == {}


def test_dispatcher_foreign_ack_does_not_close_pending_control():
    alloc = RicRequestIdAllocator()
    alloc.require_subscription = True
    alloc.bind_subscription_instance("gnb_01", 5)
    dispatcher = ControlDispatcher(rmr_client=MockRMR(), sdl_repo=MockSDL(), allocator=alloc)
    ctrl = dispatcher.dispatch_control(_decision("gnb_01", 60.0, 1))
    info = dispatcher.pending_requests[ctrl]
    # ACK de um Control da ric-app-rc (contador 1, sem subscrição) que chegou a esta xApp
    assert dispatcher.handle_ack(_ack(info["requestor_id"], 1, info["ran_function_id"]), node_id="gnb_01") is None
    assert dispatcher.pending_requests[ctrl]["status"] == "SENT"
