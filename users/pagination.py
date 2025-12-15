from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response



class CustomPagination(PageNumberPagination):
    page_size = 10
    page_size_query_param = "limit"
    page_query_param = "page"
    max_page_size = 100

    def get_paginated_response(self, data):
        total = self.page.paginator.count
        page_num = self.page.number
        total_pages = self.page.paginator.num_pages
        current_limit = self.get_page_size(self.request) or self.page.paginator.per_page
        next_page = page_num + 1 if self.page.has_next() else None
        previous_page = page_num - 1 if self.page.has_previous() else None

        return Response({
            "message": "List retrieved successfully",
            "data": data,
            "status_message": True,
            "pagination": {
                "total": total,
                "page": page_num,
                "limit": current_limit,
                "totalPages": total_pages,
                "nextPage": next_page,
                "previousPage": previous_page,
            }
        })
    
