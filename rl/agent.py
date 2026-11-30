"""Tabular Q-learning ajanı.

Q-tablosu ``durum -> aksiyon değerleri`` sözlüğüdür. Durum, ortamın ikili
gözlem vektöründen üretilen bayt anahtarıdır; yalnızca görülen durumlar
saklandığı için tablo küçük kalır.

Güncelleme kuralı:
    Q(s, a) <- Q(s, a) + alpha * (r + gamma * max_a' Q(s', a') - Q(s, a))
"""
from __future__ import annotations

import numpy as np

from core.config import Config


class QLearningAgent:
    def __init__(self, n_actions: int, alpha: float | None = None, gamma: float | None = None,
                 epsilon: float | None = None, epsilon_min: float | None = None,
                 epsilon_decay: float | None = None, seed: int | None = None) -> None:
        cfg = Config()
        self.n_actions = n_actions
        self.alpha = cfg.rl.alpha if alpha is None else alpha
        self.gamma = cfg.rl.gamma if gamma is None else gamma
        self.epsilon = cfg.rl.epsilon if epsilon is None else epsilon
        self.epsilon_min = cfg.rl.epsilon_min if epsilon_min is None else epsilon_min
        self.epsilon_decay = cfg.rl.epsilon_decay if epsilon_decay is None else epsilon_decay
        self.rng = np.random.default_rng(cfg.random_seed if seed is None else seed)
        self.q: dict[bytes, np.ndarray] = {}

    @staticmethod
    def key(obs: np.ndarray) -> bytes:
        return np.packbits(obs.astype(np.uint8)).tobytes()

    def values(self, obs: np.ndarray) -> np.ndarray:
        k = self.key(obs)
        if k not in self.q:
            self.q[k] = np.zeros(self.n_actions)
        return self.q[k]

    def act(self, obs: np.ndarray, greedy: bool = False) -> int:
        """Epsilon-greedy seçim; eşit değerler arasında rastgele seçer."""
        if not greedy and self.rng.random() < self.epsilon:
            return int(self.rng.integers(self.n_actions))
        q = self.values(obs)
        best = np.flatnonzero(q == q.max())
        return int(self.rng.choice(best))

    def update(self, obs: np.ndarray, action: int, reward: float, next_obs: np.ndarray,
               done: bool) -> None:
        q = self.values(obs)
        target = reward if done else reward + self.gamma * float(self.values(next_obs).max())
        q[action] += self.alpha * (target - q[action])

    def end_episode(self) -> None:
        self.epsilon = max(self.epsilon_min, self.epsilon * self.epsilon_decay)

    @property
    def table_size(self) -> tuple[int, int]:
        """(görülen durum sayısı, aksiyon sayısı)"""
        return len(self.q), self.n_actions
