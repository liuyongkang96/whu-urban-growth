from pywps.app.Service import Service
from process import GrowthSummary
from werkzeug.middleware.dispatcher import DispatcherMiddleware
from werkzeug.wrappers import Response

application = DispatcherMiddleware(
    Response("Not Found", status=404), {"/wps": Service([GrowthSummary()])}
)
