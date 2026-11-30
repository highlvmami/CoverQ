from core.config import Config
from core.logger import LogManager, get_logger


def test_config_is_singleton():
    assert Config() is Config()


def test_config_shared_state():
    Config().rl.alpha = 0.25
    assert Config().rl.alpha == 0.25
    Config().rl.alpha = 0.1


def test_dataset_roles_fixed():
    ds = Config().datasets
    assert ds.development == "TestGenEvalLite"
    assert ds.main_experiment == "TestGenEval"
    assert "HumanEval" in ds.external_tests


def test_log_manager_is_singleton():
    assert LogManager() is LogManager()
    assert get_logger("test").name == "coverq.test"


def test_nested_singleton_creation_does_not_deadlock():
    """Bir Singleton __init__ içinde başka bir Singleton oluşturabilmeli."""
    from core.singleton import SingletonMeta

    class Inner(metaclass=SingletonMeta):
        pass

    class Outer(metaclass=SingletonMeta):
        def __init__(self):
            self.inner = Inner()

    assert Outer().inner is Inner()
