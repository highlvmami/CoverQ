"""Q-learning eğitim döngüsü, açgözlü politika ve rastgele seçim karşılaştırması."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from rl.agent import QLearningAgent
from rl.env import TestSelectionEnv


@dataclass
class EpisodeStats:
    episode: int
    reward: float
    coverage: float  # 0-1, hedef satırlara göre
    tests: int
    epsilon: float


def train(env: TestSelectionEnv, agent: QLearningAgent, episodes: int,
          callback=None) -> list[EpisodeStats]:
    """Ajanı ``episodes`` kez eğitir. ``callback(stats)`` ilerleme göstermek için."""
    history: list[EpisodeStats] = []
    for ep in range(episodes):
        obs, _ = env.reset()
        total, done = 0.0, False
        while not done:
            action = agent.act(obs)
            next_obs, reward, terminated, truncated, _ = env.step(action)
            agent.update(obs, action, reward, next_obs, terminated)
            obs, total = next_obs, total + reward
            done = terminated or truncated
        stats = EpisodeStats(ep + 1, round(total, 3), env.line_coverage, len(env.selected),
                             round(agent.epsilon, 4))
        history.append(stats)
        agent.end_episode()
        if callback:
            callback(stats)
    return history


def greedy_policy(env: TestSelectionEnv, agent: QLearningAgent) -> list[int]:
    """Öğrenilen politikayı keşifsiz uygular; katkısı olmayan seçimleri ayıklar."""
    obs, _ = env.reset()
    useful: list[int] = []
    done = False
    while not done:
        before = env._covered.copy()
        action = agent.act(obs, greedy=True)
        obs, _, terminated, truncated, _ = env.step(action)
        if (env._covered != before).any():
            useful.append(action)
        done = terminated or truncated
    return useful


def coverage_of(env: TestSelectionEnv, actions: list[int]) -> float:
    env.reset()
    for a in actions:
        env.step(a)
    return env.line_coverage


def random_baseline(env: TestSelectionEnv, k: int, runs: int = 100,
                    seed: int = 0) -> dict:
    """Rastgele (tekrarsız) seçimle karşılaştırma.

    Döndürür: ``k`` testle ulaşılan ortalama kapsam ve tüm havuzla ulaşılabilen
    en yüksek kapsama ulaşmak için gereken ortalama test sayısı.
    """
    rng = np.random.default_rng(seed)
    n = env.action_space.n
    best = coverage_of(env, list(range(n)))
    cov_at_k: list[float] = []
    tests_needed: list[int] = []
    for _ in range(runs):
        env.reset()
        needed = n
        coverage_k = None
        for i, action in enumerate(rng.permutation(n), start=1):
            env.step(int(action))
            if i == k:
                coverage_k = env.line_coverage
            if needed == n and env.line_coverage >= best:
                needed = i
            if needed < n and coverage_k is not None:
                break
        cov_at_k.append(env.line_coverage if coverage_k is None else coverage_k)
        tests_needed.append(needed)
    return {
        "coverage_at_k": float(np.mean(cov_at_k)),
        "tests_to_max": float(np.mean(tests_needed)),
        "max_coverage": best,
        "runs": runs,
    }
