import subprocess
import unittest
from unittest.mock import patch

from pull_ci_image import pull_image


class PullImageTests(unittest.TestCase):
    @patch("pull_ci_image.time.sleep")
    @patch("pull_ci_image.subprocess.run")
    def test_success_without_retry(self, run, sleep):
        pull_image("image:17")
        run.assert_called_once_with(["docker", "pull", "image:17"], check=True, timeout=120)
        sleep.assert_not_called()

    @patch("pull_ci_image.time.sleep")
    @patch("pull_ci_image.subprocess.run")
    def test_transient_errors_retry(self, run, sleep):
        run.side_effect = [
            subprocess.CalledProcessError(1, "docker"),
            subprocess.TimeoutExpired("docker", 120),
            None,
        ]
        pull_image("image:17")
        self.assertEqual(run.call_count, 3)
        self.assertEqual([call.args[0] for call in sleep.call_args_list], [10, 20])

    @patch("pull_ci_image.time.sleep")
    @patch("pull_ci_image.subprocess.run")
    def test_permanent_failure_is_not_ignored(self, run, sleep):
        run.side_effect = subprocess.CalledProcessError(1, "docker")
        with self.assertRaisesRegex(RuntimeError, "after 6 attempts"):
            pull_image("image:17")
        self.assertEqual(run.call_count, 6)
        self.assertEqual([call.args[0] for call in sleep.call_args_list], [10, 20, 40, 60, 60])


if __name__ == "__main__":
    unittest.main()
