import os

# Prefer in-process cache during tests (no Redis required for unit tests).
os.environ.setdefault("DJANGO_USE_LOCMEM_CACHE", "True")
