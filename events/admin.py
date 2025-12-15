from django.contrib import admin
from .models import Event, EventRegistration, EventDateException,EventView

admin.site.register(Event)
admin.site.register(EventRegistration)
admin.site.register(EventDateException)
admin.site.register(EventView)