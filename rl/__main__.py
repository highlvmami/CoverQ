"""Komut satırı: python -m rl <HumanEval no | dosya.py> [--func ad] [-o test_dosyasi.py]

Örnek:
    python -m rl 0
    python -m rl ornek.py --func not_hesapla -o test_ornek.py
"""
from __future__ import annotations

import argparse
from pathlib import Path

from core.datasets import get_humaneval, load_source_file
from core.safe_path import safe_path
from rl.pipeline import generate_tests


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Q-learning ile test girdisi seçer.")
    parser.add_argument("kaynak", help="HumanEval numarası (ör. 0) veya .py dosya yolu")
    parser.add_argument("--func", help="Hedef fonksiyon (varsayılan: entry point / sonuncusu)")
    parser.add_argument("--episodes", type=int, help="Eğitim episode sayısı")
    parser.add_argument("-o", "--out", help="Üretilen pytest dosyasının yolu")
    args = parser.parse_args(argv)

    if args.kaynak.endswith(".py"):
        sample = load_source_file(args.kaynak)
        module = Path(args.kaynak).stem
    else:
        sample = get_humaneval(args.kaynak)
        module = "solution"
    run = generate_tests(sample.source, args.func or sample.entry_point,
                         episodes=args.episodes, module=module)

    print(f"Fonksiyon      : {run.func_name}")
    print(f"Aday girdi     : {len(run.results)}")
    print(f"Seçilen test   : {run.tests}")
    print(f"Satır kapsamı  : %{100 * run.coverage:.1f} (havuzla en fazla %{100 * run.max_coverage:.1f})")
    print(f"Rastgele seçim : aynı kapsam için ort. {run.baseline['tests_to_max']:.1f} test, "
          f"{run.tests} testle %{100 * run.baseline['coverage_at_k']:.1f}")
    if run.verification:
        v = run.verification
        print(f"Doğrulama      : {v.status.value}, cover rate %{v.cover_rate:.1f}, "
              f"dal %{100 * v.branch_rate:.1f}, {v.passed}/{v.tests_total} test geçti")
    if args.out:
        safe_path(args.out).write_text(run.test_code, encoding="utf-8")
        print(f"Test dosyası   : {args.out}")
    else:
        print("\n" + run.test_code)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
