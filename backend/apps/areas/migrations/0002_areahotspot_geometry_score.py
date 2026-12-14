from django.contrib.gis.db import models as gis_models
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("areas", "0001_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="areahotspot",
            name="geometry",
            field=gis_models.PolygonField(blank=True, null=True, srid=4326),
        ),
        migrations.AddField(
            model_name="areahotspot",
            name="score",
            field=models.FloatField(blank=True, null=True),
        ),
        migrations.AlterModelOptions(
            name="areahotspot",
            options={"ordering": ["name"]},
        ),
    ]
