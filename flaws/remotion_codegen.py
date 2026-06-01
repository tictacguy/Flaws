import re
import json
import shutil
import os

# Path to the fixed template file
FIXED_TEMPLATE = os.path.join(os.path.dirname(__file__), "..", "flaws-remotion", "src", "FeatureInfographic.tsx")


def generate_feature_infographic(composition: dict, product: dict) -> str:
    """
    Returns the fixed FeatureInfographic template.
    No model call needed — we have 5 high-quality templates that rotate by index.
    """
    print("   \U0001f4cb  Using fixed infographic templates (5 variants)...")
    with open(FIXED_TEMPLATE) as f:
        return f.read()


def fix_infographic(code: str, error: str, attempt: int) -> str:
    """If the fixed template somehow fails, return it fresh."""
    print(f"   \U0001f504  Infographic error ({error[:60]}), reloading fixed template...")
    with open(FIXED_TEMPLATE) as f:
        return f.read()


def _hard_patch(code: str) -> str:
    return code
