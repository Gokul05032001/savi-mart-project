"""SurveyRequest must target exactly one of Area or Property."""
from django.contrib.auth import get_user_model
from django.contrib.gis.geos import Point
from django.db import IntegrityError
from django.test import TestCase

from apps.accounts.models import Role
from apps.areas.models import Area, SelectionType
from apps.catchments.models import SurveyRequest
from apps.properties.models import Property


User = get_user_model()


class SurveyRequestConstraintTests(TestCase):
    def setUp(self):
        self.manager = User.objects.create_user(
            username="bdm",
            email="bdm@test.demo",
            password="x",
            role=Role.BD_MANAGER,
        )
        self.area = Area.objects.create(
            name="Test Area",
            selection_type=SelectionType.LOCALITY,
            center=Point(80.22, 12.98, srid=4326),
            created_by=self.manager,
        )
        self.prop = Property.objects.create(
            reference_name="P1",
            location=Point(80.22, 12.98, srid=4326),
            building_area_sqft=1000,
            created_by=self.manager,
            is_draft=False,
        )

    def test_rejects_both_targets(self):
        with self.assertRaises(IntegrityError):
            SurveyRequest.objects.create(
                area=self.area,
                property=self.prop,
                purpose="both",
                requested_by=self.manager,
            )

    def test_rejects_neither_target(self):
        with self.assertRaises(IntegrityError):
            SurveyRequest.objects.create(
                purpose="none",
                requested_by=self.manager,
            )

    def test_allows_area_only(self):
        req = SurveyRequest.objects.create(
            area=self.area,
            purpose="area study",
            requested_by=self.manager,
        )
        self.assertIsNotNone(req.pk)
