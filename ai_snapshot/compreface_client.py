"""Existing API response handling, no embedded key or private URL."""
import hashlib,math,time
import requests

def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()

def classify_response(data):
    """Keep only evidence needed for scores, detection status and model version."""
    results = data.get("result")
    if not isinstance(results, list):
        return {"status": "service_error", "similarity": None,
                "reason": "missing_result_list"}
    if len(results) != 1:
        return {"status": "detection_failed", "similarity": None,
                "source_faces": len(results)}
    matches = results[0].get("face_matches")
    if not isinstance(matches, list) or len(matches) != 1:
        return {"status": "detection_failed", "similarity": None,
                "source_faces": 1, "target_matches": len(matches) if isinstance(matches, list) else 0}
    similarity = matches[0].get("similarity")
    if (isinstance(similarity, bool) or not isinstance(similarity, (int, float))
            or not math.isfinite(similarity)):
        return {"status": "service_error", "similarity": None,
                "reason": "missing_similarity"}
    return {"status": "ok", "similarity": float(similarity),
            "plugins_versions": data.get("plugins_versions") or results[0].get("plugins_versions")}

def verify_one(session, url, key, reference, candidate, params, timeout):
    started = time.perf_counter()
    try:
        with candidate.open("rb") as source, reference.open("rb") as target:
            response = session.post(
                url, headers={"x-api-key": key}, params=params,
                files={"source_image": (candidate.name, source, "image/png"),
                       "target_image": (reference.name, target, "image/png")},
                timeout=timeout)
        if not response.ok:
            # Some CompreFace versions report missing faces as HTTP 400. Do not
            # persist the response body: errors may echo the API key.
            message = response.text.lower()
            no_face = response.status_code == 400 and any(
                phrase in message for phrase in ("no face", "face not found", "cannot detect face"))
            status = ("verification_service_not_found" if response.status_code == 404
                      else "detection_failed" if no_face else "service_error")
            result = {"status": status,
                      "similarity": None, "http_status": response.status_code}
        else:
            try:
                result = classify_response(response.json())
            except (ValueError, TypeError):
                result = {"status": "service_error", "similarity": None,
                          "reason": "invalid_json"}
    except requests.RequestException as exc:
        result = {"status": "service_error", "similarity": None,
                  "reason": type(exc).__name__}
    result["elapsed_ms"] = round((time.perf_counter() - started) * 1000)
    return result

def check_service_identity(session, base_url, timeout):
    """Do not transmit an API key to an unrelated service on the same port."""
    try:
        response = session.get(base_url.rstrip("/") + "/", timeout=timeout)
    except requests.RequestException as exc:
        raise ValueError(f"CompreFace 網址無法連線：{type(exc).__name__}") from exc
    if not response.ok or "compreface" not in response.text[:10000].lower():
        raise ValueError("指定網址的首頁不是 CompreFace；請確認 Windows 的正確網址與埠號")
