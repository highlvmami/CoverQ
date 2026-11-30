# HumanEval

`HumanEval.jsonl.gz`: OpenAI'nin [human-eval](https://github.com/openai/human-eval) reposundan alınan 164 problem (MIT lisansı).

Her satırda `task_id`, `prompt`, `entry_point`, `canonical_solution` ve `test` alanları bulunur. CoverQ'da bu veri seti **bağımsız dış test** olarak kullanılır; RL ödül ayarında kullanılmaz.
