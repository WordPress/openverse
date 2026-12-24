import asyncio
import weakref

from django.conf import settings

import structlog
from django_asgi_lifespan.signals import asgi_shutdown
from elasticsearch import AsyncElasticsearch


logger = structlog.get_logger(__name__)


_CLIENTS: weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, AsyncElasticsearch] = (
    weakref.WeakKeyDictionary()
)


@asgi_shutdown.connect
async def _close_clients(sender, **kwargs):
    while _CLIENTS:
        _, client = _CLIENTS.popitem()
        try:
            await client.close()
        except BaseException as exc:
            logger.error("Error closing Elasticsearch client", exc=exc, exc_info=True)


def get_async_es() -> AsyncElasticsearch:
    """
    Get the async Elasticsearch client of the running event loop.

    The client's aiohttp session belongs to the loop of its first request, so,
    as for ``api.utils.aiohttp.get_aiohttp_session``, each loop gets its own
    client. The application runs in a single loop, but ``async_to_sync``, in
    tests for example, runs each call in a new one.

    Waiting for a free socket counts towards ``request_timeout``, which bounds
    the wait that the sync client needs ``BoundedWaitUrllib3HttpNode`` for.
    """

    loop = asyncio.get_running_loop()
    if (client := _CLIENTS.get(loop)) is None:
        client = AsyncElasticsearch(
            settings.ES_ENDPOINT,
            **settings.ES_CLIENT_KWARGS,
            connections_per_node=settings.ES_CONNECTIONS_PER_NODE,
        )
        _CLIENTS[loop] = client
    return client
