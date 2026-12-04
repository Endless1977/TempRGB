"""Start TempRGB (dubbelklik; vraagt om administratorrechten voor sensoren, FPS en RAM-RGB)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from temprgb.app import main  # noqa: E402

if __name__ == "__main__":
    main()
