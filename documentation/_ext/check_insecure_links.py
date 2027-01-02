"""Sphinx extension to warn on insecure HTTP links in documentation.

Checks all ``docutils.nodes.reference`` nodes for ``http://`` targets and emits
a warning (which fails the build under ``sphinx-build -W``) unless the host is
explicitly allowlisted (such as local development or documentation example hosts).
"""

import ipaddress
from urllib.parse import urlsplit

from docutils import nodes
from sphinx.application import Sphinx
from sphinx.transforms import SphinxTransform
from sphinx.util import logging


logger = logging.getLogger(__name__)

DEFAULT_ALLOWED_INSECURE_HOSTS = frozenset(
    {
        "localhost",
        "example.com",
        "example.org",
        "example.net",
    }
)


def is_allowed_insecure_host(hostname: str, allowed_hosts: set[str]) -> bool:
    """Return True if *hostname* is allowed to use plain HTTP in docs."""
    normalized = hostname.strip("[]").lower()
    if not normalized:
        return True
    if normalized in allowed_hosts:
        return True
    try:
        addr = ipaddress.ip_address(normalized)
    except ValueError:
        return False
    return (
        addr.is_loopback or addr.is_private or addr.is_unspecified or addr.is_link_local
    )


class CheckInsecureLinks(SphinxTransform):
    """Warn on ``http://`` reference targets pointing to non-local hosts."""

    default_priority = 999

    def apply(self) -> None:
        config_hosts = getattr(self.config, "insecure_links_allowed_hosts", ())
        allowed_hosts = set(DEFAULT_ALLOWED_INSECURE_HOSTS) | {
            h.lower() for h in config_hosts
        }

        for node in self.document.findall(nodes.reference):
            refuri = node.get("refuri")
            if not refuri:
                continue
            parsed = urlsplit(refuri)
            if parsed.scheme.lower() != "http":
                continue
            # Ignore links synthesized by MyST's linkify_fuzzy_links from bare domains/filenames
            # (e.g. "Openverse.org" or "README.md") where the author did not write "http://".
            text = node.astext()
            if not text.lower().startswith("http://") and refuri == f"http://{text}":
                continue
            if is_allowed_insecure_host(parsed.hostname or "", allowed_hosts):
                continue
            logger.warning(
                "Insecure HTTP link %r found in documentation; use HTTPS instead.",
                refuri,
                location=node,
                type="insecure_links",
            )


def setup(app: Sphinx):
    app.add_config_value("insecure_links_allowed_hosts", (), "env")
    app.add_transform(CheckInsecureLinks)
    return {
        "version": "1.0",
        "parallel_read_safe": True,
        "parallel_write_safe": True,
    }
