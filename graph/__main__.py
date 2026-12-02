"""Komut satırı: python -m graph <HumanEval no | dosya.py> [-o klasör]

Örnek:
    python -m graph 0
    python -m graph ornek.py -o reports/graphs --ast
"""
from __future__ import annotations

import argparse
from pathlib import Path

from core.datasets import get_humaneval, load_source_file
from core.safe_path import safe_path
from core.logger import get_logger
from graph.ast_graph import build_ast_graph
from graph.cfg_builder import build_cfgs, cyclomatic_complexity
from graph.visualize import draw_ast, draw_cfg

log = get_logger("graph")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Python kodundan CFG ve AST grafiği üretir.")
    parser.add_argument("kaynak", help="HumanEval numarası (ör. 0) veya .py dosya yolu")
    parser.add_argument("-o", "--out", default="reports/graphs", help="PNG çıktı klasörü")
    parser.add_argument("--ast", action="store_true", help="AST ağacını da çiz")
    args = parser.parse_args(argv)

    sample = load_source_file(args.kaynak) if args.kaynak.endswith(".py") \
        else get_humaneval(args.kaynak)
    out = safe_path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    stem = sample.task_id.replace("/", "_").removesuffix(".py")

    for name, cfg in build_cfgs(sample.source).items():
        path = out / f"{stem}_{name}_cfg.png"
        draw_cfg(cfg, path, title=f"{sample.task_id} · {name}")
        log.info("%s: %d düğüm, %d kenar, CC=%d -> %s", name, cfg.number_of_nodes(),
                 cfg.number_of_edges(), cyclomatic_complexity(cfg), path)
    if args.ast:
        path = out / f"{stem}_ast.png"
        draw_ast(build_ast_graph(sample.source), path, title=f"AST · {sample.task_id}")
        log.info("AST -> %s", path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
