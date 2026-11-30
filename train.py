"""
Обучение TF-IDF + LogisticRegression на синтетических данных.

Запуск:
    python -m ml.train

Артефакт: ml/model.joblib
"""
from __future__ import annotations

import pathlib

import joblib
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import classification_report
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline

from synthetic_data import texts_labels


MODEL_PATH = pathlib.Path(__file__).parent / "model.joblib"


def build_pipeline() -> Pipeline:
    return Pipeline([
        ("tfidf", TfidfVectorizer(
            ngram_range=(1, 2),
            min_df=1,
            sublinear_tf=True,
        )),
        ("clf", LogisticRegression(
            max_iter=1000,
            C=10.0,
            class_weight="balanced",
        )),
    ])


def train_and_report(random_state: int = 42) -> Pipeline:
    texts, labels = texts_labels()
    X_tr, X_te, y_tr, y_te = train_test_split(
        texts, labels, test_size=0.25, random_state=random_state,
        stratify=labels,
    )
    pipe = build_pipeline()
    pipe.fit(X_tr, y_tr)
    print("=== Отчёт на отложенной части (синтетика, test_size=0.25) ===")
    print(classification_report(y_te, pipe.predict(X_te), zero_division=0))

    # Финальное обучение на всём наборе для артефакта
    final = build_pipeline()
    final.fit(texts, labels)
    return final


def main() -> None:
    final = train_and_report()
    joblib.dump(final, MODEL_PATH)
    print(f"Модель сохранена: {MODEL_PATH}")


if __name__ == "__main__":
    main()