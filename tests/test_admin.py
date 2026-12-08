from importlib.metadata import PackageNotFoundError
from unittest.mock import patch

from django import forms
from django.contrib.admin.sites import AdminSite
from django.db import models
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


class MockViewOnlyUser:
    def has_perm(self, perm):
        return perm != "extra_settings.change_setting"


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
                form = ma.get_form(request, obj, change=True)(instance=obj)
                self.assertIsInstance(form.fields["value_json"].widget, widget_class)

    def test_change_form_json_widget_minimum_version(self):
        ma = SettingAdmin(model=Setting, admin_site=AdminSite())
        obj = self._json_setting_obj
        for installed_version, widget_class in (
            ("1.1.1", forms.Textarea),
            ("2.1.1", forms.Textarea),
            ("2.2", JSONEditorWidget),
            ("2.10.0", JSONEditorWidget),
            (PackageNotFoundError("django-json-widget"), forms.Textarea),
        ):
            with (
                self.subTest(installed_version=installed_version),
                self.modify_settings(INSTALLED_APPS={"append": "django_json_widget"}),
                patch("extra_settings.admin.version", side_effect=[installed_version]),
            ):
                form = ma.get_form(request, obj, change=True)(instance=obj)
                self.assertIsInstance(form.fields["value_json"].widget, widget_class)

    def test_change_form_json_widget_keeps_custom_widgets(self):
        custom_widgets = {"name": forms.Textarea, "value_json": forms.TextInput}

        class CustomSettingForm(SettingForm):
            class Meta(SettingForm.Meta):
                widgets = custom_widgets

        class NameWidgetSettingForm(SettingForm):
            class Meta(SettingForm.Meta):
                widgets = {"name": forms.Textarea}

        class FormWidgetsSettingAdmin(SettingAdmin):
            form = CustomSettingForm

        class NameWidgetSettingAdmin(SettingAdmin):
            form = NameWidgetSettingForm

        class FormKwargSettingAdmin(SettingAdmin):
            def get_form(self, request, obj=None, change=False, **kwargs):
                kwargs["form"] = CustomSettingForm
                return super().get_form(request, obj, change, **kwargs)

        class WidgetsKwargSettingAdmin(SettingAdmin):
            def get_form(self, request, obj=None, change=False, **kwargs):
                kwargs["widgets"] = custom_widgets
                return super().get_form(request, obj, change, **kwargs)

        class FormfieldOverridesSettingAdmin(SettingAdmin):
            formfield_overrides = {
                models.CharField: {"widget": forms.Textarea},
                models.JSONField: {"widget": forms.TextInput},
            }

        obj = self._json_setting_obj
        for admin_class, value_json_widget in (
            (FormWidgetsSettingAdmin, forms.TextInput),
            (NameWidgetSettingAdmin, JSONEditorWidget),
            (FormKwargSettingAdmin, forms.TextInput),
            (WidgetsKwargSettingAdmin, forms.TextInput),
            (FormfieldOverridesSettingAdmin, forms.TextInput),
        ):
            ma = admin_class(model=Setting, admin_site=AdminSite())
            with (
                self.subTest(admin_class=admin_class.__name__),
                self.modify_settings(INSTALLED_APPS={"append": "django_json_widget"}),
            ):
                form = ma.get_form(request, obj, change=True)(instance=obj)
                self.assertIsInstance(form.fields["name"].widget, forms.Textarea)
                self.assertIsInstance(
                    form.fields["value_json"].widget, value_json_widget
                )

    def test_change_form_json_widget_without_change_permission(self):
        view_only_request = MockRequest()
        view_only_request.user = MockViewOnlyUser()
        ma = SettingAdmin(model=Setting, admin_site=AdminSite())
        obj = self._json_setting_obj
        with self.modify_settings(INSTALLED_APPS={"append": "django_json_widget"}):
            form_class = ma.get_form(view_only_request, obj, True)
        self.assertNotIn("value_json", form_class.base_fields)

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
