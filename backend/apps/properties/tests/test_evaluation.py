from django.test import SimpleTestCase

from apps.properties.services import _piecewise, _recommendation_label, haversine_m


class PropertyEvaluationUnitTests(SimpleTestCase):
    def test_haversine_known_distance(self):
        d = haversine_m(0, 0, 1, 0)
        self.assertGreater(d, 100_000)
        self.assertLess(d, 120_000)

    def test_recommendation_labels(self):
        self.assertEqual(_recommendation_label(85), "STRONGLY_RECOMMENDED")
        self.assertEqual(_recommendation_label(65), "RECOMMENDED")
        self.assertEqual(_recommendation_label(50), "NEEDS_REVIEW")
        self.assertEqual(_recommendation_label(10), "NOT_RECOMMENDED")

    def test_piecewise_interpolation(self):
        self.assertEqual(_piecewise(5, [(0, 0), (10, 100)]), 50.0)
