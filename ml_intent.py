from __future__ import annotations

import warnings
from collections.abc import Iterable
from collections import Counter
from threading import RLock

from sklearn.base import clone
from sklearn.model_selection import StratifiedKFold, cross_val_score
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.multiclass import OneVsRestClassifier
from sklearn.pipeline import Pipeline


SEED_DATA: list[tuple[str, str]] = [
    # Short process / binary names (word-TFIDF needs these as literal tokens)
    ("code", "coding"),
    ("python python3 pip conda", "coding"),
    ("node npm yarn pnpm bun deno", "coding"),
    ("git gh glab", "coding"),
    ("docker kubectl helm nerdctl podman", "coding"),
    ("zoom", "meeting"),
    ("teams webex", "meeting"),
    ("chrome chromium", "browsing"),
    ("firefox brave arc", "browsing"),
    ("safari", "browsing"),
    ("edge msedge", "browsing"),
    ("spotify", "entertainment"),
    ("backup backupd timemachine mds mdworker", "browsing"),
    ("kernel_task launchd syslogdiagnose", "browsing"),
    # Coding — IDEs, CLIs, runtimes, build tooling
    ("vscode terminal github git python node docker", "coding"),
    ("pycharm intellij terminal pytest npm cursor", "coding"),
    ("xcode android studio compiler debugger localhost", "coding"),
    ("rust cargo golang kubernetes helm terraform ansible", "coding"),
    ("webpack vite eslint prettier jest kubernetes kubectl", "coding"),
    ("sublime brackets neovim vim tmux makefile cmake gradle", "coding"),
    ("dataspell jupyter notebook scipy pandas matplotlib rstudio", "coding"),
    ("postman insomnia graphql rest api swagger openapi", "coding"),
    # Meeting / collaboration — keep distinct from Slack-as-coding
    ("zoom meet teams webex skype slack", "meeting"),
    ("calendar standup video call conference microphone", "meeting"),
    ("google meet presentation webinar camera headset", "meeting"),
    ("goto webinar bluejeans facetime discord voice channel screen", "meeting"),
    ("ringcentral dialpad conference bridge waiting room breakout", "meeting"),
    ("loom recording async video message", "meeting"),
    # Entertainment / media consumption
    ("youtube netflix spotify vlc disney hotstar", "entertainment"),
    ("twitch music podcast hulu prime video player", "entertainment"),
    ("movie stream trailer playlist album subtitles", "entertainment"),
    ("hbo max peacock crunchyroll soundcloud bandcamp audacity", "entertainment"),
    ("plex jellyfin kodi mpv media center tuner", "entertainment"),
    # Gaming
    ("valorant steam epic riot fortnite minecraft", "gaming"),
    ("battle launcher origin roblox controller game", "gaming"),
    ("discord overlay fps quest mission squad", "gaming"),
    ("league overwatch apex genshin destiny battlenet", "gaming"),
    ("nvidia geforce amd adrenaline fps counter msi afterburner", "gaming"),
    # Productivity / knowledge / design (not generic browser)
    ("notion docs sheets word excel powerpoint", "productivity"),
    ("figma miro canva trello jira confluence", "productivity"),
    ("document spreadsheet whiteboard planning workspace", "productivity"),
    ("obsidian roam evernote onenote airtable asana monday", "productivity"),
    ("slack huddle workspace channels dm thread", "productivity"),
    ("linear height clickup basecamp outreach salesforce hubspot", "productivity"),
    # Browsing / research (lighter weight than dev clusters)
    ("chrome safari firefox edge browse research", "browsing"),
    ("wikipedia stackoverflow article search browser", "browsing"),
    ("news blog forum tabs reading surfing", "browsing"),
    ("reddit hacker news medium substack newsletter feed", "browsing"),
    ("shopping amazon ebay checkout cart deals", "browsing"),
    ("maps directions travel flight hotel booking", "browsing"),
]
MIN_HISTORY_ROWS = 4
MIN_HISTORY_LABELS = 3
MAX_HISTORY_LABEL_DOMINANCE = 0.7
INTENT_LABELS = {"coding", "meeting", "entertainment", "gaming", "productivity", "browsing"}
INTENT_ALIASES = {
    "coding": "coding",
    "development": "coding",
    "developer": "coding",
    "programming": "coding",
    "meeting": "meeting",
    "media": "entertainment",
    "entertainment": "entertainment",
    "gaming": "gaming",
    "productivity": "productivity",
    "browsing": "browsing",
}


def _normalize_tokens(active_apps: Iterable[str]) -> str:
    return " ".join(str(token).strip().lower() for token in active_apps if str(token).strip())


def _build_pipeline() -> Pipeline:
    return Pipeline(
        steps=[
            (
                "vectorizer",
                TfidfVectorizer(
                    analyzer="char_wb",
                    ngram_range=(3, 5),
                    min_df=1,
                    max_df=0.98,
                    sublinear_tf=True,
                    strip_accents="unicode",
                ),
            ),
            (
                "classifier",
                OneVsRestClassifier(
                    LogisticRegression(
                        solver="liblinear",
                        max_iter=8000,
                        random_state=42,
                        class_weight="balanced",
                        C=2.0,
                        tol=1e-4,
                    )
                ),
            ),
        ]
    )


def _normalize_intent_label(raw_intent: object) -> str | None:
    normalized = str(raw_intent or "").strip().lower()
    return INTENT_ALIASES.get(normalized, normalized if normalized in INTENT_LABELS else None)


def _history_entry_to_training_row(entry: object) -> tuple[str, str] | None:
    if not isinstance(entry, dict):
        return None

    label = _normalize_intent_label(
        entry.get("effective_intent") or entry.get("predicted_intent") or entry.get("intent")
    )
    if not label:
        return None

    tokens: list[str] = []
    active_app = str(entry.get("active_app") or "").strip().lower()
    focus_app = str(entry.get("focus_app") or "").strip().lower()
    matched_processes = entry.get("matched_processes", [])

    if active_app:
        tokens.extend(active_app.replace("-", " ").split())
    if focus_app:
        tokens.extend(focus_app.replace("-", " ").split())
    if isinstance(matched_processes, list):
        for item in matched_processes[:5]:
            text = str(item or "").strip().lower()
            if text:
                tokens.extend(text.replace("-", " ").split())

    text = _normalize_tokens(tokens)
    if not text:
        return None
    return text, label


def _collect_history_training_rows(history_data: Iterable[object]) -> list[tuple[str, str]]:
    rows: list[tuple[str, str]] = []
    for entry in history_data:
        row = _history_entry_to_training_row(entry)
        if row is not None:
            rows.append(row)
    return rows


def _history_label_profile(rows: Iterable[tuple[object, str]]) -> tuple[Counter[str], float]:
    counts: Counter[str] = Counter(label for _text, label in rows)
    total = sum(counts.values())
    dominance = (max(counts.values()) / total) if total else 0.0
    return counts, dominance


def get_training_rows(history_data: Iterable[object] | None = None) -> list[tuple[str, str]]:
    history_rows = _collect_history_training_rows(history_data or [])
    return list(SEED_DATA) + history_rows


texts = [features for features, _label in SEED_DATA]
labels = [label for _features, label in SEED_DATA]

model_lock = RLock()
model: Pipeline = _build_pipeline()
with warnings.catch_warnings():
    warnings.filterwarnings(
        "ignore"
    )
    model.fit(texts, labels)


def predict_intent(active_apps: list[str]) -> str:
    text = _normalize_tokens(active_apps)
    if not text:
        return "browsing"
    with model_lock:
        active_model = model
    return str(active_model.predict([text])[0])


def predict_intent_scores(active_apps: list[str]) -> dict[str, float]:
    text = _normalize_tokens(active_apps)
    if not text:
        return {}

    with model_lock:
        active_model = model
    probabilities = active_model.predict_proba([text])[0]
    labels = active_model.named_steps["classifier"].classes_
    return {str(label): float(probability) for label, probability in zip(labels, probabilities)}


def evaluate_intent_model_cv(
    history_data: Iterable[object] | None = None,
    max_folds: int = 5,
) -> dict[str, int | float | bool]:
    training_rows = get_training_rows(history_data)
    train_x = [text for text, _label in training_rows]
    train_y = [label for _text, label in training_rows]
    if len(train_x) < 2:
        return {"available": False, "samples": len(train_x), "folds": 0, "accuracy_pct": 0.0}

    label_counts: dict[str, int] = {}
    for label in train_y:
        label_counts[label] = label_counts.get(label, 0) + 1

    min_class_count = min(label_counts.values(), default=0)
    folds = min(max_folds, min_class_count)
    if folds < 2:
        return {"available": False, "samples": len(train_x), "folds": 0, "accuracy_pct": 0.0}

    splitter = StratifiedKFold(n_splits=folds, shuffle=True, random_state=42)
    with warnings.catch_warnings():
        warnings.filterwarnings(
            "ignore"
        )
        scores = cross_val_score(_build_pipeline(), train_x, train_y, cv=splitter, scoring="accuracy")
    accuracy_pct = round(float(scores.mean()) * 100.0, 1)
    return {
        "available": True,
        "samples": len(train_x),
        "folds": folds,
        "accuracy_pct": accuracy_pct,
    }


def update_intent_model_from_history(history_data: Iterable[object]) -> dict[str, int | bool]:
    history_rows = _collect_history_training_rows(history_data)
    if len(history_rows) < MIN_HISTORY_ROWS:
        return {"updated": False, "history_rows": len(history_rows), "training_rows": len(SEED_DATA)}

    label_counts, dominance = _history_label_profile(history_rows)
    if len(label_counts) < MIN_HISTORY_LABELS:
        return {
            "updated": False,
            "history_rows": len(history_rows),
            "training_rows": len(SEED_DATA),
            "label_count": len(label_counts),
        }
    if dominance > MAX_HISTORY_LABEL_DOMINANCE:
        return {
            "updated": False,
            "history_rows": len(history_rows),
            "training_rows": len(SEED_DATA),
            "dominance": round(dominance, 3),
        }

    train_rows = list(SEED_DATA) + history_rows
    train_x = [text for text, _label in train_rows]
    train_y = [label for _text, label in train_rows]

    updated_model = clone(_build_pipeline())
    with warnings.catch_warnings():
        warnings.filterwarnings(
            "ignore"
        )
        updated_model.fit(train_x, train_y)

    with model_lock:
        global model
        model = updated_model

    return {
        "updated": True,
        "history_rows": len(history_rows),
        "training_rows": len(train_rows),
    }


def reset_intent_model() -> None:
    baseline_model = _build_pipeline()
    with warnings.catch_warnings():
        warnings.filterwarnings(
            "ignore"
        )
        baseline_model.fit(texts, labels)
    with model_lock:
        global model
        model = baseline_model
