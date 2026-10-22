"""The excluded hosted tracing service must stay excluded in mock mode too."""

import pytest
from conftest import FixtureRetriever

from ai_support_agent.agent.graph import SupportAgent
from ai_support_agent.core.errors import ConfigurationError


def test_inherited_hosted_tracing_flag_rejected(settings, pricing, source, monkeypatch):
    monkeypatch.setenv("LANGSMITH_TRACING", "true")
    with pytest.raises(ConfigurationError, match="Hosted tracing"):
        SupportAgent(settings, FixtureRetriever([source]), pricing)
