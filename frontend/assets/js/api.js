import { clearSession, setSession, state } from './state.js';

const apiBase = window.location.origin.startsWith('http')
    ? `${window.location.origin}/api/v1`
    : 'http://127.0.0.1:8000/api/v1';

export function extractErrorMessage(payload, fallback = 'Request failed') {
    if (!payload) return fallback;
    return payload.message || payload.detail || fallback;
}

export function authHeaders(addJson = true) {
    const headers = {};
    if (state.accessToken) {
        headers.Authorization = `Bearer ${state.accessToken}`;
    }
    if (addJson) {
        headers['Content-Type'] = 'application/json';
    }
    return headers;
}

export async function refreshSession() {
    if (!state.refreshToken) return false;
    const response = await fetch(`${apiBase}/auth/refresh`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ refresh_token: state.refreshToken }),
    });
    if (!response.ok) {
        clearSession();
        return false;
    }
    const data = await response.json();
    setSession(data.user, data.access_token, data.refresh_token);
    return true;
}

async function authorizedFetch(path, options = {}, addJson = true) {
    const buildInit = () => ({
        ...options,
        headers: {
            ...authHeaders(addJson),
            ...(options.headers || {}),
        },
    });

    let response = await fetch(`${apiBase}${path}`, buildInit());
    if (response.status === 401 && state.refreshToken) {
        const refreshed = await refreshSession();
        if (refreshed) {
            response = await fetch(`${apiBase}${path}`, buildInit());
        }
    }
    const data = await response.json().catch(() => ({}));
    return { ok: response.ok, status: response.status, data };
}

export async function login(email, password) {
    const response = await fetch(`${apiBase}/auth/login`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ email, password }),
    });
    return { ok: response.ok, data: await response.json().catch(() => ({})) };
}

export async function register(name, email, password) {
    const response = await fetch(`${apiBase}/auth/register`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ name, email, password }),
    });
    return { ok: response.ok, data: await response.json().catch(() => ({})) };
}

export async function logout() {
    if (!state.accessToken) {
        clearSession();
        return { ok: true };
    }
    const response = await fetch(`${apiBase}/auth/logout`, {
        method: 'POST',
        headers: authHeaders(),
        body: JSON.stringify({ refresh_token: state.refreshToken }),
    });
    clearSession();
    return { ok: response.ok };
}

export async function fetchDashboard(orgId = null) {
    const query = orgId ? `?organization_id=${orgId}` : '';
    return authorizedFetch(`/dashboard${query}`, {}, false);
}

export async function fetchOrganizations() {
    return authorizedFetch('/organizations', {}, false);
}

export async function createOrganization(name) {
    return authorizedFetch('/organizations', {
        method: 'POST',
        body: JSON.stringify({ name }),
    });
}

export async function fetchOrgMembers(orgId) {
    return authorizedFetch(`/organizations/${orgId}/members`, {}, false);
}

export async function inviteOrgMember(orgId, email, role) {
    return authorizedFetch(`/organizations/${orgId}/members`, {
        method: 'POST',
        body: JSON.stringify({ email, role }),
    });
}

export async function updateOrgMemberRole(orgId, userId, role) {
    return authorizedFetch(`/organizations/${orgId}/members/${userId}`, {
        method: 'PUT',
        body: JSON.stringify({ role }),
    });
}

export async function createProject(name, description, organizationId = null) {
    const payload = { name, description };
    if (organizationId) payload.organization_id = Number(organizationId);
    return authorizedFetch('/projects', {
        method: 'POST',
        body: JSON.stringify(payload),
    });
}

export async function fetchDatasetTypes() {
    return authorizedFetch('/datasets/types', {}, false);
}

export async function fetchDatasetOptions(datasetId) {
    return authorizedFetch(`/datasets/${datasetId}/options`, {}, false);
}

export async function fetchProjectDatasets(projectId) {
    return authorizedFetch(`/projects/${projectId}/datasets`, {}, false);
}

export async function validateDataset(datasetId) {
    return authorizedFetch(`/datasets/${datasetId}/validate`, { method: 'POST' }, false);
}

export async function remediateDataset(datasetId) {
    return authorizedFetch(`/datasets/${datasetId}/remediate`, {
        method: 'POST',
        body: JSON.stringify({
            remove_corrupt: true,
            remove_duplicates: true,
            rebalance_splits: true,
        }),
    });
}

export async function fetchDatasetItems(datasetId, { split = '', search = '' } = {}) {
    const params = new URLSearchParams();
    if (split) params.set('split', split);
    if (search) params.set('search', search);
    const qs = params.toString() ? `?${params.toString()}` : '';
    return authorizedFetch(`/datasets/${datasetId}/items${qs}`, {}, false);
}

export async function fetchDatasetItemBlobUrl(datasetId, itemId) {
    const response = await fetch(`${apiBase}/datasets/${datasetId}/items/${itemId}/file`, {
        headers: authHeaders(false),
    });
    if (!response.ok) return null;
    const blob = await response.blob();
    return URL.createObjectURL(blob);
}

export async function fetchAnnotations(datasetId, itemId = null) {
    const qs = itemId ? `?item_id=${itemId}` : '';
    return authorizedFetch(`/datasets/${datasetId}/annotations${qs}`, {}, false);
}

export async function createAnnotation(datasetId, payload) {
    return authorizedFetch(`/datasets/${datasetId}/annotations`, {
        method: 'POST',
        body: JSON.stringify(payload),
    });
}

export async function deleteAnnotation(annotationId) {
    return authorizedFetch(`/annotations/${annotationId}`, { method: 'DELETE' }, false);
}

export async function autoLabelDataset(datasetId, defaultLabel = 'object') {
    return authorizedFetch(`/datasets/${datasetId}/auto-label`, {
        method: 'POST',
        body: JSON.stringify({ default_label: defaultLabel, confidence_threshold: 0.5 }),
    });
}

export async function augmentDataset(datasetId, payload) {
    return authorizedFetch(`/datasets/${datasetId}/augment`, {
        method: 'POST',
        body: JSON.stringify(payload),
    });
}

export async function downloadDatasetExport(datasetId, format = 'coco') {
    const response = await fetch(`${apiBase}/datasets/${datasetId}/export?format=${format}`, {
        method: 'POST',
        headers: authHeaders(false),
    });
    if (!response.ok) return false;
    const blob = await response.blob();
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = `dataset_${datasetId}_${format}.zip`;
    link.click();
    URL.revokeObjectURL(url);
    return true;
}

export async function uploadDatasetFiles(
    projectId,
    files,
    datasetFormat = 'image',
    datasetName = 'uploaded-dataset',
) {
    const formData = new FormData();
    formData.append('dataset_format', datasetFormat);
    formData.append('dataset_name', datasetName || 'uploaded-dataset');
    Array.from(files).forEach((file) => formData.append('files', file));
    return authorizedFetch(
        `/projects/${projectId}/datasets/upload`,
        {
            method: 'POST',
            body: formData,
        },
        false,
    );
}

export async function fetchModelZoo(task = '', datasetType = '') {
    const params = new URLSearchParams();
    if (task) params.set('task', task);
    if (datasetType) params.set('dataset_type', datasetType);
    const qs = params.toString() ? `?${params.toString()}` : '';
    return authorizedFetch(`/model-zoo${qs}`, {}, false);
}

export async function createTrainingRun(projectId, payload) {
    return authorizedFetch(`/projects/${projectId}/training-runs`, {
        method: 'POST',
        body: JSON.stringify(payload),
    });
}

export async function fetchTrainingRuns() {
    return authorizedFetch('/trainings', {}, false);
}

export async function fetchTrainingMetrics(runId) {
    return authorizedFetch(`/trainings/${runId}/metrics`, {}, false);
}

export async function fetchTrainingLogs(runId) {
    return authorizedFetch(`/trainings/${runId}/logs`, {}, false);
}

export async function controlTrainingRun(runId, action) {
    return authorizedFetch(`/trainings/${runId}/${action}`, { method: 'POST' }, false);
}

export async function submitEvaluation(projectId, payload) {
    return authorizedFetch(`/projects/${projectId}/evaluation`, {
        method: 'POST',
        body: JSON.stringify(payload),
    });
}

export async function runAutoEvaluation(runId) {
    return authorizedFetch(`/trainings/${runId}/evaluate`, { method: 'POST' }, false);
}

export async function fetchRegisteredModels() {
    return authorizedFetch('/models', {}, false);
}

export async function registerModel(payload) {
    return authorizedFetch('/models', {
        method: 'POST',
        body: JSON.stringify(payload),
    });
}

export async function exportModel(modelId, format = 'onnx') {
    return authorizedFetch(`/models/${modelId}/export`, {
        method: 'POST',
        body: JSON.stringify({ format }),
    });
}

export async function createDeployment(projectId, payload) {
    return authorizedFetch(`/projects/${projectId}/deployments`, {
        method: 'POST',
        body: JSON.stringify(payload),
    });
}

export async function fetchDeployments() {
    return authorizedFetch('/deployments', {}, false);
}

export async function scaleDeployment(deploymentId, replicas) {
    return authorizedFetch(`/deployments/${deploymentId}/scale`, {
        method: 'POST',
        body: JSON.stringify({ replicas }),
    });
}

export async function rollbackDeployment(deploymentId) {
    return authorizedFetch(`/deployments/${deploymentId}/rollback`, {
        method: 'POST',
        body: JSON.stringify({}),
    });
}

export async function runLiveInference(deploymentId, file) {
    const formData = new FormData();
    formData.append('deployment_id', String(deploymentId));
    formData.append('file', file);
    return authorizedFetch('/inference', { method: 'POST', body: formData }, false);
}

export async function askAssistant(projectId, question) {
    return authorizedFetch('/assistant/advise', {
        method: 'POST',
        body: JSON.stringify({ project_id: Number(projectId), question }),
    });
}

export async function fetchNotifications() {
    return authorizedFetch('/notifications', {}, false);
}

export async function markNotificationRead(id) {
    return authorizedFetch(`/notifications/${id}/read`, { method: 'POST' }, false);
}

export async function createApiKey(name) {
    return authorizedFetch('/api-keys', { method: 'POST', body: JSON.stringify({ name }) });
}

export async function fetchAdminOverview() {
    return authorizedFetch('/admin/overview', {}, false);
}

export async function fetchAdminAuditLogs() {
    return authorizedFetch('/admin/audit-logs?limit=10', {}, false);
}
