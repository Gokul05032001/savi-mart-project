"""Idempotent demo data seeding for the hackathon environment.

Usage:
    python manage.py seed_demo_data
    python manage.py seed_demo_data --skip-stores-sync   # never hit the Savomart API
    python manage.py seed_demo_data --force-stores-sync  # re-sync stores even if present
    python manage.py seed_demo_data --users-only         # only users + location directory

Everything created here is clearly flagged as demo data (``is_demo``,
``is_demo_data``, "(Demo)" labels, attribution text). Safe to run repeatedly.
"""
from __future__ import annotations

import math
from datetime import timedelta

from django.contrib.gis.geos import LineString, MultiPolygon, Point, Polygon
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import Role, User

ATTRIBUTION = "Seeded demo boundaries for hackathon — not official Survey of India polygons"
SEED_SOURCE = "seed_demo"
HALF_SIDE = 0.0075  # square side ~0.015 deg (~1.6 km)

# Real login accounts (email/password). No demo role-switcher users.
DEFAULT_PASSWORD = "password"
ADMIN_USER = ("admin@savomart.local", Role.ADMINISTRATOR, "Site Administrator", DEFAULT_PASSWORD)

# Optional sample operational users so seeded workflow FKs work out of the box.
# Administrator can add/delete more users from the Users screen.
SAMPLE_USERS = [
    ("gayathri@savomart.local", Role.BD_MANAGER, "Gayathri", DEFAULT_PASSWORD),
    ("gokul@savomart.local", Role.BD_EXECUTIVE, "Gokul ", DEFAULT_PASSWORD),
    ("neetha@savomart.local", Role.SURVEY_MANAGER, "Neetha ", DEFAULT_PASSWORD),
    ("abhijith@savomart.local", Role.SURVEY_EXECUTIVE, "Abhijith ", DEFAULT_PASSWORD),
]

# (pincode, locality, office_name, lat, lon, is_approximate)
# Key localities: is_approximate=False -> square boundary is the polygon shown on the map.
# Extra localities: is_approximate=True -> UI also shows an "approximate" marker.
LOCATIONS = [
    ("600042", "Velachery", "Velachery S.O", 12.9815, 80.2209, False),
    ("600020", "Adyar", "Adyar S.O", 13.0067, 80.2570, False),
    ("600040", "Anna Nagar", "Anna Nagar S.O", 13.0850, 80.2101, False),
    ("600017", "T Nagar", "T. Nagar S.O", 13.0418, 80.2341, False),
    ("600045", "Tambaram", "Tambaram S.O", 12.9229, 80.1275, False),
    ("600116", "Porur", "Porur S.O", 13.0382, 80.1565, False),
    ("600028", "Teynampet", "Teynampet S.O", 13.0415, 80.2500, False),
    ("600034", "Nungambakkam", "Nungambakkam S.O", 13.0610, 80.2420, False),
    ("600041", "Thiruvanmiyur", "Thiruvanmiyur S.O", 12.9830, 80.2594, False),
    ("600119", "Sholinganallur", "Sholinganallur S.O", 12.9010, 80.2279, False),
    ("600011", "Perambur", "Perambur S.O", 13.1143, 80.2329, False),
    ("600010", "Kilpauk", "Kilpauk S.O", 13.0836, 80.2420, False),
    # Extras
    ("600004", "Mylapore", "Mylapore S.O", 13.0368, 80.2676, True),
    ("600078", "K K Nagar", "K.K. Nagar S.O", 13.0405, 80.1990, True),
    ("600032", "Guindy", "Guindy S.O", 13.0067, 80.2206, True),
    ("600026", "Vadapalani", "Vadapalani S.O", 13.0500, 80.2121, True),
    ("600096", "Perungudi", "Perungudi S.O", 12.9650, 80.2461, True),
    ("600091", "Madipakkam", "Madipakkam S.O", 12.9624, 80.1986, True),
    ("600053", "Ambattur", "Ambattur S.O", 13.1143, 80.1548, True),
]

# Demo feature counts for the sample Velachery analysis (NOT real survey data).
VELACHERY_DEMO_COUNTS = {
    "residential_buildings": 180,
    "apartments": 45,
    "commercial_shops": 62,
    "roads": 38,
    "public_transport": 5,
    "grocery_competitors": 4,
    "supermarkets": 1,
}


def _square(lon: float, lat: float, half: float = HALF_SIDE) -> MultiPolygon:
    ring = (
        (lon - half, lat - half),
        (lon + half, lat - half),
        (lon + half, lat + half),
        (lon - half, lat + half),
        (lon - half, lat - half),
    )
    return MultiPolygon(Polygon(ring, srid=4326), srid=4326)


def _haversine_m(lon1: float, lat1: float, lon2: float, lat2: float) -> float:
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi = p2 - p1
    dl = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


class Command(BaseCommand):
    help = "Seed idempotent demo users, Chennai locality directory, stores and a sample analysis."

    def add_arguments(self, parser):
        parser.add_argument("--skip-stores-sync", action="store_true", help="Use demo stores only; never call the Savomart API.")
        parser.add_argument("--force-stores-sync", action="store_true", help="Re-sync stores even if some already exist.")
        parser.add_argument("--users-only", action="store_true", help="Only seed users and the location directory.")

    # ------------------------------------------------------------------ main
    def handle(self, *args, **options):
        users = self.seed_users()
        self.seed_locations()
        if options["users_only"]:
            self.stdout.write(self.style.SUCCESS("Demo users + locations seeded."))
            return

        self.seed_stores(
            skip_sync=options["skip_stores_sync"],
            force_sync=options["force_stores_sync"],
        )
        try:
            with transaction.atomic():
                analysis = self.seed_sample_analysis(users)
                if analysis is not None:
                    self.seed_workflow(users, analysis)
        except Exception as exc:  # noqa: BLE001 - optional demo content must not break boot
            self.stderr.write(self.style.WARNING(f"Optional sample data skipped: {exc}"))

        self.stdout.write(self.style.SUCCESS("Demo data seeding complete."))

    # ----------------------------------------------------------------- users
    def seed_users(self) -> dict[str, User]:
        # Retire legacy demo-picker accounts
        retired = User.objects.filter(email__iendswith="@savomart.demo").update(is_active=False, is_demo=False)
        if retired:
            self.stdout.write(f"  deactivated {retired} legacy @savomart.demo accounts")

        result: dict[str, User] = {}
        for email, role, display_name, password in [ADMIN_USER, *SAMPLE_USERS]:
            username = email.split("@")[0].replace(".", "_")
            user = User.objects.filter(email__iexact=email).first()
            created = user is None
            if created:
                user = User(email=email.lower(), username=username)
            user.username = username
            user.email = email.lower()
            user.role = role
            user.display_name = display_name
            user.is_demo = False
            user.is_active = True
            user.is_staff = role == Role.ADMINISTRATOR
            user.set_password(password)
            user.save()
            result[role] = user
            self.stdout.write(f"  user {'created' if created else 'updated'}: {email} ({role})")
        return result

    # ------------------------------------------------------------- locations
    def seed_locations(self) -> None:
        from apps.areas.models import LocationDirectory

        created_n = updated_n = 0
        for pincode, locality, office, lat, lon, approx in LOCATIONS:
            _, created = LocationDirectory.objects.update_or_create(
                pincode=pincode,
                locality=locality,
                defaults={
                    "office_name": office,
                    "center": Point(lon, lat, srid=4326),
                    "boundary": _square(lon, lat),
                    "is_approximate": approx,
                    "source": SEED_SOURCE,
                    "attribution": ATTRIBUTION,
                },
            )
            created_n += int(created)
            updated_n += int(not created)
        self.stdout.write(f"  locations: {created_n} created, {updated_n} updated")

    # ---------------------------------------------------------------- stores
    def seed_stores(self, *, skip_sync: bool, force_sync: bool) -> None:
        from apps.areas.models import SavomartStore

        has_stores = SavomartStore.objects.exists()
        if has_stores and not force_sync:
            self.stdout.write(f"  stores: {SavomartStore.objects.count()} already present (use --force-stores-sync to refresh)")
            return

        if not skip_sync:
            try:
                from integrations.savomart_stores import sync_stores

                summary = sync_stores()
                self.stdout.write(f"  stores synced: {summary}")
                return
            except Exception as exc:  # noqa: BLE001
                self.stderr.write(self.style.WARNING(f"  sync_stores() failed ({exc}); using demo stores."))

        from integrations.savomart_stores.client import DEMO_STORES

        for item in DEMO_STORES:
            SavomartStore.objects.update_or_create(
                external_id=item["external_id"],
                defaults={
                    "name": item["name"],
                    "address": item.get("address", ""),
                    "pincode": item.get("pincode", ""),
                    "location": Point(item["lon"], item["lat"], srid=4326),
                    "is_operational": True,
                    "is_demo_data": True,
                    "raw_payload": item,
                },
            )
        self.stdout.write(f"  stores: {len(DEMO_STORES)} demo stores upserted")

    # --------------------------------------------------------- sample analysis
    def seed_sample_analysis(self, users: dict[str, User]):
        from apps.areas.models import (
            AnalysisStatus,
            Area,
            AreaAnalysis,
            AreaAnalysisData,
            AreaBoundary,
            AreaHotspot,
            LocationDirectory,
            SavomartStore,
            SelectionType,
        )
        from apps.areas.scoring import calculate_area_score

        manager = users[Role.BD_MANAGER]
        loc = LocationDirectory.objects.filter(pincode="600042", locality="Velachery").first()
        if loc is None:
            return None

        area_name = "Velachery (Demo Sample)"
        area = Area.objects.filter(name=area_name, pincode="600042").first()
        if area is None:
            geom = loc.boundary
            area = Area.objects.create(
                name=area_name,
                pincode="600042",
                locality="Velachery",
                selection_type=SelectionType.PINCODE,
                center=loc.center,
                bbox=geom.envelope,
                created_by=manager,
            )
            AreaBoundary.objects.create(
                area=area,
                geometry=geom,
                source=SEED_SOURCE,
                is_approximate=loc.is_approximate,
                attribution=ATTRIBUTION,
            )
            self.stdout.write("  sample area created: Velachery")

        analysis = AreaAnalysis.objects.filter(
            area=area, is_demo_data=True, status=AnalysisStatus.COMPLETED
        ).first()
        if analysis is not None:
            self.stdout.write("  sample analysis already present")
            return analysis

        cx, cy = area.center.x, area.center.y
        stores_nearby = []
        for store in SavomartStore.objects.filter(is_operational=True):
            dist = _haversine_m(cx, cy, store.location.x, store.location.y)
            if dist <= 8000:
                stores_nearby.append(
                    {
                        "id": store.pk,
                        "name": store.name,
                        "pincode": store.pincode,
                        "distance_m": round(dist, 1),
                        "distance_source": "haversine_demo",
                        "is_demo_data": True,
                        "coordinates": [store.location.x, store.location.y],
                    }
                )
        stores_nearby.sort(key=lambda s: s["distance_m"])

        score = calculate_area_score(VELACHERY_DEMO_COUNTS, stores_nearby)
        now = timezone.now()
        analysis = AreaAnalysis.objects.create(
            area=area,
            status=AnalysisStatus.COMPLETED,
            overall_score=score.overall,
            component_scores=score.components,
            weights_used=score.weights,
            strengths=score.strengths,
            risks=score.risks,
            opportunities=score.opportunities,
            explanation="[DEMO DATA] Seeded sample analysis using illustrative feature counts. " + score.explanation,
            ai_explanation=None,
            ai_metadata={"provider": "none", "note": "No AI call for seeded demo analysis"},
            missing_signals=score.missing_signals,
            data_sources=[
                {
                    "name": "seed_demo_data",
                    "attribution": "Illustrative demo feature counts — not real OSM or survey data",
                    "is_demo_data": True,
                }
            ],
            is_demo_data=True,
            started_at=now - timedelta(seconds=20),
            completed_at=now,
            created_by=manager,
        )
        AreaAnalysisData.objects.create(
            analysis=analysis,
            raw_snapshot={"demo": True, "generated_by": "seed_demo_data"},
            feature_counts=VELACHERY_DEMO_COUNTS,
            stores_nearby=stores_nearby,
            osm_features={"sample_count": 0, "demo": True},
        )

        reason = "[DEMO] Illustrative hotspot — residential density with moderate grocery competition."
        for name, dx, dy, priority in [
            ("Core locality centre", 0.0, 0.0, 1),
            ("North-east pocket", 0.004, 0.003, 2),
            ("South-west pocket", -0.004, -0.003, 3),
        ]:
            AreaHotspot.objects.create(
                analysis=analysis,
                name=f"Velachery — {name} (Demo)",
                location=Point(cx + dx, cy + dy, srid=4326),
                reason=reason,
                supporting_data={"feature_counts": VELACHERY_DEMO_COUNTS, "is_demo_data": True},
                priority=priority,
            )
        self.stdout.write(f"  sample analysis created (score {score.overall})")
        return analysis

    # ----------------------------------------------- scouting / properties / survey
    def seed_workflow(self, users: dict[str, User], analysis) -> None:
        from apps.catchments.models import SurveyRequest, SurveyRequestStatus
        from apps.properties.models import Property, PropertyStatus, PropertyStatusHistory
        from apps.scouting.models import AssignmentStatus, Priority, ScoutingAssignment
        from apps.surveys.models import SurveyTask, TaskStatus

        manager = users[Role.BD_MANAGER]
        bd_exec = users[Role.BD_EXECUTIVE]
        survey_manager = users[Role.SURVEY_MANAGER]
        survey_exec = users[Role.SURVEY_EXECUTIVE]
        area = analysis.area

        assignment = ScoutingAssignment.objects.filter(
            area=area, assigned_to=bd_exec, assigned_by=manager
        ).first()
        if assignment is None:
            assignment = ScoutingAssignment.objects.create(
                area=area,
                area_analysis=analysis,
                hotspot=analysis.hotspots.order_by("priority").first(),
                assigned_to=bd_exec,
                assigned_by=manager,
                priority=Priority.HIGH,
                instructions="[DEMO] Scout vacant ground-floor retail units (1,200+ sq ft) near the Velachery core hotspot.",
                status=AssignmentStatus.IN_PROGRESS,
                due_date=timezone.localdate() + timedelta(days=7),
            )
            self.stdout.write("  scouting assignment created")

        props_spec = [
            {
                "reference_name": "Demo Unit - Velachery Main Road",
                "address": "[Demo] 12, Velachery Main Road, Chennai",
                "pincode": "600042",
                "lon": 80.2215,
                "lat": 12.9810,
                "monthly_rent": 85000,
                "building_area_sqft": 1800,
                "frontage_ft": 28,
                "road_width_ft": 40,
                "status": PropertyStatus.SHORTLISTED,
            },
            {
                "reference_name": "Demo Unit - Velachery Bypass",
                "address": "[Demo] 45, Velachery Bypass Road, Chennai",
                "pincode": "600042",
                "lon": 80.2180,
                "lat": 12.9780,
                "monthly_rent": 62000,
                "building_area_sqft": 1400,
                "frontage_ft": 20,
                "road_width_ft": 30,
                "status": PropertyStatus.SUBMITTED,
            },
        ]
        properties: list[Property] = []
        for spec in props_spec:
            prop = Property.objects.filter(reference_name=spec["reference_name"]).first()
            if prop is None:
                prop = Property.objects.create(
                    reference_name=spec["reference_name"],
                    address=spec["address"],
                    locality="Velachery",
                    pincode=spec["pincode"],
                    location=Point(spec["lon"], spec["lat"], srid=4326),
                    monthly_rent=spec["monthly_rent"],
                    building_area_sqft=spec["building_area_sqft"],
                    frontage_ft=spec["frontage_ft"],
                    floor="Ground",
                    road_width_ft=spec["road_width_ft"],
                    road_accessibility="GOOD",
                    parking_available=True,
                    property_type="Commercial shop",
                    occupancy_status="VACANT",
                    owner_contact="Demo owner (not a real contact)",
                    comments="[DEMO] Seeded sample property.",
                    status=spec["status"],
                    is_draft=False,
                    rent_is_mock=True,
                    scouting_assignment=assignment,
                    created_by=bd_exec,
                )
                PropertyStatusHistory.objects.create(
                    property=prop,
                    previous_status="",
                    new_status=spec["status"],
                    changed_by=bd_exec if spec["status"] == PropertyStatus.SUBMITTED else manager,
                    reason="Seeded demo data",
                )
                self.stdout.write(f"  property created: {prop.reference_name}")
            properties.append(prop)

        shortlisted = properties[0]
        if not SurveyRequest.objects.filter(property=shortlisted).exists():
            request = SurveyRequest.objects.create(
                property=shortlisted,
                purpose="[DEMO] Catchment study for shortlisted Velachery property.",
                priority=Priority.MEDIUM,
                instructions="Survey the main lanes around the property; capture footfall, competitors and households.",
                status=SurveyRequestStatus.IN_PROGRESS,
                requested_by=manager,
            )
            x, y = shortlisted.location.x, shortlisted.location.y
            lanes = [
                ("Velachery Main Road (north stretch)", [(x - 0.004, y + 0.003), (x, y + 0.003), (x + 0.004, y + 0.003)]),
                ("Velachery Main Road (south stretch)", [(x - 0.004, y - 0.003), (x, y - 0.003), (x + 0.004, y - 0.003)]),
            ]
            for lane_name, coords in lanes:
                SurveyTask.objects.create(
                    survey_request=request,
                    lane_name=lane_name,
                    lane_geometry=LineString(coords, srid=4326),
                    assigned_to=survey_exec,
                    assigned_by=survey_manager,
                    priority=Priority.MEDIUM,
                    due_date=timezone.localdate() + timedelta(days=5),
                    instructions="[DEMO] Walk the lane and record counts.",
                    status=TaskStatus.ASSIGNED,
                )
            self.stdout.write("  survey request + 2 lane tasks created")
