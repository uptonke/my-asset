from pathlib import Path
from unittest import TestCase


class CronContract(TestCase):
    def test_slots_and_switch(self):
        root = Path(__file__).resolve().parents[1]
        sql = (root / 'sql/aos_cron_v1.sql').read_text()
        for job, first, retry in [('tw-close-daily', '30 8', '0 10'), ('cloud-daily', '5 9', '35 10')]:
            name = f'aos-{job}.yml'
            workflow = (root / '.github/workflows' / name).read_text()
            self.assertIn(name, sql)
            self.assertIn("github.event_name == 'schedule' && vars.AOS_CRON_SOURCE != 'supabase'", workflow)
            self.assertIn("github.event_name == 'workflow_dispatch'", workflow)
            for slot in (first, retry):
                self.assertIn(f"'{slot} * * *'", sql)
                self.assertIn(f"'{slot} * * *'", workflow)
        self.assertIn("name='AOS_GITHUB_DISPATCH_TOKEN'", sql)
        self.assertIn("if result not in (200,204)", sql)
        self.assertIn("jsonb_build_object('slot',slot)", sql)
