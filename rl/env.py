"""Test girdisi seçimi için Gymnasium ortamı.

* **Durum (gözlem):** hedef fonksiyonda şu ana kadar kapsanan satır ve dalların
  ikili vektörü (``MultiBinary``).
* **Aksiyon:** aday girdi havuzundan bir girdi seçmek (``Discrete(n_aday)``).
* **Ödül:** yeni kapsanan her satır için ``new_line_reward``, her yeni dal için
  ``new_branch_reward``, (mutasyona duyarlı modda) yeni öldürülen her mutant için
  ``new_mutant_reward``, ulaşılabilir tüm hedefler kapsanınca ``full_coverage_bonus``;
  her test için ``test_penalty`` kadar ceza. Böylece ajan az testle yüksek kapsamı öğrenir.
* **Bitiş:** ulaşılabilir her şey kapsandığında (terminated) ya da test sınırı dolduğunda
  (truncated).
"""
from __future__ import annotations

import gymnasium as gym
import numpy as np
from gymnasium import spaces

from core.config import Config
from rl.executor import CandidateResult


class TestSelectionEnv(gym.Env):
    __test__ = False  # pytest bu sınıfı test sanmasın

    metadata = {"render_modes": []}

    def __init__(self, results: list[CandidateResult], target: frozenset[int],
                 max_steps: int | None = None,
                 kills: list[frozenset[int]] | None = None) -> None:
        super().__init__()
        cfg = Config().rl
        if not results:
            raise ValueError("Aday girdi havuzu boş.")
        self.results = results
        self.target_lines = frozenset(target)
        self.max_steps = max_steps or cfg.max_tests_per_episode
        self.line_reward = cfg.new_line_reward
        self.branch_reward = cfg.new_branch_reward
        self.bonus = cfg.full_coverage_bonus
        self.penalty = cfg.test_penalty
        self.mutant_reward = cfg.new_mutant_reward
        kills = kills or [frozenset() for _ in results]

        usable = [r for r in results if r.usable]
        reach_lines = set().union(*(r.lines for r in usable)) & self.target_lines
        reach_arcs = set().union(*(r.arcs for r in usable))
        reach_mutants = set().union(*(k for k, r in zip(kills, results) if r.usable))
        # Hedefler: satırlar, dallar ve öldürülebilir mutantlar; her biri gözlemde bir bit
        self.goals: list = [("L", ln) for ln in sorted(reach_lines)] + \
                           [("A", arc) for arc in sorted(reach_arcs)] + \
                           [("M", m) for m in sorted(reach_mutants)]
        index = {g: i for i, g in enumerate(self.goals)}
        self._goal_masks = np.zeros((len(results), len(self.goals)), dtype=np.int8)
        for a, r in enumerate(results):
            if not r.usable:
                continue
            for ln in r.lines & reach_lines:
                self._goal_masks[a, index[("L", ln)]] = 1
            for arc in r.arcs:
                self._goal_masks[a, index[("A", arc)]] = 1
            for m in kills[a]:
                self._goal_masks[a, index[("M", m)]] = 1
        kinds = np.array([g[0] for g in self.goals])
        self._is_line = kinds == "L"
        self._is_arc = kinds == "A"
        self._is_mutant = kinds == "M"
        self.n_mutants = int(self._is_mutant.sum())

        self.action_space = spaces.Discrete(len(results))
        self.observation_space = spaces.MultiBinary(max(1, len(self.goals)))
        self._covered = np.zeros(len(self.goals), dtype=np.int8)
        self._steps = 0
        self.selected: list[int] = []

    # ---- yardımcılar -------------------------------------------------
    def _obs(self) -> np.ndarray:
        return self._covered.copy() if len(self.goals) else np.zeros(1, dtype=np.int8)

    @property
    def covered_lines(self) -> set[int]:
        return {g[1] for g, c in zip(self.goals, self._covered) if c and g[0] == "L"}

    @property
    def line_coverage(self) -> float:
        """Hedef fonksiyonun tüm ifade satırlarına göre kapsam (0-1)."""
        return len(self.covered_lines) / len(self.target_lines) if self.target_lines else 1.0

    @property
    def killed_mutants(self) -> set[int]:
        return {g[1] for g, c in zip(self.goals, self._covered) if c and g[0] == "M"}

    @property
    def done(self) -> bool:
        return bool(self._covered.all())

    def _info(self) -> dict:
        return {"line_coverage": self.line_coverage, "steps": self._steps,
                "selected": list(self.selected)}

    # ---- Gymnasium API -----------------------------------------------
    def reset(self, *, seed: int | None = None, options: dict | None = None):
        super().reset(seed=seed)
        self._covered[:] = 0
        self._steps = 0
        self.selected = []
        return self._obs(), self._info()

    def step(self, action: int):
        if not self.action_space.contains(int(action)):
            raise ValueError(f"Geçersiz aksiyon: {action}")
        self._steps += 1
        self.selected.append(int(action))
        new = (self._goal_masks[action] == 1) & (self._covered == 0)
        reward = (self.line_reward * int((new & self._is_line).sum())
                  + self.branch_reward * int((new & self._is_arc).sum())
                  + self.mutant_reward * int((new & self._is_mutant).sum())
                  - self.penalty)
        self._covered |= self._goal_masks[action]
        terminated = self.done
        if terminated:
            reward += self.bonus
        truncated = not terminated and self._steps >= self.max_steps
        return self._obs(), float(reward), terminated, truncated, self._info()
