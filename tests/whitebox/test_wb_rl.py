"""White box testleri: rl/agent.py ve rl/env.py (WB-RL-xx)."""
import numpy as np
import pytest

from rl.agent import QLearningAgent
from rl.candidates import Candidate
from rl.env import TestSelectionEnv
from rl.executor import CandidateResult


def _res(lines=(), arcs=(), budget=False):
    return CandidateResult(Candidate((), "x"), frozenset(lines), frozenset(arcs),
                           budget_exceeded=budget)


def test_wb_rl_01_act_kesif_dali():
    """Koşul: not greedy and random < epsilon -> True (epsilon=1, rastgele aksiyon)."""
    agent = QLearningAgent(3, epsilon=1.0, seed=0)
    assert {agent.act(np.zeros(2)) for _ in range(50)} == {0, 1, 2}


def test_wb_rl_02_act_greedy_dali_ve_esitlik():
    """Koşul: greedy=True -> kısa devre; en iyi değerler arasında seçim."""
    agent = QLearningAgent(3, epsilon=1.0, seed=0)
    s = np.zeros(2)
    agent.values(s)[:] = [0.0, 2.0, 2.0]
    assert {agent.act(s, greedy=True) for _ in range(50)} == {1, 2}


def test_wb_rl_03_update_terminal_ve_devam():
    """Dal: update -> done True (hedef = r) ve done False (hedef = r + gamma*max)."""
    agent = QLearningAgent(1, alpha=1.0, gamma=0.5, epsilon=0.0)
    s, s2 = np.array([0]), np.array([1])
    agent.values(s2)[0] = 4.0
    agent.update(s, 0, 1.0, s2, done=True)
    assert agent.values(s)[0] == 1.0
    agent.update(s, 0, 1.0, s2, done=False)
    assert agent.values(s)[0] == pytest.approx(3.0)
    assert agent.table_size == (2, 1)


def test_wb_rl_04_epsilon_azalir_ve_alt_sinirda_kalir():
    """Dal: end_episode -> max(): önce decay kolu, sonra epsilon_min kolu."""
    agent = QLearningAgent(1, epsilon=1.0, epsilon_min=0.5, epsilon_decay=0.6)
    agent.end_episode()
    assert agent.epsilon == pytest.approx(0.6)
    agent.end_episode()
    assert agent.epsilon == 0.5


def test_wb_rl_05_bos_havuz_hata():
    """Dal: TestSelectionEnv.__init__ -> not results True."""
    with pytest.raises(ValueError):
        TestSelectionEnv([], frozenset({1}))


def test_wb_rl_06_gecersiz_aksiyon():
    """Dal: step -> action_space.contains False."""
    env = TestSelectionEnv([_res({1})], frozenset({1}))
    env.reset()
    with pytest.raises(ValueError):
        env.step(5)


def test_wb_rl_07_kullanilamaz_aday_hedef_uretmez():
    """Dal: maske döngüsü -> not r.usable True (sonsuz döngüye giren aday atlanır)."""
    env = TestSelectionEnv([_res({1}), _res({2}, budget=True)], frozenset({1, 2}))
    assert env.goals == [("L", 1)]
    assert env._goal_masks[1].sum() == 0


def test_wb_rl_08_odul_bitis_ve_bonus():
    """Yol: yeni satır+dal+mutant ödülü - ceza; tüm hedefler kapsanınca terminated + bonus."""
    env = TestSelectionEnv([_res({1}, {(1, 2)})], frozenset({1, 2}),
                           kills=[frozenset({7})])
    env.reset()
    _, reward, terminated, truncated, info = env.step(0)
    expected = (env.line_reward + env.branch_reward + env.mutant_reward - env.penalty + env.bonus)
    assert reward == pytest.approx(expected)
    assert terminated and not truncated
    assert env.killed_mutants == {7} and info["line_coverage"] == 0.5


def test_wb_rl_09_test_siniri_truncated():
    """Koşul: not terminated and steps >= max_steps -> truncated True."""
    env = TestSelectionEnv([_res({1}), _res({2})], frozenset({1, 2}), max_steps=1)
    env.reset()
    _, reward, terminated, truncated, _ = env.step(0)
    assert truncated and not terminated
    _, reward, _, _, _ = env.step(0)  # yeni hedef yok: yalnızca ceza
    assert reward == pytest.approx(-env.penalty)


def test_wb_rl_10_hedefsiz_ortam():
    """Dallar: _obs -> goals boş; line_coverage -> target boş (1.0); done -> all([]) True."""
    env = TestSelectionEnv([_res()], frozenset())
    obs, _ = env.reset()
    assert obs.tolist() == [0] and env.line_coverage == 1.0 and env.done
