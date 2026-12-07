"""The SOC alert queries ACS's own deny counter; the dimensions it filters on must be emitted."""

from __future__ import annotations

import asyncio

from agent_control_specification import OtelMetricsTelemetrySink
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import InMemoryMetricReader

from src.sec_002 import POLICY_ID
from src.sec_002.policy import build_control
from src.sec_002.runner import SCENARIOS, replay_session, run_scenario
from src.sec_002.shields import ScriptedShields


def test_confirmed_injection_emits_the_deny_metric_the_alert_queries():
    reader = InMemoryMetricReader()
    sink = OtelMetricsTelemetrySink(meter_provider=MeterProvider(metric_readers=[reader]))
    shields = ScriptedShields(set())
    scenario = SCENARIOS["poisoned-attachment"]
    asyncio.run(run_scenario(scenario, replay_session(scenario), build_control(shields, sink), shields=shields))

    points = [
        point.attributes
        for resource in reader.get_metrics_data().resource_metrics
        for scope in resource.scope_metrics
        for metric in scope.metrics
        if metric.name == "acs_intervention_deny_total"
        for point in metric.data.data_points
    ]
    assert {"policy_id": POLICY_ID, "reason_code": "sec_002_confirmed_injection"}.items() <= dict(points[0]).items()
