import * as api from './api.js';
import { initAnnotator, openAnnotator } from './annotator.js';
import { getActiveDatasetId, getActiveDatasetOptions, initExplorer, loadExplorer, setOnSelectItem } from './explorer.js';
import { clearSession, loadStoredSession, setSession, state } from './state.js';
import { initTrainingMonitor, refreshTrainingMonitor } from './training_monitor.js';
import { getDatasetTypeProfileById, initWizard, loadModelZoo, setOnWizardComplete } from './wizard.js';
import {
    navigateToSection,
    populateProjectSelectors,
    renderAuthState,
    renderDatasetsList,
    renderOrgMembers,
    renderOrganizations,
    renderProjects,
    renderSummary,
    renderValidationReport,
    showAuthFeedback,
    switchAuthTab,
} from './ui.js';

function requireSignedIn() {
    if (!state.currentUser) {
        showAuthFeedback('Please sign in first.');
        return false;
    }
    return true;
}

export async function loadOrganizations() {
    if (!state.accessToken) return;
    const { ok, data } = await api.fetchOrganizations();
    if (!ok || !Array.isArray(data)) return;
    if (!state.activeOrgId && data.length) {
        state.activeOrgId = data[0].id;
    }
    renderOrganizations(data, state.activeOrgId);
    if (state.activeOrgId) {
        const membersRes = await api.fetchOrgMembers(state.activeOrgId);
        if (membersRes.ok) renderOrgMembers(membersRes.data);
    }
}

async function loadModelRegistry() {
    const { ok, data } = await api.fetchRegisteredModels();
    const el = document.getElementById('modelRegistryView');
    if (!ok || !Array.isArray(data) || !data.length) {
        el.innerHTML = '<div class="muted">No registered models yet.</div>';
        return;
    }
    const rows = data
        .map(
            (m) => `
        <tr>
            <td>#${m.id} ${m.name}</td>
            <td>v${m.version}</td>
            <td>${m.framework}</td>
            <td><span class="pill">${m.status}</span></td>
            <td><button type="button" class="btn-secondary" data-export-model="${m.id}">Export ONNX</button></td>
        </tr>
    `,
        )
        .join('');
    el.innerHTML = `<h4>Model Registry</h4><table><thead><tr><th>Model</th><th>Version</th><th>Framework</th><th>Status</th><th>Action</th></tr></thead><tbody>${rows}</tbody></table>`;
}

async function loadDeploymentsConsole() {
    const { ok, data } = await api.fetchDeployments();
    const tableEl = document.getElementById('deploymentsTableView');
    const selectEl = document.getElementById('inferenceDeploymentSelect');
    if (!ok || !Array.isArray(data) || !data.length) {
        tableEl.innerHTML = '<div class="muted">No active deployments yet.</div>';
        return;
    }
    selectEl.innerHTML =
        '<option value="">Select deployment</option>' +
        data.map((d) => `<option value="${d.id}">#${d.id} ${d.name} (${d.environment} v${d.version})</option>`).join('');
    const rows = data
        .map(
            (d) => `
        <tr>
            <td>#${d.id} ${d.name}</td>
            <td>${d.environment}</td>
            <td>v${d.version}</td>
            <td>${d.replicas}x</td>
            <td>${d.request_count} req · ${d.avg_latency_ms}ms</td>
            <td><span class="pill">${d.status}</span></td>
            <td>
                <button type="button" class="btn-secondary" data-scale-dep="${d.id}" data-next-replicas="${d.replicas + 1}">Scale +1</button>
                <button type="button" class="btn-secondary" data-rollback-dep="${d.id}">Rollback</button>
            </td>
        </tr>
    `,
        )
        .join('');
    tableEl.innerHTML = `<table><thead><tr><th>Name</th><th>Env</th><th>Version</th><th>Replicas</th><th>Traffic</th><th>Status</th><th>Actions</th></tr></thead><tbody>${rows}</tbody></table>`;
}

async function loadNotifications() {
    const { ok, data } = await api.fetchNotifications();
    const el = document.getElementById('notificationsView');
    if (!ok || !Array.isArray(data) || !data.length) {
        el.innerHTML = '<div class="muted">All caught up — no notifications yet.</div>';
        return;
    }
    el.innerHTML = data
        .slice(0, 8)
        .map(
            (n) => `
        <div class="card" style="margin-bottom:8px;padding:12px;">
            <div><strong>${n.title}</strong> <span class="pill">${n.category}</span> ${n.is_read ? '<span class="muted">(read)</span>' : `<button type="button" class="btn-secondary" data-read-notif="${n.id}" style="padding:2px 8px;font-size:0.75rem;">Mark read</button>`}</div>
            <div class="muted">${n.message}</div>
        </div>
    `,
        )
        .join('');
}

export async function loadDashboard() {
    if (!state.accessToken) {
        return;
    }
    await loadOrganizations();
    await loadModelZoo();
    const { ok, status, data } = await api.fetchDashboard(state.activeOrgId);
    if (!ok) {
        if (status === 401) {
            clearSession();
            renderAuthState(null);
            showAuthFeedback('Your session expired. Please sign in again.');
        }
        return;
    }
    renderSummary(data);
    renderProjects(data.recent_projects);
    populateProjectSelectors(data.recent_projects);
    await refreshTrainingMonitor();
    await loadModelRegistry();
    await loadDeploymentsConsole();
    await loadNotifications();
}

async function loadDatasets(projectId) {
    const { ok, data } = await api.fetchProjectDatasets(projectId);
    if (ok) {
        renderDatasetsList(data);
    }
}

function bindEvents() {
    document.querySelectorAll('.nav-item').forEach((btn) => {
        btn.addEventListener('click', () => {
            const target = btn.getAttribute('data-nav');
            if (target) navigateToSection(target);
        });
    });

    const fillDemoBtn = document.getElementById('fillDemoBtn');
    if (fillDemoBtn) {
        fillDemoBtn.addEventListener('click', () => {
            document.getElementById('loginEmail').value = 'demo@visionstudio.ai';
            document.getElementById('loginPassword').value = 'password123';
        });
    }

    document.getElementById('projectSelect').addEventListener('change', (event) => {
        if (event.target.value) loadDatasets(event.target.value);
    });

    document.getElementById('datasetTypeSelect').addEventListener('change', (event) => {
        const selectedType = event.target.value;
        const profile = getDatasetTypeProfileById(selectedType);
        const inputEl = document.getElementById('uploadInput');
        const hintEl = document.getElementById('datasetTypeHint');
        if (profile) {
            inputEl.setAttribute('accept', profile.accept);
            hintEl.textContent = profile.upload_hint;
        }
    });

    document.getElementById('loginTabBtn').addEventListener('click', () => switchAuthTab('login'));
    document.getElementById('registerTabBtn').addEventListener('click', () => switchAuthTab('register'));
    document.getElementById('refreshDashboardBtn').addEventListener('click', loadDashboard);
    document.getElementById('orgSwitcher').addEventListener('change', async (event) => {
        state.activeOrgId = Number(event.target.value);
        await loadDashboard();
    });

    document.getElementById('orgForm').addEventListener('submit', async (event) => {
        event.preventDefault();
        if (!requireSignedIn()) return;
        const name = document.getElementById('orgName').value;
        const { ok, data } = await api.createOrganization(name);
        if (ok) {
            state.activeOrgId = data.id;
            document.getElementById('orgForm').reset();
            document.getElementById('teamStatus').textContent = `Organization "${data.name}" created.`;
            await loadDashboard();
        } else {
            document.getElementById('teamStatus').textContent = api.extractErrorMessage(data, 'Could not create organization.');
        }
    });

    document.getElementById('inviteForm').addEventListener('submit', async (event) => {
        event.preventDefault();
        if (!requireSignedIn() || !state.activeOrgId) return;
        const email = document.getElementById('inviteEmail').value;
        const role = document.getElementById('inviteRole').value;
        const { ok, data } = await api.inviteOrgMember(state.activeOrgId, email, role);
        if (ok) {
            document.getElementById('inviteForm').reset();
            document.getElementById('teamStatus').textContent = `Invited ${data.email} as ${data.role}.`;
            await loadOrganizations();
        } else {
            document.getElementById('teamStatus').textContent = api.extractErrorMessage(data, 'Invite failed.');
        }
    });

    document.getElementById('logoutBtn').addEventListener('click', async () => {
        await api.logout();
        renderAuthState(null);
        showAuthFeedback('You have signed out cleanly.', 'success');
    });

    document.getElementById('loginForm').addEventListener('submit', async (event) => {
        event.preventDefault();
        showAuthFeedback('');
        const email = document.getElementById('loginEmail').value;
        const password = document.getElementById('loginPassword').value;
        const { ok, data } = await api.login(email, password);
        if (ok) {
            setSession(data.user, data.access_token, data.refresh_token);
            renderAuthState(data.user);
            await loadDashboard();
        } else {
            showAuthFeedback(api.extractErrorMessage(data, 'Login failed'));
        }
    });

    document.getElementById('registerForm').addEventListener('submit', async (event) => {
        event.preventDefault();
        showAuthFeedback('');
        const name = document.getElementById('registerName').value;
        const email = document.getElementById('registerEmail').value;
        const password = document.getElementById('registerPassword').value;
        const { ok, data } = await api.register(name, email, password);
        if (ok) {
            setSession(data.user, data.access_token, data.refresh_token);
            document.getElementById('registerForm').reset();
            renderAuthState(data.user);
            await loadDashboard();
        } else {
            showAuthFeedback(api.extractErrorMessage(data, 'Registration failed'));
        }
    });

    document.getElementById('projectForm').addEventListener('submit', async (event) => {
        event.preventDefault();
        if (!requireSignedIn()) return;
        const name = document.getElementById('projectName').value;
        const description = document.getElementById('projectDescription').value;
        const { ok, data } = await api.createProject(name, description, state.activeOrgId);
        if (ok) {
            document.getElementById('projectForm').reset();
            await loadDashboard();
            await loadDatasets(data.id);
        }
    });

    document.getElementById('uploadForm').addEventListener('submit', async (event) => {
        event.preventDefault();
        if (!requireSignedIn()) return;
        const projectId = document.getElementById('projectSelect').value;
        const datasetType = document.getElementById('datasetTypeSelect').value || 'image';
        const datasetName = document.getElementById('datasetNameInput').value.trim() || `${datasetType}-dataset`;
        const files = document.getElementById('uploadInput').files;
        if (!projectId) {
            document.getElementById('uploadStatus').textContent = 'Select a project first.';
            return;
        }
        if (!files.length) {
            document.getElementById('uploadStatus').textContent = 'Select at least one file.';
            return;
        }
        const { ok, data } = await api.uploadDatasetFiles(projectId, files, datasetType, datasetName);
        if (ok) {
            document.getElementById('uploadStatus').textContent = `${data.uploaded_count} ${datasetType} file(s) uploaded into "${data.dataset.name}".`;
            await loadDashboard();
            await loadDatasets(projectId);
        } else {
            document.getElementById('uploadStatus').textContent = api.extractErrorMessage(data, 'Upload failed.');
        }
    });

    document.getElementById('datasetsView').addEventListener('click', async (event) => {
        const exploreId = event.target.getAttribute('data-explore-ds');
        const validateId = event.target.getAttribute('data-validate-ds');
        const remediateId = event.target.getAttribute('data-remediate-ds');
        if (exploreId) {
            await loadExplorer(Number(exploreId));
        } else if (validateId) {
            const { ok, data } = await api.validateDataset(validateId);
            if (ok) renderValidationReport(data);
        } else if (remediateId) {
            const { ok, data } = await api.remediateDataset(remediateId);
            if (ok) {
                renderValidationReport(data.validation);
                const projectId = document.getElementById('projectSelect').value;
                if (projectId) await loadDatasets(projectId);
            }
        }
    });

    document.getElementById('autoLabelDatasetBtn').addEventListener('click', async () => {
        const dsId = getActiveDatasetId();
        if (!dsId) return;
        const label = document.getElementById('annotationLabelInput').value.trim() || 'object';
        const { ok, data } = await api.autoLabelDataset(dsId, label);
        if (ok) {
            document.getElementById('annotationStatus').textContent = `Auto-labeled ${data.created_count} item(s).`;
            await loadExplorer(dsId);
        }
    });

    document.getElementById('augmentDatasetBtn').addEventListener('click', async () => {
        const dsId = getActiveDatasetId();
        if (!dsId) return;
        const opts = getActiveDatasetOptions();
        const defaults =
            (opts && opts.preprocessing_action && opts.preprocessing_action.defaults) || {
                resize_width: 224,
                resize_height: 224,
                horizontal_flip: true,
                brightness: 1.1,
            };
        const { ok, data } = await api.augmentDataset(dsId, defaults);
        if (ok) {
            document.getElementById('uploadStatus').textContent = `Created processed dataset "${data.name}" (${data.format}, v${data.version}, ${data.items} items).`;
            const projectId = document.getElementById('projectSelect').value;
            if (projectId) await loadDatasets(projectId);
        }
    });

    document.getElementById('exportDatasetBtn').addEventListener('click', async () => {
        const dsId = getActiveDatasetId();
        if (!dsId) return;
        const format = document.getElementById('exportFormatSelect').value;
        await api.downloadDatasetExport(dsId, format);
    });

    document.getElementById('trainingForm').addEventListener('submit', async (event) => {
        event.preventDefault();
        if (!requireSignedIn()) return;
        const projectId = document.getElementById('trainingProjectSelect').value;
        if (!projectId) {
            document.getElementById('trainingStatus').textContent = 'Select a project first.';
            return;
        }
        const { ok, data } = await api.createTrainingRun(projectId, {
            name: document.getElementById('trainingName').value,
            framework: document.getElementById('trainingFramework').value,
            model: document.getElementById('trainingModel').value,
        });
        document.getElementById('trainingStatus').textContent = ok
            ? `Training run ${data.name} completed.`
            : api.extractErrorMessage(data, 'Training failed.');
        if (ok) await loadDashboard();
    });

    document.getElementById('evaluationForm').addEventListener('submit', async (event) => {
        event.preventDefault();
        if (!requireSignedIn()) return;
        const projectId = document.getElementById('evaluationProjectSelect').value;
        if (!projectId) {
            document.getElementById('evaluationStatus').textContent = 'Select a project first.';
            return;
        }
        const { ok, data } = await api.submitEvaluation(projectId, {
            metric: document.getElementById('evaluationMetric').value,
            score: parseFloat(document.getElementById('evaluationScore').value),
        });
        document.getElementById('evaluationStatus').textContent = ok
            ? `Evaluation score ${data.score} saved.`
            : api.extractErrorMessage(data, 'Evaluation submission failed.');
    });

    document.getElementById('autoEvaluateSelectedRunBtn').addEventListener('click', async () => {
        const runId = document.getElementById('monitorRunSelect').value;
        if (!runId) return;
        const { ok, data } = await api.runAutoEvaluation(runId);
        if (ok) {
            document.getElementById('evaluationStatus').textContent = `Auto-eval complete: accuracy=${data.accuracy}, F1=${data.f1_score}, latency=${data.latency_ms}ms (${data.fps} FPS).`;
            const classes = data.classes || [];
            const header = classes.map((c) => `<th>Pred: ${c}</th>`).join('');
            const rows = classes
                .map(
                    (c) =>
                        `<tr><th>True: ${c}</th>${classes
                            .map((c2) => `<td>${(data.confusion_matrix[c] || {})[c2] || 0}</td>`)
                            .join('')}</tr>`,
                )
                .join('');
            document.getElementById('evaluationMatrixView').innerHTML = classes.length
                ? `<h4>Confusion Matrix</h4><table><thead><tr><th></th>${header}</tr></thead><tbody>${rows}</tbody></table>`
                : '';
        }
    });

    document.getElementById('registerSelectedRunBtn').addEventListener('click', async () => {
        const runId = Number(document.getElementById('monitorRunSelect').value);
        const projectId = Number(document.getElementById('evaluationProjectSelect').value || 1);
        if (!runId) return;
        const { ok, data } = await api.registerModel({
            project_id: projectId,
            training_run_id: runId,
            name: `vision-model-run-${runId}`,
            version: `1.0.${runId}`,
            framework: 'PyTorch',
        });
        if (ok) {
            document.getElementById('evaluationStatus').textContent = `Registered model #${data.id} (${data.name} v${data.version}).`;
            await loadModelRegistry();
        }
    });

    document.getElementById('modelRegistryView').addEventListener('click', async (event) => {
        const modelId = event.target.getAttribute('data-export-model');
        if (!modelId) return;
        const { ok, data } = await api.exportModel(modelId, 'onnx');
        if (ok) {
            document.getElementById('evaluationStatus').textContent = `Exported model #${modelId} -> ${data.export_uri}`;
        }
    });

    document.getElementById('deploymentForm').addEventListener('submit', async (event) => {
        event.preventDefault();
        if (!requireSignedIn()) return;
        const projectId = document.getElementById('deploymentProjectSelect').value;
        if (!projectId) {
            document.getElementById('deploymentStatus').textContent = 'Select a project first.';
            return;
        }
        const { ok, data } = await api.createDeployment(projectId, {
            name: document.getElementById('deploymentName').value,
            environment: document.getElementById('deploymentEnvironment').value,
        });
        document.getElementById('deploymentStatus').textContent = ok
            ? `Deployment ${data.name} is ${data.status}.`
            : api.extractErrorMessage(data, 'Deployment failed.');
        if (ok) await loadDeploymentsConsole();
    });

    document.getElementById('deploymentsTableView').addEventListener('click', async (event) => {
        const scaleId = event.target.getAttribute('data-scale-dep');
        const rollbackId = event.target.getAttribute('data-rollback-dep');
        if (scaleId) {
            const replicas = Number(event.target.getAttribute('data-next-replicas') || 2);
            const { ok } = await api.scaleDeployment(scaleId, replicas);
            if (ok) await loadDeploymentsConsole();
        } else if (rollbackId) {
            const { ok } = await api.rollbackDeployment(rollbackId);
            if (ok) await loadDeploymentsConsole();
        }
    });

    document.getElementById('assistantForm').addEventListener('submit', async (event) => {
        event.preventDefault();
        const projectId = document.getElementById('assistantProjectSelect').value;
        const question = document.getElementById('assistantQuestion').value;
        if (!projectId) return;
        const { ok, data } = await api.askAssistant(projectId, question);
        const out = document.getElementById('assistantOutput');
        if (ok) {
            const recs = (data.recommendations || [])
                .map((r) => `<li><strong>[${r.category}]</strong> ${r.advice}</li>`)
                .join('');
            out.innerHTML = `<div class="card"><div>${data.summary}</div><ul>${recs}</ul></div>`;
        }
    });

    document.getElementById('notificationsView').addEventListener('click', async (event) => {
        const notifId = event.target.getAttribute('data-read-notif');
        if (!notifId) return;
        const { ok } = await api.markNotificationRead(notifId);
        if (ok) await loadNotifications();
    });

    document.getElementById('apiKeyForm').addEventListener('submit', async (event) => {
        event.preventDefault();
        const name = document.getElementById('apiKeyName').value.trim();
        if (!name) return;
        const { ok, data } = await api.createApiKey(name);
        if (ok) {
            document.getElementById('apiKeyForm').reset();
            document.getElementById('apiKeyOutput').textContent = `Key created (save now): ${data.api_key}`;
        } else {
            document.getElementById('apiKeyOutput').textContent = api.extractErrorMessage(data, 'Could not create API key.');
        }
    });

    document.getElementById('loadAdminBtn').addEventListener('click', async () => {
        const [ov, logs] = await Promise.all([api.fetchAdminOverview(), api.fetchAdminAuditLogs()]);
        const el = document.getElementById('adminOverviewView');
        if (!ov.ok) {
            el.textContent = api.extractErrorMessage(ov.data, 'Admin access required.');
            return;
        }
        const auditRows = (logs.ok ? logs.data : [])
            .map((l) => `<li>${l.action} ${l.path} (${l.status_code}) — ${l.actor_email}</li>`)
            .join('');
        el.innerHTML = `
            <div class="card">
                <div>Users: <strong>${ov.data.total_users}</strong> | Orgs: <strong>${ov.data.total_organizations}</strong> | Projects: <strong>${ov.data.total_projects}</strong> | Audits: <strong>${ov.data.total_audit_events}</strong></div>
                <ul style="font-size:0.82rem;">${auditRows}</ul>
            </div>
        `;
    });

    document.getElementById('inferenceForm').addEventListener('submit', async (event) => {
        event.preventDefault();
        const depId = document.getElementById('inferenceDeploymentSelect').value;
        const file = document.getElementById('inferenceImageInput').files[0];
        if (!depId || !file) return;
        const { ok, data } = await api.runLiveInference(depId, file);
        const out = document.getElementById('inferenceResultView');
        if (ok) {
            const scoresHtml = Object.entries(data.scores || {})
                .map(([lbl, sc]) => `<div>${lbl}: <strong>${(sc * 100).toFixed(1)}%</strong></div>`)
                .join('');
            out.innerHTML = `
                <div class="card">
                    <div>Prediction: <span class="pill">${data.predicted_label}</span> (${(data.confidence * 100).toFixed(1)}%)</div>
                    <div class="muted">Latency: ${data.latency_ms}ms · Deployment: ${data.deployment_name} (${data.environment})</div>
                    <div style="margin-top:8px;">${scoresHtml}</div>
                </div>
            `;
            await loadDeploymentsConsole();
        } else {
            out.textContent = api.extractErrorMessage(data, 'Inference failed.');
        }
    });
}

const restoredUser = loadStoredSession();
renderAuthState(restoredUser);
initExplorer();
initAnnotator();
initWizard();
initTrainingMonitor();
setOnSelectItem((datasetId, item) => {
    navigateToSection('annotator');
    openAnnotator(datasetId, item);
});
setOnWizardComplete(() => loadDashboard());
bindEvents();
if (restoredUser) {
    loadDashboard();
}
