async function fetchJson(url, opts) {
  const res = await fetch(url, opts);
  if (!res.ok) throw new Error(await res.text());
  return res.json();
}

function esc(val) {
  if (val === null || val === undefined) return "-";
  return String(val)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;");
}

function formatWib(tsStr) {
  if (!tsStr) return "-";
  const d = new Date(tsStr);
  if (Number.isNaN(d.getTime())) return esc(tsStr);
  const wibMs = d.getTime() + 7 * 3600 * 1000;
  const w = new Date(wibMs);
  const pad = (n, len = 2) => String(n).padStart(len, "0");
  return `${w.getUTCFullYear()}-${pad(w.getUTCMonth() + 1)}-${pad(w.getUTCDate())} ${pad(w.getUTCHours())}:${pad(w.getUTCMinutes())}:${pad(w.getUTCSeconds())} WIB`;
}

const GAS_ENGLISH_MAP = {
  1: { name: "Ethanol", label: "1 (Ethanol)" },
  2: { name: "Ethylene", label: "2 (Ethylene)" },
  3: { name: "Ammonia", label: "3 (Ammonia)" },
  4: { name: "Acetaldehyde", label: "4 (Acetaldehyde)" },
  5: { name: "Acetone", label: "5 (Acetone)" },
  6: { name: "Toluene", label: "6 (Toluene)" },
};

const GAS_NAME_ALIAS = {
  etanol: "Ethanol",
  ethanol: "Ethanol",
  etilena: "Ethylene",
  ethylene: "Ethylene",
  amonia: "Ammonia",
  ammonia: "Ammonia",
  asetaldehida: "Acetaldehyde",
  acetaldehyde: "Acetaldehyde",
  aseton: "Acetone",
  acetone: "Acetone",
  toluena: "Toluene",
  toluene: "Toluene",
};

function formatGasName(kelasGas, rawName) {
  if (kelasGas && GAS_ENGLISH_MAP[kelasGas]) {
    return GAS_ENGLISH_MAP[kelasGas].name;
  }
  if (!rawName) return "-";
  const key = String(rawName).trim().toLowerCase();
  return GAS_NAME_ALIAS[key] || rawName;
}

function deviceStatusBadge(status) {
  if (status === "daring") return '<span class="badge badge-ok">ONLINE</span>';
  if (status === "luring_shutdown") return '<span class="badge badge-warn">OFFLINE (Shutdown)</span>';
  return '<span class="badge badge-danger">LOST CONTACT (LWT)</span>';
}

const GAS_COLORS = ["#38bdf8", "#22c55e", "#f59e0b", "#a855f7", "#ec4899", "#14b8a6"];

function renderBarChart6Gas(sebaranGas) {
  const svg = document.getElementById("inferenceChart");
  const countByClass = {};
  (sebaranGas || []).forEach((item) => {
    countByClass[item.kelas] = Number(item.jumlah || 0);
  });

  const items = [1, 2, 3, 4, 5, 6].map((k) => ({
    kelas: k,
    label: GAS_ENGLISH_MAP[k].label,
    jumlah: countByClass[k] || 0,
  }));

  const totalSamples = items.reduce((acc, it) => acc + it.jumlah, 0);
  const maxVal = Math.max(1, ...items.map((it) => it.jumlah));

  const width = 900;
  const chartTop = 34;
  const chartBottom = 212;
  const chartHeight = chartBottom - chartTop;
  const padLeft = 52;
  const padRight = 24;
  const plotW = width - padLeft - padRight;
  const slotW = plotW / items.length;
  const barW = Math.min(76, slotW * 0.54);

  const gridLines = [0, 0.25, 0.5, 0.75, 1].map((frac) => {
    const y = chartBottom - frac * chartHeight;
    const tickVal = Math.round(frac * maxVal);
    return `
      <line x1="${padLeft}" y1="${y.toFixed(1)}" x2="${width - padRight}" y2="${y.toFixed(1)}" stroke="#1f2937" stroke-width="1" />
      <text x="${padLeft - 8}" y="${(y + 4).toFixed(1)}" fill="#94a3b8" font-size="11" text-anchor="end">${tickVal}</text>
    `;
  }).join("");

  const bars = items.map((it, idx) => {
    const count = it.jumlah;
    const barH = (count / maxVal) * chartHeight;
    const cx = padLeft + idx * slotW + slotW / 2;
    const x = cx - barW / 2;
    const y = chartBottom - barH;
    const color = GAS_COLORS[idx % GAS_COLORS.length];
    return `
      <rect x="${x.toFixed(1)}" y="${y.toFixed(1)}" width="${barW.toFixed(1)}" height="${Math.max(2, barH).toFixed(1)}" rx="5" fill="${color}" fill-opacity="0.88" />
      <text x="${cx.toFixed(1)}" y="${Math.max(16, y - 7).toFixed(1)}" fill="#f8fafc" font-size="12.5" font-weight="700" text-anchor="middle">${count}</text>
      <text x="${cx.toFixed(1)}" y="${chartBottom + 18}" fill="#cbd5e1" font-size="11.5" font-weight="600" text-anchor="middle">${esc(it.label)}</text>
    `;
  }).join("");

  svg.innerHTML = `
    <text x="${padLeft}" y="18" fill="#94a3b8" font-size="11.5">Total P2 6-Gas Classifications: ${totalSamples} samples</text>
    ${gridLines}
    <line x1="${padLeft}" y1="${chartBottom}" x2="${width - padRight}" y2="${chartBottom}" stroke="#334155" stroke-width="1.5" />
    ${bars}
  `;
}

async function refreshAll() {
  const excludeSyn = document.getElementById("chkExcludeSynthetic").checked;
  const devFilter = document.getElementById("selDeviceFilter").value;
  const rangeFilter = document.getElementById("selTimeRange").value;

  const [devData, infData, otaData, healthData, alarmData, fwData] = await Promise.all([
    fetchJson("/api/perangkat"),
    fetchJson(`/api/telemetri/inferensi?rentang=${encodeURIComponent(rangeFilter)}&exclude_synthetic=${excludeSyn}&device_id=${encodeURIComponent(devFilter)}`),
    fetchJson("/api/ota/ringkasan"),
    fetchJson(`/api/kesehatan/penerimaan?exclude_synthetic=${excludeSyn}`),
    fetchJson("/api/alarm"),
    fetchJson("/api/firmware"),
  ]);

  // Device dropdowns (D3 & D7)
  const devOptions = '<option value="">All Devices</option>' +
    devData.perangkat.map((d) => `<option value="${esc(d.device_id)}">${esc(d.device_id)}</option>`).join("");
  const selDev = document.getElementById("selDeviceFilter");
  const curDev = selDev.value;
  selDev.innerHTML = devOptions;
  selDev.value = curDev;

  const histDev = document.getElementById("histDevice");
  const curHistDev = histDev.value;
  histDev.innerHTML = devOptions;
  histDev.value = curHistDev;

  // D1 & D2
  const onlineCnt = devData.perangkat.filter((d) => d.status_koneksi === "daring").length;
  document.getElementById("kpiOnline").textContent = `${onlineCnt} / ${devData.perangkat.length}`;
  document.getElementById("tblDevices").innerHTML = devData.perangkat.map((d) => `
    <tr>
      <td><code>${esc(d.device_id)}</code></td>
      <td>${esc(d.tenant)}</td>
      <td>${deviceStatusBadge(d.status_koneksi)}</td>
      <td>${esc(d.alasan_luring || "-")}</td>
      <td><strong>${esc(d.fw_versi_aktif)}</strong></td>
      <td><span class="badge badge-info">Slot ${esc(d.slot_aktif || "A")}</span></td>
      <td>${esc(d.mode_aktif || d.mode_terakhir || "live")}</td>
      <td>${formatWib(d.terakhir_terlihat)}</td>
    </tr>
  `).join("") || '<tr><td colspan="8">No devices registered yet.</td></tr>';

  // D3
  renderBarChart6Gas(infData.sebaran_gas);
  document.getElementById("tblInference").innerHTML = [...infData.data].reverse().slice(0, 30).map((r) => `
    <tr>
      <td>${formatWib(r.ts_efektif)}</td>
      <td><code>${esc(r.device_id)}</code></td>
      <td>${r.kelas_gas ? `<strong>${esc(r.kelas_gas)}</strong>` : "-"}</td>
      <td><span class="badge badge-info">${esc(formatGasName(r.kelas_gas, r.nama_gas || r.label_inferensi))}</span></td>
      <td>${Number(r.nilai_inferensi ?? 0).toFixed(2)}</td>
      <td>${(Number(r.skor_kepercayaan ?? 0) * 100).toFixed(1)}%</td>
      <td>${Number(r.latensi_ms ?? 0).toFixed(1)}</td>
      <td>${esc(r.slot_aktif || "A")}</td>
      <td>${esc(r.mode)}${r.synthetic ? " (synthetic)" : ""}</td>
      <td>${r.di_luar_rentang ? '<span class="badge badge-warn">Out of Range</span>' : '<span class="badge badge-ok">Normal</span>'}</td>
    </tr>
  `).join("") || '<tr><td colspan="10">No inference records in this time range.</td></tr>';

  // D4
  document.getElementById("kpiStalled").textContent = otaData.jumlah_mandek;
  document.getElementById("tblOta").innerHTML = otaData.kampanye.map((c) => `
    <tr>
      <td><code>${esc(c.campaign_id)}</code></td>
      <td><code>${esc(c.target_device_id)}</code></td>
      <td>${esc(c.fw_version)}</td>
      <td><span class="badge badge-info">${esc(c.state)}</span></td>
      <td>${esc(c.chunk_diterima)} / ${esc(c.chunk_total)}</td>
      <td>${esc(c.lama_di_state_detik)}s</td>
      <td>${c.mandek ? '<span class="badge badge-danger">STALLED</span>' : esc(c.status_kampanye)}</td>
      <td>${esc(c.alasan_gagal || c.error_message || "-")}</td>
    </tr>
  `).join("") || '<tr><td colspan="8">No OTA campaigns yet.</td></tr>';

  document.getElementById("tblOtaFailed").innerHTML = otaData.riwayat_gagal.map((c) => `
    <tr>
      <td><code>${esc(c.campaign_id)}</code></td>
      <td><code>${esc(c.target_device_id)}</code></td>
      <td><span class="badge badge-danger">${esc(c.status_kampanye)}</span></td>
      <td>${esc(c.alasan_gagal)}</td>
    </tr>
  `).join("") || '<tr><td colspan="4">No failed or rolled-back campaigns.</td></tr>';

  // Firmware select
  const fwSel = document.getElementById("otaFwSelect");
  const curFw = fwSel.value;
  fwSel.innerHTML = fwData.firmware.map((f) =>
    `<option value="${f.id}">v${esc(f.fw_version)} (${esc(f.nama_file)})</option>`
  ).join("") || '<option value="">No firmware uploaded</option>';
  if (curFw) fwSel.value = curFw;

  // D5
  const ring = healthData.ringkasan;
  document.getElementById("kpiAccepted").textContent = ring.total_diterima;
  document.getElementById("kpiRejected").textContent = `${ring.total_ditolak} (${ring.laju_penolakan_persen}%)`;
  document.getElementById("kpiDuplicate").textContent = `${ring.total_duplikat} (${ring.laju_duplikat_persen}%)`;
  document.getElementById("tblDeadLetter").innerHTML = healthData.surat_mati.slice(0, 20).map((s) => `
    <tr>
      <td>${formatWib(s.ts_terima)}</td>
      <td><code>${esc(s.topik)}</code></td>
      <td><span class="badge badge-danger">${esc(s.alasan_penolakan)}</span></td>
      <td>${esc(s.ukuran_byte)} B</td>
    </tr>
  `).join("") || '<tr><td colspan="4">No dead-letter messages recorded.</td></tr>';

  // D6
  document.getElementById("kpiAlarms").textContent = alarmData.alarm_aktif.length;
  document.getElementById("tblAlarms").innerHTML = alarmData.riwayat.slice(0, 25).map((a) => `
    <tr>
      <td>${formatWib(a.ts_efektif)}</td>
      <td><code>${esc(a.device_id)}</code></td>
      <td>${esc(a.kode_kejadian)}</td>
      <td><span class="badge ${a.tingkat === "critical" ? "badge-danger" : "badge-warn"}">${esc(a.tingkat)}</span></td>
      <td>${esc(a.pesan)}</td>
      <td>${a.diakui ? '<span class="badge badge-ok">Acknowledged</span>' : `<button class="btn btn-secondary btn-sm" onclick="ackAlarm(${a.id})">Acknowledge</button>`}</td>
    </tr>
  `).join("") || '<tr><td colspan="6">No alarms recorded.</td></tr>';
}

window.ackAlarm = async function (id) {
  await fetchJson(`/api/alarm/${id}/akui`, { method: "POST" });
  await refreshAll();
};

document.getElementById("formUploadFw").addEventListener("submit", async (e) => {
  e.preventDefault();
  const fd = new FormData();
  fd.append("fw_version", document.getElementById("fwVersion").value);
  fd.append("fw_version_code", document.getElementById("fwCode").value);
  fd.append("catatan_perubahan", document.getElementById("fwNotes").value);
  fd.append("file", document.getElementById("fwFile").files[0]);
  const res = await fetchJson("/api/firmware/upload", { method: "POST", body: fd });
  document.getElementById("fwMsg").textContent = `Uploaded v${res.firmware.fw_version} (SHA-256: ${res.firmware.fw_sha256.slice(0, 12)}...)`;
  await refreshAll();
});

document.getElementById("formStartOta").addEventListener("submit", async (e) => {
  e.preventDefault();
  const body = {
    firmware_id: Number(document.getElementById("otaFwSelect").value),
    device_id: document.getElementById("otaDeviceId").value,
    tenant: document.getElementById("otaTenant").value,
  };
  const res = await fetchJson("/api/ota/kampanye", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  document.getElementById("otaMsg").textContent = `Campaign ${res.manifest.campaign_id} dispatched to ${res.manifest.device_id}`;
  await refreshAll();
});

document.getElementById("btnRefresh").addEventListener("click", () => {
  refreshAll();
  if (!document.getElementById("tab-historical").classList.contains("hidden")) {
    loadHistorical();
  }
});
document.getElementById("chkExcludeSynthetic").addEventListener("change", () => {
  refreshAll();
  if (!document.getElementById("tab-historical").classList.contains("hidden")) {
    histState.offset = 0;
    loadHistorical();
  }
});
document.getElementById("selDeviceFilter").addEventListener("change", refreshAll);
document.getElementById("selTimeRange").addEventListener("change", refreshAll);

// ---------------------------------------------------------------------------
// D7: Historical Data
// ---------------------------------------------------------------------------
const SUBTOPIK_BY_SUMBER = {
  telemetri: [
    ["", "All Subtopics"],
    ["telemetry/inference", "telemetry/inference"],
    ["telemetry/raw", "telemetry/raw"],
    ["telemetry/health", "telemetry/health"],
  ],
  kejadian: [
    ["", "All Subtopics"],
    ["event/alarm", "event/alarm"],
    ["state/online", "state/online"],
    ["ota/status", "ota/status"],
    ["ota/ack", "ota/ack"],
  ],
  surat_mati: [
    ["", "All Reasons"],
    ["json_tidak_sah", "json_tidak_sah"],
    ["versi_tidak_dikenal", "versi_tidak_dikenal"],
    ["medan_hilang", "medan_hilang"],
    ["tipe_salah", "tipe_salah"],
    ["id_tidak_cocok", "id_tidak_cocok"],
    ["terlalu_besar", "terlalu_besar"],
    ["topik_tidak_sah", "topik_tidak_sah"],
  ],
};

const histState = { offset: 0, total: 0 };

function syncHistSubtopikOptions() {
  const sumber = document.getElementById("histSumber").value;
  const sel = document.getElementById("histSubtopik");
  sel.innerHTML = (SUBTOPIK_BY_SUMBER[sumber] || []).map(
    ([v, lbl]) => `<option value="${esc(v)}">${esc(lbl)}</option>`
  ).join("");
}

function buildHistQueryParams(includePaging = true) {
  const params = new URLSearchParams();
  params.set("sumber", document.getElementById("histSumber").value);
  params.set("exclude_synthetic", document.getElementById("chkExcludeSynthetic").checked);
  const dev = document.getElementById("histDevice").value;
  const sub = document.getElementById("histSubtopik").value;
  const mode = document.getElementById("histMode").value;
  const awal = document.getElementById("histAwal").value;
  const akhir = document.getElementById("histAkhir").value;
  if (dev) params.set("device_id", dev);
  if (sub) params.set("subtopik", sub);
  if (mode) params.set("mode", mode);
  if (awal) params.set("awal", awal);
  if (akhir) params.set("akhir", akhir);
  if (includePaging) {
    params.set("limit", document.getElementById("histLimit").value);
    params.set("offset", String(histState.offset));
  }
  return params.toString();
}

async function loadHistorical() {
  const data = await fetchJson(`/api/historis?${buildHistQueryParams(true)}`);
  histState.total = data.total;
  const ring = data.ringkasan || {};
  document.getElementById("histTotal").textContent = data.total;
  document.getElementById("histAvgVal").textContent = ring.rata_nilai !== null && ring.rata_nilai !== undefined ? Number(ring.rata_nilai).toFixed(2) : "-";
  document.getElementById("histAvgLat").textContent = ring.rata_latensi_ms !== null && ring.rata_latensi_ms !== undefined ? Number(ring.rata_latensi_ms).toFixed(2) : "-";
  document.getElementById("histWindow").textContent = ring.waktu_pertama
    ? `${formatWib(ring.waktu_pertama)} to ${formatWib(ring.waktu_terakhir)}`
    : "-";

  const limit = Number(data.limit);
  const page = Math.floor(data.offset / limit) + 1;
  const totalPages = Math.max(1, Math.ceil(data.total / limit));
  document.getElementById("histPageInfo").textContent = `Page ${page} of ${totalPages} (${data.total} rows)`;
  document.getElementById("btnHistPrev").disabled = data.offset <= 0;
  document.getElementById("btnHistNext").disabled = data.offset + data.data.length >= data.total;

  const thead = document.getElementById("histThead");
  const tbody = document.getElementById("histTbody");
  if (data.sumber === "telemetri") {
    thead.innerHTML = `<tr>
      <th>Timestamp (WIB)</th><th>Device ID</th><th>Subtopic</th><th>FW</th><th>Slot</th>
      <th>Class</th><th>Gas / Label</th><th>Value</th><th>Confidence</th><th>Latency (ms)</th>
      <th>Mode</th><th>Range</th><th>msg_id</th>
    </tr>`;
    tbody.innerHTML = data.data.map((r) => `<tr>
      <td>${formatWib(r.ts_efektif)}</td>
      <td><code>${esc(r.device_id)}</code></td>
      <td><code>${esc(r.subtopik)}</code></td>
      <td>${esc(r.fw_version)}</td>
      <td>${esc(r.slot_aktif || "A")}</td>
      <td>${r.kelas_gas ? `<strong>${esc(r.kelas_gas)}</strong>` : "-"}</td>
      <td>${r.nama_gas || r.label_inferensi ? `<span class="badge badge-info">${esc(formatGasName(r.kelas_gas, r.nama_gas || r.label_inferensi))}</span>` : "-"}</td>
      <td>${r.nilai_inferensi !== null && r.nilai_inferensi !== undefined ? Number(r.nilai_inferensi).toFixed(2) : "-"}</td>
      <td>${r.skor_kepercayaan !== null && r.skor_kepercayaan !== undefined ? (Number(r.skor_kepercayaan) * 100).toFixed(1) + "%" : "-"}</td>
      <td>${r.latensi_ms !== null && r.latensi_ms !== undefined ? Number(r.latensi_ms).toFixed(1) : "-"}</td>
      <td>${esc(r.mode)}${r.synthetic ? " (synthetic)" : ""}</td>
      <td>${r.di_luar_rentang ? '<span class="badge badge-warn">Out of Range</span>' : '<span class="badge badge-ok">Normal</span>'}</td>
      <td><code>${esc(r.msg_id)}</code></td>
    </tr>`).join("") || '<tr><td colspan="13">No matching historical telemetry records.</td></tr>';
  } else if (data.sumber === "kejadian") {
    thead.innerHTML = `<tr>
      <th>Timestamp (WIB)</th><th>Device ID</th><th>Subtopic</th><th>Code / State</th>
      <th>Severity</th><th>Message</th><th>Mode</th><th>msg_id</th>
    </tr>`;
    tbody.innerHTML = data.data.map((r) => `<tr>
      <td>${formatWib(r.ts_efektif)}</td>
      <td><code>${esc(r.device_id)}</code></td>
      <td><code>${esc(r.subtopik)}</code></td>
      <td><span class="badge badge-info">${esc(r.kode_kejadian)}</span></td>
      <td>${esc(r.tingkat || "-")}</td>
      <td>${esc(r.pesan || "-")}</td>
      <td>${esc(r.mode)}${r.synthetic ? " (synthetic)" : ""}</td>
      <td><code>${esc(r.msg_id)}</code></td>
    </tr>`).join("") || '<tr><td colspan="8">No matching historical events.</td></tr>';
  } else {
    thead.innerHTML = `<tr>
      <th>Received (WIB)</th><th>Topic Device</th><th>Topic</th>
      <th>Rejection Reason</th><th>Detail</th><th>Size</th>
    </tr>`;
    tbody.innerHTML = data.data.map((r) => `<tr>
      <td>${formatWib(r.ts_terima)}</td>
      <td><code>${esc(r.device_id_topik || "-")}</code></td>
      <td><code>${esc(r.topik)}</code></td>
      <td><span class="badge badge-danger">${esc(r.alasan_penolakan)}</span></td>
      <td>${esc(r.detail)}</td>
      <td>${esc(r.ukuran_byte)} B</td>
    </tr>`).join("") || '<tr><td colspan="6">No matching dead-letter records.</td></tr>';
  }
}

document.querySelectorAll(".tab-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".tab-btn").forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
    const target = btn.getAttribute("data-tab");
    document.getElementById("tab-live").classList.toggle("hidden", target !== "live");
    document.getElementById("tab-historical").classList.toggle("hidden", target !== "historical");
    document.getElementById("tab-report").classList.toggle("hidden", target !== "report");
    if (target === "historical") {
      loadHistorical();
    } else if (target === "report") {
      loadReportStatus();
    }
  });
});

// ---------------------------------------------------------------------------
// M7: Automated PDF Report
// ---------------------------------------------------------------------------
function initReportDefaultDates() {
  const nowWib = new Date(Date.now() + 7 * 3600 * 1000);
  const y = nowWib.getUTCFullYear();
  const m = String(nowWib.getUTCMonth() + 1).padStart(2, "0");
  const d = String(nowWib.getUTCDate()).padStart(2, "0");
  const awalEl = document.getElementById("repAwal");
  const akhirEl = document.getElementById("repAkhir");
  if (!awalEl.value) awalEl.value = `${y}-${m}-${d}T00:00`;
  if (!akhirEl.value) akhirEl.value = `${y}-${m}-${d}T23:59`;
}

function renderReportSummary(data) {
  const pdfReady = Boolean(data.tersedia ?? data.pdf_tersedia);
  const statReady = Boolean(data.stat_tersedia ?? data.stat);
  document.getElementById("btnReportPdf").disabled = !pdfReady;
  document.getElementById("btnReportStat").disabled = !statReady;
  document.getElementById("btnReportZip").disabled = !statReady;

  const st = data.stat;
  if (!st) return;

  const k1 = st.kelompok_1_penerimaan || {};
  const k2 = st.kelompok_2_ketersediaan || {};
  const k3 = st.kelompok_3_inferensi || {};
  const k4 = st.kelompok_4_latensi || {};
  const k5 = st.kelompok_5_ota || {};
  const k6 = st.kelompok_6_pembandingan || {};

  document.getElementById("repK1").textContent = `${k1.total_diterima ?? 0} / ${k1.total_ditolak ?? 0} / ${k1.total_duplikat ?? 0}`;
  document.getElementById("repK2").textContent = `${k2.rata_proporsi_daring_persen ?? 100}%`;
  document.getElementById("repK3").textContent = `${k3.jumlah_sampel ?? 0} samples`;
  document.getElementById("repK4").textContent = `${k4.median_ms ?? 0} / ${k4.p95_ms ?? 0} ms`;
  document.getElementById("repK5").textContent = `${k5.berhasil ?? 0} ok / ${k5.gagal ?? 0} fail / ${k5.rollback ?? 0} rb`;
  document.getElementById("repK6").textContent = `p=${k6.p_value ?? "-"} (δ=${k6.ukuran_efek_cliffs_delta ?? "-"})`;

  const jb = st.jumlah_baris_kueri || {};
  document.getElementById("tblReportMeta").innerHTML = `
    <tr><td>Data Period (WIB)</td><td><code>${formatWib(st.periode?.awal)}</code> to <code>${formatWib(st.periode?.akhir)}</code></td></tr>
    <tr><td>Generator Version</td><td>${esc(st.versi_pembangkit)}</td></tr>
    <tr><td>Query Row Counts</td><td>Ingestion: ${esc(jb.penerimaan)}, Episodes: ${esc(jb.episode_luring)}, Inference: ${esc(jb.inferensi)}, OTA: ${esc(jb.ota_baris)}</td></tr>
    <tr><td>Label Distribution (G3)</td><td><code>${esc(JSON.stringify(k3.frekuensi_label || {}))}</code></td></tr>
    <tr><td><code>stat.json</code> SHA-256</td><td><code>${esc(data.stat_sha256 || "-")}</code></td></tr>
    <tr><td>PDF Report SHA-256</td><td><code>${esc(data.pdf_sha256 || "-")}</code></td></tr>
  `;
}

async function loadReportStatus() {
  initReportDefaultDates();
  const data = await fetchJson("/api/laporan/status");
  renderReportSummary(data);
  if (data.tersedia) {
    document.getElementById("repMsg").textContent = "Latest PDF report is ready for download.";
  }
}

document.getElementById("btnReportGenerate").addEventListener("click", async () => {
  initReportDefaultDates();
  const btn = document.getElementById("btnReportGenerate");
  const msgEl = document.getElementById("repMsg");
  btn.disabled = true;
  btn.textContent = "Generating PDF...";
  msgEl.textContent = "Running SQL queries, statistics, gnuplot figures, and pdflatex compilation...";
  try {
    const res = await fetchJson("/api/laporan/buat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        awal: document.getElementById("repAwal").value,
        akhir: document.getElementById("repAkhir").value,
      }),
    });
    renderReportSummary(res);
    msgEl.textContent = "Done! PDF report, gnuplot figures, and stat.json are ready to download.";
  } catch (err) {
    msgEl.textContent = `Report generation failed: ${err.message}`;
  } finally {
    btn.disabled = false;
    btn.textContent = "Generate PDF Report";
  }
});

document.getElementById("btnReportPdf").addEventListener("click", () => {
  window.location.href = "/api/laporan/unduh/pdf";
});
document.getElementById("btnReportStat").addEventListener("click", () => {
  window.location.href = "/api/laporan/unduh/stat";
});
document.getElementById("btnReportZip").addEventListener("click", () => {
  window.location.href = "/api/laporan/unduh/zip";
});

document.getElementById("histSumber").addEventListener("change", () => {
  syncHistSubtopikOptions();
  histState.offset = 0;
  loadHistorical();
});
document.getElementById("btnHistApply").addEventListener("click", () => {
  histState.offset = 0;
  loadHistorical();
});
document.getElementById("btnHistReset").addEventListener("click", () => {
  document.getElementById("histDevice").value = "";
  document.getElementById("histMode").value = "";
  document.getElementById("histAwal").value = "";
  document.getElementById("histAkhir").value = "";
  syncHistSubtopikOptions();
  histState.offset = 0;
  loadHistorical();
});
document.getElementById("btnHistPrev").addEventListener("click", () => {
  const limit = Number(document.getElementById("histLimit").value);
  histState.offset = Math.max(0, histState.offset - limit);
  loadHistorical();
});
document.getElementById("btnHistNext").addEventListener("click", () => {
  const limit = Number(document.getElementById("histLimit").value);
  if (histState.offset + limit < histState.total) {
    histState.offset += limit;
    loadHistorical();
  }
});
document.getElementById("btnHistExport").addEventListener("click", () => {
  window.location.href = `/api/historis/ekspor?${buildHistQueryParams(false)}`;
});

syncHistSubtopikOptions();
refreshAll();
setInterval(refreshAll, 3000);
