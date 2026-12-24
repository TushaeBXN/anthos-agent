"""Tests for agent.portal_tags — Anthos Portal request tag contract."""

from __future__ import annotations


def test_anthos_client_tag_includes_current_version():
    """The client tag must reflect anthos_cli.__version__ verbatim."""
    from anthos_cli import __version__
    from agent.portal_tags import anthos_client_tag

    assert anthos_client_tag() == f"client=anthos-client-v{__version__}"


def test_anthos_client_tag_format():
    """The client tag has the exact shape Anthos Portal expects."""
    from agent.portal_tags import anthos_client_tag

    tag = anthos_client_tag()
    assert tag.startswith("client=anthos-client-v")
    # No spaces, no commas — single tag value
    assert " " not in tag
    assert "," not in tag


def test_anthos_portal_tags_contains_product_and_client():
    """Every Anthos Portal request gets BOTH the product tag and the version tag."""
    from agent.portal_tags import anthos_client_tag, anthos_portal_tags

    tags = anthos_portal_tags()
    assert "product=anthos-agent" in tags
    assert anthos_client_tag() in tags
    assert len(tags) == 2


def test_anthos_portal_tags_returns_fresh_list():
    """Callers mutate the returned list; we must not share state across calls."""
    from agent.portal_tags import anthos_portal_tags

    a = anthos_portal_tags()
    a.append("client=test-mutation")
    b = anthos_portal_tags()
    assert "client=test-mutation" not in b


def test_auxiliary_client_anthos_extra_body_uses_helper():
    """auxiliary_client.ANTHOS_EXTRA_BODY must match the canonical helper output."""
    from agent.auxiliary_client import ANTHOS_EXTRA_BODY
    from agent.portal_tags import anthos_portal_tags

    assert ANTHOS_EXTRA_BODY == {"tags": anthos_portal_tags()}


def test_anthos_provider_profile_uses_helper():
    """The Anthos provider profile (main agent loop) must use the canonical tags."""
    from agent.portal_tags import anthos_portal_tags
    from providers import get_provider_profile

    profile = get_provider_profile("anthos")
    assert profile is not None
    body = profile.build_extra_body()
    assert body["tags"] == anthos_portal_tags()
