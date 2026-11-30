"""US6: veri seti bazlı toplu değerlendirme ve CSV/HTML rapor."""
from batch.datasets import list_datasets, load_dataset
from batch.evaluate import SampleResult, evaluate_dataset, evaluate_sample
from batch.report import save_report, summarize

__all__ = ["list_datasets", "load_dataset", "evaluate_dataset", "evaluate_sample",
           "SampleResult", "save_report", "summarize"]
