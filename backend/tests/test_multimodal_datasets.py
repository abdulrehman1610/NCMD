"""Tests verifying dataset-type-aware ingestion, validation, preprocessing, export, and Model Zoo filtering."""

from __future__ import annotations

import io
import json
import struct
import wave
import zipfile


def _make_wav_bytes(sample_rate: int = 8000, frames: int = 800) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(struct.pack("<" + "h" * frames, *([0] * frames)))
    return buf.getvalue()


def test_dataset_types_catalog_and_model_zoo_filtering(client):
    res = client.get("/api/v1/datasets/types")
    assert res.status_code == 200
    types = {t["id"]: t for t in res.json()["types"]}
    assert set(types.keys()) == {"image", "video", "csv", "audio", "text"}

    # CSV options should not include image-only formats like coco/yolo
    csv_exports = {f["value"] for f in types["csv"]["export_formats"]}
    assert csv_exports == {"csv", "jsonl"}

    # Model Zoo filters cleanly by dataset_type
    audio_models = client.get("/api/v1/model-zoo?dataset_type=audio").json()["models"]
    assert any("Whisper" in m["name"] for m in audio_models)
    assert all(m["task"] == "audio" for m in audio_models)

    text_models = client.get("/api/v1/model-zoo?dataset_type=text").json()["models"]
    assert any("BERT" in m["name"] for m in text_models)
    assert all(m["task"] == "nlp" for m in text_models)

    csv_models = client.get("/api/v1/model-zoo?dataset_type=csv").json()["models"]
    assert all(m["task"] == "tabular" for m in csv_models)


def test_csv_dataset_validation_cleaning_and_jsonl_export(client, auth_headers):
    csv_data = b"feature_a,feature_b,label\n1.0,2.0,ok\n1.0,2.0,ok\n,,\n3.5,4.2,defect\n"
    up = client.post(
        "/api/v1/projects/1/datasets/upload",
        data={"dataset_format": "csv", "dataset_name": "sensors-csv"},
        files=[("files", ("sensors.csv", csv_data, "text/csv"))],
        headers=auth_headers,
    )
    assert up.status_code == 200
    ds = up.json()["dataset"]
    assert ds["format"] == "csv"

    opts = client.get(f"/api/v1/datasets/{ds['id']}/options", headers=auth_headers)
    assert opts.status_code == 200
    assert opts.json()["preprocessing_action"]["operation"] == "csv_clean"

    val = client.post(f"/api/v1/datasets/{ds['id']}/validate", headers=auth_headers)
    assert val.status_code == 200
    # Valid CSV (not flagged as corrupt image!), warns about empty cells
    assert val.json()["corrupt_count"] == 0

    cleaned = client.post(
        f"/api/v1/datasets/{ds['id']}/augment",
        json={"drop_empty_rows": True, "deduplicate_rows": True},
        headers=auth_headers,
    )
    assert cleaned.status_code == 200
    cleaned_id = cleaned.json()["id"]
    items = client.get(f"/api/v1/datasets/{cleaned_id}/items", headers=auth_headers).json()
    meta = json.loads(items[0]["metadata_json"])
    assert meta["rows"] == 2
    assert meta["cleaned"] is True

    exp = client.post(f"/api/v1/datasets/{cleaned_id}/export?format=jsonl", headers=auth_headers)
    assert exp.status_code == 200
    with zipfile.ZipFile(io.BytesIO(exp.content)) as zf:
        assert "dataset.jsonl" in zf.namelist()


def test_text_audio_and_video_datasets_validate_according_to_modality(client, auth_headers):
    # Text dataset
    txt_up = client.post(
        "/api/v1/projects/1/datasets/upload",
        data={"dataset_format": "text", "dataset_name": "reviews-nlp"},
        files=[("files", ("review.txt", b"  GREAT   Product!!  \n", "text/plain"))],
        headers=auth_headers,
    )
    assert txt_up.status_code == 200
    txt_ds_id = txt_up.json()["dataset"]["id"]
    txt_val = client.post(f"/api/v1/datasets/{txt_ds_id}/validate", headers=auth_headers)
    assert txt_val.status_code == 200
    assert txt_val.json()["corrupt_count"] == 0

    txt_clean = client.post(
        f"/api/v1/datasets/{txt_ds_id}/augment",
        json={"lowercase_text": True, "strip_extra_whitespace": True},
        headers=auth_headers,
    ).json()
    txt_item = client.get(f"/api/v1/datasets/{txt_clean['id']}/items", headers=auth_headers).json()[0]
    dl = client.get(f"/api/v1/datasets/{txt_clean['id']}/items/{txt_item['id']}/file", headers=auth_headers)
    assert dl.content == b"great product!!"

    # Audio dataset (real WAV)
    wav_up = client.post(
        "/api/v1/projects/1/datasets/upload",
        data={"dataset_format": "audio", "dataset_name": "speech-wav"},
        files=[("files", ("clip.wav", _make_wav_bytes(), "audio/wav"))],
        headers=auth_headers,
    )
    assert wav_up.status_code == 200
    wav_ds_id = wav_up.json()["dataset"]["id"]
    wav_item = client.get(f"/api/v1/datasets/{wav_ds_id}/items", headers=auth_headers).json()[0]
    wav_meta = json.loads(wav_item["metadata_json"])
    assert wav_meta["sample_rate"] == 8000
    assert wav_meta["channels"] == 1
    wav_val = client.post(f"/api/v1/datasets/{wav_ds_id}/validate", headers=auth_headers)
    assert wav_val.json()["corrupt_count"] == 0

    # Video dataset (MP4 ftyp container header)
    mp4_bytes = b"\x00\x00\x00\x18ftypisom\x00\x00\x02\x00isomiso2"
    vid_up = client.post(
        "/api/v1/projects/1/datasets/upload",
        data={"dataset_format": "video", "dataset_name": "clips-mp4"},
        files=[("files", ("line.mp4", mp4_bytes, "video/mp4"))],
        headers=auth_headers,
    )
    assert vid_up.status_code == 200
    vid_ds_id = vid_up.json()["dataset"]["id"]
    vid_val = client.post(f"/api/v1/datasets/{vid_ds_id}/validate", headers=auth_headers)
    assert vid_val.json()["corrupt_count"] == 0
