
import unittest
from unittest.mock import MagicMock, patch
import os
import sys

# Add current directory to path so we can import scheduler
sys.path.append(os.path.abspath('.'))

from scheduler import ResourceScheduler

class TestPriorityVerification(unittest.TestCase):
    def setUp(self):
        self.scheduler = ResourceScheduler(dry_run=False)
        self.mock_proc = MagicMock()
        self.pid = 1234
        self.name = "test_proc"

    def test_unix_applied_success(self):
        # Case: Before=0, Target=-5, After=-5
        # Need 3 values because: 1. before check, 2. the set call itself, 3. after check
        self.mock_proc.nice.side_effect = [0, None, -5] 
        
        with patch('os.geteuid', return_value=0):
            action = self.scheduler._set_priority_unix(self.pid, self.name, 'above', 0, self.mock_proc)
            
        self.assertEqual(action['status'], 'applied')
        self.assertEqual(action['from_priority'], '0')
        self.assertEqual(action['to_priority'], '-5')

    def test_unix_no_change(self):
        # Case: Before=0, Target=-5, After=0 (failed to apply but no exception)
        self.mock_proc.nice.side_effect = [0, 0] # before, after
        
        with patch('os.geteuid', return_value=501): # Non-root
            action = self.scheduler._set_priority_unix(self.pid, self.name, 'above', 0, self.mock_proc)
            
        self.assertEqual(action['status'], 'no_change')
        self.assertIn("priority stayed at 0 (no change)", action['message'])

    def test_unix_warning_with_no_change(self):
        # Case: Exception occurs and no change happened
        self.mock_proc.nice.side_effect = [0, Exception("Permission Denied"), 0] # before, apply, after (mocking after next)
        
        # Reset mock to handle multiple calls correctly
        self.mock_proc.nice = MagicMock()
        self.mock_proc.nice.side_effect = [0, Exception("Permission Denied"), 0]
        
        action = self.scheduler._set_priority_unix(self.pid, self.name, 'above', 0, self.mock_proc)
            
        self.assertEqual(action['status'], 'warning')
        self.assertIn("Could not change priority", action['message'])

    def test_unix_applied_despite_exception(self):
        # Case: Exception occurs but the value actually changed (renice fallback maybe?)
        self.mock_proc.nice = MagicMock()
        self.mock_proc.nice.side_effect = [0, Exception("psutil failed"), -5] # before, apply, after
        
        with patch('subprocess.run') as mock_run:
            # Simulate renice success
            mock_run.return_value = MagicMock(returncode=0)
            action = self.scheduler._set_priority_unix(self.pid, self.name, 'above', 0, self.mock_proc)
            
        self.assertEqual(action['status'], 'applied')
        self.assertEqual(action['to_priority'], '-5')

if __name__ == '__main__':
    unittest.main()
