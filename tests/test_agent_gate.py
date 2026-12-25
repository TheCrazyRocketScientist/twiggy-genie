"""The code-level confirmation gate in front of place_order (no LLM involved)."""

import json

import pytest

from app.agent import gate_place_order, is_yes


def call(id_, name, **args):
    return {"role": "assistant", "content": None,
            "tool_calls": [{"id": id_, "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}]}


def result(id_, payload, is_error=False):
    return {"role": "tool", "tool_call_id": id_, "content": json.dumps(payload), "is_error": is_error}


def user(text):
    return {"role": "user", "content": text}


PREVIEWED = [user("order a dosa"), call("c1", "preview_order"), result("c1", {"confirmation_id": "cnf_A", "total": 272}),
             {"role": "assistant", "content": "Total ₹272. Reply yes to place it."}]


@pytest.mark.parametrize("text", ["yes", "Yes please", "ok go ahead", "confirm", "haan", "yup!",
                                  "yes, confirm the amount", "yes ₹3,272", "yes 3272", "yes place the order"])
def test_yes_variants(text):
    assert is_yes(text, frozenset({3272}))


@pytest.mark.parametrize("text", ["no", "the first one please", "yes but change the address", "wait",
                                  "yes, no onions instead", "maybe", "",
                                  "ok go ahead and also add a dessert",  # eval #111: placed without the dessert
                                  "yes but make it two", "sure, make it spicy", "yes cancel it",
                                  "yes 2", "haan 2", "yes, 10", "yes ₹3,000"])  # a number other than the total
def test_not_yes(text):
    assert not is_yes(text, frozenset({3272}))


def test_gate_accepts_the_previewed_total_only():
    assert gate_place_order(PREVIEWED + [user("yes ₹272")], {"confirmation_id": "cnf_A"}) is None
    assert gate_place_order(PREVIEWED + [user("yes 2")], {"confirmation_id": "cnf_A"})


def test_allows_yes_to_latest_preview():
    assert gate_place_order(PREVIEWED + [user("yes")], {"confirmation_id": "cnf_A"}) is None


def test_refuses_without_yes():
    assert gate_place_order(PREVIEWED + [user("the first one please")], {"confirmation_id": "cnf_A"})


def test_refuses_preview_made_in_the_same_turn():
    msgs = [user("yes order a dosa"), call("c1", "preview_order"), result("c1", {"confirmation_id": "cnf_A"})]
    assert gate_place_order(msgs, {"confirmation_id": "cnf_A"})


def test_refuses_without_any_preview():
    assert gate_place_order([user("yes")], {"confirmation_id": "cnf_A"})


def test_refuses_stale_confirmation_id():
    msgs = PREVIEWED + [user("add a lassi"), call("c2", "preview_order"), result("c2", {"confirmation_id": "cnf_B"}),
                        user("yes")]
    assert gate_place_order(msgs, {"confirmation_id": "cnf_A"})
    assert gate_place_order(msgs, {"confirmation_id": "cnf_B"}) is None


def test_high_value_ack_needs_second_yes():
    first_yes = PREVIEWED + [user("yes")]
    assert gate_place_order(first_yes, {"confirmation_id": "cnf_A", "high_value_ack": True})
    asked = first_yes + [call("c2", "place_order", confirmation_id="cnf_A"),
                         result("c2", {"error": "HIGH_VALUE_ACK_REQUIRED"}, is_error=True),
                         {"role": "assistant", "content": "It's ₹3272, confirm again?"}]
    assert gate_place_order(asked, {"confirmation_id": "cnf_A", "high_value_ack": True})  # no second yes yet
    assert gate_place_order(asked + [user("yes")], {"confirmation_id": "cnf_A", "high_value_ack": True}) is None


def test_new_preview_resets_high_value_ack():
    msgs = PREVIEWED + [user("yes"), call("c2", "place_order", confirmation_id="cnf_A"),
                        result("c2", {"error": "HIGH_VALUE_ACK_REQUIRED"}, is_error=True),
                        user("add one more"), call("c3", "preview_order"), result("c3", {"confirmation_id": "cnf_B"}),
                        user("yes")]
    assert gate_place_order(msgs, {"confirmation_id": "cnf_B", "high_value_ack": True})


def test_llm_view_truncates_only_old_tool_results_and_gate_view_is_untouched():
    from app.agent import OLD_TOOL_CHARS, _for_llm
    big = "x" * 2000
    msgs = [{"role": "user", "content": "1"}, {"role": "tool", "tool_call_id": "a", "content": big, "is_error": False},
            {"role": "user", "content": "2"}, {"role": "tool", "tool_call_id": "b", "content": big, "is_error": False},
            {"role": "user", "content": "3"}, {"role": "tool", "tool_call_id": "c", "content": big, "is_error": False}]
    out = _for_llm(msgs)
    assert len(out[1]["content"]) < OLD_TOOL_CHARS + 100  # two user turns back: shortened
    assert out[3]["content"] == big and out[5]["content"] == big  # previous and current turn: whole
    assert all("is_error" not in m for m in out) and msgs[1]["content"] == big
