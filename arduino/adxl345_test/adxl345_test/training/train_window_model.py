"""
Trains the fall detection model on 2-second windows, matching how main.py uses it
on the Arduino UNO Q: 25 Hz samples in m/s^2, 50 samples per window, +-2 g range.

Run from any folder:
    pip install scikit-learn numpy
    python train_window_model.py

Saves fall_detection_model.pkl next to main.py. Use the same scikit-learn version
here and on the board, or the saved model may not load.
"""

import json
import pickle
import re
from pathlib import Path

import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import GroupKFold

HERE = Path(__file__).resolve().parent
OUTPUT = HERE.parent / "python" / "fall_detection_model.pkl"
DATA = next(p for p in HERE.parents[2].glob("healthcare_*") if p.is_dir())

WINDOW = 50               # samples: 2 s at 25 Hz
TRAIN_STEP = 25           # 1 s between training windows
TEST_STEP = 12            # about 0.5 s between predictions, as in main.py
LIMIT = 2 * 9.81          # the ADXL345 is set to +-2 g in the sketch
MAX_ADL_WINDOWS = 20      # stops long recordings from dominating


def window_features(arr):
    """The order must match window_features() in main.py."""
    mag = np.linalg.norm(arr, axis=1)
    feats = []
    for c in (arr[:, 0], arr[:, 1], arr[:, 2], mag):
        feats += [c.mean(), c.std(), c.max(), c.min()]
    return feats


def windows(values, step):
    v = np.clip(values[::2], -LIMIT, LIMIT)          # dataset is 50 Hz -> 25 Hz
    return [v[i:i + WINDOW] for i in range(0, max(1, len(v) - WINDOW + 1), step)]


def load():
    data = []
    for split in ("training", "testing"):
        for path in sorted((DATA / split).glob("*.json")):
            payload = json.loads(path.read_text())["payload"]
            person = re.search(r"_(S[AE]\d+)_", path.name).group(1)
            data.append((path.name.split(".")[0], person, np.array(payload["values"], float)))
    return data


def fit(recordings):
    X, y = [], []
    for label, _, values in recordings:
        w = windows(values, TRAIN_STEP)
        if label == "FALL":      # keep only the window with the impact
            w = [max(w, key=lambda a: np.linalg.norm(a, axis=1).max())]
        else:
            w = w[:MAX_ADL_WINDOWS]
        X += [window_features(a) for a in w]
        y += [label] * len(w)
    model = RandomForestClassifier(n_estimators=100, random_state=42,
                                   class_weight="balanced", n_jobs=-1)
    return model.fit(X, y)


def alarm(model, values):
    """True if any window in the recording is classed as a fall."""
    X = [window_features(a) for a in windows(values, TEST_STEP)]
    return "FALL" in model.predict(X)


if __name__ == "__main__":
    data = load()
    people = [d[1] for d in data]
    print(f"{len(data)} recordings from {len(set(people))} people")

    # Every test person is left out of training.
    caught = falls = false_alarms = normal = 0
    for train_idx, test_idx in GroupKFold(5).split(data, groups=people):
        model = fit([data[i] for i in train_idx])
        for i in test_idx:
            label, _, values = data[i]
            hit = alarm(model, values)
            if label == "FALL":
                falls += 1
                caught += hit
            else:
                normal += 1
                false_alarms += hit
    print(f"Falls detected: {caught}/{falls} ({caught / falls:.1%})")
    print(f"Normal recordings with a false alarm: {false_alarms}/{normal} "
          f"({false_alarms / normal:.1%})")

    final = fit(data)
    final.n_jobs = 1
    with open(OUTPUT, "wb") as f:
        pickle.dump(final, f)
    print(f"Saved {OUTPUT}")
