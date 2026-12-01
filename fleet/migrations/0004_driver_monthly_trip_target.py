from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("fleet", "0003_company"),
    ]

    operations = [
        migrations.AddField(
            model_name="driver",
            name="monthly_trip_target",
            field=models.PositiveIntegerField(
                default=15,
                help_text="Target number of completed trips per month (default 15).",
                verbose_name="Monthly Trip Target",
            ),
        ),
    ]
