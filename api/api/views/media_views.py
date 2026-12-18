from collections.abc import Mapping

from django.conf import settings
from rest_framework import status
from rest_framework.decorators import action
from rest_framework.exceptions import APIException, NotFound, Throttled
from rest_framework.response import Response
from rest_framework.viewsets import ReadOnlyModelViewSet

import structlog
from adrf.generics import GenericAPIView as AsyncAPIView
from adrf.viewsets import ViewSetMixin as AsyncViewSetMixin
from asgiref.sync import sync_to_async

from api.constants.media_types import MediaType
from api.controllers import search_controller
from api.controllers.elasticsearch.related import related_media
from api.models import ContentSource
from api.models.base import OpenLedgerModel
from api.models.media import AbstractMedia
from api.serializers import media_serializers
from api.serializers.source_serializers import SourceSerializer
from api.utils import image_proxy
from api.utils.pagination import StandardPagination
from api.utils.search_context import SearchContext
from api.utils.throttle import (
    AnonThumbnailRateThrottle,
    OAuth2IdThumbnailRateThrottle,
    OpenverseReferrerAnonThumbnailRateThrottle,
)


logger = structlog.get_logger(__name__)

MediaListRequestSerializer = (
    media_serializers.PaginatedRequestSerializer
    | media_serializers.MediaSearchRequestSerializer
)


class MediaViewSet(AsyncViewSetMixin, AsyncAPIView, ReadOnlyModelViewSet):
    view_is_async = True

    lookup_field = "identifier"
    lookup_value_converter = "uuid"

    pagination_class = StandardPagination

    # Populate these in the corresponding subclass
    model_class: type[AbstractMedia] = None
    addon_model_class: type[OpenLedgerModel] = None
    media_type: MediaType | None = None
    query_serializer_class = None
    default_index = None

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        required_fields = [
            self.model_class,
            self.media_type,
            self.query_serializer_class,
            self.default_index,
        ]
        if any(val is None for val in required_fields):
            msg = "Viewset fields are not completely populated."
            raise ValueError(msg)

    def get_queryset(self):
        # The alternative to a sub-query would be using `extra` to do a join
        # to the content source table and filtering `filter_content`. However,
        # that assumes that a content source entry exists, which is not necessarily
        # the case. We often don't add a content source until after works from
        # new source are available in the API, and sometimes not even then.
        # Search returns results with sources that do not have a ContentSource
        # table entry. Therefore, to maintain that assumption, a subquery is the only
        # workable approach, as Django's `extra` does not provide any facility for
        # handling null relations on the join.
        return self.model_class.objects.exclude(
            source__in=ContentSource.objects.filter(filter_content=True).values_list(
                "source_identifier"
            )
        )

    def throttled(self, request, wait):
        if request.auth:
            super().throttled(request, wait)

        raise Throttled(
            wait,
            "Request was throttled. Please register with our API and respect the rate "
            f"limits. See {settings.CANONICAL_ORIGIN}/v1/#tag/auth for how to register.",
        )

    def get_serializer_context(self):
        context = super().get_serializer_context()
        req_serializer = self._get_request_serializer(self.request)
        context.update({"validated_data": req_serializer.validated_data})
        return context

    def _get_request_serializer(self, request, lookup_context=None):
        if (req_serializer := getattr(self, "_request_serializer", None)) is None:
            req_serializer = self.query_serializer_class(
                data=request.query_params,
                context={"request": request, "media_type": self.media_type}
                | (lookup_context or {}),
            )
            req_serializer.is_valid(raise_exception=True)
            self._request_serializer = req_serializer
        return req_serializer

    async def _aget_request_serializer(self, request):
        """
        Validate the query parameters on the event loop.

        Async actions must call this before anything that gets the serializer
        context: the validators need data from Redis and Elasticsearch, which
        is awaited here, as they cannot look it up on the event loop.
        """

        lookup_context = await self.query_serializer_class.aget_lookup_context(
            request.query_params, self.media_type, request
        )
        return self._get_request_serializer(request, lookup_context)

    @staticmethod
    async def _aget_data(serializer):
        """
        Serialize in one thread hop rather than adrf's one per field.

        Representations can query the database, such as the audio set of an
        audio track.
        """

        return await sync_to_async(lambda: serializer.data)()

    def get_db_results(
        self,
        results,
        include_addons=False,
    ) -> tuple[list[AbstractMedia], list[OpenLedgerModel]]:
        """
        Map ES hits to ORM model instances.

        ORM instances have all necessary info needed for serializers whereas ES
        hits only contain the subset of fields needed for indexing and search.
        This function issues one query to the DB, using the ``identifier`` field
        which is both unique and indexed, so it's quite performant.

        :param results: the list of ES hits
        :param include_addons: whether to include add-ons with results
        :return: the corresponding list of ORM model instances
        """

        identifiers = []
        hits = []
        for hit in results:
            identifiers.append(hit.identifier)
            hits.append(hit)

        results = list(self.get_queryset().filter(identifier__in=identifiers))
        results.sort(key=lambda x: identifiers.index(str(x.identifier)))
        for result, hit in zip(results, hits):
            result.fields_matched = getattr(hit.meta, "highlight", None)

        if include_addons and self.addon_model_class:
            addons = list(self.addon_model_class.objects.filter(pk__in=identifiers))
        else:
            addons = []

        return (results, addons)

    # Standard actions

    async def retrieve(self, request, *_, **__):
        await self._aget_request_serializer(request)
        instance = await self.aget_object()
        search_context = (
            await SearchContext.build([str(instance.identifier)], self.default_index)
        ).asdict()
        serializer_context = search_context | self.get_serializer_context()
        serializer = self.get_serializer(instance, context=serializer_context)

        return Response(await self._aget_data(serializer))

    async def list(self, request, *_, **__):
        params = await self._aget_request_serializer(request)
        return await self.get_media_results(request, params)

    def include_addons(self, serializer):
        """
        Whether to include objects of the addon model when mapping hits to
        objects of the media model.

        If the media type has an addon model, this method should be overridden
        in the subclass to return ``True`` based on serializer input.

        :param serializer: the validated serializer instance
        :return: whether to include addon model objects
        """

        return False

    async def get_media_results(
        self,
        request,
        params: MediaListRequestSerializer,
    ):
        page_size = self.paginator.page_size = params.data["page_size"]
        page = self.paginator.page = params.data["page"]
        self.paginator.warnings = params.context["warnings"]

        hashed_ip = hash(self._get_user_ip(request))
        filter_dead = params.validated_data.get("filter_dead", True)

        if pref_index := params.validated_data.get("index"):
            logger.info(f"Using preferred index {pref_index} for media.")
            search_index = pref_index
            exact_index = True
        else:
            logger.info("Using default index for media.")
            search_index = self.default_index
            exact_index = False

        try:
            (
                results,
                num_pages,
                num_results,
                search_context,
            ) = await search_controller.query_media(
                params,
                search_index,
                exact_index,
                page_size,
                hashed_ip,
                filter_dead,
                page,
            )
            self.paginator.page_count = params.clamp_page_count(num_pages)
            self.paginator.result_count = params.clamp_result_count(num_results)
        except ValueError as e:
            raise APIException(getattr(e, "message", str(e)))

        include_addons = self.include_addons(params)
        results, addons = await sync_to_async(self.get_db_results)(
            results, include_addons
        )
        serializer_context = (
            search_context
            | self.get_serializer_context()
            | {"addons": {addon.audio_identifier: addon for addon in addons}}
        )

        serializer = self.get_serializer(results, many=True, context=serializer_context)
        return self.get_paginated_response(await self._aget_data(serializer))

    # Extra actions

    # drf-spectacular's ``extend_schema_view`` wraps inherited view methods in a
    # sync function, which adrf then runs in a thread without awaiting the
    # coroutine. Subclasses must therefore override each async view method,
    # applying these decorators to the extra actions, as they do for
    # ``thumbnail``. Each call makes a new ``action``: drf-spectacular stores
    # the schema in the ``kwargs`` that ``action`` gives the method, so a shared
    # one would give both media types the docs of the last one decorated.

    @staticmethod
    def stats_action(func):
        return action(
            detail=False, serializer_class=SourceSerializer, pagination_class=None
        )(func)

    async def stats(self, request, *_, **__):
        await self._aget_request_serializer(request)
        source_counts = await search_controller.get_sources(self.default_index)
        context = self.get_serializer_context() | {
            "source_counts": source_counts,
        }

        sources = ContentSource.objects.filter(
            media_type=self.default_index, filter_content=False
        )
        serializer = self.get_serializer(sources, many=True, context=context)
        return Response(await self._aget_data(serializer))

    @staticmethod
    def related_action(func):
        return action(detail=True)(func)

    async def related(self, request, identifier=None, *_, **__):
        await self._aget_request_serializer(request)
        try:
            results = await related_media(
                uuid=identifier,
                index=self.default_index,
                filter_dead=settings.FILTER_DEAD_LINKS_BY_DEFAULT,
            )
            self.paginator.page_count = 1
            # `page_size` refers to the maximum number of related images to return.
            self.paginator.page_size = 10
            # `result_count` is hard-coded and is equal to the page size.
            self.paginator.result_count = 10
        except ValueError as e:
            raise APIException(getattr(e, "message", str(e)))
        # If there are no hits in the search controller
        except IndexError:
            raise NotFound

        serializer_context = self.get_serializer_context()

        results, _ = await sync_to_async(self.get_db_results)(results)

        serializer = self.get_serializer(results, many=True, context=serializer_context)
        return self.get_paginated_response(await self._aget_data(serializer))

    def report(self, request, identifier):
        data = request.data
        # Anything else is left for the serializer to reject.
        if isinstance(data, Mapping):
            # `QueryDict | dict` turns multipart values into lists; `copy()` keeps them scalar.
            data = data.copy()
            data["identifier"] = identifier
        serializer = self.get_serializer(data=data)
        serializer.is_valid(raise_exception=True)
        serializer.save()

        return Response(data=serializer.data, status=status.HTTP_201_CREATED)

    async def get_image_proxy_media_info(self) -> image_proxy.MediaInfo:
        raise NotImplementedError(
            "Subclasses must implement `get_image_proxy_media_info`"
        )

    thumbnail_action = action(
        detail=True,
        url_path="thumb",
        url_name="thumb",
        serializer_class=media_serializers.MediaThumbnailRequestSerializer,
        throttle_classes=[
            AnonThumbnailRateThrottle,
            OpenverseReferrerAnonThumbnailRateThrottle,
            OAuth2IdThumbnailRateThrottle,
        ],
    )

    async def thumbnail(self, request):
        await self._aget_request_serializer(request)
        serializer = self.get_serializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)

        media_info = await self.get_image_proxy_media_info()

        return await image_proxy.get(
            media_info,
            request_config=image_proxy.RequestConfig(
                accept_header=request.headers.get("Accept", "image/*"),
                **serializer.validated_data,
            ),
        )

    # Helper functions

    @staticmethod
    def _get_user_ip(request):
        """
        Read request headers to find the correct IP address.

        It is assumed that X-Forwarded-For has been sanitized by the load balancer and
        thus cannot be rewritten by malicious users.

        :param request: a Django request object
        :return: an IP address
        """

        x_forwarded_for = request.META.get("HTTP_X_FORWARDED_FOR")
        if x_forwarded_for:
            ip = x_forwarded_for.split(",")[0]
        else:
            ip = request.META.get("REMOTE_ADDR")
        return ip
