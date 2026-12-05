from pywps.app.Service import Service
from process import CompareModels, GrowthSummary
from werkzeug.middleware.dispatcher import DispatcherMiddleware
from werkzeug.wrappers import Response

growth_summary = GrowthSummary()
application = DispatcherMiddleware(
    Response("Not Found", status=404),
    {"/wps": Service([growth_summary, CompareModels(growth_summary.data)])},
)
