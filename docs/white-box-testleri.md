# White box testleri

White box testleri, kaynak kodun iç yapısına (kontrol akışı, dallar ve koşullar) bakılarak
tasarlanmıştır. Projenin kritik modülleri için her `if`/`elif` kolu, döngü giriş/çıkışı,
`try`/`except` yolu ve bileşik koşulların hem doğru hem yanlış sonuçları en az bir testle
çalıştırılır. Testler `tests/whitebox/` klasöründedir; her testin kimliği (WB-xxx-nn) ve
docstring'i, kapsadığı dalı ya da yolu söyler.

## Kapsam ölçütleri

| Ölçüt | Uygulama |
|---|---|
| İfade (statement) kapsamı | Seçilen modüllerdeki her çalıştırılabilir satır |
| Dal (branch) kapsamı | Her karar noktasının True ve False çıkışı (`coverage --branch`) |
| Koşul kapsamı | Bileşik koşullarda her alt koşulun ayrı ayrı doğru/yanlış olması (ör. `_param_count`, `explain` satır aralığı, `step` truncated) |
| Yol kapsamı | Fonksiyonun baştan sona önemli yolları (ör. `run_mutation`: sözdizimi hatası → mutant yok → orijinalde başarısız → tam yol) |
| Sınır değer | `_short` için 40/41 karakter, `epsilon_min` alt sınırı, `max_steps` |

## Çalıştırma

```bash
python -m pytest tests/whitebox -q

# Dal kapsamı raporu
python -m coverage run --branch \
  --include="graph/cfg_builder.py,metrics/code_metrics.py,evaluation/mutation.py,rl/agent.py,rl/env.py,core/syntax_help.py" \
  -m pytest -q tests/whitebox
python -m coverage report -m
```

## Sonuç (67 test, 1 Aralık 2026)

| Modül | İfade | Dal | Kapsam |
|---|---|---|---|
| `core/syntax_help.py` | 39/39 | 10/10 | %100 |
| `evaluation/mutation.py` | 194/194 | 61/62 | %99 |
| `graph/cfg_builder.py` | 159/159 | 56/58 | %99 |
| `metrics/code_metrics.py` | 92/92 | 7/8 | %99 |
| `rl/agent.py` | 37/37 | 4/4 | %100 |
| `rl/env.py` | 84/84 | 16/16 | %100 |
| **Toplam** | **605/605** | **154/158** | **%99** |

Kapsanmayan 4 dal bilinçli olarak bırakılmıştır:

* `cfg_builder.py` satır 27 ve 29, `code_metrics.py` satır 52: `hasattr(ast, "TryStar")` /
  `hasattr(ast, "Match")` sürüm korumaları. Python 3.11+ üzerinde her zaman True'dur; False
  kolu yalnızca eski Python sürümlerinde çalışır.
* `mutation.py` satır 115: karşılaştırma operatörünün takas tablosunda olmaması. Python'daki
  tüm karşılaştırma operatörleri tabloda olduğundan bu kol erişilemez (savunma amaçlı).

## Test → yol eşlemesi

### `graph/cfg_builder.py` — `tests/whitebox/test_wb_cfg_builder.py`

| Kimlik | Test | Kapsanan dal / koşul / yol |
|---|---|---|
| WB-CFG-01 | `test_wb_cfg_01_duz_kod_tek_blok_docstring_atlanir` | Yol: _strip_docstring True dalı -> _body basit ifade dalı (blok oluştur + blok genişlet). |
| WB-CFG-02 | `test_wb_cfg_02_docstring_olmayan_govde_korunur` | Yol: _strip_docstring False dalı (ilk ifade string sabiti değil). |
| WB-CFG-03 | `test_wb_cfg_03_else_olmayan_if` | Dal: _if -> stmt.orelse False; False kenarı doğrudan çıkışa gider. |
| WB-CFG-04 | `test_wb_cfg_04_else_olan_if` | Dal: _if -> stmt.orelse True; iki kol da ayrı bloğa gider. |
| WB-CFG-05 | `test_wb_cfg_05_for_dongusu_tuple_hedef_ve_else` | Dallar: _loop -> For, hedef Tuple (parantez soyulur), orelse True; geri kenar. |
| WB-CFG-06 | `test_wb_cfg_06_while_break_donguden_cikar` | Dallar: _loop -> While, orelse False; _compound -> Break (döngü içinde). |
| WB-CFG-07 | `test_wb_cfg_07_continue_basliga_doner` | Dal: _compound -> Continue (döngü içinde): geri kenar başlığa bağlanır. |
| WB-CFG-08 | `test_wb_cfg_08_dongu_disinda_break_continue` | Dallar: Break ve Continue için self._loops boş (False) kolu: kenar eklenmez. |
| WB-CFG-09 | `test_wb_cfg_09_return_sonrasi_erisilemeyen_kod` | Yol: _body -> `not preds` True: return sonrası ifadeler grafiğe eklenmez. |
| WB-CFG-10 | `test_wb_cfg_10_raise_kenari` | Dal: _compound -> Raise: çıkışa 'raise' etiketli kenar. |
| WB-CFG-11 | `test_wb_cfg_11_with_blogu` | Dal: _compound -> With. |
| WB-CFG-12 | `test_wb_cfg_12_try_tum_parcalar` | Dallar: _try -> tipli ve tipsiz handler, orelse True, finalbody True. |
| WB-CFG-13 | `test_wb_cfg_13_try_else_ve_finally_yok` | Dallar: _try -> orelse False, finalbody False. |
| WB-CFG-14 | `test_wb_cfg_14_match_case_ve_eslesmeme` | Dal: _compound -> Match: her case ayrı düğüm + 'no match' çıkışı. |
| WB-CFG-15 | `test_wb_cfg_15_ayni_adli_fonksiyonlar_satirla_ayrilir` | Dal: build_cfgs -> ad zaten var (True kolu): anahtar 'ad@L<satır>'. |
| WB-CFG-16 | `test_wb_cfg_16_connect_var_olan_kenari_atlar` | Dal: _connect -> has_edge True: kenar ikinci kez eklenmez, etiketi değişmez. |
| WB-CFG-17 | `test_wb_cfg_17_short_sinir_degerleri` | Koşul: len(text) <= limit (40 -> True, 41 -> False ve '…' ile kısaltma). |

### `metrics/code_metrics.py` — `tests/whitebox/test_wb_metrics.py`

| Kimlik | Test | Kapsanan dal / koşul / yol |
|---|---|---|
| WB-MET-01 | `test_wb_met_01_parametre_sayisi_dallari` | Koşul: a.args dolu mu VE ilk ad self/cls mi; vararg/kwarg bool sayımı. |
| WB-MET-02 | `test_wb_met_02_ic_ice_derinlik` | Dal: _nesting_depth -> düğüm _NESTING_NODES içinde (True) / değil (False). |
| WB-MET-03 | `test_wb_met_03_sozdizimi_hatasi` | Dal: compute_metrics -> SyntaxError yakalanır, MetricsError fırlatılır. |
| WB-MET-04 | `test_wb_met_04_bos_kaynak_sifira_bolme_yok` | Dallar: raw.loc 0, ccs boş, params boş -> 0.0 kolları. |
| WB-MET-05 | `test_wb_met_05_sinif_metotlari_ve_ozet` | Yol: sınıf blokları atlanır, metotlar fonksiyon sayılır; summary() per_function içermez. |

### `evaluation/mutation.py` — `tests/whitebox/test_wb_mutation.py`

| Kimlik | Test | Kapsanan dal / koşul / yol |
|---|---|---|
| WB-MUT-01 | `test_wb_mut_01_operator_dallari` | Her _sites dalı (AOR, ASR, ROR çoklu, LCR, UOD not/-, CRP bool/int/float/str boş-dolu). |
| WB-MUT-02 | `test_wb_mut_02_return_docstring_ve_annotation` | Dallar: RET (değerli return), return None/çıplak return atlanır, docstring ve annotation atlanır. |
| WB-MUT-03 | `test_wb_mut_03_satir_filtresi_ve_ust_sinir` | Dallar: lines verildi (satır dışı atlanır); max_mutants doldu (döngü kırılır). |
| WB-MUT-04 | `test_wb_mut_04_derlenemeyen_mutant_atlanir` | Dal: compile -> SyntaxError/ValueError: mutant listeye eklenmez. |
| WB-MUT-05 | `test_wb_mut_05_skor_dallari` | Dallar: score -> total 0 (0.0) / total > 0; zaman aşımı öldürülmüş sayılır. |
| WB-MUT-06 | `test_wb_mut_06_sozdizimi_hatasi_erken_donus` | Dal: run_mutation -> kaynak/test derlenemez. |
| WB-MUT-07 | `test_wb_mut_07_mutant_yok_erken_donus` | Dal: run_mutation -> not mutants True. |
| WB-MUT-08 | `test_wb_mut_08_orijinalde_gecmeyen_test` | Dal: baseline status != 'survived' -> başarısız test nedeni raporlanır. |
| WB-MUT-09 | `test_wb_mut_09_test_bulunamadi` | Dal: baseline status == 'error' (test_* fonksiyonu yok). |
| WB-MUT-10 | `test_wb_mut_10_tam_yol_guclu_test` | Yol: baseline geçer -> tüm mutantlar çalışır -> rapor (öldürülen > 0). |
| WB-MUT-11 | `test_wb_mut_11_alt_surec_hatasi` | Dal: run_resumable RuntimeError fırlatır -> hata mesajı rapora yazılır. |

### `rl/agent.py, rl/env.py` — `tests/whitebox/test_wb_rl.py`

| Kimlik | Test | Kapsanan dal / koşul / yol |
|---|---|---|
| WB-RL-01 | `test_wb_rl_01_act_kesif_dali` | Koşul: not greedy and random < epsilon -> True (epsilon=1, rastgele aksiyon). |
| WB-RL-02 | `test_wb_rl_02_act_greedy_dali_ve_esitlik` | Koşul: greedy=True -> kısa devre; en iyi değerler arasında seçim. |
| WB-RL-03 | `test_wb_rl_03_update_terminal_ve_devam` | Dal: update -> done True (hedef = r) ve done False (hedef = r + gamma*max). |
| WB-RL-04 | `test_wb_rl_04_epsilon_azalir_ve_alt_sinirda_kalir` | Dal: end_episode -> max(): önce decay kolu, sonra epsilon_min kolu. |
| WB-RL-05 | `test_wb_rl_05_bos_havuz_hata` | Dal: TestSelectionEnv.__init__ -> not results True. |
| WB-RL-06 | `test_wb_rl_06_gecersiz_aksiyon` | Dal: step -> action_space.contains False. |
| WB-RL-07 | `test_wb_rl_07_kullanilamaz_aday_hedef_uretmez` | Dal: maske döngüsü -> not r.usable True (sonsuz döngüye giren aday atlanır). |
| WB-RL-08 | `test_wb_rl_08_odul_bitis_ve_bonus` | Yol: yeni satır+dal+mutant ödülü - ceza; tüm hedefler kapsanınca terminated + bonus. |
| WB-RL-09 | `test_wb_rl_09_test_siniri_truncated` | Koşul: not terminated and steps >= max_steps -> truncated True. |
| WB-RL-10 | `test_wb_rl_10_hedefsiz_ortam` | Dallar: _obs -> goals boş; line_coverage -> target boş (1.0); done -> all([]) True. |

### `core/syntax_help.py` — `tests/whitebox/test_wb_syntax_help.py`

| Kimlik | Test | Kapsanan dal / koşul / yol |
|---|---|---|
| WB-SYN-01 | `test_wb_syn_01_kural_eslesir` | Dal: _RULES döngüsünde eşleşme (break). |
| WB-SYN-02 | `test_wb_syn_02_hicbir_kural_eslesmez` | Dal: _RULES döngüsü eşleşmeden biter -> varsayılan sorun/çözüm. |
| WB-SYN-03 | `test_wb_syn_03_satir_araligi_disinda` | Koşul: line var VE 0 < line <= len(lines) -> False kolu: exc.text kullanılır. |
| WB-SYN-04 | `test_wb_syn_04_ipucu_baska_satirda` | Dallar: ipucu bulundu ve hit != line -> '(satır n)' eklenir; hit == line -> eklenmez. |
| WB-SYN-05 | `test_wb_syn_05_metin_icindeki_isaretler_ipucu_uretmez` | Dal: smart False -> _code_part metin ve yorumları temizler. |
| WB-SYN-06 | `test_wb_syn_06_akilli_tirnak_ham_metinde_aranir` | Dal: smart True -> satır temizlenmeden aranır. |
