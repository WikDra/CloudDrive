const CONFIG = {
  apiBase: "",
  tokenKey: "cloudDriveToken",
};

const state = {
  token: localStorage.getItem(CONFIG.tokenKey) || "",
  user: null,
  currentFolderId: null,
  breadcrumbs: [{ id: null, name: "My Drive" }],
  folders: [],
  files: [],
  busy: false,
};

const els = {
  authGrid: document.getElementById("authGrid"),
  authForm: document.getElementById("authForm"),
  authUsername: document.getElementById("authUsername"),
  authPassword: document.getElementById("authPassword"),
  loginButton: document.getElementById("loginButton"),
  registerButton: document.getElementById("registerButton"),
  dashboard: document.getElementById("dashboard"),
  userSection: document.getElementById("userSection"),
  usernameDisplay: document.getElementById("usernameDisplay"),
  logoutButton: document.getElementById("logoutButton"),
  breadcrumbs: document.getElementById("breadcrumbs"),
  currentFolderName: document.getElementById("currentFolderName"),
  filesBadge: document.getElementById("filesBadge"),
  filesList: document.getElementById("filesList"),
  newFolderButton: document.getElementById("newFolderButton"),
  uploadFileInput: document.getElementById("uploadFile"),
  toast: document.getElementById("toast"),
  toastMessage: document.getElementById("toastMessage"),
  newFolderModal: document.getElementById("newFolderModal"),
  newFolderForm: document.getElementById("newFolderForm"),
  folderNameInput: document.getElementById("folderNameInput"),
  closeFolderModal: document.getElementById("closeFolderModal"),
  cancelFolderModal: document.getElementById("cancelFolderModal"),
  themeToggle: document.getElementById("themeToggle"),
};

function setupTheme() {
  const savedTheme = localStorage.getItem("theme");
  const systemPrefersLight = window.matchMedia("(prefers-color-scheme: light)");

  const applyTheme = (theme) => {
    if (theme === "light") {
      document.body.classList.add("light-mode");
      els.themeToggle.querySelector(".sun-icon").classList.add("hidden");
      els.themeToggle.querySelector(".moon-icon").classList.remove("hidden");
    } else {
      document.body.classList.remove("light-mode");
      els.themeToggle.querySelector(".sun-icon").classList.remove("hidden");
      els.themeToggle.querySelector(".moon-icon").classList.add("hidden");
    }
  };

  // Initial apply
  if (savedTheme) {
    applyTheme(savedTheme);
  } else if (systemPrefersLight.matches) {
    applyTheme("light");
  }

  // Toggle button listener
  els.themeToggle.onclick = () => {
    const isLight = document.body.classList.contains("light-mode");
    const nextTheme = isLight ? "dark" : "light";
    applyTheme(nextTheme);
    localStorage.setItem("theme", nextTheme);
  };

  // System preference listener
  systemPrefersLight.addEventListener("change", (e) => {
    if (!localStorage.getItem("theme")) {
      applyTheme(e.matches ? "light" : "dark");
    }
  });
}

function setBusy(value) {
  state.busy = value;
  document.querySelectorAll("button, input").forEach((el) => {
    if (el.id !== 'uploadFile') {
      el.disabled = value;
    }
  });
}

function showToast(message) {
  els.toastMessage.textContent = message;
  els.toast.classList.remove("hidden");
  window.clearTimeout(showToast.timeoutId);
  showToast.timeoutId = window.setTimeout(() => {
    els.toast.classList.add("hidden");
  }, 3000);
}

function apiHeaders() {
  const headers = new Headers({
    "Accept": "application/json",
  });
  if (state.token) {
    headers.set("Authorization", `Bearer ${state.token}`);
  }
  return headers;
}

async function apiFetch(path, options = {}) {
  const headers = apiHeaders();
  if (options.headers) {
    for (const [key, value] of Object.entries(options.headers)) {
      headers.set(key, value);
    }
  }

  const response = await fetch(`${CONFIG.apiBase}${path}`, {
    ...options,
    headers,
  });

  if (response.status === 401 && state.token) {
    handleLogout("Session expired.");
  }

  return response;
}

function formatBytes(size) {
  if (size < 1024) return `${size} B`;
  const units = ["KB", "MB", "GB"];
  let val = size / 1024;
  let i = 0;
  while (val >= 1024 && i < units.length - 1) {
    val /= 1024;
    i++;
  }
  return `${val.toFixed(1)} ${units[i]}`;
}

function formatDate(iso) {
  return new Intl.DateTimeFormat("en-US", { 
    month: "short", day: "numeric", year: "numeric",
    hour: "numeric", minute: "2-digit"
  }).format(new Date(iso));
}

function renderBreadcrumbs() {
  els.breadcrumbs.innerHTML = "";
  state.breadcrumbs.forEach((crumb, index) => {
    const span = document.createElement("span");
    span.className = "crumb";
    span.textContent = crumb.name;
    span.dataset.folderId = crumb.id || "";
    if (index < state.breadcrumbs.length - 1) {
      span.onclick = () => navigateTo(crumb.id, crumb.name, true);
    }
    els.breadcrumbs.appendChild(span);
  });
  els.currentFolderName.textContent = state.breadcrumbs[state.breadcrumbs.length - 1].name;
}

async function navigateTo(folderId, folderName, isBacktrack = false) {
  state.currentFolderId = folderId;
  
  if (isBacktrack) {
    const index = state.breadcrumbs.findIndex(b => b.id === folderId);
    state.breadcrumbs = state.breadcrumbs.slice(0, index + 1);
  } else if (folderId !== null) {
    state.breadcrumbs.push({ id: folderId, name: folderName });
  } else {
    state.breadcrumbs = [{ id: null, name: "My Drive" }];
  }

  renderBreadcrumbs();
  await loadContents();
}

async function loadContents() {
  try {
    const folderParam = state.currentFolderId ? `?parent_id=${state.currentFolderId}` : "";
    const fileParam = state.currentFolderId ? `?folder_id=${state.currentFolderId}` : "";
    
    const [foldersRes, filesRes] = await Promise.all([
      apiFetch(`/api/v1/folders${folderParam}`),
      apiFetch(`/api/v1/files${fileParam}`)
    ]);

    if (!foldersRes.ok || !filesRes.ok) throw new Error("Failed to load contents.");

    state.folders = await foldersRes.json();
    state.files = await filesRes.json();
    renderFilesList();
  } catch (error) {
    showToast(error.message);
  }
}

function getFolderIcon() {
  return `<svg viewBox="0 0 24 24" fill="currentColor" stroke="none"><path d="M10 4H4c-1.1 0-1.99.9-1.99 2L2 18c0 1.1.9 2 2 2h16c1.1 0 2-.9 2-2V8c0-1.1-.9-2-2-2h-8l-2-2z"/></svg>`;
}

function getFileIcon() {
  return `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M13 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9z"/><polyline points="13 2 13 9 20 9"/></svg>`;
}

function getDeleteIcon() {
  return `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="3 6 5 6 21 6"/><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/></svg>`;
}

function getDownloadIcon() {
  return `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/></svg>`;
}

function renderFilesList() {
  els.filesList.innerHTML = "";
  const totalItems = state.folders.length + state.files.length;
  els.filesBadge.textContent = `${totalItems} item${totalItems === 1 ? "" : "s"}`;

  if (totalItems === 0) {
    els.filesList.innerHTML = `
      <div class="empty-state fade-in">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5">
          <path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z"/>
        </svg>
        <p>This folder is empty</p>
      </div>`;
    return;
  }

  state.folders.forEach(folder => {
    const row = document.createElement("div");
    row.className = "file-row is-folder fade-in";
    row.innerHTML = `
      <div class="file-name-cell">
        <div class="file-icon">${getFolderIcon()}</div>
        <span class="file-name">${folder.name}</span>
      </div>
      <div class="file-size">--</div>
      <div class="file-date">${formatDate(folder.created_at)}</div>
      <div class="file-actions">
        <button class="btn-icon btn-danger" onclick="event.stopPropagation(); deleteItem('folder', '${folder.id}')" title="Delete">
          ${getDeleteIcon()}
        </button>
      </div>
    `;
    row.onclick = () => navigateTo(folder.id, folder.name);
    els.filesList.appendChild(row);
  });

  state.files.forEach(file => {
    const row = document.createElement("div");
    row.className = "file-row is-file fade-in";
    row.innerHTML = `
      <div class="file-name-cell">
        <div class="file-icon">${getFileIcon()}</div>
        <span class="file-name">${file.display_name}</span>
      </div>
      <div class="file-size">${formatBytes(file.size_bytes)}</div>
      <div class="file-date">${formatDate(file.created_at)}</div>
      <div class="file-actions">
        <button class="btn-icon" onclick="downloadFile('${file.id}', '${file.display_name}')" title="Download">
          ${getDownloadIcon()}
        </button>
        <button class="btn-icon btn-danger" onclick="deleteItem('file', '${file.id}')" title="Delete">
          ${getDeleteIcon()}
        </button>
      </div>
    `;
    els.filesList.appendChild(row);
  });
}

window.deleteItem = async (type, id) => {
  if (!confirm(`Are you sure you want to delete this ${type}?`)) return;
  try {
    const path = type === 'folder' ? `/api/v1/folders/${id}` : `/api/v1/files/${id}`;
    const res = await apiFetch(path, { method: "DELETE" });
    if (!res.ok) throw new Error(`Failed to delete ${type}.`);
    showToast(`${type.charAt(0).toUpperCase() + type.slice(1)} deleted.`);
    await loadContents();
  } catch (error) {
    showToast(error.message);
  }
};

window.downloadFile = async (id, name) => {
  try {
    const res = await apiFetch(`/api/v1/files/${id}/download`);
    if (!res.ok) throw new Error("Download failed.");
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = name;
    a.click();
    URL.revokeObjectURL(url);
  } catch (error) {
    showToast(error.message);
  }
};

async function handleAuth(action) {
  const username = els.authUsername.value.trim();
  const password = els.authPassword.value;

  if (!username || password.length < 8) {
    showToast("Invalid credentials (min 8 char password).");
    return;
  }

  setBusy(true);
  try {
    const res = await fetch(`/api/v1/auth/${action}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ username, password }),
    });

    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Authentication failed.");

    state.token = data.access_token;
    state.user = data.user;
    localStorage.setItem(CONFIG.tokenKey, state.token);
    setSessionUi(true);
    await loadContents();
  } catch (error) {
    showToast(error.message);
  } finally {
    setBusy(false);
  }
}

function setSessionUi(online) {
  els.authGrid.classList.toggle("hidden", online);
  els.dashboard.classList.toggle("hidden", !online);
  els.userSection.classList.toggle("hidden", !online);
  if (online && state.user) {
    els.usernameDisplay.textContent = state.user.username;
  }
}

function handleLogout(msg) {
  state.token = "";
  state.user = null;
  localStorage.removeItem(CONFIG.tokenKey);
  setSessionUi(false);
  if (msg) showToast(msg);
}

els.authForm.onsubmit = (e) => {
  e.preventDefault();
  handleAuth(e.submitter.dataset.action);
};

els.logoutButton.onclick = () => handleLogout("Signed out successfully.");

els.newFolderButton.onclick = () => {
  els.newFolderModal.classList.remove("hidden");
  els.folderNameInput.focus();
};

const closeFolderModal = () => {
  els.newFolderModal.classList.add("hidden");
  els.folderNameInput.value = "";
};

els.closeFolderModal.onclick = closeFolderModal;
els.cancelFolderModal.onclick = closeFolderModal;

els.newFolderForm.onsubmit = async (e) => {
  e.preventDefault();
  const name = els.folderNameInput.value.trim();
  if (!name) return;

  setBusy(true);
  try {
    const res = await apiFetch("/api/v1/folders", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name, parent_id: state.currentFolderId }),
    });
    if (!res.ok) throw new Error("Failed to create folder.");
    closeFolderModal();
    showToast("Folder created.");
    await loadContents();
  } catch (error) {
    showToast(error.message);
  } finally {
    setBusy(false);
  }
};

els.uploadFileInput.onchange = async (e) => {
  const file = e.target.files[0];
  if (!file) return;

  setBusy(true);
  showToast(`Uploading ${file.name}...`);
  try {
    const folderId = state.currentFolderId ? `&folder_id=${state.currentFolderId}` : "";
    const res = await apiFetch(`/api/v1/files?display_name=${encodeURIComponent(file.name)}${folderId}`, {
      method: "POST",
      body: file,
    });
    if (!res.ok) throw new Error("Upload failed.");
    showToast(`Uploaded ${file.name} successfully.`);
    await loadContents();
  } catch (error) {
    showToast(error.message);
  } finally {
    setBusy(false);
    e.target.value = "";
  }
};

async function init() {
  setupTheme();
  if (state.token) {
    try {
      const res = await apiFetch("/api/v1/me");
      if (res.ok) {
        state.user = await res.json();
        setSessionUi(true);
        await loadContents();
      } else {
        handleLogout();
      }
    } catch {
      handleLogout();
    }
  }
}

init();