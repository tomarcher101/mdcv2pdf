"""Allow ``python -m mdcv2pdf CV.md [-o CV.pdf]``."""

from .cli import main

raise SystemExit(main())
