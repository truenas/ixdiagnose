from ixdiagnose.utils.command import Command
from ixdiagnose.utils.middleware import AdminMiddlewareCommand, MiddlewareCommand

from .base import Plugin
from .metrics import CommandMetric, MiddlewareClientMetric

METRICS_SERVICE_UNIT = "truenas_metrics"


class Reporting(Plugin):
    name = "reporting"
    metrics = [
        MiddlewareClientMetric(
            "graphs",
            [
                MiddlewareCommand(
                    "reporting.netdata_graphs",
                    result_key="all_graphs",
                )
            ],
        ),
        MiddlewareClientMetric(
            "cpu_temperatures",
            [AdminMiddlewareCommand("reporting.cpu_temperatures")],
        ),
        CommandMetric(
            "services_status",
            [
                Command(
                    ["systemctl", "status", METRICS_SERVICE_UNIT],
                    "Metrics Service Status",
                    serializable=False,
                    # 3 is an inactive unit and 4 is one that is not installed, and both are answers worth keeping.
                    safe_returncodes=[0, 3, 4],
                ),
            ],
        ),
        CommandMetric(
            "services_logs",
            [
                Command(
                    ["journalctl", "-u", METRICS_SERVICE_UNIT, "-n", "1000", "--no-pager"],
                    "Metrics Service Logs",
                    serializable=False,
                ),
            ],
        ),
    ]
