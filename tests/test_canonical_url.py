"""Tests for canonical URLs independent of a publishing platform's domain."""

from unittest.mock import Mock, patch

from src.client.devto_client import DevToClient
from src.main import PostPublisher
from src.managers.publication_manager import PublicationManager
from src.models.post_content import PostContent


def test_devto_is_default_even_when_hashnode_credentials_exist(monkeypatch):
    monkeypatch.delenv("ENABLED_PLATFORMS", raising=False)
    monkeypatch.setenv("DEVTO_API_KEY", "test-key")
    monkeypatch.setenv("HASHNODE_API_KEY", "test-key")
    monkeypatch.setenv("HASHNODE_USERNAME", "test-user")
    monkeypatch.setenv("HASHNODE_PUBLICATION_ID", "0" * 24)
    with patch("src.main.DevToClient"), patch("src.main.HashnodeClient") as hashnode:
        publisher = PostPublisher()
        assert list(publisher.platform_clients) == ["devto"]
        hashnode.assert_not_called()


def test_explicit_canonical_url_reaches_devto_create_and_update(monkeypatch):
    url = "https://devsecblueprint.com/walkthroughs/self-hosting-kiro-crew"
    post = PostContent.from_frontmatter({
        "title": "Kiro Crew", "slug": "kiro-crew", "domain": "old.hashnode.dev",
        "canonicalUrl": url,
    }, "Article content")
    assert post.canonical_url == url
    manager = PublicationManager({})
    payload = manager._create_content_dict(post, post.body_markdown, "devto")
    monkeypatch.setattr("src.client.devto_client.API_TOKEN", "test-key")
    client = DevToClient()
    with patch("src.client.devto_client.requests.post") as create, \
         patch("src.client.devto_client.requests.put") as update, \
         patch("src.client.devto_client.handle_api_response", return_value={"id": 123}):
        client.publish_article(payload, True)
        client.update_article("123", payload, True)
    assert create.call_args.kwargs["json"]["article"]["canonical_url"] == url
    assert update.call_args.kwargs["json"]["article"]["canonical_url"] == url


def test_canonical_only_change_triggers_update():
    post = PostContent.from_frontmatter({
        "title": "Article", "canonicalUrl": "https://dev.to/user/article-123",
    }, "Article content")
    client = Mock()
    client.get_article.return_value = {
        "title": post.title, "body_markdown": post.body_markdown,
        "tags": post.tags, "published": True, "cover_image": post.cover,
        "canonical_url": "https://old.hashnode.dev/article",
    }
    manager = PublicationManager({})
    assert manager._needs_update(post, "123", client, "devto")
    client.get_article.return_value["canonical_url"] = post.canonical_url
    assert not manager._needs_update(post, "123", client, "devto")


def test_legacy_domain_and_slug_still_resolve():
    post = PostContent.from_frontmatter({"domain": "example.com", "slug": "article"}, "")
    assert post.canonical_url == "https://example.com/article"
