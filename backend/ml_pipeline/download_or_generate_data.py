"""Dataset strategy: use a real Kaggle water_potability.csv if present, else
generate a physically-grounded calibrated synthetic dataset (seed 42)."""

import os
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
DATA_DIR = HERE / "data"
FEATURES = ["ph", "Hardness", "Solids", "Chloramines", "Sulfate", "Conductivity", "Organic_carbon", "Trihalomethanes", "Turbidity"]


def _try_download(url: str, dest: Path) -> bool:
    if not url:
        return False
    try:
        import httpx

        resp = httpx.get(url, timeout=30, follow_redirects=True)
        if resp.status_code == 200 and len(resp.content) > 1000:
            dest.write_bytes(resp.content)
            return True
    except Exception:
        return False
    return False


def _try_kaggle_cli(dest: Path) -> bool:
    """Use the Kaggle CLI when credentials are configured (~/.kaggle/kaggle.json
    or KAGGLE_CONFIG_DIR) — the spec's primary real-dataset path."""
    kaggle_bin = shutil.which("kaggle")
    if not kaggle_bin:
        return False
    config_dir = Path(os.environ.get("KAGGLE_CONFIG_DIR", str(Path.home() / ".kaggle")))
    if not (config_dir / "kaggle.json").exists() and not os.environ.get("KAGGLE_USERNAME"):
        return False
    try:
        subprocess.run(
            [kaggle_bin, "datasets", "download", "-d", "adityakadiwal/water-potability",
             "-f", "water_potability.csv", "-p", str(DATA_DIR), "--unzip"],
            timeout=180, check=False, capture_output=True,
        )
        return dest.exists() and dest.stat().st_size > 1000
    except Exception:
        return False


def generate_synthetic(n: int = 5000, seed: int = 42) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    # Latent contamination profile per sample drives correlations + label
    latent = rng.beta(1.6, 2.2, n)  # 0 clean .. 1 contaminated
    ph = np.clip(rng.normal(7.3 - 1.1 * latent + 0.4 * rng.standard_normal(n) * 0.3, 0.55, n), 4.5, 10.2)
    conductivity = np.clip(rng.normal(320 + 900 * latent, 180, n) + rng.standard_normal(n) * 60, 60, 2800)
    solids = np.clip(0.65 * conductivity + rng.normal(0, 80, n), 80, 3200)
    hardness = np.clip(120 + 260 * latent + 0.12 * conductivity + rng.normal(0, 45, n), 20, 950)
    organic = np.clip(rng.gamma(2.0, 1.4, n) * (0.7 + 1.6 * latent), 0.1, 18)
    thm = np.clip(18 + 55 * latent + 6 * organic + rng.normal(0, 18, n), 1, 260)
    turbidity = np.clip(rng.gamma(2.2, 2.0, n) * (0.5 + 2.2 * latent), 0.05, 60)
    chloramines = np.clip(rng.normal(1.8 + 1.5 * (1 - latent), 0.9, n), 0.05, 9)
    sulfate = np.clip(90 + 300 * latent + 0.1 * solids + rng.normal(0, 55, n), 10, 900)

    df = pd.DataFrame({
        "ph": ph, "Hardness": hardness, "Solids": solids, "Chloramines": chloramines,
        "Sulfate": sulfate, "Conductivity": conductivity, "Organic_carbon": organic,
        "Trihalomethanes": thm, "Turbidity": turbidity,
    })

    # Ground-truth potability: logistic on regulatory exceedances (noisy by design)
    def exceed(v, lim):
        return np.maximum(0, np.log(np.maximum(v, 1e-6) / lim))

    logit = (
        2.6
        - 2.4 * exceed(df["Turbidity"].values, 5.0)
        - 1.8 * exceed(df["Solids"].values, 500.0)
        - 1.6 * exceed(df["Trihalomethanes"].values, 80.0)
        - 1.4 * exceed(df["Organic_carbon"].values, 2.0)
        - 1.2 * exceed(df["Sulfate"].values, 250.0)
        - 1.0 * np.abs(df["ph"].values - 7.3)
        - 1.1 * np.maximum(0, df["Conductivity"].values - 800) / 800
        - latent * 1.2
        + rng.normal(0, 0.35, n)
    )
    prob = 1 / (1 + np.exp(-logit))
    df["Potability"] = (rng.random(n) < prob).astype(int)

    # Realistic MCAR/MAR missingness 10-25%
    for col in FEATURES:
        rate = rng.uniform(0.10, 0.25)
        mask = rng.random(n) < rate
        # MAR: higher missingness for turbidity when organic carbon high
        df.loc[mask, col] = np.nan
    df.loc[rng.random(n) < 0.20, "Turbidity"] = np.nan
    df.loc[(df["Organic_carbon"] > 6) & (rng.random(n) < 0.35), "Trihalomethanes"] = np.nan
    return df


def ensure_dataset() -> tuple[Path, str]:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    real = DATA_DIR / "water_potability.csv"
    if real.exists() and real.stat().st_size > 1000:
        try:
            df = pd.read_csv(real)
            if "Potability" in df.columns and all(c in df.columns for c in FEATURES):
                return real, "kaggle-water-potability"
        except Exception:
            pass
    if _try_kaggle_cli(real):
        try:
            df = pd.read_csv(real)
            if "Potability" in df.columns and all(c in df.columns for c in FEATURES):
                return real, "kaggle-cli-water-potability"
        except Exception:
            pass
    url = os.environ.get("WATER_POTABILITY_URL", "")
    if url and _try_download(url, real):
        try:
            df = pd.read_csv(real)
            if "Potability" in df.columns:
                return real, "downloaded-water-potability"
        except Exception:
            pass
    synth = DATA_DIR / "water_quality_calibrated.csv"
    df = generate_synthetic()
    df.to_csv(synth, index=False)
    return synth, "physically-grounded-synthetic-seed42"


if __name__ == "__main__":
    path, source = ensure_dataset()
    print(f"Dataset ready: {path} ({source})")
    print(pd.read_csv(path).shape)
