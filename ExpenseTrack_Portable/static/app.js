function formatDots(num) {
    const n = Math.round(Number(num) || 0);
    const re = new RegExp("\\B(?=(\\d{3})+(?!\\d))", "g");
    return n.toString().replace(re, ".");
}

function formatMoneyInput(el) {
    const re = new RegExp("[^\\d]", "g");
    const digits = el.value.replace(re, "");
    el.value = digits ? formatDots(digits) : "";
}

function showToast(msg, level = "safe") {
    const t = document.getElementById("toast");
    if (!t) return;
    t.className = "toast " + level;
    t.innerText = msg;
    t.style.display = "block";
    clearTimeout(window._toastTimer);
    window._toastTimer = setTimeout(() => { t.style.display = "none"; }, 4200);
}

function showScreen(name, btn) {
    document.querySelectorAll(".screen").forEach(s => s.classList.remove("active"));
    document.querySelectorAll(".nav-btn").forEach(b => b.classList.remove("active"));
    const target = document.getElementById("screen-" + name);
    if (target) target.classList.add("active");
    if (btn) btn.classList.add("active");
    if (name === "history") loadHistory();
    if (name === "budget") loadBudgets();
    if (name === "analysis") loadAnalytics();
}

async function logout() {
    await fetch("/api/logout", { method: "POST" });
    window.location.href = "/auth";
}

let selectedReceiptFile = null;
let cameraStream = null;

function handleFileSelect(e) {
    const file = e.target.files[0];
    if (!file) return;
    closeCamera();
    selectedReceiptFile = file;
    const url = URL.createObjectURL(file);
    document.getElementById("preview-box").innerHTML = `<img src="${url}" alt="Receipt">`;
}

async function openCamera() {
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
        showToast("Your browser does not support direct camera access!", "danger");
        return;
    }
    try {
        cameraStream = await navigator.mediaDevices.getUserMedia({
            video: { facingMode: "environment" },
            audio: false
        });
        const video = document.getElementById("camera-video");
        video.srcObject = cameraStream;
        document.getElementById("camera-wrap").style.display = "block";
        document.getElementById("preview-box").style.display = "none";
        document.getElementById("btn-open-cam").style.display = "none";
        document.getElementById("btn-snap").style.display = "inline-block";
        document.getElementById("btn-close-cam").style.display = "inline-block";
    } catch (err) {
        showToast("Unable to open camera (please allow Camera permission in your browser).", "danger");
    }
}

function capturePhoto() {
    const video = document.getElementById("camera-video");
    const canvas = document.getElementById("camera-canvas");
    canvas.width = video.videoWidth || 1280;
    canvas.height = video.videoHeight || 720;
    canvas.getContext("2d").drawImage(video, 0, 0, canvas.width, canvas.height);

    canvas.toBlob((blob) => {
        selectedReceiptFile = new File([blob], "receipt_cam.jpg", { type: "image/jpeg" });
        const url = URL.createObjectURL(blob);
        document.getElementById("preview-box").innerHTML = `<img src="${url}" alt="Captured Receipt">`;
        closeCamera();
        showToast("Photo captured! Click 'Scan OCR' to read it.", "safe");
    }, "image/jpeg", 0.92);
}

function closeCamera() {
    if (cameraStream) {
        cameraStream.getTracks().forEach(t => t.stop());
        cameraStream = null;
    }
    document.getElementById("camera-wrap").style.display = "none";
    document.getElementById("preview-box").style.display = "flex";
    document.getElementById("btn-open-cam").style.display = "inline-block";
    document.getElementById("btn-snap").style.display = "none";
    document.getElementById("btn-close-cam").style.display = "none";
}

document.addEventListener("DOMContentLoaded", () => {
    const today = new Date().toISOString().slice(0, 10);
    const dtEl = document.getElementById("ent-date");
    if (dtEl) dtEl.value = today;
    const fileEl = document.getElementById("receipt-file");
    if (fileEl) fileEl.addEventListener("change", handleFileSelect);
});

async function scanReceipt() {
    if (!selectedReceiptFile) {
        showToast("Please choose or capture a receipt image first!", "warning");
        return;
    }
    const statusEl = document.getElementById("scan-status");
    statusEl.innerText = "Scanning OCR...";
    const fd = new FormData();
    fd.append("file", selectedReceiptFile);

    const res = await fetch("/api/scan", { method: "POST", body: fd });
    const data = await res.json();
    statusEl.innerText = "";

    if (!data.ok) {
        showToast(data.error || "Failed to scan receipt", "danger");
        return;
    }
    const d = data.data;
    document.getElementById("ent-store").value = d.store_name || "";
    document.getElementById("ent-date").value = d.date || new Date().toISOString().slice(0, 10);
    document.getElementById("ent-amount").value = d.amount ? formatDots(d.amount) : "";
    document.getElementById("ent-category").value = d.category || "Other";
    document.getElementById("ent-note").value = d.note || "";
    document.getElementById("ent-raw").value = d.raw_text || "";
    showToast(`Scanned successfully with ${d.engine}! Please review details.`, "safe");
}

async function saveExpense() {
    const payload = {
        store_name: document.getElementById("ent-store").value,
        date: document.getElementById("ent-date").value,
        amount: document.getElementById("ent-amount").value,
        category: document.getElementById("ent-category").value,
        note: document.getElementById("ent-note").value,
        raw_text: document.getElementById("ent-raw").value,
    };
    const res = await fetch("/api/expenses", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload)
    });
    const data = await res.json();
    if (!data.ok) {
        showToast(data.error, "danger");
        return;
    }
    const a = data.alert;
    if (a && a.level === "danger") {
        showToast(`BUDGET EXCEEDED '${a.category}': ${formatDots(a.spent)} / ${formatDots(a.limit)} VND (${a.percent}%)`, "danger");
    } else if (a && a.level === "warning") {
        showToast(`WARNING '${a.category}' reached ${a.percent}% of budget!`, "warning");
    } else {
        showToast("Expense saved to history!", "safe");
    }
    document.getElementById("ent-store").value = "";
    document.getElementById("ent-amount").value = "";
    document.getElementById("ent-note").value = "";
}

async function loadHistory() {
    const month = document.getElementById("filter-month").value;
    const cat = document.getElementById("filter-category").value;
    const res = await fetch(`/api/expenses?month=${encodeURIComponent(month)}&category=${encodeURIComponent(cat)}`);
    const data = await res.json();
    const tbody = document.getElementById("history-tbody");
    tbody.innerHTML = "";
    if (!data.items.length) {
        tbody.innerHTML = `<tr><td colspan="7" style="text-align:center;color:#94a3b8;">No transactions found</td></tr>`;
        return;
    }
    data.items.forEach(r => {
        tbody.innerHTML += `
            <tr>
                <td>${r.id}</td>
                <td><b>${r.store_name}</b></td>
                <td>${r.date}</td>
                <td style="font-weight:700;color:#0f172a;">${formatDots(r.amount)} VND</td>
                <td>${r.category}</td>
                <td>${r.note || ""}</td>
                <td><button class="btn btn-danger" style="padding:5px 10px;font-size:12px;" onclick="deleteExpense(${r.id})">Delete</button></td>
            </tr>`;
    });
}

async function deleteExpense(id) {
    if (!confirm("Are you sure you want to delete this transaction?")) return;
    await fetch(`/api/expenses/${id}`, { method: "DELETE" });
    showToast("Transaction deleted.", "safe");
    loadHistory();
}

function exportCsv() {
    const month = document.getElementById("filter-month").value;
    window.location.href = `/api/export.csv?month=${encodeURIComponent(month)}`;
}

async function loadBudgets() {
    const month = document.getElementById("budget-month").value;
    const res = await fetch(`/api/budgets?month=${encodeURIComponent(month)}`);
    const data = await res.json();
    const list = document.getElementById("budget-list");
    list.innerHTML = "";
    data.items.forEach(b => {
        const w = Math.min(b.percent, 100);
        list.innerHTML += `
            <div class="budget-item">
                <div class="budget-head">
                    <span>${b.category}: ${formatDots(b.spent)} / ${formatDots(b.limit)} VND (${b.percent}%)</span>
                    <span class="badge ${b.level}">${b.label}</span>
                </div>
                <div class="progress-track">
                    <div class="progress-fill ${b.level}" style="width:${w}%"></div>
                </div>
            </div>`;
    });
}

async function saveBudget() {
    const payload = {
        month: document.getElementById("budget-month").value,
        category: document.getElementById("budget-category").value,
        limit: document.getElementById("budget-limit").value,
    };
    const res = await fetch("/api/budgets", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload)
    });
    const data = await res.json();
    if (data.ok) {
        showToast("Budget updated!", "safe");
        document.getElementById("budget-limit").value = "";
        loadBudgets();
    } else {
        showToast(data.error, "danger");
    }
}

async function loadAnalytics() {
    const month = document.getElementById("report-month").value;
    const res = await fetch(`/api/analytics?month=${encodeURIComponent(month)}`);
    const data = await res.json();
    drawPieChart(data.budgets);
    drawBarChart(data.weekly);
}

function drawPieChart(budgets) {
    const canvas = document.getElementById("pie-chart");
    const ctx = canvas.getContext("2d");
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    const items = budgets.filter(b => b.spent > 0);
    const total = items.reduce((s, b) => s + b.spent, 0);
    const colors = ["#2563eb", "#16a34a", "#f59e0b", "#ef4444", "#8b5cf6", "#06b6d4"];
    const legend = document.getElementById("pie-legend");
    legend.innerHTML = "";

    if (!total) {
        ctx.fillStyle = "#64748b";
        ctx.font = "15px Segoe UI";
        ctx.fillText("No data for this month", 130, 150);
        return;
    }

    let start = -Math.PI / 2;
    const cx = 210, cy = 150, r = 115;
    items.forEach((item, idx) => {
        const slice = (item.spent / total) * Math.PI * 2;
        ctx.beginPath();
        ctx.moveTo(cx, cy);
        ctx.arc(cx, cy, r, start, start + slice);
        ctx.closePath();
        ctx.fillStyle = colors[idx % colors.length];
        ctx.fill();
        start += slice;

        const pct = ((item.spent / total) * 100).toFixed(1);
        legend.innerHTML += `<div style="margin:4px 0;"><span style="display:inline-block;width:12px;height:12px;background:${colors[idx % colors.length]};border-radius:3px;margin-right:6px;"></span><b>${item.category}</b>: ${formatDots(item.spent)} VND (${pct}%)</div>`;
    });
}

function drawBarChart(weekly) {
    const canvas = document.getElementById("bar-chart");
    const ctx = canvas.getContext("2d");
    ctx.clearRect(0, 0, canvas.width, canvas.height);

    const labels = Object.keys(weekly);
    const values = Object.values(weekly).map(v => v / 1000);
    const maxVal = Math.max(...values, 100);
    const padL = 55, padB = 40, padT = 30, chartH = canvas.height - padB - padT;
    const barW = 58, gap = 36;

    ctx.strokeStyle = "#cbd5e1";
    ctx.beginPath();
    ctx.moveTo(padL, padT);
    ctx.lineTo(padL, padT + chartH);
    ctx.lineTo(canvas.width - 20, padT + chartH);
    ctx.stroke();

    labels.forEach((lbl, i) => {
        const h = (values[i] / maxVal) * (chartH - 15);
        const x = padL + 24 + i * (barW + gap);
        const y = padT + chartH - h;

        ctx.fillStyle = "#2563eb";
        ctx.fillRect(x, y, barW, h);

        ctx.fillStyle = "#0f172a";
        ctx.font = "12px Segoe UI";
        ctx.textAlign = "center";
        ctx.fillText(lbl, x + barW / 2, padT + chartH + 20);
        ctx.fillText(formatDots(values[i]) + "k", x + barW / 2, y - 6);
    });
}

async function sendChat() {
    const inp = document.getElementById("chat-input");
    const msg = inp.value.trim();
    if (!msg) return;
    const log = document.getElementById("chat-log");
    log.innerHTML += `<div class="msg user">${msg}</div>`;
    inp.value = "";

    const monthEl = document.getElementById("report-month");
    const month = monthEl ? monthEl.value : "";
    const res = await fetch("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message: msg, month })
    });
    const data = await res.json();
    log.innerHTML += `<div class="msg bot">${data.reply}</div>`;
    log.scrollTop = log.scrollHeight;
}

async function saveSettings() {
    const payload = {
        AI_PROVIDER: document.getElementById("cfg-provider").value,
        AI_API_KEY: document.getElementById("cfg-apikey").value,
        AI_BASE_URL: document.getElementById("cfg-baseurl").value,
        AI_MODEL: document.getElementById("cfg-model").value,
    };
    const res = await fetch("/api/settings", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload)
    });
    const data = await res.json();
    if (data.ok) {
        showToast("AI configuration saved to .env!", "safe");
    } else {
        showToast(data.error || "Permission denied.", "danger");
    }
}
