import numpy as np
import pandas as pd

from xmercato.models import good_buy


def test_label_scales_the_minutes_threshold_with_the_role():
    cases = pd.DataFrame(
        {"ruolo": ["titolare", "riserva", "riserva"], "quota_dopo": [0.45, 0.12, 0.05],
         "eta": [25.0, 25.0, 25.0], "valore": [10e6, 1e6, 1e6], "valore_dopo": [10e6, 1e6, 1e6]}
    )  # fmt: skip
    train = pd.DataFrame(
        {"ruolo": ["titolare"] * 3 + ["rotazione"] * 3 + ["riserva"] * 3,
         "quota_dopo": [0.6] * 3 + [0.3] * 3 + [0.15] * 3}
    )  # fmt: skip
    age_change = pd.Series(0.0, index=range(17, 37))
    # Threshold for a reserve: 40% x 0.15 / 0.6 = 10%.
    assert list(good_buy.label(cases, train, age_change)) == [1, 1, 0]


def test_value_criterion_uses_the_age_curve():
    cases = pd.DataFrame(
        {"ruolo": ["titolare"] * 2, "quota_dopo": [0.9, 0.9], "eta": [31.0, 31.0],
         "valore": [10e6, 10e6], "valore_dopo": [7.5e6, 5e6]}
    )  # fmt: skip
    train = pd.DataFrame({"ruolo": ["titolare"], "quota_dopo": [0.6]})
    age_change = pd.Series(np.log(0.85), index=range(17, 37))  # -15% a year
    assert list(good_buy.label(cases, train, age_change)) == [1, 0]  # 7.2 mln expected


def test_logistic_fit_recovers_a_signal():
    rng = np.random.default_rng(0)
    x = np.column_stack([np.ones(5000), rng.normal(size=5000)])
    y = (rng.random(5000) < 1 / (1 + np.exp(-(0.5 + 1.5 * x[:, 1])))).astype(float)
    b = good_buy.fit(x, y, ridge=0.0)
    assert abs(b[1] - 1.5) < 0.15


def test_loans_are_moves_back_to_the_seller_within_a_season():
    from xmercato.models import good_buy as gb

    transfers = pd.DataFrame(
        {
            "player_id": [1, 1, 2, 3, 3],
            "transfer_date": ["2022-07-10", "2023-06-30", "2022-07-15", "2022-07-20", "2025-07-01"],
            "from_club_id": [10, 20, 10, 10, 20],
            "to_club_id": [20, 10, 30, 20, 10],
        }
    )
    moves = transfers.iloc[[0, 2, 3]]
    assert gb._loans(transfers, moves).tolist() == [True, False, False]


def test_candidate_cases_and_bands():
    from xmercato.models import good_buy as gb

    cand = pd.DataFrame(
        {
            "valore_mln": [10.0, 2.0],
            "eta": [24.0, 31.0],
            "club": ["Inter", "Lecce"],
            "minuti_quota": [0.8, 0.1],
            "gol": [8, 0],
            "assist": [4, 0],
            "campionato_2025_26": ["Liga", "GR1"],
            "ruolo_previsto": ["titolare", "riserva"],
            "slot": ["ATT", "DC"],
        }
    )
    frame = gb.candidate_cases(cand, pd.Series({"Inter": 20e6, "Lecce": 1e6}), {"Liga": "ES1"})
    assert frame["rapporto_rosa"].tolist() == [0.5, 2.0]
    assert frame["campionato_prima"].tolist() == ["ES1", "altro"]
    assert frame.loc[1, "ga90_prima"] == 0
    assert gb.design(frame).shape[0] == 2
    assert gb.band(np.array([0.1, 0.4, 0.7])).tolist() == ["bassa", "media", "alta"]
