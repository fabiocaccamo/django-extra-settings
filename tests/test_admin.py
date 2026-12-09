from enum import StrEnum

from django.contrib.admin.sites import AdminSite
from django.test import RequestFactory, TestCase, override_settings
from django.utils.functional import lazystr

from extra_settings.admin import SettingAdmin, SettingGroupFilter
from extra_settings.forms import SettingForm
from extra_settings.models import Setting


class MockRequest:
    pass


class MockSuperUser:
    def has_perm(self, perm):
        return True


request = MockRequest()
request.user = MockSuperUser()


class SettingGroup(StrEnum):
    CHATS = "Chats"


GROUPED_DEFAULTS = [
    {
        "name": "BILLING_LIMIT",
        "type": "int",
        "value": 1,
        "group": lazystr("Billing"),
    },
    {"name": "BILLING_RETRY", "type": "bool", "value": True, "group": "Billing"},
    {
        "name": "CHATS_ENABLED",
        "type": "bool",
        "value": True,
        "group": SettingGroup.CHATS,
    },
    {"name": "UNGROUPED", "type": "bool", "value": True},
]
UNGROUPED_DEFAULTS = [
    {key: value for key, value in item.items() if key != "group"}
    for item in GROUPED_DEFAULTS
]
GROUPED_NAMES = {
    "BILLING_LIMIT": "Billing",
    "BILLING_RETRY": "Billing",
    "CHATS_ENABLED": "Chats",
}


class CustomQuerysetSettingAdmin(SettingAdmin):
    def get_queryset(self, request):
        return Setting.objects.order_by("name")


class ExtraSettingsAdminTestCase(TestCase):
    def setUp(self):
        self._setting_obj, setting_created = Setting.objects.get_or_create(
            name="PACKAGE_NAME",
            defaults={
                "value_type": Setting.TYPE_STRING,
                "value_string": "django-extra-settings",
            },
        )
        self._site = AdminSite()

    def tearDown(self):
        pass

    def _changelist(self, admin_class=SettingAdmin, **params):
        changelist_request = RequestFactory().get("/", params)
        changelist_request.user = MockSuperUser()
        ma = admin_class(model=Setting, admin_site=self._site)
        return ma.get_changelist_instance(changelist_request)

    def test_changelist_groups(self):
        Setting.set_defaults(GROUPED_DEFAULTS)
        for defaults, show_groups, columns, sortable_by, ordering, groups in (
            (
                GROUPED_DEFAULTS,
                True,
                ["name", "group"],
                ("name", "group"),
                ("name",),
                GROUPED_NAMES,
            ),
            (
                GROUPED_DEFAULTS,
                False,
                ["name", "value_type"],
                ("name",),
                (),
                GROUPED_NAMES,
            ),
            (
                UNGROUPED_DEFAULTS,
                True,
                ["name", "group"],
                ("name", "group"),
                ("name",),
                {},
            ),
        ):
            with (
                self.subTest(grouped=bool(groups), show_groups=show_groups),
                override_settings(
                    EXTRA_SETTINGS_DEFAULTS=defaults,
                    EXTRA_SETTINGS_SHOW_GROUPS=show_groups,
                ),
            ):
                changelist = self._changelist()
                ma = changelist.model_admin
                self.assertEqual(changelist.list_display[1:3], columns)
                self.assertEqual(changelist.sortable_by, sortable_by)
                self.assertEqual(ma.get_ordering(request), ordering)
                self.assertEqual(
                    any(
                        isinstance(spec, SettingGroupFilter)
                        for spec in changelist.filter_specs
                    ),
                    show_groups,
                )
                self.assertEqual(
                    {obj.name: ma.group(obj) for obj in changelist.result_list},
                    {obj.name: groups.get(obj.name) for obj in Setting.objects.all()},
                )

    @override_settings(
        EXTRA_SETTINGS_DEFAULTS=GROUPED_DEFAULTS,
        EXTRA_SETTINGS_SHOW_GROUPS=True,
    )
    def test_changelist_group_filter(self):
        Setting.set_defaults(GROUPED_DEFAULTS)
        ungrouped = set(
            Setting.objects.exclude(name__in=GROUPED_NAMES).values_list(
                "name", flat=True
            )
        )
        group_filter = self._changelist().filter_specs[0]
        self.assertEqual(
            group_filter.lookup_choices,
            [
                ("Billing", "Billing (2)"),
                ("Chats", "Chats (1)"),
                ("-", f"No group ({len(ungrouped)})"),
            ],
        )
        for group, names in (
            ("Billing", {"BILLING_RETRY", "BILLING_LIMIT"}),
            ("Chats", {"CHATS_ENABLED"}),
            ("-", ungrouped),
        ):
            with self.subTest(group=group):
                changelist = self._changelist(group=group)
                self.assertEqual({obj.name for obj in changelist.result_list}, names)

    @override_settings(
        EXTRA_SETTINGS_DEFAULTS=GROUPED_DEFAULTS[:-1],
        EXTRA_SETTINGS_SHOW_GROUPS=True,
    )
    def test_changelist_group_filter_without_ungrouped(self):
        Setting.objects.all().delete()
        Setting.set_defaults(GROUPED_DEFAULTS[:-1])
        group_filter = self._changelist().filter_specs[0]
        self.assertEqual(
            group_filter.lookup_choices,
            [("Billing", "Billing (2)"), ("Chats", "Chats (1)")],
        )

    @override_settings(EXTRA_SETTINGS_SHOW_GROUPS=True)
    def test_changelist_group_ordering(self):
        Setting.set_defaults(GROUPED_DEFAULTS)
        names = list(Setting.objects.order_by("name").values_list("name", flat=True))
        ungrouped = [name for name in names if name not in GROUPED_NAMES]
        billing = ["BILLING_LIMIT", "BILLING_RETRY"]
        for admin_class, defaults, direction, expected in (
            (
                SettingAdmin,
                GROUPED_DEFAULTS,
                "",
                [*ungrouped, *billing, "CHATS_ENABLED"],
            ),
            (
                SettingAdmin,
                GROUPED_DEFAULTS,
                "-",
                ["CHATS_ENABLED", *billing, *ungrouped],
            ),
            (
                CustomQuerysetSettingAdmin,
                GROUPED_DEFAULTS,
                "",
                [*ungrouped, *billing, "CHATS_ENABLED"],
            ),
            (SettingAdmin, UNGROUPED_DEFAULTS, "-", names),
        ):
            with (
                self.subTest(
                    admin_class=admin_class.__name__,
                    grouped=defaults is GROUPED_DEFAULTS,
                    direction=direction,
                ),
                override_settings(EXTRA_SETTINGS_DEFAULTS=defaults),
            ):
                group_column = self._changelist(admin_class).list_display.index("group")
                changelist = self._changelist(
                    admin_class, o=f"{direction}{group_column}"
                )
                self.assertEqual([obj.name for obj in changelist.result_list], expected)

    def test_changelist_search_description(self):
        Setting.objects.create(
            name="API_TOKEN",
            value_type=Setting.TYPE_STRING,
            value_string="secret",
            description="Rotate it monthly",
        )
        for search_description, names in ((True, {"API_TOKEN"}), (False, set())):
            with (
                self.subTest(search_description=search_description),
                override_settings(EXTRA_SETTINGS_SEARCH_DESCRIPTION=search_description),
            ):
                changelist = self._changelist(q="monthly")
                self.assertEqual({obj.name for obj in changelist.result_list}, names)

    def test_changelist_form(self):
        ma = SettingAdmin(model=Setting, admin_site=AdminSite())
        self.assertEqual(ma.get_changelist_form(request=None), SettingForm)

    def test_fieldsets(self):
        ma = SettingAdmin(model=Setting, admin_site=AdminSite())
        self.assertEqual(
            ma.get_fieldsets(request),
            (
                (
                    None,
                    {
                        "classes": ("wide",),
                        "fields": ("name", "value_type"),
                    },
                ),
            ),
        )
        self.assertEqual(
            ma.get_fieldsets(request, self._setting_obj),
            (
                (
                    None,
                    {
                        "classes": ("wide",),
                        "fields": (
                            "name",
                            "value_type",
                            "value_string",
                            "validator",
                            "description",
                        ),
                    },
                ),
            ),
        )

    def test_modeladmin_save(self):
        ma = SettingAdmin(model=Setting, admin_site=AdminSite())
        ma.save_model(obj=Setting(), request=None, form=None, change=None)

    def test_modeladmin_str(self):
        ma = SettingAdmin(model=Setting, admin_site=AdminSite())
        self.assertEqual(str(ma), "extra_settings.SettingAdmin")

    def test_readonly_fields(self):
        ma = SettingAdmin(model=Setting, admin_site=AdminSite())
        self.assertEqual(ma.get_readonly_fields(request), ())
        self.assertEqual(
            ma.get_readonly_fields(request, self._setting_obj), ("value_type",)
        )
