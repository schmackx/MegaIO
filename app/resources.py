"""Mitgelieferte Dateien finden – im Quellordner genauso wie in der gebauten EXE."""
import os
import sys


def resource(*parts: str) -> str:
    base = getattr(sys, "_MEIPASS", None) or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, *parts)
