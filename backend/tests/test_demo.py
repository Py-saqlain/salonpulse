import io
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import MagicMock,patch
from uuid import uuid4
from app.demo import LABEL,fixtures,main,private_path,SERVICES

class DemoSafetyTests(unittest.TestCase):
    def test_default_command_is_plan_only(self):
        with patch('sys.argv',['demo']),patch('app.demo.initialize') as initialize,patch('sys.stdout',new_callable=io.StringIO) as out:
            main();initialize.assert_not_called();self.assertIn('No database access',out.getvalue())
    def test_credentials_must_be_ignored_by_git(self):
        with self.assertRaises(ValueError):private_path(Path('README.md'))
    def test_existing_identity_is_verified_without_overwrite(self):
        bid,uid=uuid4(),uuid4();session=MagicMock();owner=MagicMock(business_id=bid,email='synthetic@example.com')
        session.get.side_effect=[MagicMock(),owner]
        self.assertFalse(fixtures(session,{'business_id':str(bid),'owner':{'id':str(uid),'email':owner.email}}))
        session.add.assert_not_called();session.flush.assert_not_called()
    def test_existing_unrelated_identity_is_rejected(self):
        session=MagicMock();session.get.side_effect=[MagicMock(),None]
        with self.assertRaises(ValueError):fixtures(session,{'business_id':str(uuid4()),'owner':{'id':str(uuid4()),'email':'synthetic@example.com'}})
        session.add.assert_not_called()
