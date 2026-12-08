from datetime import datetime, timedelta, timezone
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import pytest
from sklearn.model_selection import train_test_split
from sklearn.metrics import roc_auc_score, precision_score, recall_score, f1_score

from app.services.feature_service import local_hour_features
from app.models.campaign import FailedSignIn
from app.services.campaign_service import password_delay, utc_now


def test_authenticated_zone_enrollment(client, user_headers):
    path = "/api/auth/me/time-zone"
    assert client.put(path, json={"name": "Asia/Kolkata"}).status_code == 401
    assert client.put(path, headers=user_headers, json={"name": "Missing/Zone"}).status_code == 422
    for zone in ("Asia/Kolkata", "America/Chicago"):
        assert client.put(path, headers=user_headers, json={"name": zone}).json()["name"] == "Asia/Kolkata"


def test_personal_clock_crosses_midnight_and_dst():
    # 23:30 local before DST, then 00:30 local after DST.
    now = datetime(2026, 3, 10, 4, 30, tzinfo=timezone.utc)
    history = [datetime(2026, 3, d, 4, 30) for d in range(2, 7)]
    sin, cos, unusual, deviation = local_hour_features(now, history, "America/New_York")
    assert sin > 0 and cos > .98 and unusual == 0 and deviation == pytest.approx(1/12)
    assert local_hour_features(now + timedelta(hours=10), history, "America/New_York")[2] == 1
    assert local_hour_features(now, history[:4], "America/New_York")[2:] == (0, 0)
    assert local_hour_features(now, history, None) == (0, 0, 0, 0)


def test_cooldown_increases_caps_and_expires(db_session):
    now = utc_now()
    email = "cooldown@example.invalid"
    for seconds in (0, 0, 5, 10, 20, 40, 80, 80):
        db_session.add(FailedSignIn(email=email, ip="192.0.2.1", device="test", reason="invalid_password",
                                    simulated=False, at=now))
        db_session.flush()
        assert password_delay(db_session, email, now) == seconds
        now += timedelta(seconds=seconds)
        assert password_delay(db_session, email, now) == 0


def test_shipped_model_reproduces_holdout():
    root = Path(__file__).resolve().parents[2]
    models = root / "backend/models"
    meta = json.loads((models / "model_metadata.json").read_text())
    df = pd.read_csv(root / "ml-data/sample_login_data.csv")
    subtle = df[df.scenario == "subtle"]
    assert len(subtle) == 350 and subtle.is_ato.eq(1).all()
    assert subtle[["failed_attempts_1h", "country_changed", "is_unusual_hour"]].eq(0).all().all()
    assert subtle.geo_distance_km.le(50).all()
    _, test = train_test_split(df, test_size=.2, random_state=42, stratify=df.scenario)
    values = joblib.load(models / "scaler.joblib").transform(test[meta["features"]].to_numpy())
    forest = joblib.load(models / "model.joblib")
    flags = forest.predict(values) == -1
    for group, counts in meta["test_groups"].items():
        mask = test.scenario == group
        assert counts == {"rows": int(mask.sum()), "flagged": int(flags[mask].sum())}
    scores = -forest.decision_function(values)
    for name, metric in [("roc_auc", roc_auc_score(test.is_ato, scores)),
                         ("precision", precision_score(test.is_ato, flags)),
                         ("recall", recall_score(test.is_ato, flags)),
                         ("f1_score", f1_score(test.is_ato, flags))]:
        assert meta[name] == round(float(metric), 4)
