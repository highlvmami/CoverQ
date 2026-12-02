"""Komut satırı: python -m batch <veri seti> [--path yol] [--limit N] [--workers N]

Örnek:
    python -m batch HumanEval --limit 20
    python -m batch TestGenEvalLite --path data/raw/TestGenEvalLite/test.parquet
    python -m batch TestGenEval --out reports/tge --resume   # yarıda kalan koşuya devam
    python -m batch --list
"""
from __future__ import annotations

import argparse
import json
import random
import logging
import os
from pathlib import Path

from batch.datasets import list_datasets, load_dataset
from core.safe_path import allowed_roots, safe_path
from batch.evaluate import SampleResult, evaluate_dataset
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
    parser.add_argument("--sample", type=int,
                        help="Rastgele N örnek seç (tohum config'teki random_seed)")
    parser.add_argument("--exclude", help="Bu veri setindeki örnekleri dışarıda bırak "
                        "(ör. ana deneyde geliştirme setini: --exclude TestGenEvalLite)")
    parser.add_argument("--resume", action="store_true",
                        help="--out klasöründeki ara sonuçlardan devam et")
    parser.add_argument("--list", action="store_true", help="Veri setlerini listele")
    args = parser.parse_args(argv)

    if args.list or not args.dataset:
        for d in list_datasets():
            state = "hazır" if d.available else "yok"
            print(f"{d.name:<22} {d.role_text:<26} {state:<5} {d.location}")
        return 0

    logging.getLogger("coverq").setLevel("WARNING")
    samples = load_dataset(args.dataset, safe_path(args.path) if args.path else None, args.limit)
    if args.exclude:
        from batch.datasets import same_instance
        skip = {s.task_id for s in load_dataset(args.exclude)}
        # Geliştirme setindeki instance'lar ana deneyde kullanılmaz (veri sızıntısı olmasın).
        samples = [s for s in samples
                   if s.task_id not in skip and not any(same_instance(s.task_id, k) for k in skip)]
    if args.sample and args.sample < len(samples):
        from core.config import Config
        samples = random.Random(Config().random_seed).sample(samples, args.sample)
    print(f"{args.dataset}: {len(samples)} örnek değerlendiriliyor...")

    # Her biten örnek ara sonuç dosyasına yazılır; koşu yarıda kalırsa --resume ile
    # yalnızca kalan örnekler değerlendirilir.
    if args.out:
        out_real = os.path.realpath(args.out)
        if not any(out_real == r or out_real.startswith(r + os.sep) for r in allowed_roots()):
            parser.error(f"İzin verilmeyen konum: {out_real}")
        args.out = out_real
    checkpoint = Path(args.out) / "ara_sonuclar.jsonl" if args.out else None
    done: list[SampleResult] = []
    if args.resume:
        if checkpoint is None:
            parser.error("--resume için --out gerekli")
        if checkpoint.exists():
            for line in checkpoint.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    done.append(SampleResult(**json.loads(line)))
        wanted = {s.task_id for s in samples}
        done = list({r.sample_id: r for r in done if r.sample_id in wanted}.values())
        finished = {r.sample_id for r in done}
        samples_left = [s for s in samples if s.task_id not in finished]
        print(f"  {len(done)} örnek daha önce bitmiş, {len(samples_left)} örnek kaldı.")
    else:
        samples_left = samples
        if checkpoint and checkpoint.exists():
            checkpoint.unlink()
    if checkpoint:
        checkpoint.parent.mkdir(parents=True, exist_ok=True)

    def progress(count: int, total: int, result) -> None:
        if checkpoint:
            with open(checkpoint, "a", encoding="utf-8") as fh:
                fh.write(json.dumps(result.as_row(), ensure_ascii=False) + "\n")
        print(f"\r  {len(done) + count}/{len(samples)}  {result.sample_id[:40]:<40}",
              end="", flush=True)

    new_results = evaluate_dataset(args.dataset, samples_left, workers=args.workers,
                                   episodes=args.episodes, with_mutation=not args.no_mutation,
                                   callback=progress)
    order = {s.task_id: i for i, s in enumerate(samples)}
    results = sorted([*done, *new_results], key=lambda r: order.get(r.sample_id, 0))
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
