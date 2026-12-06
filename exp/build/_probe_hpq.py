import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
import os, time
os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")
os.environ.setdefault("HF_HOME", _R(r".hf_cache"))
from huggingface_hub import list_repo_files, hf_hub_download

cands = ["suminJo/HiddenPathQA", "suminJo/HiddenPathQA-dev", "HiddenPathQA/HiddenPathQA"]
for repo in cands:
    for attempt in range(3):
        try:
            files = list_repo_files(repo, repo_type="dataset")
            print(f"  OK {repo}: {files[:12]}")
            break
        except Exception as e:
            if attempt == 2:
                print(f"  FAIL {repo}: {type(e).__name__}: {str(e)[:100]}")
            time.sleep(2)
