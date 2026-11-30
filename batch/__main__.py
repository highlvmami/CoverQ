"""Komut satırı: python -m batch <veri seti> [--path yol] [--limit N] [--workers N]

Örnek:
    python -m batch HumanEval --limit 20
    python -m batch TestGenEvalLite --path data/raw/TestGenEvalLite/test.parquet
    python -m batch --list
"""
from __future__ import annotations

import argparse
import logging

from batch.datasets import list_datasets, load_dataset
from batch.evaluate import evaluate_dataset
from batch.report import save_report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Veri setinde toplu değerlendirme yapar.")
    parser.add_argument("dataset", nargs="?", help="Veri seti adı (ör. HumanEval)")
    parser.add_argument("--path", help="Veri seti dosyası veya klasörü")
    parser.add_argument("--limit", type=int, help="En fazla örnek sayısı")
    parser.add_argument("--workers", type=int, default=4, help="Paralel iş sayısı")
    parser.add_argument("--episodes", type=int, help="RL eğitim episode sayısı")
    parser.add_argument("--no-mutation", action="store_true", help="Mutation testini atla")
    parser.add_argument("--out", help="Rapor klasörü")
    parser.add_argument("--list", action="store_true", help="Veri setlerini listele")
    args = parser.parse_args(argv)

    if args.list or not args.dataset:
        for d in list_datasets():
            state = "hazır" if d.available else "yok"
            print(f"{d.name:<22} {d.role_text:<26} {state:<5} {d.location}")
        return 0

    logging.getLogger("coverq").setLevel("WARNING")
    samples = load_dataset(args.dataset, args.path, args.limit)
    print(f"{args.dataset}: {len(samples)} örnek değerlendiriliyor...")

    def progress(done: int, total: int, result) -> None:
        print(f"\r  {done}/{total}  {result.sample_id[:40]:<40}", end="", flush=True)

    results = evaluate_dataset(args.dataset, samples, workers=args.workers,
                               episodes=args.episodes, with_mutation=not args.no_mutation,
                               callback=progress)
    print()
    paths = save_report(results, args.out)
    from batch.report import summarize
    s = summarize(results)
    print(f"Cover rate %{s['cover_rate']} · dal %{s['branch_rate']} · mutation %{s['mutation_score']}"
          f" · compilation %{s['compilation_rate']} · RL {s['rl_tests_avg']} / rastgele "
          f"{s['random_tests_avg']} test")
    for kind, path in paths.items():
        print(f"  {kind:<12} {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
