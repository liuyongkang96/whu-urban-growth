"""PyWPS 1.0.0 growth_summary process."""

import json
import os

from pywps import Process, LiteralInput, ComplexOutput, Format
from pywps.app.exceptions import ProcessError

from summary import GrowthData


class GrowthSummary(Process):
    def __init__(self):
        self.data = GrowthData(os.environ["GRID_PATH"], os.environ["PREDICTIONS_PATH"])
        super().__init__(
            handler=self._execute,
            identifier="growth_summary",
            title="Summarize five-year settlement growth predictions",
            inputs=[
                LiteralInput("t", "Cutoff year", data_type="integer", min_occurs=1),
                LiteralInput("model", "Prediction model", data_type="string", min_occurs=1),
                LiteralInput("bbox", "WGS84 west,south,east,north", data_type="string", min_occurs=1),
            ],
            outputs=[ComplexOutput("result", "Summary as JSON", supported_formats=[Format("application/json")])],
        )

    def _execute(self, request, response):
        try:
            result = self.data.summarize(
                request.inputs["t"][0].data,
                request.inputs["model"][0].data,
                request.inputs["bbox"][0].data,
            )
        except ValueError as exc:
            raise ProcessError(str(exc)) from exc
        response.outputs["result"].data = json.dumps(result, ensure_ascii=False)
        response.outputs["result"].data_format = Format("application/json")
        return response


class CompareModels(Process):
    def __init__(self, data):
        self.data = data
        super().__init__(
            handler=self._execute,
            identifier="compare_models",
            title="Compare three settlement growth models in a selected area",
            inputs=[
                LiteralInput("t", "Cutoff year", data_type="integer", min_occurs=1),
                LiteralInput("bbox", "WGS84 west,south,east,north", data_type="string", min_occurs=1),
            ],
            outputs=[ComplexOutput("result", "Comparison as JSON", supported_formats=[Format("application/json")])],
        )

    def _execute(self, request, response):
        try:
            result = self.data.compare_models(request.inputs["t"][0].data,
                                              request.inputs["bbox"][0].data)
        except ValueError as exc:
            raise ProcessError(str(exc)) from exc
        response.outputs["result"].data = json.dumps(result, ensure_ascii=False)
        response.outputs["result"].data_format = Format("application/json")
        return response
