import pytest

from eightbitdo_repair.models import MODELS


def test_every_receiver_points_to_a_single_model():
    keys = [(model.receiver_pid, model.made_for) for model in MODELS]
    assert len(keys) == len(set(keys))


@pytest.mark.parametrize("model", MODELS, ids=lambda model: model.name)
def test_ids_of_a_model_do_not_clash(model):
    pids = [model.controller_pid, model.receiver_pid]
    if model.xbox_mode:
        pids.append(model.xbox_mode.pid)
    assert len(pids) == len(set(pids))
    assert all(0 < pid <= 0xFFFF for pid in pids)
