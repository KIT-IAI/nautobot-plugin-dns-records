"""Regression tests for exact LOC decimal bounds in Django and DRF."""

import warnings
from decimal import Decimal

from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.validators import MaxValueValidator
from django.db.migrations.loader import MigrationLoader
from django.test import SimpleTestCase
from rest_framework.exceptions import ValidationError as APIValidationError

from nautobot_dns_records.api.serializers import LocRecordSerializer
from nautobot_dns_records.models import LocRecord


class LocDecimalFieldTestCase(SimpleTestCase):
    """Exercise LOC model and serializer fields without database access."""

    bounds = (
        ("secLat", "0", "59.999", "0.001"),
        ("secLong", "0", "59.999", "0.001"),
        ("altitude", "-100000", "42849672.95", "0.01"),
        ("precision", "0", "90000000.0", "0.01"),
    )

    def serializer_field(self, name):
        """Construct the standard field using the actual LOC serializer."""
        model_field = LocRecord._meta.get_field(name)
        field_class, kwargs = LocRecordSerializer().build_standard_field(name, model_field)
        return field_class(**kwargs)

    def test_decimal_serializer_bounds_do_not_emit_warnings(self):
        for name, _, maximum, _ in self.bounds:
            with self.subTest(field=name):
                with warnings.catch_warnings(record=True) as caught:
                    warnings.simplefilter("always")
                    field = self.serializer_field(name)
                self.assertFalse(
                    [
                        warning
                        for warning in caught
                        if "value should be an integer or Decimal instance" in str(warning.message)
                    ]
                )
                self.assertIsInstance(field.max_value, Decimal)
                self.assertEqual(field.max_value, Decimal(maximum))

    def test_model_field_accepts_exact_boundaries(self):
        for name, minimum, maximum, step in self.bounds:
            with self.subTest(field=name):
                field = LocRecord._meta.get_field(name)
                low, high, increment = map(Decimal, (minimum, maximum, step))
                self.assertEqual(field.clean(low, None), low)
                self.assertEqual(field.clean(high, None), high)
                with self.assertRaises(DjangoValidationError):
                    field.clean(low - increment, None)
                with self.assertRaises(DjangoValidationError):
                    field.clean(high + increment, None)

    def test_serializer_field_accepts_exact_boundaries(self):
        for name, minimum, maximum, step in self.bounds:
            with self.subTest(field=name):
                field = self.serializer_field(name)
                low, high, increment = map(Decimal, (minimum, maximum, step))
                self.assertEqual(field.run_validation(str(low)), low)
                self.assertEqual(field.run_validation(str(high)), high)
                with self.assertRaises(APIValidationError):
                    field.run_validation(str(low - increment))
                with self.assertRaises(APIValidationError):
                    field.run_validation(str(high + increment))

    def test_migration_state_records_decimal_bounds(self):
        loader = MigrationLoader(None)
        state = loader.project_state([("nautobot_dns_records", "0007_loc_decimal_bounds")])
        loc_model = state.apps.get_model("nautobot_dns_records", "LocRecord")
        for name, _, maximum, _ in self.bounds:
            with self.subTest(field=name):
                field = loc_model._meta.get_field(name)
                validator = next(item for item in field.validators if isinstance(item, MaxValueValidator))
                self.assertIsInstance(validator.limit_value, Decimal)
                self.assertEqual(validator.limit_value, Decimal(maximum))
