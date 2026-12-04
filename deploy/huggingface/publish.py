"""Upload the assembled Space to Hugging Face. Run by .github/workflows/demo.yml.

Needs HF_TOKEN (a write token, kept as a GitHub secret) and HF_SPACE ("user/name").
"""

import os
import sys

from huggingface_hub import HfApi

folder = sys.argv[1] if len(sys.argv) > 1 else "space"
HfApi(token=os.environ["HF_TOKEN"]).upload_folder(
    folder_path=folder,
    repo_id=os.environ["HF_SPACE"],
    repo_type="space",
    # Code removed from the repo must go from the Space too.
    delete_patterns=["src/**", "ui/**", "locales/**"],
    commit_message=f"Deploy {os.environ.get('GITHUB_SHA', 'local')[:7]}",
)
print(f"Published https://huggingface.co/spaces/{os.environ['HF_SPACE']}")
