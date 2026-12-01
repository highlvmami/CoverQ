"""Üretilen testlerin dışa aktarılması.

RL her fonksiyon için ayrı bir pytest dosyası üretir. Bu modül onları tek, temiz
bir dosyada birleştirir (içe aktarmalar en üstte ve tekrarsız) ve isteğe bağlı
olarak kaynak kod, test dosyası ve çalıştırma talimatını içeren bir .zip paketi
hazırlar. Paket başka bir bilgisayarda ``pytest`` ile doğrudan çalıştırılabilir.
"""
from __future__ import annotations

import ast
import io
import re
import zipfile
from datetime import datetime

from core.i18n import tr
from core.version import __version__


def _is_docstring(node: ast.stmt) -> bool:
    return (isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant)
            and isinstance(node.value.value, str))


def merge_test_files(parts: list[str], docstring: str | None = None) -> str:
    """Birden çok pytest dosyasını tek dosyada birleştirir.

    İçe aktarmalar en üste tekrarsız toplanır, dosya başı açıklamaları atılır, aynı
    adlı test fonksiyonları ``_2``, ``_3`` ekiyle yeniden adlandırılır. Ayrıştırılamayan
    bir parça olduğu gibi eklenir.
    """
    imports: list[str] = []
    bodies: list[str] = []
    names: set[str] = set()
    for part in parts:
        if not part or not part.strip():
            continue
        try:
            tree = ast.parse(part)
        except SyntaxError:
            bodies.append(part.strip("\n"))
            continue
        lines = part.splitlines()
        for i, node in enumerate(tree.body):
            if i == 0 and _is_docstring(node):
                continue
            start = min([node.lineno] + [d.lineno for d in
                                         getattr(node, "decorator_list", [])]) - 1
            text = "\n".join(lines[start:node.end_lineno])
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                for line in text.splitlines():
                    if line.strip() and line not in imports:
                        imports.append(line)
                continue
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                name, k = node.name, 2
                while name in names:
                    name, k = f"{node.name}_{k}", k + 1
                if name != node.name:
                    text = re.sub(rf"\b(def|class) {re.escape(node.name)}\b",
                                  rf"\1 {name}", text, count=1)
                names.add(name)
            bodies.append(text)
    head = [f'"""{docstring}"""'] if docstring else []
    std = [i for i in imports if not i.startswith("from ") or "pytest" in i]
    own = [i for i in imports if i not in std]
    blocks = ["\n".join(head + std)] if head or std else []
    if own:
        blocks.append("\n".join(own))
    out = "\n\n".join(b for b in blocks if b)
    if bodies:
        out += "\n\n\n" + "\n\n\n".join(bodies)
    return out.strip("\n") + "\n"


def count_tests(code: str) -> int:
    """Dosyadaki ``test_*`` fonksiyonu sayısı."""
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return 0
    return sum(isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
               and n.name.startswith("test") for n in tree.body)


def export_test_file(test_code: str, sample_id: str, module: str) -> str:
    """İndirilecek test dosyası: açıklama başlığıyla birlikte, tek parça."""
    note = tr("{sample} için CoverQ v{v} tarafından üretilen testler ({date}).\n\n"
              "Çalıştırmak için bu dosyayı {module}.py ile aynı klasöre koyun:\n"
              "    pytest --cov={module} --cov-branch",
              sample=sample_id, v=__version__, module=module,
              date=datetime.now().strftime("%d.%m.%Y %H:%M"))
    return merge_test_files([test_code], docstring=note)


def export_bundle(source: str, test_code: str, sample_id: str, module: str,
                  extra: dict[str, str] | None = None) -> bytes:
    """Kaynak kod + test dosyası + talimat içeren .zip paketi (bayt)."""
    tests = export_test_file(test_code, sample_id, module)
    readme = tr("CoverQ test paketi\n==================\n\n"
                "Kaynak: {sample}\nTest sayısı: {n}\nOluşturma: {date} (CoverQ v{v})\n\n"
                "Çalıştırma\n----------\n"
                "    pip install pytest pytest-cov\n"
                "    pytest -v --cov={module} --cov-branch --cov-report=term-missing\n\n"
                "Testler kodun bugünkü davranışını kaydeder (regresyon testi). Kod değişip "
                "farklı sonuç verirse ilgili test başarısız olur.\n",
                sample=sample_id, n=count_tests(tests), module=module, v=__version__,
                date=datetime.now().strftime("%d.%m.%Y %H:%M"))
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(f"{module}.py", source)
        zf.writestr(f"test_{module}.py", tests)
        zf.writestr(tr("BENIOKU.txt"), readme)
        for name, text in (extra or {}).items():
            zf.writestr(name, text)
    return buf.getvalue()
