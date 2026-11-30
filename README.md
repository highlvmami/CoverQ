# CoverQ

Python projeleri için **pekiştirmeli öğrenme (tabular Q-learning)** ile otomatik test girdisi seçen, kod kapsamını (cover rate) ölçen ve test kalitesini değerlendiren bir araç. Projede LLM kullanılmaz.

## Özellikler

- **US1** – Python kaynak kodundan AST ve kontrol akış grafiği üretme ve görselleştirme
- **US2** – 10+ kod metriği (cyclomatic complexity, LOC, LLOC, SLOC, yorum satırı, Halstead değerleri, maintainability index)
- **US3** – Q-learning ajanı ile aday girdi havuzundan test seçimi; ödül yeni kapsanan satırlara bağlı
- **US4** – Proje ve test kodu yükleme, cover rate ve test sayısını gösteren arayüz
- **US5** – Mutation score, test çalışma süresi ve compilation rate
- **US6** – Veri seti bazlı toplu değerlendirme ve CSV/HTML rapor

## Mimari

Katmanlı mimari kullanılır; her katman ayrı bir pakettir. Ayarlar ve log yönetimi **Singleton** kalıbıyla `core/` altındadır.

| Katman | İçerik | Araçlar |
|---|---|---|
| `graph/` | Koddan AST ve graph üretimi (US1) | ast, networkx, matplotlib |
| `metrics/` | Kod metrikleri (US2) | radon |
| `core/` | Ayarlar, log, kod ve test çalıştırıcı, cover rate | pytest, coverage.py, subprocess |
| `rl/` | RL ortamı ve Q-learning ajanı (US3) | gymnasium, numpy |
| `evaluation/` | Mutation score, süre, compilation rate (US5) | mutmut |
| `batch/` | Toplu test ve veri seti raporu (US6) | pandas |
| `ui/` | Dosya yükleme, sonuç ve rapor ekranları (US4) | streamlit |
| `games/` | Labirent ve Fare, Amiral Batı | – |
| `tests/` | White box testler | pytest |
| `docs/` | Sözleşme, STD, SonarQube ve test kanıtları | – |

## Veri setleri

Veri sızıntısını önlemek için roller baştan sabittir (`core/config.py`):

| Veri seti | Rol |
|---|---|
| TestGenEvalLite | Geliştirme ve ödül ayarı |
| TestGenEval | Ana deney |
| HumanEval | Bağımsız dış test |
| 67_Python_Code_Small | Bağımsız dış test |

Veri setleri `data/raw/` altına konur ve repoya eklenmez.

## Kurulum

Python 3.10 veya üstü gerekir.

```bash
git clone https://github.com/highlvmami/CoverQ.git
cd CoverQ
python -m venv .venv
# Windows: .venv\Scripts\activate
source .venv/bin/activate
pip install -r requirements.txt
```

## Kullanım

> Arayüz US4 ile eklenecek.

```bash
streamlit run ui/app.py
```

Testleri çalıştırmak için:

```bash
pytest
```

## Ekran görüntüleri

> Her user story tamamlandıkça eklenecek.

- Graph görünümü (US1)
- Metrik tablosu (US2)
- Cover rate ve test sayısı (US3, US4)
- Mutation score (US5)
- Toplu değerlendirme raporu (US6)

## Proje yönetimi

Görevler GitHub Issues ve GitHub Projects panosunda (To do, Doing, Done) takip edilir. Her user story ayrı bir dalda geliştirilir (`feat/us1-graph` gibi) ve tamamlanınca `main`'e birleştirilir.
