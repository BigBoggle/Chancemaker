function sortTableByColumn(table, columnIndex, type) {
  const tbody = table.querySelector("tbody");
  const rows = Array.from(tbody.querySelectorAll("tr"));

  // Determine sorting direction
  const currentDirection = table.dataset.sortDirection || "asc";
  const currentColumn = table.dataset.sortColumn;

  const direction =
    currentColumn == columnIndex && currentDirection === "asc" ? "desc" : "asc";

  rows.sort((a, b) => {
    let valA = a.cells[columnIndex].textContent.trim();
    let valB = b.cells[columnIndex].textContent.trim();

    if (type === "number") {
      valA = parseFloat(valA.replace(/[^\d.-]/g, ""));
      valB = parseFloat(valB.replace(/[^\d.-]/g, ""));

      valA = Number.isNaN(valA) ? -Infinity : valA;
      valB = Number.isNaN(valB) ? -Infinity : valB;
    } else if (type === "odds") {
      const parseOdds = (value) => {
        if (value.includes("-")) {
          const parts = value.split("-").map(Number);
          return parts.length === 2 && parts[1] !== 0
            ? parts[0] / parts[1]
            : Infinity;
        }
        const num = parseFloat(value.replace(/[^\d.-]/g, ""));
        return Number.isNaN(num) ? Infinity : num;
      };

      valA = parseOdds(valA);
      valB = parseOdds(valB);
    } else {
      valA = valA.toLowerCase();
      valB = valB.toLowerCase();
    }

    if (valA < valB) return direction === "asc" ? -1 : 1;
    if (valA > valB) return direction === "asc" ? 1 : -1;

    return 0;
  });

  rows.forEach((row) => tbody.appendChild(row));

  table.dataset.sortColumn = columnIndex;
  table.dataset.sortDirection = direction;

  const headers = table.querySelectorAll("th");
  headers.forEach((header, index) => {
    header.classList.remove("sorted-column");

    if (index === columnIndex) {
      header.classList.add("sorted-column");
      header.dataset.direction = direction;
    } else {
      delete header.dataset.direction;
    }
  });
}

function getBestPick(entries) {
  const candidates = (entries || []).filter((e) => !e.scratched);
  if (candidates.length === 0) return null;

  let best = null;
  let bestScore = -Infinity;

  for (const entry of candidates) {
    const pred = entry.predictions?.[0];
    const prob = pred?.win_probability;
    const odds = entry.morning_line_odds;

    if (typeof prob !== "number") continue;

    const score =
      typeof odds === "number" && odds > 0 ? prob * (odds + 1) - 1 : prob;

    if (score > bestScore) {
      bestScore = score;
      best = {
        entry,
        prob,
        odds,
        ev: typeof odds === "number" && odds > 0 ? score : null,
      };
    }
  }

  return best;
}

function createProbabilityChart(card, race) {
  if (typeof Chart === "undefined") {
    console.error("Chart.js is not loaded.");
    return;
  }

  const chartEntries = (race.entries || []).filter((entry) => {
    const probability = entry.predictions?.[0]?.win_probability;
    return !entry.scratched && typeof probability === "number";
  });

  if (chartEntries.length === 0) return;

  const chartCanvas = card.querySelector(".probability-chart");

  new Chart(chartCanvas, {
    type: "bar",
    data: {
      labels: chartEntries.map((entry) => entry.horse_name),
      datasets: [
        {
          label: "Win probability",
          data: chartEntries.map(
            (entry) => entry.predictions[0].win_probability * 100,
          ),
          backgroundColor: "#50d8d7",
          borderColor: "#547aa5",
          borderWidth: 1,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: {
        legend: { display: false },
        title: {
          display: true,
          text: "Predicted Win Probability",
          color: "#e9e9e9",
        },
      },
      scales: {
        x: {
          ticks: { color: "#e9e9e9" },
          grid: { color: "#4f5165" },
        },
        y: {
          beginAtZero: true,
          max: 100,
          ticks: {
            color: "#e9e9e9",
            callback: (value) => `${value}%`,
          },
          title: {
            display: true,
            text: "Probability (%)",
            color: "#e9e9e9",
          },
          grid: { color: "#4f5165" },
        },
      },
    },
  });
}

async function fetchAllRaces(queryString = "") {
  const url = queryString ? `/races?${queryString}` : "/races";
  const response = await fetch(url);
  if (!response.ok) {
    throw new Error(`HTTP error: ${response.status}`);
  }
  return response.json();
}

async function loadDirectory() {
  const datesBody = document.getElementById("datesBody");
  const locationsBody = document.getElementById("locationsBody");

  try {
    const races = await fetchAllRaces();

    if (!races.length) {
      datesBody.innerHTML =
        '<tr><td colspan="4">No race dates in database yet.</td></tr>';
      locationsBody.innerHTML =
        '<tr><td colspan="4">No locations in database yet.</td></tr>';
      return;
    }

    const dateMap = new Map();
    const locationMap = new Map();

    for (const race of races) {
      if (!dateMap.has(race.race_date)) {
        dateMap.set(race.race_date, {
          date: race.race_date,
          tracks: new Set(),
          count: 0,
        });
      }
      const dEntry = dateMap.get(race.race_date);
      dEntry.tracks.add(race.track_name);
      dEntry.count += 1;

      const locKey = `${race.track_name}||${race.track_location}`;
      if (!locationMap.has(locKey)) {
        locationMap.set(locKey, {
          track: race.track_name,
          location: race.track_location,
          count: 0,
        });
      }
      locationMap.get(locKey).count += 1;
    }

    datesBody.innerHTML = Array.from(dateMap.values())
      .map(
        (d) => `
        <tr>
          <td>${d.date}</td>
          <td>${Array.from(d.tracks).join(", ")}</td>
          <td>${d.count}</td>
          <td><a href="/view?date=${encodeURIComponent(d.date)}">View Races</a></td>
        </tr>`,
      )
      .join("");

    locationsBody.innerHTML = Array.from(locationMap.values())
      .map(
        (loc) => `
        <tr>
          <td>${loc.track}</td>
          <td>${loc.location}</td>
          <td>${loc.count}</td>
          <td><a href="/view?track=${encodeURIComponent(loc.track)}">View Races</a></td>
        </tr>`,
      )
      .join("");
  } catch (err) {
    console.error("Directory error:", err);
    datesBody.innerHTML =
      '<tr><td colspan="4" style="color:red;">Failed to load dates.</td></tr>';
    locationsBody.innerHTML =
      '<tr><td colspan="4" style="color:red;">Failed to load locations.</td></tr>';
  }
}

async function loadRaces() {
  const dash = (v) => (v === null || v === undefined || v === "" ? "—" : v);
  const container = document.getElementById("raceContainer");
  const ctx = document.getElementById("viewContext");
  const params = new URLSearchParams();
  if (ctx?.dataset.date) params.set("date", ctx.dataset.date);
  if (ctx?.dataset.track) params.set("track", ctx.dataset.track);

  try {
    const races = await fetchAllRaces(params.toString());
    console.log("Races received:", races);
    console.log("Number of races:", races.length);
    container.innerHTML = "";

    if (!races.length) {
      container.innerHTML = "<p>No races found for this selection.</p>";
      return;
    }

    races.forEach((race) => {
      const card = document.createElement("div");
      card.className = "race-card";

      let rowsHtml = "";
      race.entries.forEach((entry) => {
        const pred = entry.predictions[0] || {};
        const isWinner = pred.is_winner ? "winner" : "";
        const winProb =
          pred.win_probability != null
            ? (pred.win_probability * 100).toFixed(1) + "%"
            : "—";

        rowsHtml += `
  <tr class="${isWinner}">
    <td>${entry.program_number}</td>
    <td>${entry.horse_name}</td>
    <td>${dash(entry.horse_trainer)}</td>
    <td>${dash(entry.jockey_name)}</td>
    <td>${dash(entry.running_style)}</td>
    <td>${dash(entry.morning_line_odds)}</td>
    <td>${dash(entry.speed_figures)}</td>
    <td>${pred.rank != null ? "#" + pred.rank : "—"}</td>
    <td>${winProb}</td>
  </tr>`;
      });

      const best = getBestPick(race.entries);
      const bestPickHtml = best
        ? `<p class="best-pick"><strong>Best Pick (Odds + Prob):</strong> #${best.entry.program_number} ${best.entry.horse_name} — ${(best.prob * 100).toFixed(1)}% prob @ ${dash(best.odds)} odds${best.ev !== null ? ` (EV: ${best.ev >= 0 ? "+" : ""}${best.ev.toFixed(2)})` : ""}</p>`
        : `<p class="best-pick"><strong>Best Pick (Odds + Prob):</strong> Unavailable</p>`;

      card.innerHTML = `
        <h2>${race.race_name}</h2>
        <p><strong>Track:</strong> ${race.track_name} (${race.track_location}) | <strong>Date:</strong> ${race.race_date} | <strong>Distance:</strong> ${race.race_distance_f}f</p>
        ${bestPickHtml}
        <div class="chart-container">
          <canvas class="probability-chart" aria-label="Predicted win probability by horse"></canvas>
        </div>
        <table>
          <thead>
            <tr>
              <th onclick="sortTableByColumn(this.closest('table'), 0, 'number')">Program #</th>
              <th onclick="sortTableByColumn(this.closest('table'), 1, 'text')">Horse</th>
              <th onclick="sortTableByColumn(this.closest('table'), 2, 'text')">Trainer</th>
              <th onclick="sortTableByColumn(this.closest('table'), 3, 'text')">Jockey</th>
              <th onclick="sortTableByColumn(this.closest('table'), 4, 'text')">Style</th>
              <th onclick="sortTableByColumn(this.closest('table'), 5, 'odds')">Odds</th>
              <th onclick="sortTableByColumn(this.closest('table'), 6, 'number')">Speed</th>
              <th onclick="sortTableByColumn(this.closest('table'), 7, 'number')">Rank</th>
              <th onclick="sortTableByColumn(this.closest('table'), 8, 'number')">Probability</th>
            </tr>
          </thead>
          <tbody>
            ${rowsHtml}
          </tbody>
        </table>
      `;

      container.appendChild(card);
      createProbabilityChart(card, race);

      const table = card.querySelector("table");
      sortTableByColumn(table, 0, "number");
    });
  } catch (error) {
    console.error("Error:", error);
    container.innerHTML =
      '<p style="color: red;">Failed to load race data.</p>';
  }
}

document.addEventListener("DOMContentLoaded", function () {
  if (
    document.getElementById("datesBody") &&
    document.getElementById("locationsBody")
  ) {
    loadDirectory();
  }
  if (document.getElementById("raceContainer")) {
    loadRaces();
  }
});
