"""Opsiyonel gereksinim: koddan optimum test sayısı ve tahmini hata sayısı.

**Optimum test sayısı.** Bir test, kontrol akış grafiğinde (CFG) girişten çıkışa giden bir
yürüyüştür. Bütün dallardan en az bir kez geçmek için gereken en az yürüyüş sayısı, her
kenarın alt sınırı 1 olan en küçük akış problemidir ve kod çalıştırılmadan hesaplanır.
Döngü içindeki dallar tek testte farklı turlarda gezilebildiği için sayıyı artırmaz.
Üst sınır McCabe'in bağımsız yol sayısıdır (cyclomatic complexity). Tahmin, bütün yolların
gerçekten çalıştırılabildiğini varsayar; özyinelemeli fonksiyonlarda tek test birden çok yolu
gezebildiğinden gerçek sayı tahminden küçük olabilir.

**Tahmini hata sayısı.** Halstead'in ``B = V / 3000`` tahminidir. RL'in ürettiği testlerin
mutation score'u bu testlerin hata yakalama oranı kabul edilerek testlerden sonra kalması
beklenen hata sayısı ``B · (1 − mutation score)`` ile bulunur.
"""
from __future__ import annotations

from dataclasses import dataclass

import networkx as nx

from graph.cfg_builder import build_cfgs, cyclomatic_complexity


@dataclass(frozen=True)
class TestEstimate:
    """Bir fonksiyon için tahmini test sayısı aralığı."""

    __test__ = False  # adı Test ile başlasa da pytest sınıfı değildir

    name: str
    optimum: int     # bütün dalları kapsamak için en az test
    upper: int       # bağımsız yol sayısı (cyclomatic complexity)


def minimum_paths(cfg: nx.DiGraph) -> int:
    """CFG'nin bütün kenarlarını kapsayan en az giriş-çıkış yürüyüşü sayısı."""
    entry, end = cfg.graph["entry"], cfg.graph["exit"]
    # Her kenardan 1 birim akış zorunlu; kalan akışın düğüm dengesi demand olarak verilir.
    flow = nx.DiGraph()
    for node in cfg.nodes:
        flow.add_node(node, demand=cfg.out_degree(node) - cfg.in_degree(node))
    flow.add_edges_from(cfg.edges, weight=0)
    flow.add_edge(end, entry, weight=1)
    return max(1, nx.min_cost_flow(flow)[end][entry])


def estimate_tests(source: str) -> dict[str, TestEstimate]:
    """Her fonksiyon ve metot (``Sınıf.metot``) için test sayısı tahmini."""
    out = {}
    for name, cfg in build_cfgs(source).items():
        optimum = minimum_paths(cfg)
        out[name] = TestEstimate(name, optimum, max(optimum, cyclomatic_complexity(cfg)))
    return out


def remaining_bugs(bugs: float, mutation_score: float) -> float:
    """Testlerden sonra kalması beklenen hata sayısı (``mutation_score`` yüzde olarak)."""
    return round(bugs * (1 - mutation_score / 100), 4)
