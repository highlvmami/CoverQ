<div align="center">

# CoverQ

**Python kodu için pekiştirmeli öğrenme tabanlı otomatik test girdisi seçimi ve kod kapsamı analizi.**

<p>
  <img src="https://img.shields.io/badge/python-3.10%2B-3776AB?logo=python&logoColor=white" alt="Python 3.10+">
  <img src="https://img.shields.io/badge/RL-Q--learning-7B42BC" alt="Q-learning">
  <img src="https://img.shields.io/badge/Gymnasium-0081A5" alt="Gymnasium">
  <img src="https://img.shields.io/badge/networkx-graph-2C7BB6" alt="networkx">
  <img src="https://img.shields.io/badge/coverage.py-pytest-0A9EDC?logo=pytest&logoColor=white" alt="coverage.py + pytest">
  <img src="https://img.shields.io/badge/Streamlit-FF4B4B?logo=streamlit&logoColor=white" alt="Streamlit">
</p>

<p>
  <a href="https://github.com/highlvmami/CoverQ/releases/latest/download/CoverQ-Setup.exe">
    <img src="https://img.shields.io/badge/Windows%20i%C3%A7in%20indir-CoverQ--Setup.exe-3B5BDB?style=for-the-badge&logo=windows&logoColor=white" alt="Windows için indir">
  </a>
  <br>
  <a href="https://github.com/highlvmami/CoverQ/releases/latest"><img src="https://img.shields.io/github/v/release/highlvmami/CoverQ?label=s%C3%BCr%C3%BCm&color=3B5BDB" alt="Son sürüm"></a>
</p>
<sub>Küçük kurulum sihirbazını çalıştırın; uygulamanın son sürümünü internetten indirir (yaklaşık 70 MB), doğrular, kurar ve kısayolları oluşturur. Uygulama açılışta kendini günceller.</sub>

</div>

CoverQ, bir Python projesini ve testlerini alıp kodun ne kadarının test edildiğini ölçer, ardından bir **Q-learning ajanı** ile az sayıda testle yüksek kapsama ulaşan test girdilerini seçer. Kodun kontrol akış grafiğini çizer, 10'dan fazla kod metriği hesaplar, mutation score ile testlerin gerçekten hata yakalayıp yakalamadığını ölçer ve bütün bunları veri setleri üzerinde toplu olarak raporlar.

Projede büyük dil modeli (LLM) kullanılmaz; test seçimi tamamen kendi yazdığımız tabular Q-learning ile yapılır.

## Ekran görüntüleri

<p align="center">
  <img src="docs/screenshots/ui-overview.png" width="80%" alt="Arayüz: tüm analizler tek tıkla">
</p>
<p align="center"><sub>Genel bakış: <b>Tüm analizleri çalıştır</b> düğmesi derleme, metrikler, RL ile test üretimi, cover rate, mutation ve kendi testi adımlarını sırayla uygular; adım adım sonuçlar, fonksiyon bazında tablo ve 0-100 arası CoverQ skoru üretir.</sub></p>

<p align="center">
  <img src="docs/screenshots/ui-graph.png" width="49%" alt="Arayüz: kod ve kontrol akış grafiği">
  <img src="docs/screenshots/ui-metrics.png" width="49%" alt="Arayüz: metrik tablosu">
</p>
<p align="center"><sub>Sol: seçilen fonksiyonun kodu ve kontrol akış grafiği. Sağ: modül ve fonksiyon bazında metrikler.</sub></p>

<p align="center">
  <img src="docs/screenshots/ui-rl.png" width="80%" alt="Arayüz: RL ile test üretimi">
</p>
<p align="center"><sub>RL sekmesi: Q-learning ajanı 20 aday girdiden 8 test seçip %100 kapsama ulaşıyor ve 20 mutanttan 19'unu öldürüyor; rastgele seçim aynı kapsam için ortalama 9.7 test gerektiriyor.</sub></p>

<p align="center">
  <img src="docs/screenshots/ui-mutation.png" width="80%" alt="Arayüz: mutation score">
</p>
<p align="center"><sub>Mutation sekmesi: RL'in ürettiği 8 test 20 mutanttan 19'unu öldürüyor (%95). Hayatta kalan tek mutant hata mesajının metnini değiştiriyor.</sub></p>

<p align="center">
  <img src="docs/screenshots/ui-coverage.png" width="80%" alt="Arayüz: cover rate, test sonuçları ve satır kapsamı">
</p>
<p align="center"><sub>Cover rate sekmesi: kod ve testler ayrı süreçte çalıştırılır; kapsanan satırlar yeşil, kapsanmayanlar kırmızı.</sub></p>

<p align="center">
  <img src="docs/screenshots/us1-cfg.png" width="42%" alt="HumanEval/0 için kontrol akış grafiği">
</p>
<p align="center"><sub><code>HumanEval/0</code> için kontrol akış grafiği: döngüler turuncu, koşullar sarı, geri dönüş kenarları kesikli.</sub></p>

<p align="center">
  <img src="docs/screenshots/us1-ast.png" alt="HumanEval/0 için AST ağacı">
</p>
<p align="center"><sub>Aynı fonksiyonun soyut sözdizimi ağacı (AST).</sub></p>

<p align="center">
  <img src="docs/screenshots/ui-batch.png" width="80%" alt="Arayüz: toplu değerlendirme">
</p>
<p align="center"><sub>Toplu rapor sekmesi: seçilen veri setindeki her örnek için cover rate, dal kapsamı, mutation score ve compilation rate; tablo CSV ve HTML olarak indirilebilir.</sub></p>

## Özellikler

| | Özellik | Durum |
|---|---|---|
| **US1** | Koddan AST ve kontrol akış grafiği (CFG) üretip çizme | ✅ |
| **US2** | 27 kod metriği: LOC, LLOC, SLOC, yorum ve boş satır, cyclomatic complexity (toplam, ortalama, en yüksek), iç içe geçme derinliği, parametre sayısı, 11 Halstead değeri, maintainability index; fonksiyon bazında tablo ve CSV | ✅ |
| | Cover rate: proje ve test kodu pytest + coverage.py ile ayrı süreçte çalışır; satır ve dal kapsamı, test sayısı, geçen/kalan testler; import hatası, sözdizimi hatası ve zaman aşımı yakalanır | ✅ |
| **US3** | Q-learning ajanı ile aday girdi havuzundan test seçimi; ödül yeni kapsanan satır ve dallara bağlı; seçilen girdilerden pytest dosyası üretilir ve coverage.py ile doğrulanır; rastgele seçimle karşılaştırma | ✅ |
| **US4** | Proje ve test kodu yükleme, cover rate ve test sayısını gösteren arayüz: KPI kartları, ilerleme çubukları, halka grafikler ve analiz adımları kutusu | ✅ |
| **US5** | Mutation score (7 operatör: aritmetik, karşılaştırma, mantıksal, tekli, sabit, return, atamalı), test çalışma süresi ve compilation rate | ✅ |
| **US6** | Veri seti bazlı toplu değerlendirme, CSV ve HTML rapor | ✅ |
| | Koddan tahmin: optimum test sayısı (kontrol akış grafiğinden) ve testlerden önce/sonra beklenen hata sayısı (Halstead + mutation score) | ✅ |
| | Üretilen testleri dışa aktarma: tek, temiz pytest dosyası (.py) ya da kaynak kod + testler + çalıştırma talimatı içeren .zip paketi | ✅ |
| | Analiz geçmişi: her koşu kaydedilir; skor trendi grafiği, iki koşuyu ölçüm ölçüm karşılaştırma, CSV dışa aktarma | ✅ |
| | Sunuma hazır rapor: tek kod analizi için HTML ve PDF (skor, yorum, mutantlar, kaynak kod, testler), toplu değerlendirme için PDF; ek paket gerektirmez | ✅ |
| | Hayatta kalan mutantlar için test önerisi: mutantı öldüren girdi bulunur, "şu testi ekle" olarak gösterilir ve tek tıkla mutation score yeniden ölçülür | ✅ |
| | Log sayfası: hatalar kırmızı, uyarılar turuncu, başarılı işler yeşil; türe göre süzme, arama, indirme ve temizleme | ✅ |
| | Ayarlar paneli: analiz varsayılanları, skor ağırlıkları, güncellemeler, klasörler, bakım, koyu tema, yazı boyutu, Türkçe/İngilizce arayüz | ✅ |

## Nasıl çalışır

- **Graph.** Kod `ast` ile ayrıştırılır. Her fonksiyon için art arda çalışan ifadeler tek blokta toplanır; `if`, `for`, `while`, `try`, `with`, `match`, `return`, `break` ve `continue` dalları kenar olarak eklenir. Erişilemeyen kod (ör. `return` sonrası) grafiğe girmez. Grafikten McCabe karmaşıklığı `E − N + 2` ile hesaplanır.
- **Aday girdi havuzu.** Parametre tipleri tip ipuçlarından, varsayılan değerlerden, parametrenin nasıl kullanıldığından (ör. `puan >= 85`) ve adından tahmin edilir. Koddaki sabitlerden sınır değerler (`c-1`, `c`, `c+1`) eklenir. Her aday ayrı bir süreçte bir kez çalıştırılır ve kapsadığı satırlar ve dallar kaydedilir; sonsuz döngüler satır olayı sınırıyla kesilir.
- **RL ortamı (Gymnasium).** Durum, o ana kadar kapsanan satır ve dalların ikili vektörüdür. Aksiyon, havuzdan bir girdi seçmektir.
- **Ödül.** Yeni kapsanan her satır için +1, her yeni dal için +0.5, ulaşılabilir her şey kapsanınca +5 bonus, her test için −0.5 ceza. Böylece ajan az testle yüksek cover rate'i öğrenir.
- **Ajan.** Tabular Q-learning (`Q(s,a) ← Q(s,a) + α·(r + γ·max Q(s',·) − Q(s,a))`), epsilon-greedy keşif. Eğitimden sonra öğrenilen politika keşifsiz uygulanır, seçilen girdiler kodun verdiği gerçek sonuçlarla pytest dosyasına dönüştürülür.
- **Mutasyona duyarlı ödül.** İsteğe bağlı olarak (varsayılan açık) her aday girdinin hangi mutantların sonucunu değiştirdiği önceden hesaplanır ve yeni öldürülen her mutant için +0.5 ödül verilir. Böylece ajan yalnızca satırları kapsayan değil, sınır değerleri gerçekten test eden girdileri seçer: `not_hesapla` örneğinde mutation score %60'tan %95'e çıkıyor.
- **Karşılaştırma.** Aynı havuzdan rastgele seçim 100 kez tekrarlanır; aynı test sayısıyla ulaşılan kapsam ve en yüksek kapsama ulaşmak için gereken test sayısı raporlanır. HumanEval'in 164 probleminde RL ortalama 1.8 testle, rastgele seçim 3.7 testle aynı kapsama ulaşıyor.
- **Ölçüm.** Seçilen testler `pytest` + `coverage.py` ile ayrı bir süreçte, zaman aşımıyla çalıştırılır.
- **Mutation testing.** Koda mutmut'taki operatörlerle aynı mantıkta küçük hatalar eklenir (`<` → `<=`, `+` → `-`, `and` → `or`, `85` → `86`, `return x` → `return None` ...). Testlerden en az biri başarısız olursa mutant "öldürülmüş" sayılır; `mutation score = öldürülen / toplam`. Mutmut 3 Windows'ta çalışmadığından CoverQ kendi AST tabanlı motorunu kullanır; tüm mutantlar tek bir alt süreçte çalışır, sonsuz döngüye giren mutantlar "zaman aşımı" olarak kesilir.
- **Optimum test sayısı ve hata tahmini.** Bir test, kontrol akış grafiğinde girişten çıkışa giden bir yürüyüştür; bütün dallardan en az bir kez geçmek için gereken en az yürüyüş sayısı en küçük akış problemi olarak çözülür (`metrics/estimate.py`) ve kod çalıştırılmadan bulunur. Üst sınır cyclomatic complexity'dir. Tahmin yalnızca dal kapsamını hedefler; mutant öldürmek için daha fazla test gerekebilir, özyinelemeli fonksiyonlarda daha azı yetebilir. Beklenen hata sayısı Halstead'in `hacim / 3000` değeridir; testlerden sonra kalması beklenen hata `tahmini hata × (1 − mutation score)` ile hesaplanır.
- **Compilation rate.** Python'da derleme, kaynağın bytecode'a çevrilebilmesidir (`py_compile` ile aynı adım). Kaynak ve test dosyalarından derlenebilenlerin oranı raporlanır.
- **Toplu değerlendirme.** Her örnekte modül fonksiyonları ve sınıf metotları (en fazla 8) için RL ile test üretilir, testler tek dosyada birleştirilip ölçülür. Takılan bir girdi ya da mutant (ör. çok büyük sayılarla hesap) yalnızca o öğe için zaman aşımı sayılır; alt süreç bir sonraki öğeden yeniden başlar ve koşu devam eder. Bir örnekteki hata yalnızca o satıra yazılır.

### HumanEval sonuçları (164 problem)

| Ölçüm | Değer |
|---|---|
| Başarıyla değerlendirilen örnek | 164 / 164 |
| Compilation rate (kaynak / üretilen testler) | %100 / %100 |
| Cover rate (satır) | %93.93 (136 problemde %100) |
| Dal kapsamı | %90.72 |
| Mutation score | %77.06 |
| Test sayısı: RL / rastgele seçim (aynı kapsam için) | 2.41 / 3.69 |
| Üretilen testlerin geçme oranı | %100 |
| Toplam süre (4 paralel iş) | 516 sn |

`python -m batch HumanEval --workers 4` ile yeniden üretilebilir; RL 200 bölüm eğitilir, rastgele tohum 42'dir.

### 67_Python_Code_Small sonuçları (67 örnek)

Bağımsız dış test. Veri seti, her satırında bir fonksiyon bulunan `67_Phython_Code_Small_DataSet.xlsx` dosyasından doğrudan okunur.

| Ölçüm | Değer |
|---|---|
| Ölçülen örnek | 64 / 67 (1'i derlenemiyor, 2'sinde test üretilebilecek fonksiyon yok) |
| Compilation rate (kaynak / üretilen testler) | %98.51 / %100 |
| Cover rate (satır) | %98.09 (57 örnekte %100) |
| Dal kapsamı | %96.63 |
| Mutation score | %32.95 |
| Test sayısı: RL / rastgele seçim (aynı kapsam için) | 2.2 / 3.74 |
| Optimum test sayısı (koddan tahmin) | 1.70 |
| Üretilen testlerin geçme oranı | %100 |
| Örneklerin toplam işlem süresi | 94 sn (4 paralel işle yaklaşık 25 sn) |

`python -m batch 67_Python_Code_Small --workers 4` ile yeniden üretilebilir (200 bölüm, tohum 42). Derlenemeyen örnek `lower_case`: `try` satırından sonra girinti eksik. Test üretilemeyen iki örnek (`mean`, `sums`) yalnızca `*args` parametresi alıyor. Mutation score düşük, çünkü fonksiyonların çoğu sonucu döndürmek yerine `print` ile ekrana yazıyor; üretilen testler dönüş değerini denetlediğinden çıktıyı değiştiren mutantlar yakalanmıyor. Değer döndüren 24 fonksiyonda skor ortalama %83.35, yalnızca ekrana yazan 40 fonksiyonda %2.71.

### TestGenEvalLite sonuçları (160 örnek)

TestGenEval örnekleri Django, sympy, scikit-learn, pytest gibi gerçek projelerin dosyalarıdır. Dosyalar kurulu kütüphanelere karşı çalıştırılır (`pip install -r requirements-datasets.txt`); göreli importlar dosyanın paket yoluna göre mutlak hale getirilir. Örnekler bu projelerin eski commitlerinden alındığından bir kısmı güncel kütüphane sürümleriyle açılamaz. Bunlar "ortam uyumsuz" (`env_error`) olarak ayrı sayılır; orijinal benchmark bu yüzden her proje sürümü için ayrı Docker imajı kullanır.

| Ölçüm | Değer |
|---|---|
| Ölçülen örnek | 75 / 160 (84 ortam uyumsuz, 1'inde test edilebilir fonksiyon/metot yok) |
| Compilation rate (kaynak / üretilen testler) | %100 / %100 |
| Cover rate (tüm modül) | %39.08 |
| Dal kapsamı | %13.45 |
| Mutation score (test üretilen fonksiyon ve metotlardaki mutantlar) | %17.01 |
| Test sayısı: RL / rastgele seçim (aynı kapsam için) | 11.95 / 23.36 |
| Üretilen testlerin geçme oranı | %99.11 |

**Sınıf desteği.** Modül fonksiyonlarının yanında sınıf metotları için de test üretilir. Örnek metotlarında nesne, `__init__` parametreleri için üretilen aday değerlerle kurulur (`Hesap(3).durum()`); statik ve sınıf metotları sınıf üzerinden çağrılır (`Hesap.faiz(1.5)`). Dunder metotlar, property'ler ve soyut metotlar atlanır; `__init__` her metot testinde zaten çalışır. Örnek başına en fazla 8 hedef seçilir, önce modül fonksiyonları gelir. Bu sayede yalnızca sınıf içeren dosyalar da ölçülür: Lite'ta ölçülen örnek 55'ten 75'e, cover rate %34.59'dan %39.08'e çıktı. Mutation score biraz düştü (%20.67 → %17.01), çünkü artık metotların ve kurucuların mutantları da sayılıyor ve tahmin edilen kurucu argümanlarıyla kurulan nesnelerde bazı dallara ulaşılamıyor. Ortam uyumsuz sayısı arttı, çünkü önceden "fonksiyon yok" diye atlanan dosyaların bir kısmı güncel kütüphanelerle içe aktarılamıyor.

Cover rate tüm modül üzerinden ölçülür; gerçek projelerin sınıfları dış bağımlılıklarla (veritabanı, yapılandırma, başka nesneler) kurulduğundan kapsam HumanEval'den düşüktür.

### TestGenEval ana deney sonuçları (300 örnek)

Ana deney TestGenEval'in 1210 dosyasından, TestGenEvalLite'taki projeler (instance'lar) çıkarıldıktan sonra sabit tohumla (42) rastgele seçilen 300 dosya üzerinde yapıldı. Böylece geliştirme ve ödül ayarında kullanılan örnekler ana deneye sızmaz.

```bash
python -m batch TestGenEval --sample 300 --exclude TestGenEvalLite --workers 8 --episodes 100 --out reports/testgeneval_main
```

| Ölçüm | Değer |
|---|---|
| Ölçülen örnek | 125 / 300 (170 ortam uyumsuz, 1'inde test edilebilir fonksiyon/metot yok, 4'ünde test üretilemedi) |
| Compilation rate (kaynak / üretilen testler) | %100 / %100 |
| Cover rate (tüm modül) | %37.21 |
| Dal kapsamı | %13.11 |
| Mutation score (test üretilen fonksiyon ve metotlardaki mutantlar) | %17.21 |
| Test sayısı: RL / rastgele seçim (aynı kapsam için) | 12.9 / 25.31 |
| Üretilen testlerin geçme oranı | %97.76 |

RL ajanı aynı kapsama rastgele seçimden yaklaşık %49 daha az testle ulaşıyor; bu oran Lite (11.95 / 23.36) ve HumanEval (2.41 / 3.69) sonuçlarıyla tutarlı. Sınıf desteğinden önce aynı 300 örnekte 94 örnek ölçülebiliyordu (cover rate %30.89, dal kapsamı %8.88, mutation score %24.22).

**Doğrulama: TestGenEval'in tamamı (1210 örnek).** Örneklemin temsil gücünü kontrol etmek için tüm set de koşuldu (`python -m batch TestGenEval --workers 8 --episodes 100 --out reports/testgeneval_full`). 505 örnek ölçüldü (685 ortam uyumsuz, 11'inde test edilebilir fonksiyon/metot yok, 9'unda test üretilemedi); sınıf desteğinden önce bu sayı 369'du. Cover rate %37.64, dal kapsamı %13.47, mutation score %17.22, compilation rate %100, testlerin geçme oranı %98.67; RL 12.68, rastgele seçim 26.2 testle aynı kapsama ulaşıyor. Değerler 300 örneklik ana deneyle örtüşüyor.

## Mimari

Katmanlı mimari kullanılır; her katman ayrı bir pakettir. Ayarlar ve log yönetimi **Singleton** kalıbıyla `core/` altındadır.

| Katman | İçerik | Araçlar |
|---|---|---|
| `graph/` | Koddan AST ve CFG üretimi, çizim (US1) | ast, networkx, matplotlib |
| `metrics/` | Kod metrikleri (US2) | radon |
| `core/` | Ayarlar, log, veri seti yükleme, kod ve test çalıştırıcı | pytest, coverage.py, subprocess |
| `rl/` | RL ortamı ve Q-learning ajanı (US3) | gymnasium, numpy |
| `evaluation/` | Mutation score, süre, compilation rate (US5) | ast (kendi mutasyon motoru) |
| `batch/` | Toplu test ve veri seti raporu (US6) | pandas |
| `ui/` | Dosya yükleme, sonuç ve rapor ekranları (US4) | streamlit |
| `tests/` | White box testler | pytest |
| `docs/` | Belgeler, ekran görüntüleri, SonarQube ve test kanıtları | – |

## Veri setleri

Veri sızıntısını önlemek için roller baştan sabittir (`core/config.py`):

| Veri seti | Rol |
|---|---|
| TestGenEvalLite | Geliştirme ve ödül ayarı |
| TestGenEval | Ana deney |
| HumanEval | Bağımsız dış test |
| 67_Python_Code_Small | Bağımsız dış test |

HumanEval (164 problem, MIT lisansı) `data/humaneval/` altında repoyla birlikte gelir. Diğer veri setleri `data/raw/<ad>/` altına konur ve repoya eklenmez:

- **TestGenEval / TestGenEvalLite**: Hugging Face'ten indirilen `.parquet` veya `.jsonl` dosyası. Kaynak kod `code_src`, test `test_src` alanından okunur.
- **67_Python_Code_Small**: her satırında bir fonksiyon bulunan `.xlsx` dosyası, `.py` dosyalarından oluşan klasör ya da `.zip`. Aynı klasördeki `test_<ad>.py` o dosyanın testi sayılır.

## Kurulum

Gereksinim: Python 3.10 veya üstü.

```bash
git clone https://github.com/highlvmami/CoverQ.git
cd CoverQ
python -m venv .venv
# Windows: .venv\Scripts\activate
source .venv/bin/activate
pip install -r requirements.txt
```

## Kullanım

### Masaüstü uygulaması (Windows)

[CoverQ-Setup.exe](https://github.com/highlvmami/CoverQ/releases/latest/download/CoverQ-Setup.exe) kurulum sihirbazını indirip çalıştırın. Python kurmak ya da yönetici izni vermek gerekmez; uygulama kendi penceresinde açılır.

- **Kurulum sihirbazı:** Uygulamayı içinde taşımaz; GitHub'daki son sürümü (sürüm, tarih, boyut) gösterir, kurulum klasörünü (varsayılan `%LOCALAPPDATA%\Programs\CoverQ`) ve kısayolları sorar. Sıkı paket (`CoverQ-windows.tar.xz`) indirilir; indirme hız ve kalan süreyle izlenir, ardından GitHub'ın yayınladığı SHA-256 özetiyle doğrulanır. Açılan her dosya adı, klasörü, türü, ve boyutuyla listelenir (aranabilir, sıralanabilir). Sonunda türlere göre dağılım ve toplamlar gösterilir; liste kurulum klasöründe `kurulum.json` olarak saklanır. Uygulama Windows "Uygulamalar" listesine eklenir ve oradan ya da `Kaldir.cmd` ile kaldırılabilir.

<p align="center"><img src="docs/screenshots/kurulum-sihirbazi.png" width="49%" alt="Kurulum sihirbazı: indirilen dosyaların listesi"> <img src="docs/screenshots/kurulum-bitti.png" width="49%" alt="Kurulum sihirbazı: özet"></p>

- **Otomatik güncelleme:** Uygulama her açılışta GitHub'daki son sürümü denetler. Daha yeni bir sürüm varsa aynı sıkı paketi indirip doğrular, kendini günceller ve yeniden başlar. İnternet yoksa mevcut sürümle açılır. Ayarlar > Güncellemeler'den kapatılabilir.
- Raporlar ve loglar `Kullanıcı klasörü\CoverQ` altına yazılır.
- Kaynak koddan pencereli sürümü çalıştırmak için: `pip install -r requirements-desktop.txt` ve `python -m desktop` (kaynak koddan çalışırken güncelleme `git pull` ile yapılır).

Yeni sürüm yayınlamak için `core/version.py` içindeki sürümü artırıp (ör. `1.0.1`) main'e gönderin. GitHub Actions Windows paketini ve kurulum sihirbazını derler, test eder ve `v1.0.1` sürümü olarak yayınlar; kurulu uygulamalar bir sonraki açılışta güncellenir.

### Kaynak koddan

Arayüzü başlat:

```bash
streamlit run ui/app.py
```

Kenar çubuğundan bir HumanEval problemi ya da hazır örnek seç, bir `.py` dosyası yükle veya kodu yapıştır. **Graph** sekmesi fonksiyon başına kontrol akış grafiğini ve AST'yi, **Metrikler** sekmesi tüm metrikleri gösterir ve CSV olarak indirmeye izin verir. **Cover rate** sekmesinde test dosyalarını yükleyip ya da yapıştırıp (HumanEval problemlerinde kendi testi hazır gelir) **Testleri çalıştır** ile kapsamı ölçersin. Testler kaynak kodu `solution` modülü olarak (yüklenen dosyada dosyanın adıyla) içe aktarır.

**Hazır örnekler.** Programı hızlıca denemek için `data/ornekler/` altında 10 örnek dosya gelir; kenar çubuğunda **Hazır örnekler** seçilerek listeden açılır. Hatalı örneklerin docstring'inde kasıtlı sorunlar tek tek yazılıdır.

| Örnek | Satır | İçerik | Durum |
|---|---|---|---|
| Opython1 | 13 | Harf notu hesaplama | Kusursuz |
| Opython2 | 31 | Asal, faktöriyel, ortalama | Mantık hataları (1 asal sayılıyor, boş liste) |
| Opython3 | 44 | Metin işlemleri | Kod kokuları (kullanılmayan değişken, `== None`, çıplak except) |
| Opython4 | 44 | Banka hesabı sınıfı | Kusursuz (sınıf, statik metot) |
| Opython5 | 58 | Liste işlemleri | Değiştirilebilir varsayılan argüman, yanlış medyan |
| Opython6 | 26 | İndirim ve KDV | Sözdizimi hatası (eksik `:`), program açıklamasını gösterir |
| Opython7 | 99 | Stok yönetimi | Derin iç içe if, tekrarlanan kod, sınır hatası |
| Opython8 | 125 | Matris ve sayı dizisi yardımcıları | Kusursuz |
| Opython9 | 160 | Öğrenci not sistemi | Yanlış ağırlık, tam sayı bölmesi, ölü kod |
| Opython10 | 228 | Kütüphane yönetim sistemi | Karışık: eksik doğrulama, büyük/küçük harf, karmaşık koşullar |


**Mutation** sekmesinde RL'in ürettiği testleri, HumanEval testini ya da kendi testlerini seçip mutation score, compilation rate ve test süresini görürsün; hayatta kalan mutantlar ayrıca listelenir.

Kenar çubuğundaki **Tüm analizleri çalıştır** düğmesi seçilen koda bütün ölçümleri tek seferde uygular ve sonuçları **Genel bakış** sekmesinde gösterir. CoverQ skoru varsayılan olarak `0.40 · satır kapsamı + 0.20 · dal kapsamı + 0.30 · mutation score + 0.10 · testlerin geçme oranı` ile hesaplanır (ağırlıklar Ayarlar'dan değiştirilebilir); özet JSON/CSV, üretilen testler .py olarak indirilebilir.

**Toplu rapor** sekmesinde veri setini ve örnek sayısını seçip **Değerlendirmeyi başlat** ile tüm örnekleri ölçersin. Bilgisayarda bulunmayan veri setleri için dosya (.xlsx, .zip, .parquet, .jsonl) yükleyebilirsin.

**RL test üretimi** sekmesinde hedef fonksiyonu seçip **RL ile test üret** ile ajanı eğitirsin; seçilen testler, eğitim grafikleri ve indirilebilir pytest dosyası gösterilir.

Kenar çubuğunun altındaki **Ayarlar** düğmesi şu bölümleri açar:

| Bölüm | İçerik |
|---|---|
| Analiz | RL episode sayısı, mutation testi aç/kapa, test zaman aşımı, toplu değerlendirmede işçi sayısı, rastgelelik tohumu (seed) |
| Skor | CoverQ skorunun dört ağırlığı; biri değişince diğerleri oranını koruyarak ayarlanır, toplam hep %100 |
| Görünüm | Koyu tema, yazı boyutu, arayüz dili (Türkçe / English) |
| Güncellemeler | Kurulu sürüm, **Şimdi denetle**, açılışta otomatik güncelleme, sürüm notları |
| Klasörler | Rapor, log ve veri seti klasörlerini görme, değiştirme ve dosya gezgininde açma |
| Bakım | Önbelleği ve logları temizleme, ayarları sıfırlama, ayarları JSON olarak dışa/içe aktarma |
| Hakkında | Sürüm, GitHub bağlantısı, Python ve kütüphane sürümleri |

Ayarlar `Kullanıcı klasörü/CoverQ/settings.json` dosyasında saklanır (`COVERQ_SETTINGS` ortam değişkeniyle başka bir dosya gösterilebilir) ve toplu değerlendirmenin alt süreçleri dahil her yerde geçerlidir.

Komut satırından RL ile test üret:

```bash
python -m rl 0                                   # HumanEval/0
python -m rl ornek.py --func not_hesapla -o test_ornek.py
```

Komut satırından bir veri setinin tamamını değerlendir (rapor `reports/<veri seti>_<zaman>/` altına CSV, JSON ve HTML olarak yazılır):

```bash
python -m batch --list                              # veri setleri ve bulunup bulunmadıkları
python -m batch HumanEval --workers 4               # 164 problemin tamamı
python -m batch TestGenEvalLite --limit 50          # data/raw/TestGenEvalLite/ altındaki dosya
python -m batch 67_Python_Code_Small --path 67_Phython_Code_Small_DataSet.xlsx
```

Komut satırından HumanEval'deki bir problemin ya da kendi dosyanın grafiğini çiz:

```bash
python -m graph 0                     # HumanEval/0 için CFG
python -m graph 0 --ast               # CFG ve AST birlikte
python -m graph ornek.py -o cikti/    # kendi dosyan, PNG'ler cikti/ klasörüne
```

Çıktılar varsayılan olarak `reports/graphs/` altına yazılır.

Testleri çalıştır:

```bash
pytest
```


## Test ve kalite

* **White box testleri:** `tests/whitebox/` altında kontrol akışı, dal ve koşul kapsamına göre
  tasarlanmış 67 test. Kritik modüllerde (CFG, metrikler, mutation, Q-learning ortamı ve ajanı,
  sözdizimi yardımı) dal kapsamı %99. Hangi testin hangi dalı kapsadığı:
  [docs/white-box-testleri.md](docs/white-box-testleri.md).
* **SonarQube:** `sonar-project.properties` ve `.github/workflows/sonarqube.yml`. Her push'ta
  testler dal kapsamıyla çalışır, `coverage.xml` SonarQube'a gönderilir.
* **SonarCloud sonucu (2 Aralık 2026):** Quality gate geçti; güvenlik, güvenilirlik ve bakım
  kolaylığı A, açık sorun yok, kod tekrarı %0. İlk analizdeki 22 bulgu (yol doğrulama, alt süreç
  komutu, regex, CI bağımlılık sabitleme vb.) düzeltildi. Kasıtlı hatalı demo dosyaları
  (`data/ornekler/`) analiz dışıdır (`.sonarcloud.properties`).

  ![SonarCloud özeti](docs/screenshots/sonarqube.png)

## Proje düzeni

| Yol | Ne |
|---|---|
| `core/singleton.py` | Thread-safe Singleton metasınıfı |
| `core/config.py` | Ayarlar: RL hiperparametreleri, zaman aşımı, veri seti rolleri |
| `core/settings.py` | Kullanıcı ayarlarını (Ayarlar paneli) saklama, doğrulama, skor ağırlıkları |
| `core/i18n.py`, `core/i18n_en.py` | Arayüz dili: Türkçe metinlerin İngilizce karşılıkları |
| `core/maintenance.py` | Önbellek/log temizleme ve klasör açma |
| `core/logger.py` | Konsol ve `logs/coverq.log` için ortak logger |
| `core/datasets.py` | HumanEval ve tek dosya yükleyicileri, HumanEval testini pytest'e çevirme |
| `core/runner.py` | pytest + coverage.py çalıştırıcısı, cover rate ve test sonuçları |
| `graph/cfg_builder.py` | Fonksiyon başına kontrol akış grafiği |
| `graph/ast_graph.py` | AST ağacını networkx grafiğine çevirme |
| `graph/visualize.py` | CFG ve AST çizimi |
| `rl/candidates.py` | Aday test girdisi havuzu |
| `rl/executor.py` | Adayları ayrı süreçte çalıştırıp satır ve dal kapsamını ölçme |
| `rl/env.py` | Gymnasium ortamı |
| `rl/agent.py` | Tabular Q-learning ajanı |
| `rl/trainer.py` | Eğitim döngüsü ve rastgele seçim karşılaştırması |
| `rl/testgen.py`, `rl/pipeline.py` | pytest dosyası üretimi ve uçtan uca akış |
| `evaluation/mutation.py` | Mutant üretimi ve mutation score |
| `evaluation/compilation.py` | Compilation rate ve test süresi |
| `metrics/code_metrics.py` | Modül ve fonksiyon bazında kod metrikleri |
| `metrics/estimate.py` | Optimum test sayısı ve kalan hata tahmini |
| `ui/app.py` | Streamlit arayüzü |
| `ui/settings_panel.py` | Ayarlar düğmesi ve penceresi |
| `tests/` | pytest ile white box testler |

## Proje yönetimi

Görevler GitHub Issues ve GitHub Projects panosunda (To do, Doing, Done) takip edilir: [CoverQ TaskBoard](https://github.com/users/highlvmami/projects/3). Teslim: 24 Aralık 2026.

![CoverQ TaskBoard](docs/screenshots/taskboard.png)
