"""Django project package for the CiteTrace backend.

The shared pipeline package (``pipeline/contract.py``) lives at the repository root,
one level above ``backend/``. Every entry point (manage.py, gunicorn, pytest) imports
this package first, so this is the one place that makes ``import pipeline`` work.
"""

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent

if str(REPO_ROOT) not in sys.path:
    sys.path.append(str(REPO_ROOT))
