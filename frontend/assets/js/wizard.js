import * as api from './api.js';
import { state } from './state.js';

let zooModels = [];
let zooPresets = {};
let datasetTypeProfiles = {};
let wizardStep = 1;
let onWizardComplete = null;

export function setOnWizardComplete(fn) {
    onWizardComplete = fn;
}

function renderStepVisibility() {
    for (let s = 1; s <= 4; s += 1) {
        const el = document.getElementById(`wizardStep${s}`);
        if (el) el.classList.toggle('hidden', s !== wizardStep);
        const pill = document.getElementById(`wizardPill${s}`);
        if (pill) pill.classList.toggle('active', s === wizardStep);
    }
    document.getElementById('wizardPrevBtn').classList.toggle('hidden', wizardStep === 1);
    document.getElementById('wizardNextBtn').classList.toggle('hidden', wizardStep === 4);
    document.getElementById('wizardLaunchBtn').classList.toggle('hidden', wizardStep !== 4);
    if (wizardStep === 4) {
        renderReviewSummary();
    }
}

function renderCompatibleTasks() {
    const dsType = document.getElementById('wizardDatasetType').value || 'image';
    const profile = datasetTypeProfiles[dsType];
    const taskSelect = document.getElementById('wizardTask');
    if (profile && Array.isArray(profile.compatible_tasks) && profile.compatible_tasks.length) {
        taskSelect.innerHTML = profile.compatible_tasks
            .map((t) => `<option value="${t.value}">${t.label}</option>`)
            .join('');
    }
    renderModelCards();
}

function renderModelCards() {
    const task = document.getElementById('wizardTask').value;
    const filtered = task ? zooModels.filter((m) => m.task === task) : zooModels;
    const select = document.getElementById('wizardModelSelect');
    select.innerHTML = filtered
        .map(
            (m) =>
                `<option value="${m.id}" data-framework="${m.framework}">${m.name} (${m.framework} · ${m.speed} · ${m.params_m}M)</option>`,
        )
        .join('');
    renderPresetDetails();
}

function renderPresetDetails() {
    const presetKey = document.getElementById('wizardPreset').value;
    const preset = zooPresets[presetKey];
    const details = document.getElementById('wizardPresetDetails');
    if (!preset) {
        details.textContent = '';
        return;
    }
    details.textContent = `${preset.description} (epochs=${preset.epochs}, batch=${preset.batch_size}, lr=${preset.learning_rate}, optimizer=${preset.optimizer})`;
}

function renderReviewSummary() {
    const name = document.getElementById('wizardProjectName').value || '(untitled)';
    const desc = document.getElementById('wizardProjectDesc').value || '—';
    const dsType = document.getElementById('wizardDatasetType').value;
    const task = document.getElementById('wizardTask').value;
    const modelId = document.getElementById('wizardModelSelect').value;
    const model = zooModels.find((m) => m.id === modelId);
    const presetKey = document.getElementById('wizardPreset').value;
    const preset = zooPresets[presetKey] || {};
    document.getElementById('wizardReview').innerHTML = `
        <div class="card">
            <div><strong>Project:</strong> ${name}</div>
            <div class="muted">${desc}</div>
            <div style="margin-top:8px;"><strong>Dataset Type:</strong> ${dsType.toUpperCase()} | <strong>Task:</strong> ${task} | <strong>Model:</strong> ${model ? `${model.name} (${model.framework})` : modelId}</div>
            <div class="muted">Preset: ${presetKey} · epochs=${preset.epochs || 10}, lr=${preset.learning_rate || 0.001}</div>
        </div>
    `;
}

export async function loadModelZoo() {
    const [zooRes, typesRes] = await Promise.all([api.fetchModelZoo(), api.fetchDatasetTypes()]);
    if (typesRes.ok && Array.isArray(typesRes.data.types)) {
        datasetTypeProfiles = {};
        typesRes.data.types.forEach((p) => {
            datasetTypeProfiles[p.id] = p;
        });
    }
    if (zooRes.ok) {
        zooModels = zooRes.data.models || [];
        zooPresets = zooRes.data.presets || {};
    }
    renderCompatibleTasks();
}

export function getDatasetTypeProfileById(id) {
    return datasetTypeProfiles[id] || null;
}

export function initWizard() {
    document.getElementById('wizardDatasetType').addEventListener('change', renderCompatibleTasks);
    document.getElementById('wizardTask').addEventListener('change', renderModelCards);
    document.getElementById('wizardPreset').addEventListener('change', renderPresetDetails);
    document.getElementById('wizardPrevBtn').addEventListener('click', () => {
        wizardStep = Math.max(1, wizardStep - 1);
        renderStepVisibility();
    });
    document.getElementById('wizardNextBtn').addEventListener('click', () => {
        wizardStep = Math.min(4, wizardStep + 1);
        renderStepVisibility();
    });
    document.getElementById('wizardLaunchBtn').addEventListener('click', async () => {
        const name = document.getElementById('wizardProjectName').value.trim();
        const desc = document.getElementById('wizardProjectDesc').value.trim();
        const statusEl = document.getElementById('wizardStatus');
        if (!name) {
            statusEl.textContent = 'Enter a project name in Step 1.';
            return;
        }
        const modelId = document.getElementById('wizardModelSelect').value;
        const model = zooModels.find((m) => m.id === modelId) || { name: modelId, framework: 'PyTorch' };
        const presetKey = document.getElementById('wizardPreset').value;
        const preset = zooPresets[presetKey] || { epochs: 10, batch_size: 16, learning_rate: 0.001 };

        const projRes = await api.createProject(name, desc, state.activeOrgId);
        if (!projRes.ok) {
            statusEl.textContent = api.extractErrorMessage(projRes.data, 'Failed to create project.');
            return;
        }
        const runRes = await api.createTrainingRun(projRes.data.id, {
            name: `${model.id || 'run'}-${presetKey}`,
            framework: model.framework,
            model: model.name,
            config_json: JSON.stringify(preset),
        });
        if (runRes.ok) {
            statusEl.textContent = `Launched project "${projRes.data.name}" with ${model.name} (${presetKey}).`;
            wizardStep = 1;
            renderStepVisibility();
            if (onWizardComplete) await onWizardComplete();
        } else {
            statusEl.textContent = api.extractErrorMessage(runRes.data, 'Project created, run launch failed.');
        }
    });
    renderStepVisibility();
}
