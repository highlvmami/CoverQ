"""Singleton tasarım kalıbı için metasınıf."""
import threading


class SingletonMeta(type):
    """Bu metasınıfı kullanan her sınıftan yalnızca tek bir örnek oluşturulur."""

    _instances: dict = {}
    _lock = threading.RLock()  # iç içe Singleton oluşturmada kilitlenmeyi önler

    def __call__(cls, *args, **kwargs):
        if cls not in cls._instances:
            with cls._lock:
                if cls not in cls._instances:
                    cls._instances[cls] = super().__call__(*args, **kwargs)
        return cls._instances[cls]
