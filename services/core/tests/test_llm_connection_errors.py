from functools import partial

from fastapi import FastAPI
from fastapi.testclient import TestClient
import httpx
import pytest

from core.app.api import jobs, settings
from core.db.session import init_db, reset_db_for_tests
from core.llm.active_test import LLMActiveTestError, run_llm_connectivity_test


def test_settings_returns_original_provider_error_and_job_preflight_keeps_its_contract(monkeypatch, tmp_path):
	monkeypatch.setenv("DATA_DIR", str(tmp_path))
	reset_db_for_tests()
	init_db()

	def provider_response(request):
		assert request.url.path == "/v1/chat/completions"
		return httpx.Response(429, json={"error": {
			"message": "No API credits available.",
			"code": "credit_balance_exhausted",
			"type": "insufficient_quota",
		}})

	probe = partial(run_llm_connectivity_test, transport=httpx.MockTransport(provider_response))
	monkeypatch.setattr(settings, "run_llm_connectivity_test", probe)
	monkeypatch.setattr(jobs, "run_llm_connectivity_test", probe)
	app = FastAPI()
	app.include_router(settings.router, prefix="/api/v1")
	app.include_router(jobs.router, prefix="/api/v1")

	try:
		with TestClient(app) as client:
			assert client.put("/api/v1/settings/llm/providers/openai/secret", json={"apiKey": "fake-key"}).is_success
			selection = {"providerId": "openai", "modelId": "gpt-4o"}
			assert client.put("/api/v1/settings/llm/active", json=selection).is_success
			for test_path in ("active/test", "providers/openai/test"):
				response = client.post(f"/api/v1/settings/llm/{test_path}", json={"modelId": "gpt-4o"})
				assert response.status_code == 503
				error = response.json()["error"]
				assert error["message"] == "No API credits available."
				assert error["details"] == {
					"reason": "provider_unavailable",
					"providerStatus": 429,
					"providerCode": "credit_balance_exhausted",
					"providerType": "insufficient_quota",
				}

			response = client.post("/api/v1/jobs", json={
				"sourceType": "bilibili",
				"sourceUrl": "https://www.bilibili.com/video/BV1xx411c7mD",
			})
			assert response.status_code == 400
			assert response.json()["error"]["details"] == {"reason": "provider_unavailable"}
	finally:
		reset_db_for_tests()


@pytest.mark.parametrize(
	("response", "message", "reason"),
	[
		(httpx.Response(429, text="Slow down.\nTry again later."), "Slow down.\nTry again later.", "provider_unavailable"),
		(httpx.Response(429), "Provider returned HTTP 429", "provider_unavailable"),
		(httpx.Response(429, text="<!doctype html><html>Proxy block</html>"), "Provider returned HTTP 429", "provider_unavailable"),
		(httpx.Response(429, text="x" * (16 * 1024 + 1)), "Provider returned HTTP 429", "provider_unavailable"),
		(httpx.Response(401, json={"error": {"message": "Key revoked."}}), "Key revoked.", "invalid_credentials"),
	],
)
def test_connectivity_probe_preserves_http_status(response, message, reason):
	with pytest.raises(LLMActiveTestError) as caught:
		run_llm_connectivity_test(
			base_url="https://provider.example/v1",
			api_key="fake-key",
			model="demo",
			transport=httpx.MockTransport(lambda _: response),
		)
	assert caught.value.message == message
	assert caught.value.reason == reason
	assert caught.value.provider_status == response.status_code


def test_connectivity_probe_reports_timeout_without_upstream_http_status():
	def on_request(request):
		raise httpx.ConnectTimeout("mock timeout", request=request)

	with pytest.raises(LLMActiveTestError) as caught:
		run_llm_connectivity_test(
			base_url="https://provider.example/v1",
			api_key="fake-key",
			model="demo",
			transport=httpx.MockTransport(on_request),
		)
	assert caught.value.message == "Timed out connecting to the provider."
	assert caught.value.provider_status is None
