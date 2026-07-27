from unittest.mock import patch

from django.contrib.auth import authenticate
from django.test import override_settings
from django.test import TestCase
from django.urls import reverse

from web_page.auth_backends import ExternalUserProfile, InstitutionAuthBackend
from web_page.models import LabAttempt, UniGroup, User
from web_page.views import LAB2_COMPOSITION_RESULTS, _build_lab_export_pdf


class LabPageTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='student', password='password')
        self.client.force_login(self.user)

    def test_lab2_mode2_returns_selected_results_and_comparison_graph(self):
        response = self.client.post(reverse('lab_page', args=[2]), {
            'research_mode': 'Влияние состава покрытия',
            'composition_coating': 'TiZrAlN',
        })

        self.assertEqual(response.status_code, 200)
        self.assertIsNone(response.context['error_message'])
        self.assertEqual(response.context['graph_data']['mode'], 'mode2')
        self.assertEqual(
            response.context['graph_data']['coatings'],
            list(LAB2_COMPOSITION_RESULTS),
        )
        self.assertEqual(
            [item['value'] for item in response.context['result_items']],
            ['42', '428', '16.1', '1.57'],
        )

    def test_lab2_mode2_rejects_unknown_coating(self):
        response = self.client.post(reverse('lab_page', args=[2]), {
            'research_mode': 'Влияние состава покрытия',
            'composition_coating': 'UnknownCoating',
        })

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.context['error_message'],
            'Для выбранного покрытия отсутствуют данные расчета.',
        )
        self.assertEqual(response.context['result_items'], [])
        self.assertIsNone(response.context['graph_data'])

    def test_lab3_rejects_unknown_processed_material(self):
        response = self.client.post(reverse('lab_page', args=[3]), {
            'coating': 'TiAlMe2N',
            'tool_material': 'МК8',
            'processed_material': 'UnknownMaterial',
            'alloying_element': 'Cr',
            'alloying_content': '5',
        })

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.context['error_message'],
            'Выберите корректный обрабатываемый материал.',
        )
        self.assertEqual(response.context['result_items'], [])
        self.assertIsNone(response.context['graph_data'])

    def test_lab6_mode1_rejects_unknown_tool_material(self):
        response = self.client.post(reverse('lab_page', args=[6]), {
            'research_mode': 'Влияние содержания легирующего элемента',
            'coating': 'TiAlMe2N',
            'tool_material': 'UnknownMaterial',
            'processed_material': '30ХГСА',
            'alloying_element': 'Cr',
            'alloying_content': '5',
        })

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.context['error_message'],
            'Выберите корректный инструментальный материал.',
        )
        self.assertEqual(response.context['result_items'], [])
        self.assertIsNone(response.context['graph_data'])

    def test_lab6_mode2_rejects_unknown_coating(self):
        response = self.client.post(reverse('lab_page', args=[6]), {
            'research_mode': 'Влияние состава покрытия',
            'tool_material': 'МК8',
            'processed_material': '30ХГСА',
            'stress_coating': 'UnknownCoating',
        })

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.context['error_message'],
            'Выбранное покрытие недоступно для указанного материала инструмента.',
        )
        self.assertEqual(response.context['result_items'], [])
        self.assertIsNone(response.context['graph_data'])

    def test_successful_student_lab_calculation_saves_attempt(self):
        response = self.client.post(reverse('lab_page', args=[2]), {
            'research_mode': 'Влияние состава покрытия',
            'composition_coating': 'TiZrAlN',
        })

        self.assertEqual(response.status_code, 200)
        self.assertEqual(LabAttempt.objects.filter(user=self.user, lab_id=2).count(), 1)
        attempt = LabAttempt.objects.get(user=self.user, lab_id=2)
        self.assertEqual(attempt.form_values['composition_coating'], 'TiZrAlN')
        self.assertEqual(attempt.result_items[0]['value'], '42')
        self.assertEqual(response.context['saved_attempt'], attempt)

    def test_export_does_not_create_duplicate_attempt(self):
        LabAttempt.objects.create(
            user=self.user,
            lab_id=2,
            form_values={'research_mode': 'Влияние состава покрытия', 'composition_coating': 'TiZrAlN'},
            result_items=[{'label': 'микротвердость Hµ, ГПа', 'value': '42'}],
            graph_data=None,
        )

        response = self.client.post(reverse('lab_page', args=[2]), {
            'research_mode': 'Влияние состава покрытия',
            'composition_coating': 'TiZrAlN',
            'export_format': 'xlsx',
        })

        self.assertEqual(response.status_code, 200)
        self.assertEqual(LabAttempt.objects.filter(user=self.user, lab_id=2).count(), 1)


class GroupProgressTests(TestCase):
    def setUp(self):
        self.group = UniGroup.objects.create(name='СПФбд-11')
        self.teacher = User.objects.create_user(
            username='teacher',
            password='password',
            is_teacher=True,
        )
        self.student = User.objects.create_user(
            username='student',
            password='password',
            full_name='Студент СПФбд-11',
            uni_group=self.group,
        )
        LabAttempt.objects.create(
            user=self.student,
            lab_id=2,
            form_values={'composition_coating': 'TiZrAlN'},
            result_items=[{'label': 'микротвердость Hµ, ГПа', 'value': '42'}],
            graph_data=None,
        )

    def test_teacher_sees_group_progress(self):
        self.client.force_login(self.teacher)

        response = self.client.get(reverse('group_progress', args=[self.group.id]))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Студент СПФбд-11')
        self.assertContains(response, '1 / 7')

    def test_student_cannot_open_group_progress(self):
        self.client.force_login(self.student)

        response = self.client.get(reverse('group_progress', args=[self.group.id]))

        self.assertEqual(response.status_code, 403)


class InstitutionAuthBackendTests(TestCase):
    @override_settings(INSTITUTION_AUTH_ENABLED=False)
    def test_local_model_backend_still_authenticates_when_institution_auth_disabled(self):
        User.objects.create_user(username='local-user', password='password')

        user = authenticate(username='local-user', password='password')

        self.assertIsNotNone(user)
        self.assertEqual(user.username, 'local-user')

    def test_sync_user_creates_student_with_group_from_external_profile(self):
        backend = InstitutionAuthBackend()

        user = backend._sync_user(ExternalUserProfile(
            username='i.ivanov',
            full_name='Иван Иванов',
            group_name='СПФбд-11',
            is_teacher=False,
        ))

        self.assertEqual(user.username, 'i.ivanov')
        self.assertEqual(user.full_name, 'Иван Иванов')
        self.assertFalse(user.is_teacher)
        self.assertEqual(user.uni_group.name, 'СПФбд-11')
        self.assertFalse(user.has_usable_password())

    def test_sync_user_creates_teacher_without_group_from_external_profile(self):
        backend = InstitutionAuthBackend()

        user = backend._sync_user(ExternalUserProfile(
            username='teacher.ulstu',
            full_name='Преподаватель УлГТУ',
            group_name='Преподаватели',
            is_teacher=True,
        ))

        self.assertEqual(user.full_name, 'Преподаватель УлГТУ')
        self.assertTrue(user.is_teacher)
        self.assertIsNone(user.uni_group)


class LabExportPdfTests(TestCase):
    def test_pdf_uses_builtin_fonts_when_ttf_registration_fails(self):
        with (
            patch('reportlab.pdfbase.ttfonts.TTFont'),
            patch(
                'reportlab.pdfbase.pdfmetrics.registerFont',
                side_effect=RuntimeError('font unavailable'),
            ) as register_font,
        ):
            pdf = _build_lab_export_pdf(
                {'id': 2, 'title': 'Механические свойства'},
                [{'label': 'Покрытие', 'current_value': 'TiN'}],
                [{'label': 'Модуль упругости', 'value': '307'}],
                None,
            )

        self.assertTrue(pdf.startswith(b'%PDF-'))
        self.assertEqual(register_font.call_count, 3)
