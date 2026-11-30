"""US3 uçtan uca: aday üret -> çalıştır -> Q-learning eğit -> test dosyası üret -> doğrula."""
from __future__ import annotations

import time
from dataclasses import dataclass, field

from core.config import Config
from core.logger import get_logger
from core.runner import RunResult, run_code_and_tests
from evaluation.mutation import generate_mutants
from rl.agent import QLearningAgent
from rl.candidates import KIND_BOUNDARY, KIND_EMPTY, KIND_NEGATIVE, KIND_TYPICAL, \
    find_function, generate_candidates
from rl.env import TestSelectionEnv
from rl.executor import CandidateResult, ExecutionError, execute_candidates, \
    mutant_kill_matrix, target_lines
from rl.testgen import build_test_file
from rl.trainer import EpisodeStats, coverage_of, greedy_policy, random_baseline, train

log = get_logger("rl")


@dataclass
class RLRun:
    func_name: str
    target_lines: frozenset[int]
    results: list[CandidateResult]
    history: list[EpisodeStats]
    selected: list[CandidateResult]
    coverage: float                 # seçilen testlerle hedef satır kapsamı (0-1)
    max_coverage: float             # tüm aday havuzuyla ulaşılabilecek kapsam (0-1)
    baseline: dict
    test_code: str
    q_table: tuple[int, int]
    duration: float
    verification: RunResult | None = None
    kind_counts: dict[str, int] = field(default_factory=dict)
    mutation_aware: bool = False
    mutants_total: int = 0          # üretilen mutant sayısı
    mutants_killed: int = 0         # seçilen girdilerin sonucunu değiştirdiği mutantlar

    @property
    def tests(self) -> int:
        return len(self.selected)


def generate_tests(source: str, func_name: str | None = None, episodes: int | None = None,
                   verify: bool = True, module: str = "solution",
                   callback=None, mutation_aware: bool | None = None) -> RLRun:
    """Hedef fonksiyon için RL ile test girdisi seçer ve pytest dosyası üretir."""
    cfg = Config()
    started = time.perf_counter()
    func_name = func_name or find_function(source).name
    episodes = episodes or cfg.rl.episodes

    candidates = generate_candidates(source, func_name)
    results = execute_candidates(source, func_name, candidates)
    target = target_lines(source, func_name)

    mutation_aware = cfg.rl.mutation_aware if mutation_aware is None else mutation_aware
    kills, mutants_total = None, 0
    if mutation_aware:
        mutants = generate_mutants(source, cfg.rl.max_mutants)
        mutants_total = len(mutants)
        if mutants:
            try:
                kills = mutant_kill_matrix(func_name, results, [m.source for m in mutants])
            except ExecutionError as exc:  # mutant matrisi olmadan yalnızca kapsamla devam et
                log.warning("%s: mutasyona duyarlı ödül kapatıldı: %s", func_name, exc)

    env = TestSelectionEnv(results, target, kills=kills)
    agent = QLearningAgent(env.action_space.n)
    history = train(env, agent, episodes, callback=callback)

    actions = greedy_policy(env, agent)
    coverage = coverage_of(env, actions)
    max_cov = coverage_of(env, list(range(env.action_space.n)))
    baseline = random_baseline(env, k=max(1, len(actions)), seed=cfg.random_seed)
    selected = [results[a] for a in actions]
    test_code = build_test_file(func_name, selected, module=module)

    kinds = {k: 0 for k in (KIND_BOUNDARY, KIND_NEGATIVE, KIND_EMPTY, KIND_TYPICAL)}
    for res in selected:
        kinds[res.candidate.kind] += 1

    coverage_of(env, actions)  # ortamı seçilen testlerin durumuna getir
    killed = len(env.killed_mutants)
    run = RLRun(func_name, target, results, history, selected, coverage, max_cov, baseline,
                test_code, agent.table_size, 0.0, kind_counts=kinds,
                mutation_aware=bool(kills), mutants_total=mutants_total, mutants_killed=killed)
    if verify:
        run.verification = run_code_and_tests(source, test_code, module=module)
    run.duration = time.perf_counter() - started
    log.info("RL: %s, %d aday, %d test seçildi, kapsam %%%.1f (en fazla %%%.1f), %.1f sn",
             func_name, len(results), run.tests, 100 * coverage, 100 * max_cov, run.duration)
    return run
