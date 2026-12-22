"""Measure how a hard choice reacts when you push it.

Read in this order:

    engine.py    the steps: set up, let it rest, push it three ways, put it in words
    prompts.py   every word the model is shown
    verdict.py   what the numbers mean, in plain code
    model.py     one HTTP call to any OpenAI-compatible endpoint
"""

from pathlib import Path

__version__ = "2.0.0"
ROOT = Path(__file__).resolve().parent.parent
