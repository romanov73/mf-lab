from unittest.mock import patch

from django.test import TestCase
from django.urls import reverse

from web_page.models import User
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
