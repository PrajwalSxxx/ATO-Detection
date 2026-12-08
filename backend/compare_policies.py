"""Compare the two login policies on illustrative, hand-authored scenarios."""
from dataclasses import replace
from app.ml.feature_pipeline import FEATURE_NAMES, feature_vector_to_array
from app.ml.inference import predict
from app.ml.model_registry import model_registry
from app.services.feature_service import FeatureVector
from app.services.risk_service import MLResult, compute_risk_score


def main():
    model_registry.load_model()
    if not model_registry.model_loaded:
        raise SystemExit("Trained model unavailable")
    base = FeatureVector(**dict.fromkeys(FEATURE_NAMES, 0))
    base = replace(base, login_hour_cos=-1, logins_last_hour=1, logins_last_24h=3,
                   seconds_since_last_login_log=9, ua_rarity_score=0.1)
    cases = {
        "Familiar laptop (legitimate)": base,
        "Replacement phone (legitimate)": replace(base, is_new_device=1, os_changed=1, browser_changed=1),
        "Traveler (legitimate)": replace(base, is_new_ip=1, is_new_ip_subnet=1, country_changed=1, geo_distance_km=4200),
        "Combined warning signs (simulated)": replace(base, is_new_device=1, is_tor=True, failed_attempts_15min=4,
                                                      failed_attempts_1h=4, country_changed=1, impossible_travel_flag=1),
    }
    for name, features in cases.items():
        prediction = predict(feature_vector_to_array(features), model_registry)
        rules = compute_risk_score(features, MLResult(0, 0, False, False))
        hybrid = compute_risk_score(features, MLResult(**prediction, model_loaded=True))
        print(f"{name}: rules {rules.score:.1f} {rules.decision}, hybrid {hybrid.score:.1f} {hybrid.decision}")


if __name__ == "__main__":
    main()
