"""Phase 3 tests: real file storage, image metadata extraction, ZIP import, versioning, splits."""

from __future__ import annotations

import io
import zipfile
from uuid import uuid4

from PIL import Image


def _make_png(width: int = 32, height: int = 24, color: tuple[int, int, int] = (200, 40, 40)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (width, height), color).save(buf, format="PNG")
    return buf.getvalue()


def test_real_image_upload_metadata_and_file_download(client, auth_headers):
    img_bytes = _make_png(64, 48, (30, 120, 220))
    res = client.post(
        "/api/v1/projects/1/datasets/upload",
        files=[("files", ("part_01.png", img_bytes, "image/png"))],
        headers=auth_headers,
    )
    assert res.status_code == 200
    dataset_id = res.json()["dataset"]["id"]

    items_res = client.get(f"/api/v1/datasets/{dataset_id}/items", headers=auth_headers)
    assert items_res.status_code == 200
    items = items_res.json()
    assert len(items) == 1
    item = items[0]
    assert item["width"] == 64
    assert item["height"] == 48
    assert item["size_bytes"] == len(img_bytes)
    assert len(item["sha256"]) == 64

    dl = client.get(f"/api/v1/datasets/{dataset_id}/items/{item['id']}/file", headers=auth_headers)
    assert dl.status_code == 200
    assert dl.content == img_bytes


def test_zip_import_version_snapshot_and_split_rebalance(client, auth_headers):
    archive_buf = io.BytesIO()
    with zipfile.ZipFile(archive_buf, "w") as zf:
        zf.writestr("defect/img1.png", _make_png(40, 40, (255, 0, 0)))
        zf.writestr("defect/img2.png", _make_png(40, 40, (240, 10, 10)))
        zf.writestr("ok/img3.png", _make_png(40, 40, (0, 200, 0)))
        zf.writestr("ok/img4.png", _make_png(40, 40, (10, 220, 10)))

    ds_name = f"factory-zip-{uuid4().hex[:6]}"
    imported = client.post(
        f"/api/v1/projects/1/datasets/import?name={ds_name}",
        files=[("files", ("batch.zip", archive_buf.getvalue(), "application/zip"))],
        headers=auth_headers,
    )
    assert imported.status_code == 200
    assert imported.json()["uploaded_count"] == 4
    ds_id = imported.json()["dataset"]["id"]

    items = client.get(f"/api/v1/datasets/{ds_id}/items", headers=auth_headers).json()
    label_hints = {it["label_hint"] for it in items}
    assert label_hints == {"defect", "ok"}

    splits = client.post(
        f"/api/v1/datasets/{ds_id}/splits",
        json={"train_ratio": 0.5, "val_ratio": 0.25},
        headers=auth_headers,
    )
    assert splits.status_code == 200
    assert sum(splits.json().values()) == 4

    snap = client.post(f"/api/v1/datasets/{ds_id}/snapshot", json={}, headers=auth_headers)
    assert snap.status_code == 200
    snap_ds = snap.json()
    assert snap_ds["version"] == 2
    assert snap_ds["parent_version_id"] == ds_id
    assert snap_ds["items"] == 4
