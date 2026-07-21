"""OpenSearch client compatibility tests."""


def test_opensearch_async_client_import_path():
    """The async extra must expose AsyncOpenSearch from the package root."""
    from opensearchpy import AsyncOpenSearch as PackageAsyncOpenSearch
    from app.core.opensearch import AsyncOpenSearch

    assert PackageAsyncOpenSearch is AsyncOpenSearch
    assert AsyncOpenSearch.__name__ == "AsyncOpenSearch"
