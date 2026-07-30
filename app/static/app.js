// Z-Factory Importer frontend
const $ = (id) => document.getElementById(id);
let lastInspection = null;
let users = [];
let selectedUserId = "";
let currentLogin = { available: true, reason: "" };

const toast = (msg) => {
  const t = $("toast");
  t.textContent = msg;
  t.className = "toast show";
  setTimeout(() => (t.className = "toast"), 2200);
};

const api = async (path, opts = {}) => {
  const res = await fetch(path, { headers: { "Content-Type": "application/json" }, ...opts });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const d = data.detail || {};
    throw new Error(d.error || data.error || "HTTP " + res.status);
  }
  return data;
};

const esc = (s) => String(s == null ? "" : s).replace(/[&<>"]/g, (c) =>
  ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

// ---- env ----
async function loadEnv() {
  try {
    const e = await api("/api/env");
    const found = e.found
      ? '<span class="pill ok">已识别</span>'
      : '<span class="pill bad">未找到</span>';
    const run = e.designer_running
      ? '<span class="pill bad">设计器运行中 · 写入锁定</span>'
      : '<span class="pill ok">设计器未运行 · 可写入</span>';
    $("env").innerHTML =
      '<span class="env-path" title="' + esc(e.data_dir) + '">' + esc(e.data_dir) + "</span>" +
      found + run;
    if (e.ledger_path) $("ledger-path").textContent = e.ledger_path;
    if (e.backups_dir) $("backups-path").textContent = e.backups_dir;
    if (e.current_login) currentLogin = e.current_login;
    renderUsers();
  } catch (err) {
    $("env").innerHTML = '<span class="pill bad">' + esc(err.message) + "</span>";
  }
}

// ---- users ----
async function loadUsers() {
  $("user-count").textContent = "加载中...";
  try {
    const data = await api("/api/users");
    users = data.users || [];
    renderUsers();
  } catch (err) {
    $("user-list").innerHTML = "";
    $("user-count").innerHTML = '<span class="err-line">' + esc(err.message) + "</span>";
  }
}

function renderUsers() {
  $("user-count").textContent = "共 " + users.length + " 个账号";
  // explain why no account is highlighted as "current login"
  if (currentLogin && !currentLogin.available) {
    $("user-info").innerHTML =
      '<span class="warn-line">当前登录检测不可用:' + esc(currentLogin.reason) +
      "。可手动选择账号,导入/回滚不受影响。</span>";
  } else {
    $("user-info").textContent = "";
  }
  if (!users.length) {
    $("user-list").innerHTML = '<div class="hint">未发现 userId</div>';
    return;
  }
  // default-select current login, else first
  if (!users.find((u) => u.user_id === selectedUserId)) {
    const cur = users.find((u) => u.is_current);
    selectedUserId = (cur || users[0]).user_id;
  }
  $("user-list").innerHTML = users.map((u) => {
    const sel = u.user_id === selectedUserId ? " selected" : "";
    const badges = [];
    if (u.is_current) badges.push('<span class="badge current">当前登录</span>');
    badges.push(u.logged_in_here
      ? '<span class="badge here">本机登录过</span>'
      : '<span class="badge dim">本机无记录</span>');
    return (
      '<div class="user-card' + sel + '" data-uid="' + esc(u.user_id) + '">' +
        '<div class="uc-left">' +
          '<div class="uc-name">' + esc(u.name) + '<span class="uc-id">' + esc(u.user_id) + "</span></div>" +
          '<div class="uc-meta">' + u.project_count + " 个项目 · 最近 " + esc(u.last_active || "未知") + "</div>" +
        "</div>" +
        '<div class="uc-badges">' + badges.join("") + "</div>" +
      "</div>"
    );
  }).join("");
  // wire clicks
  document.querySelectorAll(".user-card").forEach((el) => {
    el.onclick = () => { selectedUserId = el.dataset.uid; renderUsers(); };
  });
}

// ---- inspect ----
async function inspect() {
  const source = $("source").value.trim();
  if (!source) return toast("请填写源路径");
  $("inspect-out").innerHTML = '<span class="hint">分析中...</span>';
  try {
    const r = await api("/api/inspect", { method: "POST", body: JSON.stringify({ source }) });
    lastInspection = r;
    renderInspection(r);
    if (r.ok) renderVersionEditor(r);
  } catch (err) {
    lastInspection = null;
    $("inspect-out").innerHTML = '<span class="err-line">' + esc(err.message) + "</span>";
  }
}

function renderInspection(r) {
  if (!r.ok) {
    const kind = r.kind === "sz_encrypted" ? "加密 .sz 包" : "不可用";
    $("inspect-out").innerHTML =
      '<span class="pill bad">' + kind + "</span> " +
      '<span class="err-line">' + esc(r.error) + "</span>";
    return;
  }
  const item = (k, v) => '<span class="k">' + k + "</span><span>" + v + "</span>";
  const fld = (label, ok) => '<span class="badge ' + (ok ? "here" : "dim") + '">' + label + (ok ? " 有" : " 缺") + "</span>";
  const warns = (r.warnings || []).map((w) => '<div class="warn-line">⚠ ' + esc(w) + "</div>").join("");
  const comps = Object.entries(r.component_versions || {})
    .map(([v, ts]) => "<tr><td>" + esc(v) + "</td><td>" + esc(ts.join(", ")) + "</td></tr>").join("");
  $("inspect-out").innerHTML =
    '<div class="kv">' +
      item("类型", '<span class="badge current">' + esc(r.kind) + "</span>") +
      item("包名", esc(r.package_name || "-")) +
      item("applicationId", esc(r.application_id || "-")) +
      item("文件", fld("main.sz", r.has_main_sz) + " " + fld("project.flow", r.has_project_flow)) +
    "</div>" + warns +
    (comps ? '<table><tr><th>组件版本</th><th>组件</th></tr>' + comps + "</table>" : "");
}

function renderVersionEditor(r) {
  const fields = ["runtimeVersion", "factoryVersion", "supportVersion", "supportPatch", "lastSaveVersion", "version"];
  $("versions").innerHTML = fields.map((f) =>
    '<div class="vfield"><label>' + f + '</label><input id="v-' + f + '" value="' + esc(r.versions[f] || "") + '"></div>'
  ).join("");
}

function collectVersions() {
  const out = {};
  ["runtimeVersion", "factoryVersion", "supportVersion", "supportPatch", "lastSaveVersion", "version"].forEach((f) => {
    const el = $("v-" + f);
    if (el) out[f] = el.value.trim();
  });
  return out;
}

async function autoFitVersion() {
  const note = $("autofit-note");
  const typed = $("curver").value.trim();
  let v;
  if (typed) {
    // derive everything from the user-typed version string
    const parts = typed.split(/[.\s]+/).filter(Boolean);
    if (parts.length < 3) {
      note.innerHTML = '<span class="err-line">版本格式不对,至少三段,如 7.3.6 或 7.3.6.0</span>';
      return;
    }
    const factory = parts.slice(0, 3).join(".");
    const patch = parts[3] || "0";
    const runtime = parts.length >= 4 ? parts.slice(0, 4).join(".") : factory + "." + patch;
    v = {
      factoryVersion: factory, supportVersion: factory,
      runtimeVersion: runtime, lastSaveVersion: runtime, supportPatch: patch, detected: true,
    };
  } else {
    note.textContent = "自动检测中...";
    try {
      v = await api("/api/current-version");
    } catch (err) {
      note.innerHTML = '<span class="err-line">' + esc(err.message) + "</span>";
      return;
    }
    if (!v.detected) {
      note.innerHTML = '<span class="err-line">未检测到本机版本,请在左侧输入框填写,如 7.3.6.0。</span>';
      return;
    }
  }
  if (!$("v-runtimeVersion")) renderVersionEditor({ versions: {} });  // ensure fields exist
  const map = {
    factoryVersion: v.factoryVersion, supportVersion: v.supportVersion,
    runtimeVersion: v.runtimeVersion, lastSaveVersion: v.lastSaveVersion,
    supportPatch: v.supportPatch,
  };
  Object.entries(map).forEach(([f, val]) => {
    const el = $("v-" + f);
    if (el && val != null) el.value = val;
  });
  note.innerHTML =
    '<span class="badge current">已适配</span> factoryVersion=' + esc(v.factoryVersion) +
    " · runtimeVersion=" + esc(v.runtimeVersion) + " · patch=" + esc(v.supportPatch);
}

async function refreshCurrentVersion() {
  const note = $("autofit-note");
  note.textContent = "正在检测当前版本...";
  let v;
  try {
    v = await api("/api/current-version");
  } catch (err) {
    note.innerHTML = '<span class="err-line">' + esc(err.message) + "</span>";
    return;
  }
  if (!v.detected) {
    $("curver").value = "";
    note.innerHTML =
      '<span class="err-line">未检测到本机版本,请在左侧输入框填写,如 7.3.6.0。</span>';
    return;
  }
  $("curver").value = v.runtimeVersion;
  let html =
    '<span class="badge current">当前版本 ' + esc(v.runtimeVersion) + "</span> " +
    esc(v.source || "");
  if (v.warning) html += '<div class="warn-line">⚠ ' + esc(v.warning) + "</div>";
  note.innerHTML = html;
}

function importBody() {
  if (!selectedUserId) throw new Error("请先选择一个目标账号");
  return { source: $("source").value.trim(), user_id: selectedUserId, user_name: "", versions: collectVersions() };
}

// ---- preview / import ----
function renderPlan(r, imported) {
  if (!r.application_id) {
    $("plan-out").innerHTML = '<span class="err-line">' + esc(r.error || "无法生成计划") + "</span>";
    return;
  }
  const item = (k, v) => '<span class="k">' + k + "</span><span>" + v + "</span>";
  const vc = Object.entries(r.version_changes || {})
    .map(([f, c]) => "<tr><td>" + esc(f) + "</td><td>" + esc(c.old || "-") + "</td><td><b>" + esc(c.new) + "</b></td></tr>").join("");
  const warns = (r.warnings || []).map((w) => '<div class="warn-line">⚠ ' + esc(w) + "</div>").join("");
  const head = imported ? '<span class="pill ok">导入成功</span>' : '<span class="badge current">预览</span>';
  const idNote = r.id_regenerated ? ' <span class="badge dim">id 已重生</span>' : "";
  $("plan-out").innerHTML =
    head +
    '<div class="kv">' +
      item("目标账号", esc(r.user_name || "") + " (" + esc(r.user_id) + ")") +
      item("文件夹名", esc(r.folder_name)) +
      item("applicationId", esc(r.application_id) + idNote) +
      item("原 id", esc(r.original_application_id || "-")) +
    "</div>" + warns +
    (vc ? '<table><tr><th>版本字段</th><th>原</th><th>新</th></tr>' + vc + "</table>" : "");
}

async function preview() {
  $("plan-out").innerHTML = '<span class="hint">生成预览...</span>';
  try {
    const r = await api("/api/preview", { method: "POST", body: JSON.stringify(importBody()) });
    renderPlan(r, false);
  } catch (err) {
    $("plan-out").innerHTML = '<span class="err-line">' + esc(err.message) + "</span>";
  }
}

async function doImport() {
  if (!confirm("确认导入?请确保 Z-Factory 已完全退出。可随时在历史里一键回滚。")) return;
  $("plan-out").innerHTML = '<span class="hint">导入中...</span>';
  try {
    const r = await api("/api/import", { method: "POST", body: JSON.stringify(importBody()) });
    renderPlan({
      user_id: r.user_id, user_name: r.user_name, folder_name: r.folder_name,
      application_id: r.application_id, original_application_id: r.original_application_id,
      id_regenerated: r.id_regenerated, version_changes: r.version_changes, warnings: r.warnings,
    }, true);
    toast("导入完成 · 已记账,可回滚");
    loadHistory();
  } catch (err) {
    $("plan-out").innerHTML = '<span class="err-line">' + esc(err.message) + "</span>";
  }
}

// ---- history ----
async function loadHistory() {
  try {
    const data = await api("/api/history");
    const rows = (data.entries || []).map((e) => {
      const rb = e.status === "active"
        ? '<button class="danger" onclick="rollback(\'' + e.import_id + "')\">回滚</button>"
        : '<span class="badge dim">已回滚</span>';
      return "<tr><td>" + esc(e.human_time) + "</td><td>" + esc(e.package_name) + "</td>" +
        "<td>" + esc(e.user_name || "") + "<br><span class='hint'>" + esc(e.user_id) + "</span></td>" +
        "<td>" + esc(e.application_id) + "</td><td>" + rb + "</td></tr>";
    }).join("");
    $("history-out").innerHTML = rows
      ? '<table><tr><th>时间</th><th>流程</th><th>账号</th><th>applicationId</th><th>操作</th></tr>' + rows + "</table>"
      : '<span class="hint">暂无导入记录</span>';
  } catch (err) {
    $("history-out").innerHTML = '<span class="err-line">' + esc(err.message) + "</span>";
  }
}

async function rollback(id) {
  if (!confirm("确认回滚?将删除该次导入的文件夹和数据库登记行。")) return;
  try {
    const r = await api("/api/rollback", { method: "POST", body: JSON.stringify({ import_id: id }) });
    toast("已回滚 · 关系行 " + r.deleted.user_application_relation + " / 项目行 " + r.deleted.application + " / 文件夹 " + (r.deleted.folder ? "已删" : "否"));
    loadHistory();
  } catch (err) { toast(err.message); }
}
window.rollback = rollback;

// ---- backups ----
async function loadBackups() {
  try {
    const data = await api("/api/backups");
    const rows = (data.backups || []).map((b) =>
      "<tr><td>" + esc(b.name) + "</td><td>" + (b.size / 1024).toFixed(0) + " KB</td>" +
      "<td><button class='danger' onclick=\"restore('" + b.path + "')\">整体还原</button></td></tr>"
    ).join("");
    $("backups-out").innerHTML = rows
      ? '<table><th>备份</th><th>大小</th><th>操作</th>' + rows + "</table>"
      : '<span class="hint">暂无备份</span>';
  } catch (err) {
    $("backups-out").innerHTML = '<span class="err-line">' + esc(err.message) + "</span>";
  }
}
async function restore(p) {
  if (!confirm("终极还原:用该备份覆盖 sqlite.db,确定?")) return;
  try {
    await api("/api/restore", { method: "POST", body: JSON.stringify({ path: p }) });
    toast("已整体还原");
    loadHistory();
  } catch (err) { toast(err.message); }
}
window.restore = restore;

// ---- wire up ----
$("btn-inspect").onclick = inspect;
$("btn-users").onclick = loadUsers;
$("btn-refresh-ver").onclick = refreshCurrentVersion;
$("btn-autofit").onclick = autoFitVersion;
$("btn-preview").onclick = preview;
$("btn-import").onclick = doImport;
$("btn-history").onclick = loadHistory;
$("btn-backups").onclick = loadBackups;
loadEnv();
loadUsers();
loadHistory();
refreshCurrentVersion();
