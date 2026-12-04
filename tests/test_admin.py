from django import forms
from django.contrib.admin.sites import AdminSite
from django.test import TestCase
from django_json_widget.widgets import JSONEditorWidget

from extra_settings.admin import SettingAdmin
from extra_settings.forms import SettingForm
from extra_settings.models import Setting


class MockRequest:
    pass


class MockSuperUser:
    def has_perm(self, perm):
        return True


request = MockRequest()
request.user = MockSuperUser()


class ExtraSettingsAdminTestCase(TestCase):
    def setUp(self):
        self._setting_obj, setting_created = Setting.objects.get_or_create(
            name="PACKAGE_NAME",
            defaults={
                "value_type": Setting.TYPE_STRING,
                "value_string": "django-extra-settings",
            },
        )
        self._json_setting_obj = Setting.objects.create(
            name="PACKAGE_DATA",
            value_type=Setting.TYPE_JSON,
            value_json={"name": "django-extra-settings"},
        )
        self._site = AdminSite()

    def tearDown(self):
        pass

    def test_changelist_form(self):
        ma = SettingAdmin(model=Setting, admin_site=AdminSite())
        self.assertEqual(ma.get_changelist_form(request=None), SettingForm)

    def test_changelist_form_json_widget(self):
        ma = SettingAdmin(model=Setting, admin_site=AdminSite())
        queryset = Setting.objects.filter(pk=self._json_setting_obj.pk)
        with self.modify_settings(INSTALLED_APPS={"append": "django_json_widget"}):
            formset = ma.get_changelist_formset(request)(queryset=queryset)
            widget = formset.forms[0].fields["value_json"].widget
        self.assertIsInstance(widget, forms.Textarea)

    def test_change_form_json_widget(self):
        ma = SettingAdmin(model=Setting, admin_site=AdminSite())
        obj = self._json_setting_obj
        for action, widget_class in (
            ("append", JSONEditorWidget),
            ("remove", forms.Textarea),
        ):
            with (
                self.subTest(action=action),
                self.modify_settings(INSTALLED_APPS={action: "django_json_widget"}),
            ):
                form = ma.get_form(request, obj, True)(instance=obj)
                self.assertIsInstance(form.fields["value_json"].widget, widget_class)

    def test_change_form_json_widget_keeps_form_widgets(self):
        class CustomSettingForm(SettingForm):
            class Meta(SettingForm.Meta):
                widgets = {"name": forms.Textarea, "value_json": forms.Textarea}

        class CustomSettingAdmin(SettingAdmin):
            form = CustomSettingForm

        ma = CustomSettingAdmin(model=Setting, admin_site=AdminSite())
        obj = self._json_setting_obj
        with self.modify_settings(INSTALLED_APPS={"append": "django_json_widget"}):
            form = ma.get_form(request, obj)(instance=obj)
        self.assertIsInstance(form.fields["name"].widget, forms.Textarea)
        self.assertIsInstance(form.fields["value_json"].widget, forms.Textarea)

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
