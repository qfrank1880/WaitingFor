"""Standalone draft build. Never opens the regular WaitingFor database."""
from main import main

if __name__ == "__main__":
    raise SystemExit(main(draft=True))
