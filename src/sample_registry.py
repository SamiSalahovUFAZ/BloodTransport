import re
from io import BytesIO
from uuid import uuid4

import qrcode
from flask import Blueprint, Response, abort, current_app, g, redirect, render_template, request, url_for
from qrcode.image.svg import SvgPathImage

from .roles import can_view
from .workflow import EDITABLE_STAGES

SAMPLE_CODE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,39}")


def register_sample_registry(app, repository):
    registry = Blueprint("sample_registry", __name__)

    def scoped_job(request_id):
        job = repository.get(request_id)
        if job is None or not can_view(g.account, job):
            abort(404)
        return job

    def render_manifest(job, error=None, status=200):
        return render_template(
            "samples/manifest.html", job=job, samples=repository.list_samples(job["id"]),
            editable=g.account["role"] == "dispatcher" and job["status"] in EDITABLE_STAGES,
            error=error,
        ), status

    @registry.get("/samples")
    def shipments():
        jobs = [job for job in repository.list_all() if can_view(g.account, job)]
        return render_template("samples/shipments.html", jobs=jobs)

    @registry.route("/samples/shipments/<request_id>", methods=["GET", "POST"])
    def manifest(request_id):
        job = scoped_job(request_id)
        if request.method == "GET":
            return render_manifest(job)
        if g.account["role"] != "dispatcher":
            abort(403)

        codes = [value.strip() for value in request.form.get("codes", "").splitlines() if value.strip()]
        if not 1 <= len(codes) <= 50 or any(not SAMPLE_CODE.fullmatch(code) for code in codes):
            return render_manifest(job, "Enter 1–50 sample codes, one per line. Use up to 40 letters, digits, dots, dashes or underscores per code.", 400)
        if len({code.casefold() for code in codes}) != len(codes):
            return render_manifest(job, "Each sample code must be unique in this shipment.", 400)
        register_error = repository.register_samples(
            job, [(str(uuid4()), code) for code in codes], g.account["username"],
            request.form.get("revision", ""),
        )
        if register_error:
            return render_manifest(repository.get(request_id), register_error, 409)
        return redirect(url_for(".manifest", request_id=request_id), code=303)

    def scoped_sample(request_id, sample_id):
        job = scoped_job(request_id)
        sample = next((item for item in repository.list_samples(request_id) if item["id"] == sample_id), None)
        if sample is None:
            abort(404)
        return job, sample

    @registry.get("/samples/shipments/<request_id>/labels/<sample_id>")
    def label(request_id, sample_id):
        job, sample = scoped_sample(request_id, sample_id)
        return render_template("samples/label.html", job=job, sample=sample)

    @registry.get("/samples/shipments/<request_id>/labels/<sample_id>/qr.svg")
    def label_qr(request_id, sample_id):
        scoped_sample(request_id, sample_id)
        scheme = "https" if current_app.config["SESSION_COOKIE_SECURE"] else request.scheme
        target = url_for(".manifest", request_id=request_id, _anchor=f"sample-{sample_id}", _external=True, _scheme=scheme)
        output = BytesIO()
        qrcode.make(target, image_factory=SvgPathImage).save(output)
        return Response(output.getvalue(), mimetype="image/svg+xml")

    app.register_blueprint(registry)
