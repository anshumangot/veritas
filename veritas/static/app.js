"use strict";
const $ = (id) => document.getElementById(id);
let file = null, lastRun = null, planId = null, chainOn = false;

const pct = (x) => (x * 100).toFixed(2) + "%";
const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const cls = (x) => (x > 0 ? "pos" : x < 0 ? "neg" : "");

function toast(msg, err = false) {
  const t = $("toast");
  t.textContent = msg; t.className = "show" + (err ? " err" : "");
  clearTimeout(toast.id); toast.id = setTimeout(() => (t.className = ""), 3500);
}

async function api(url, opts) {
  const res = await fetch(url, opts);
  const body = await res.json().catch(() => ({}));
  if (!res.ok) {
    const d = body.detail;
    throw new Error(typeof d === "string" ? d : Array.isArray(d) ? d.map((e) => e.msg).join("; ") : "Request failed (" + res.status + ")");
  }
  return body;
}

function formData() {
  const fd = new FormData();
  if (file) fd.append("file", file);
  fd.append("fast", $("fast").value); fd.append("slow", $("slow").value);
  fd.append("cost_bps", $("cost").value); fd.append("risk_free_rate", $("rf").value);
  return fd;
}

function setPlan(id) {
  planId = id;
  $("plan").hidden = id === null;
  if (id !== null) $("plan").textContent = `Plan #${id} locked. Register will be checked against it.`;
}

function busy(btn, on) { btn.classList.toggle("busy", on); btn.disabled = on; }

function setFile(f) {
  file = f;
  $("dropTitle").textContent = f ? f.name : "Using built-in synthetic sample";
  $("dropHint").innerHTML = f ? (f.size / 1024).toFixed(1) + " KB · click to replace" : "Drop a CSV with <code>date</code>,<code>close</code> columns, or click to browse";
  $("clearFile").hidden = !f;
  $("regBtn").disabled = true;
  setPlan(null);
}

function render(run) {
  const r = run.report;
  $("empty").hidden = true; $("out").hidden = false;
  const items = [
    ["Total return", pct(r.total_return), cls(r.total_return)],
    ["Annualized", pct(r.annualized_return), cls(r.annualized_return)],
    ["Volatility", pct(r.annualized_volatility), ""],
    ["Sharpe", r.sharpe_ratio.toFixed(2), cls(r.sharpe_ratio)],
    ["Max drawdown", pct(r.max_drawdown), "neg"],
    ["VaR 95% (1d)", pct(r.historical_var_95_daily), "neg"],
    ["Buy & hold", pct(r.buy_hold_total_return), cls(r.buy_hold_total_return)],
    ["Trades", r.trades, ""],
  ];
  $("metrics").innerHTML = items.map(([k, v, c]) => `<div class="m"><small>${k}</small><b class="${c}">${v}</b></div>`).join("");
  $("range").textContent = `${r.start} → ${r.end} · ${r.observations} obs`;
  chart(r.equity_curve);
  $("hashes").innerHTML = Object.entries(run.hashes).map(([k, v]) =>
    `<div><dt>${k.replace("_", " ")}</dt><dd>${v}</dd><button class="link copy" data-h="${v}">Copy</button></div>`).join("");
}

function chart(pts) {
  const W = 800, H = 280, P = { l: 46, r: 10, t: 10, b: 22 };
  const vals = pts.flatMap((p) => [p.equity, p.buy_hold]);
  let lo = Math.min(...vals), hi = Math.max(...vals); const pad = (hi - lo) * 0.08 || 0.05; lo -= pad; hi += pad;
  const x = (i) => P.l + (i / (pts.length - 1)) * (W - P.l - P.r);
  const y = (v) => P.t + (1 - (v - lo) / (hi - lo)) * (H - P.t - P.b);
  const path = (k) => pts.map((p, i) => (i ? "L" : "M") + x(i).toFixed(1) + " " + y(p[k]).toFixed(1)).join("");
  let grid = "";
  for (let i = 0; i <= 4; i++) {
    const v = lo + ((hi - lo) * i) / 4;
    grid += `<line x1="${P.l}" x2="${W - P.r}" y1="${y(v)}" y2="${y(v)}" stroke="var(--line)"/><text x="${P.l - 6}" y="${y(v) + 4}" text-anchor="end" font-size="11" fill="var(--mute)">${v.toFixed(2)}</text>`;
  }
  $("chart").innerHTML = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Equity curve of strategy versus buy and hold">${grid}
    <line x1="${P.l}" x2="${W - P.r}" y1="${y(1)}" y2="${y(1)}" stroke="var(--mute)" stroke-dasharray="4 4" opacity=".5"/>
    <path d="${path("buy_hold")}" fill="none" stroke="var(--mute)" stroke-width="1.5"/>
    <path d="${path("equity")}" fill="none" stroke="var(--acc)" stroke-width="2.2"/>
    <line id="cur" y1="${P.t}" y2="${H - P.b}" stroke="var(--mute)" opacity="0"/></svg><div class="tip" id="tip" hidden></div>`;
  const svg = $("chart").querySelector("svg"), tip = $("tip"), cur = $("cur");
  svg.addEventListener("mousemove", (e) => {
    const b = svg.getBoundingClientRect(), fx = ((e.clientX - b.left) / b.width) * W;
    const i = Math.max(0, Math.min(pts.length - 1, Math.round(((fx - P.l) / (W - P.l - P.r)) * (pts.length - 1))));
    const p = pts[i]; cur.setAttribute("x1", x(i)); cur.setAttribute("x2", x(i)); cur.setAttribute("opacity", 1);
    tip.hidden = false; tip.style.left = (x(i) / W) * b.width + "px"; tip.style.top = (y(p.equity) / H) * b.height + 24 + "px";
    tip.innerHTML = `${p.date}<br>Strategy <b>${p.equity.toFixed(3)}</b> · B&amp;H ${p.buy_hold.toFixed(3)}`;
  });
  svg.addEventListener("mouseleave", () => { tip.hidden = true; cur.setAttribute("opacity", 0); });
}

async function run(register) {
  lastRun = null;
  const btn = register ? $("regBtn") : $("runBtn");
  busy(btn, true);
  try {
    const fd = formData();
    if (register && planId !== null) fd.append("prereg_id", planId);
    const data = await api(register ? "/api/register" : "/api/run", { method: "POST", body: fd });
    lastRun = data; render(data);
    if (register) { toast("Registered as experiment #" + data.record.id); loadRegistry(); }
  } catch (e) { toast(e.message, true); }
  finally { busy(btn, false); $("regBtn").disabled = register || !lastRun; }
}

async function lockPlan() {
  busy($("planBtn"), true);
  try {
    const fd = formData(); fd.append("hypothesis", $("hyp").value);
    const plan = await api("/api/preregister", { method: "POST", body: fd });
    setPlan(plan.id); toast("Plan #" + plan.id + " locked"); loadRegistry();
  } catch (e) { toast(e.message, true); }
  busy($("planBtn"), false);
}

async function loadChain() {
  const el = $("chain");
  try {
    const c = await api("/api/integrity");
    el.className = "chain " + (c.ok ? "ok" : "bad");
    el.innerHTML = c.ok
      ? `<span class="pill ok">✓ Chain intact</span>${c.count} signed record(s) · head <code>${c.head.slice(0, 24)}…</code> <button class="link copy" data-h="${c.head}">Copy head</button>`
      : `<span class="pill fail">✗ Tampering detected</span>record #${c.broken_at}: ${esc(c.reason)}`;
  } catch (e) { el.textContent = "Integrity check unavailable"; }
}

async function loadRegistry() {
  loadChain();
  try {
    chainOn = (await api("/api/chain/status")).configured;
    const rows = await api("/experiments");
    $("noRows").hidden = rows.length > 0;
    $("rows").innerHTML = rows.map((r) => `<tr data-id="${r.id}"><td>#${r.id}</td><td>${esc(r.name)}${r.kind === "preregistration" ? '<span class="tag">plan</span>' : ""}${r.prereg_id ? `<span class="tag">plan #${r.prereg_id}</span>` : ""}${r.anchor ? `<span class="tag" title="tx ${esc(r.anchor.tx_hash)}">on-chain</span>` : ""}</td>
      <td>${esc((r.registered_at || "").slice(0, 19).replace("T", " "))}</td>
      <td>${Number.isFinite(r.metrics?.sharpe_ratio) ? r.metrics.sharpe_ratio.toFixed(2) : "–"}</td><td class="hash">${esc((r.report_hash || r.config_hash).slice(0, 16))}…</td>
      <td>${r.dataset_file && r.kind !== "study" ? `<button class="btn verify" data-id="${r.id}">Verify</button> ${r.kind === "preregistration" ? "" : `<a class="btn" href="/api/experiments/${r.id}/bundle">Proof</a>`}${chainOn && r.kind !== "preregistration" && !r.anchor ? ` <button class="btn anchor" data-id="${r.id}">Anchor</button>` : ""}` : '<span class="hash">hash-only</span>'} <span class="res"></span></td></tr>`).join("");
  } catch (e) { toast(e.message, true); }
}

document.addEventListener("click", async (e) => {
  const c = e.target.closest(".copy");
  if (c) { try { await navigator.clipboard.writeText(c.dataset.h); toast("Hash copied"); } catch { toast("Copy failed", true); } }
  const a = e.target.closest(".anchor");
  if (a) {
    busy(a, true);
    try { await api(`/api/experiments/${a.dataset.id}/anchor`, { method: "POST" }); toast("Anchored on-chain"); loadRegistry(); }
    catch (err) { toast(err.message, true); busy(a, false); }
  }
  const v = e.target.closest(".verify");
  if (v) {
    busy(v, true);
    try {
      const out = await api(`/api/experiments/${v.dataset.id}/recompute`, { method: "POST" });
      v.closest("tr").querySelector(".res").innerHTML = out.verified
        ? `<span class="pill ok">✓ ${out.kind === "preregistration" ? "plan intact" : "hashes + chain"}${out.onchain && out.onchain.checked ? " + on-chain" : ""}${out.prereg ? " + matches plan" : ""}</span>`
        : Object.entries(out.checks).map(([k, ok]) => `<span class="pill ${ok ? "ok" : "fail"}">${ok ? "✓" : "✗"} ${k.replace("_hash", "")}</span>`).join("") + (out.chain_ok ? "" : '<span class="pill fail">✗ chain</span>');
      if (out.prereg && !out.prereg.matches) v.closest("tr").querySelector(".res").innerHTML += '<span class="pill fail">✗ plan</span>';
      if (out.onchain && out.onchain.checked && !out.onchain.match) v.closest("tr").querySelector(".res").innerHTML += '<span class="pill fail">✗ on-chain</span>';
    } catch (err) { toast(err.message, true); }
    busy(v, false);
  }
});

const drop = $("drop");
$("file").addEventListener("change", (e) => e.target.files[0] && setFile(e.target.files[0]));
["dragover", "dragenter"].forEach((n) => drop.addEventListener(n, (e) => { e.preventDefault(); drop.classList.add("over"); }));
["dragleave", "drop"].forEach((n) => drop.addEventListener(n, () => drop.classList.remove("over")));
drop.addEventListener("drop", (e) => { e.preventDefault(); if (e.dataTransfer.files[0]) setFile(e.dataTransfer.files[0]); });
$("clearFile").addEventListener("click", () => { $("file").value = ""; setFile(null); });
$("runBtn").addEventListener("click", () => run(false));
$("planBtn").addEventListener("click", lockPlan);
$("regBtn").addEventListener("click", () => run(true));
$("refresh").addEventListener("click", loadRegistry);
["fast", "slow", "cost", "rf"].forEach((id) => $(id).addEventListener("input", () => { $("regBtn").disabled = true; setPlan(null); }));
loadRegistry();
