import * as api from './api.js';

let currentDatasetId = null;
let currentDatasetOptions = null;
let currentViewMode = 'grid';
let cachedItems = [];
let onSelectItemCallback = null;

export function setOnSelectItem(fn) {
    onSelectItemCallback = fn;
}

export function getActiveDatasetId() {
    return currentDatasetId;
}

export function getActiveDatasetOptions() {
    return currentDatasetOptions;
}

function applyDatasetTypeControls(options) {
    if (!options) return;
    const formatLabel = (options.format || 'image').toUpperCase();
    document.getElementById('explorerTitle').textContent = `Dataset Explorer (#${currentDatasetId} · ${formatLabel})`;

    // Update Preprocessing / Augmentation button label per dataset type
    const augBtn = document.getElementById('augmentDatasetBtn');
    if (augBtn && options.preprocessing_action) {
        augBtn.textContent = options.preprocessing_action.label;
    }

    // Populate Export formats strictly compatible with this dataset type
    const exportSelect = document.getElementById('exportFormatSelect');
    if (exportSelect && Array.isArray(options.export_formats)) {
        exportSelect.innerHTML = options.export_formats
            .map((fmt) => `<option value="${fmt.value}">${fmt.label}</option>`)
            .join('');
    }

    // Populate Annotation modes compatible with this dataset type
    const modeSelect = document.getElementById('annotationModeSelect');
    if (modeSelect && Array.isArray(options.annotation_modes)) {
        modeSelect.innerHTML = options.annotation_modes
            .map((m) => `<option value="${m.value}">${m.label}</option>`)
            .join('');
        modeSelect.dispatchEvent(new Event('change'));
    }
}

export async function loadExplorer(datasetId) {
    currentDatasetId = datasetId;
    const panel = document.getElementById('explorerPanel');
    if (!datasetId) {
        panel.classList.add('hidden');
        return;
    }
    panel.classList.remove('hidden');

    const optRes = await api.fetchDatasetOptions(datasetId);
    currentDatasetOptions = optRes.ok ? optRes.data : null;
    applyDatasetTypeControls(currentDatasetOptions);

    const split = document.getElementById('explorerSplitFilter').value;
    const search = document.getElementById('explorerSearch').value.trim();
    const { ok, data } = await api.fetchDatasetItems(datasetId, { split, search });
    cachedItems = ok && Array.isArray(data) ? data : [];
    renderExplorerItems(cachedItems);
}

function summarizeItemMeta(item, fmt) {
    let meta = {};
    try {
        meta = JSON.parse(item.metadata_json || '{}');
    } catch {
        meta = {};
    }
    if (fmt === 'image') return item.width ? `${item.width}x${item.height}` : 'Image';
    if (fmt === 'csv') return meta.rows !== undefined ? `${meta.rows} rows · ${meta.columns} cols` : 'CSV';
    if (fmt === 'text') return meta.words !== undefined ? `${meta.words} words · ${meta.lines} lines` : 'Text';
    if (fmt === 'audio') return meta.duration_s !== undefined ? `${meta.duration_s}s · ${meta.sample_rate}Hz` : 'Audio';
    if (fmt === 'video') return `${Math.max(1, Math.round((item.size_bytes || 0) / 1024))} KB video`;
    return fmt.toUpperCase();
}

function renderExplorerItems(items) {
    const container = document.getElementById('explorerItems');
    const fmt = (currentDatasetOptions && currentDatasetOptions.format) || 'image';

    if (!items.length) {
        container.innerHTML = '<div class="muted">No matching items in this dataset.</div>';
        return;
    }

    if (currentViewMode === 'list') {
        const rows = items
            .map(
                (it) => `
            <tr data-item-id="${it.id}" class="clickable-row">
                <td>${it.filename}</td>
                <td>${summarizeItemMeta(it, fmt)}</td>
                <td><span class="pill">${it.split}</span></td>
                <td>${it.label_hint || '—'}</td>
                <td><button type="button" class="btn-secondary" data-annotate-item="${it.id}">${fmt === 'image' ? 'Annotate' : 'Label'}</button></td>
            </tr>
        `,
            )
            .join('');
        container.innerHTML = `<table><thead><tr><th>File</th><th>Details</th><th>Split</th><th>Label Hint</th><th>Action</th></tr></thead><tbody>${rows}</tbody></table>`;
        return;
    }

    container.innerHTML = `<div class="explorer-grid">${items
        .map(
            (it) => `
        <div class="explorer-card" data-item-id="${it.id}">
            <div class="explorer-thumb" id="thumb-${it.id}">
                <span class="pill">${fmt.toUpperCase()}</span>
            </div>
            <div class="explorer-meta">
                <strong>${it.filename}</strong>
                <div class="muted">${summarizeItemMeta(it, fmt)} · ${it.split}</div>
                <button type="button" class="btn-secondary" data-annotate-item="${it.id}">${fmt === 'image' ? 'Annotate' : 'Label'}</button>
            </div>
        </div>
    `,
        )
        .join('')}</div>`;

    if (fmt === 'image') {
        items.forEach(async (it) => {
            const thumb = document.getElementById(`thumb-${it.id}`);
            if (!thumb) return;
            const blobUrl = await api.fetchDatasetItemBlobUrl(currentDatasetId, it.id);
            if (blobUrl) {
                thumb.innerHTML = `<img src="${blobUrl}" alt="${it.filename}" />`;
            } else {
                thumb.innerHTML = '<span class="muted">No preview</span>';
            }
        });
    }
}

function renderInspector(item) {
    const inspector = document.getElementById('explorerInspector');
    if (!item) {
        inspector.innerHTML = '<div class="muted">Select an item to inspect metadata.</div>';
        return;
    }
    const fmt = (currentDatasetOptions && currentDatasetOptions.format) || 'image';
    let parsedMeta = {};
    try {
        parsedMeta = JSON.parse(item.metadata_json || '{}');
    } catch {
        parsedMeta = {};
    }
    const extraRows = Object.entries(parsedMeta)
        .map(([k, v]) => `<div class="muted">${k}: ${Array.isArray(v) ? v.join(', ') : v}</div>`)
        .join('');

    inspector.innerHTML = `
        <h4>${item.filename}</h4>
        <div class="muted">Type: <span class="pill">${fmt.toUpperCase()}</span></div>
        <div class="muted">ID: #${item.id} · Split: ${item.split}</div>
        <div class="muted">Size: ${item.size_bytes} bytes</div>
        ${fmt === 'image' ? `<div class="muted">Dimensions: ${item.width ? `${item.width}x${item.height}` : 'N/A'}</div>` : ''}
        ${extraRows}
        <div class="muted">Label Hint: ${item.label_hint || 'None'}</div>
        <div class="muted" style="word-break:break-all;">SHA-256: ${item.sha256 || 'N/A'}</div>
    `;
}

export function initExplorer() {
    document.getElementById('explorerSearch').addEventListener('input', () => {
        if (currentDatasetId) loadExplorer(currentDatasetId);
    });
    document.getElementById('explorerSplitFilter').addEventListener('change', () => {
        if (currentDatasetId) loadExplorer(currentDatasetId);
    });
    document.getElementById('explorerViewToggle').addEventListener('click', () => {
        currentViewMode = currentViewMode === 'grid' ? 'list' : 'grid';
        document.getElementById('explorerViewToggle').textContent =
            currentViewMode === 'grid' ? 'Switch to List' : 'Switch to Grid';
        renderExplorerItems(cachedItems);
    });
    document.getElementById('explorerItems').addEventListener('click', (event) => {
        const annotateId = event.target.getAttribute('data-annotate-item');
        const card = event.target.closest('[data-item-id]');
        const itemId = Number(annotateId || (card && card.getAttribute('data-item-id')));
        if (!itemId) return;
        const item = cachedItems.find((it) => it.id === itemId);
        renderInspector(item);
        if (annotateId && item && onSelectItemCallback) {
            onSelectItemCallback(currentDatasetId, item);
        }
    });
}
