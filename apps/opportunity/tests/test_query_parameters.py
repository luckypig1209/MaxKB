"""Exercise real GET/QueryDict input through the production list views."""
import json
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import patch
from zoneinfo import ZoneInfo

from common.constants.permission_constants import RoleConstants
from django.test import TestCase
from opportunity.models import OpportunityRecord
from opportunity.services.analysis import confirm_analysis
from opportunity.tests.test_opportunity_record import create_confirmable_analysis
from opportunity.views.analysis import AnalysisView
from opportunity.views.record import OpportunityRecordView
from rest_framework.test import APIRequestFactory, force_authenticate


class OpportunityGetQueryTests(TestCase):
    def setUp(self):
        self.factory = APIRequestFactory()
        self.rows = []
        for user, product, status, day, hour in [
            ('u1', 'P1', 'PENDING', 13, 10),
            ('u2', 'P2', 'FOLLOWING', 12, 12),
            ('u3', 'P1', 'CLOSED', 13, 23),
        ]:
            analysis = create_confirmable_analysis(user)
            confirm_analysis(analysis, 'ACCEPT', product_code=product, user_id=user)
            record = OpportunityRecord.objects.get(analysis=analysis)
            record.status = status
            record.accepted_at = datetime(2026, 11, day, hour, 59, tzinfo=ZoneInfo('Asia/Shanghai'))
            if product == 'P2':
                record.department_code = 'D2'
                record.department_name = '研发中心'
            record.save()
            self.rows.append(record)
        cross = create_confirmable_analysis('cross', 'ws-b')
        confirm_analysis(cross, 'ACCEPT', product_code='P1', user_id='cross')

    def get_page(self, query=None, *, manager=True, workspace='ws-a', analyses=False, raw_query=''):
        endpoint = 'analyses' if analyses else 'records'
        path = f'/admin/api/workspace/{workspace}/opportunity/{endpoint}'
        request = self.factory.get(path + raw_query, query or {})
        role = RoleConstants.WORKSPACE_MANAGE if manager else RoleConstants.USER
        scoped_role = role.get_workspace_role()(None, {'workspace_id': workspace})
        force_authenticate(
            request, user=SimpleNamespace(id='u1', is_active=True),
            token=SimpleNamespace(role_list=[str(scoped_role)], permission_list=[]),
        )
        module = 'analysis' if analyses else 'record'
        view = AnalysisView if analyses else OpportunityRecordView
        with patch(f'opportunity.views.{module}.is_workspace_manage', return_value=manager):
            response = view.as_view()(request, workspace_id=workspace)
        return json.loads(response.content)

    def assert_total(self, query, total, **kwargs):
        result = self.get_page(query, **kwargs)
        self.assertEqual(result['code'], 200, result)
        self.assertEqual(result['data']['total'], total)
        return result['data']

    def test_product_and_department_names_and_codes_are_scalar(self):
        for query in [
            {'product_code': 'P1'}, {'product_code': '翼观'},
            {'department_code': 'D1'}, {'department_code': '云网运营'},
        ]:
            with self.subTest(query=query):
                self.assert_total(query, 2)

    def test_each_follow_up_status_and_empty_result(self):
        for status, total in [('PENDING', 1), ('FOLLOWING', 1), ('CLOSED', 1), ('TRANSFERRED', 0)]:
            with self.subTest(status=status):
                page = self.assert_total({'status': status}, total)
                self.assertTrue(all(row['status'] == status for row in page['records']))

    def test_shanghai_date_range_and_combined_filters(self):
        dates = {'start_time': '2026-11-13T00:00:00+08:00', 'end_time': '2026-11-13T23:59:59.999+08:00'}
        self.assert_total(dates, 2)
        page = self.assert_total({**dates, 'product_code': 'P1', 'department_code': 'D1', 'status': 'PENDING'}, 1)
        self.assertEqual(page['records'][0]['id'], str(self.rows[0].id))
        self.assertEqual(page['records'][0]['accepted_at'], '2026-11-13T10:59:00+08:00')

    def test_no_filters_and_pagination(self):
        self.assert_total({}, 3)
        page = self.assert_total({'current_page': 2, 'page_size': 1}, 3)
        self.assertEqual(page['current'], 2)
        self.assertEqual(page['size'], 1)
        self.assertEqual(len(page['records']), 1)

    def test_regular_user_cannot_expand_owner_or_workspace_scope(self):
        page = self.assert_total({'product_code': 'P1', 'owner_user_id': 'u3'}, 1, manager=False)
        self.assertEqual(page['records'][0]['id'], str(self.rows[0].id))
        self.assert_total({'product_code': 'P2'}, 0, manager=False)
        self.assert_total({}, 1, workspace='ws-b')

    def test_invalid_filters_still_fail_validation(self):
        for query in [
            {'status': 'INVALID'}, {'page_size': 101}, {'start_time': 'invalid'},
            {'start_time': '2026-11-14T00:00:00+08:00', 'end_time': '2026-11-13T00:00:00+08:00'},
        ]:
            with self.subTest(query=query):
                self.assertNotEqual(self.get_page(query)['code'], 200)

    def test_repeated_scalar_parameter_uses_last_value(self):
        result = self.get_page(raw_query='?product_code=P2&product_code=P1')
        self.assertEqual(result['code'], 200, result)
        self.assertEqual(result['data']['total'], 2)

    def test_analysis_list_accepts_get_filters_and_keeps_owner_scope(self):
        self.assert_total({'status': 'CONFIRMED'}, 3, analyses=True)
        self.assert_total({'status': 'CONFIRMED', 'create_user': 'u1'}, 1, analyses=True)
        self.assert_total({'start_time': '2020-01-01T00:00:00+08:00', 'end_time': '2099-01-01T00:00:00+08:00'}, 3, analyses=True)
        self.assert_total({'status': 'CONFIRMED', 'create_user': 'u2'}, 0, analyses=True, manager=False)
