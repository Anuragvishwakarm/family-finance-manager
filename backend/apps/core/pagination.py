from rest_framework.pagination import PageNumberPagination


class StandardPagination(PageNumberPagination):
    """?page=1&page_size=25 (max 100), as in design part 8.1."""

    page_size = 25
    page_size_query_param = "page_size"
    max_page_size = 100
