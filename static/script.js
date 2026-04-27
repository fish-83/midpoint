/**
 * 中間駅提案アプリ - フロントエンドスクリプト
 */

// ===== 初期化 =====

let participantCount = 0;

document.addEventListener("DOMContentLoaded", () => {
  loadStations();
  addParticipant("Aさん", "");
  addParticipant("Bさん", "");
  addParticipant("Cさん", "");

  document.getElementById("add-btn").addEventListener("click", () => addParticipant());
  document.getElementById("search-btn").addEventListener("click", handleSearch);
});


// ===== 駅リスト取得（入力補完用） =====

async function loadStations() {
  try {
    const res = await fetch("/api/stations");
    const data = await res.json();
    const datalist = document.getElementById("station-list");
    datalist.innerHTML = data.stations
      .map(s => `<option value="${escapeHtml(s)}">`)
      .join("");
  } catch (e) {
    console.warn("駅リストの取得に失敗しました", e);
  }
}


// ===== 参加者行の追加・削除 =====

function addParticipant(defaultName = "", defaultStation = "") {
  participantCount++;
  const id = participantCount;

  const row = document.createElement("div");
  row.className = "participant-row";
  row.dataset.id = id;

  row.innerHTML = `
    <input
      type="text"
      class="participant-name-input"
      placeholder="名前"
      value="${escapeHtml(defaultName)}"
      aria-label="参加者名"
    >
    <input
      type="text"
      class="participant-station-input"
      list="station-list"
      placeholder="最寄駅（例：吉祥寺）"
      value="${escapeHtml(defaultStation)}"
      aria-label="最寄駅"
    >
    <button class="remove-btn" type="button" aria-label="削除" onclick="removeParticipant(${id})">
      ✕
    </button>
  `;

  document.getElementById("participants-list").appendChild(row);
  // 新規追加時は駅名入力にフォーカス
  if (defaultName === "") {
    row.querySelector(".participant-station-input").focus();
  }
}

function removeParticipant(id) {
  const row = document.querySelector(`.participant-row[data-id="${id}"]`);
  if (!row) return;

  const list = document.getElementById("participants-list");
  if (list.querySelectorAll(".participant-row").length <= 2) {
    showError("参加者は2人以上必要です");
    return;
  }
  row.remove();
}


// ===== 検索処理 =====

async function handleSearch() {
  hideError();
  const participants = collectParticipants();

  if (participants.length < 2) {
    showError("参加者を2人以上入力してください");
    return;
  }

  const emptyStation = participants.find(p => !p.station.trim());
  if (emptyStation) {
    showError(`「${emptyStation.name}」の最寄駅が入力されていません`);
    return;
  }

  const priority = document.querySelector('input[name="priority"]:checked')?.value || "balanced";
  const datetimeStr = document.getElementById("datetime-input").value || null;

  setLoading(true);

  try {
    const res = await fetch("/api/search", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        participants,
        datetime_str: datetimeStr,
        priority,
      }),
    });

    if (!res.ok) throw new Error(`サーバーエラー: ${res.status}`);

    const data = await res.json();
    renderResults(data);
  } catch (e) {
    showError("検索中にエラーが発生しました: " + e.message);
  } finally {
    setLoading(false);
  }
}

function collectParticipants() {
  return Array.from(document.querySelectorAll(".participant-row")).map(row => ({
    name: row.querySelector(".participant-name-input").value.trim() || "名無し",
    station: row.querySelector(".participant-station-input").value.trim(),
  }));
}


// ===== 結果の描画 =====

function renderResults(data) {
  const section = document.getElementById("results-section");
  const list = document.getElementById("results-list");
  const notice = document.getElementById("unknown-stations-notice");

  section.classList.remove("hidden");

  // 未知の駅の通知
  if (data.unknown_stations && data.unknown_stations.length > 0) {
    notice.classList.remove("hidden");
    notice.textContent = `⚠️ データにない駅のため除外しました: ${data.unknown_stations.join("、")}`;
  } else {
    notice.classList.add("hidden");
  }

  list.innerHTML = "";

  if (!data.results || data.results.length === 0) {
    list.innerHTML = `
      <div class="card" style="text-align:center; color:var(--text-muted); padding:32px;">
        候補駅が見つかりませんでした。<br>駅名を確認してください。
      </div>`;
    return;
  }

  data.results.forEach((result, index) => {
    list.appendChild(buildResultCard(result, index));
  });

  // スクロール
  section.scrollIntoView({ behavior: "smooth", block: "start" });
}

function buildResultCard(result, index) {
  const card = document.createElement("div");
  card.className = `result-card rank-${result.rank <= 3 ? result.rank : "other"}`;
  card.style.animationDelay = `${index * 60}ms`;

  const rankEmoji = result.rank === 1 ? "🥇" : result.rank === 2 ? "🥈" : result.rank === 3 ? "🥉" : result.rank;
  const badgeClass = result.rank <= 3 ? `rank-${result.rank}` : "rank-other";

  // 参加者テーブル行
  const participantRows = result.participants.map(p => {
    const transferClass = p.transfers === 0 ? "zero" : "";
    const transferText = p.transfers === 0 ? "なし" : `${p.transfers}回`;
    return `
      <tr>
        <td>${escapeHtml(p.participant_name)}</td>
        <td>${p.time_minutes}<span class="summary-unit">分</span></td>
        <td>¥${p.fare_yen.toLocaleString()}</td>
        <td><span class="transfers-badge ${transferClass}">${transferText}</span></td>
      </tr>
    `;
  }).join("");

  card.innerHTML = `
    <div class="result-card-header">
      <div class="rank-badge ${badgeClass}">${rankEmoji}</div>
      <div>
        <div class="station-name">${escapeHtml(result.station)}駅</div>
      </div>
      <div class="score-chip">スコア: ${result.score}</div>
    </div>

    <div class="summary-grid">
      <div class="summary-item">
        <div class="summary-label">平均移動時間</div>
        <div class="summary-value">${result.avg_time}<span class="summary-unit">分</span></div>
      </div>
      <div class="summary-item">
        <div class="summary-label">時間差（最大）</div>
        <div class="summary-value">${result.time_diff}<span class="summary-unit">分</span></div>
      </div>
      <div class="summary-item">
        <div class="summary-label">平均運賃</div>
        <div class="summary-value">¥${result.avg_fare.toLocaleString()}</div>
      </div>
    </div>

    <table class="participants-table">
      <thead>
        <tr>
          <th>参加者</th>
          <th>時間</th>
          <th>運賃</th>
          <th>乗換</th>
        </tr>
      </thead>
      <tbody>
        ${participantRows}
      </tbody>
    </table>

    <div class="reason-box">
      <div class="reason-label">💡 おすすめの理由</div>
      <div>${escapeHtml(result.reason)}</div>
    </div>
  `;

  return card;
}


// ===== ローディング状態 =====

function setLoading(isLoading) {
  const btn = document.getElementById("search-btn");
  const text = document.getElementById("search-btn-text");
  btn.disabled = isLoading;
  text.innerHTML = isLoading
    ? `<span class="loading-spinner"></span>検索中...`
    : "🔍 集合駅を探す";
}


// ===== エラー表示 =====

function showError(message) {
  const box = document.getElementById("error-box");
  box.textContent = "⚠️ " + message;
  box.classList.remove("hidden");
  box.scrollIntoView({ behavior: "smooth", block: "nearest" });
}

function hideError() {
  document.getElementById("error-box").classList.add("hidden");
}


// ===== XSSを防ぐエスケープ処理 =====

function escapeHtml(str) {
  return String(str)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#039;");
}
