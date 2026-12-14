from django.test import SimpleTestCase

from apps.areas.scoring import calculate_area_score


class AreaScoringTests(SimpleTestCase):
    def test_score_is_deterministic_and_weighted(self):
        counts = {
            "residential_buildings": 200,
            "apartments": 40,
            "commercial_shops": 50,
            "roads": 40,
            "public_transport": 6,
            "grocery_competitors": 2,
        }
        stores = [{"distance_m": 3500, "name": "Demo"}]
        a = calculate_area_score(counts, stores)
        b = calculate_area_score(counts, stores)
        self.assertEqual(a.overall, b.overall)
        self.assertEqual(a.components, b.components)
        self.assertTrue(0 <= a.overall <= 100)
        self.assertIn("residential", a.components)

    def test_missing_data_uses_neutral_not_zero(self):
        result = calculate_area_score({}, None)
        self.assertTrue(result.missing_signals)
        # Neutral components are 50 when missing
        self.assertEqual(result.components["residential"], 50.0)
        self.assertEqual(result.components["proximity"], 50.0)

    def test_close_store_penalises_proximity(self):
        far = calculate_area_score(
            {"residential_buildings": 100, "commercial_shops": 20, "roads": 20, "public_transport": 2, "grocery_competitors": 2},
            [{"distance_m": 5000}],
        )
        near = calculate_area_score(
            {"residential_buildings": 100, "commercial_shops": 20, "roads": 20, "public_transport": 2, "grocery_competitors": 2},
            [{"distance_m": 200}],
        )
        self.assertGreater(far.components["proximity"], near.components["proximity"])
