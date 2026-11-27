"""Download the free AI models once (run by the installer):  python -m app.download_models
Download progress bars are shown so the person installing can see it is working."""
import os
import warnings
from pathlib import Path

os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
os.environ.pop("HF_HUB_DISABLE_PROGRESS_BARS", None)       # we want the download bars here
os.environ.setdefault("HF_HUB_VERBOSITY", "error")              # no "set a HF_TOKEN" warning


def main():
    warnings.filterwarnings("ignore")                       # keep the installer window tidy
    from .settings import load_config
    cfg = load_config(Path(__file__).resolve().parent.parent)

    print("  Part 1 of 2: image model (about 600 MB)...", flush=True)
    from transformers.utils import logging as hf_logging
    hf_logging.set_verbosity_error()
    from .image_classifier import ImageClassifier
    ImageClassifier(cfg["clip_model"])

    print("  Part 2 of 2: text reading models (about 100 MB)...", flush=True)
    try:   # use the Windows certificate store for the download
        import truststore
        truststore.inject_into_ssl()
    except ImportError:
        pass
    import easyocr
    easyocr.Reader(list(cfg["ocr_languages"]), gpu=False, verbose=True)   # verbose = show download progress
    print("  Ready.", flush=True)


if __name__ == "__main__":
    main()
