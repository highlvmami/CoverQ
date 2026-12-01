"""US3 white box testleri: aday havuzu, ortam, Q-learning ve uçtan uca akış."""
import numpy as np
import pytest

from core.datasets import get_humaneval
from rl.agent import QLearningAgent
from rl.candidates import KIND_BOUNDARY, generate_candidates, param_types, find_function
from rl.env import TestSelectionEnv
from rl.executor import execute_candidates, target_lines
from rl.pipeline import generate_tests
from rl.testgen import build_test_file

NOT = '''def not_hesapla(puan):
    """Puanı harf notuna çevirir."""
    if puan < 0 or puan > 100:
        raise ValueError("Puan 0-100 arasında olmalı")
    if puan >= 85:
        return "AA"
    if puan >= 70:
        return "BB"
    return "FF"
'''


def _env(source=NOT, name="not_hesapla"):
    results = execute_candidates(source, name, generate_candidates(source, name))
    return TestSelectionEnv(results, target_lines(source, name)), results


def test_candidates_include_boundaries_from_constants():
    cands = generate_candidates(NOT, "not_hesapla")
    values = {c.args[0] for c in cands}
    assert {84, 85, 86, 69, 70, 71, -1, 101} <= values
    assert any(c.kind == KIND_BOUNDARY for c in cands)
    assert len({repr(c.args) for c in cands}) == len(cands)  # tekrar yok


def test_param_types_from_annotations():
    func = find_function(get_humaneval(0).source)
    assert param_types(func) == [("numbers", "list[float]"), ("threshold", "float")]


def test_executor_records_lines_exceptions_and_infinite_loops():
    results = execute_candidates(NOT, "not_hesapla", generate_candidates(NOT, "not_hesapla"))
    assert any(r.raised == "ValueError" for r in results)
    assert any(r.repr == "'AA'" for r in results)
    loop = execute_candidates("def f():\n    while True:\n        pass\n", "f",
                              generate_candidates("def f():\n    while True:\n        pass\n"))
    assert loop[0].budget_exceeded


def test_env_reward_and_termination():
    env, results = _env()
    obs, _ = env.reset()
    assert obs.sum() == 0
    aa = next(i for i, r in enumerate(results) if r.repr == "'AA'")
    _, reward, terminated, _, info = env.step(aa)
    assert reward > 0 and not terminated
    _, reward_again, _, _, _ = env.step(aa)  # aynı test yeni bir şey kapsamaz
    assert reward_again == pytest.approx(-env.penalty)
    for a in range(env.action_space.n):
        _, _, terminated, _, info = env.step(a)
        if terminated:
            break
    assert terminated and info["line_coverage"] == 1.0


def test_q_learning_update_rule():
    agent = QLearningAgent(2, alpha=0.5, gamma=0.9, epsilon=0.0)
    s, s2 = np.array([0, 0]), np.array([1, 0])
    agent.values(s2)[1] = 2.0
    agent.update(s, 0, 1.0, s2, done=False)
    assert agent.values(s)[0] == pytest.approx(0.5 * (1.0 + 0.9 * 2.0))
    assert agent.act(s, greedy=True) == 0


def test_agent_learns_fewer_tests_than_random():
    run = generate_tests(NOT, verify=False, episodes=150)
    assert run.coverage == 1.0
    first = np.mean([h.tests for h in run.history[:20]])
    last = np.mean([h.tests for h in run.history[-20:]])
    assert last < first
    assert run.tests <= run.baseline["tests_to_max"]


def test_end_to_end_generated_tests_pass_with_full_coverage():
    run = generate_tests(NOT, episodes=100)
    assert "pytest.raises(ValueError)" in run.test_code
    v = run.verification
    assert v.status.value == "ok"
    assert v.cover_rate == 100.0
    assert v.tests_total == run.tests


def test_testgen_handles_floats_and_unprintable_results():
    from rl.candidates import Candidate
    from rl.executor import CandidateResult
    code = build_test_file("f", [
        CandidateResult(Candidate((1.5,), "Tipik"), frozenset(), frozenset(), repr="0.30000000000000004"),
        CandidateResult(Candidate((2,), "Tipik"), frozenset(), frozenset(), repr="<object at 0x1>"),
    ])
    assert "pytest.approx(0.30000000000000004)" in code
    assert "yalnızca çalıştırılır" in code
    compile(code, "test_x.py", "exec")


HESAP = '''
class Hesap:
    def __init__(self, bakiye=0):
        if bakiye < 0:
            raise ValueError("negatif")
        self.bakiye = bakiye

    def durum(self):
        if self.bakiye > 1000:
            return "zengin"
        return "normal"

    @staticmethod
    def faiz(oran: float):
        return oran * 2 if oran > 0.5 else 0

    @property
    def x(self):
        return 1
'''


def test_class_methods_are_testable_targets():
    from rl.candidates import testable_targets
    assert testable_targets(HESAP) == ["Hesap.durum", "Hesap.faiz"]


def test_instance_method_builds_object_from_init_arguments():
    run = generate_tests(HESAP, "Hesap.durum", episodes=60, module="solution")
    assert run.coverage == 1.0  # __init__ satırları ve 1000 sınırı dahil
    assert "from solution import Hesap" in run.test_code
    assert "Hesap(" in run.test_code and ").durum()" in run.test_code
    assert run.verification.failed == 0 and run.verification.tests_total == run.tests


def test_static_method_is_called_on_class():
    run = generate_tests(HESAP, "Hesap.faiz", episodes=40, module="solution")
    assert run.coverage == 1.0
    assert "Hesap.faiz(" in run.test_code
    assert run.verification.failed == 0


def test_cfg_keys_use_class_qualified_names():
    from graph.cfg_builder import build_cfgs
    assert {"Hesap.__init__", "Hesap.durum", "Hesap.faiz", "Hesap.x"} <= set(build_cfgs(HESAP))
