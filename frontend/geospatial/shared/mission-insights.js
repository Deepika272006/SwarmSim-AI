(() => {
    const $ = id => document.getElementById(id);
    const page = document.body.dataset.insights;

    let missions = [];
    let generation = 0;

    const esc = value => String(value ?? "N/A")
        .replace(/[&<>"']/g, c => ({
            "&": "&amp;",
            "<": "&lt;",
            ">": "&gt;",
            '"': "&quot;",
            "'": "&#39;"
        })[c]);

    const number = (v, digits = 1) =>
        typeof v === "number" && Number.isFinite(v)
            ? v.toFixed(digits)
            : "N/A";

    const idOf = m =>
        m.mission_id ??
        m.id ??
        m.configuration?.mission_id ??
        m.plan?.configuration?.mission_id;

    const deploymentOf = m =>
        m.deployment?.deployment ?? m.deployment;

    async function api(path) {
        const response = await fetch(path, {
            cache: "no-store"
        });

        if (!response.ok) {
            throw new Error("API HTTP " + response.status);
        }

        return response.json();
    }

    function metric(label, value) {
        return `
        <div class="insight-card">
            <div class="metric-label">${esc(label)}</div>
            <div class="metric-value">${esc(value)}</div>
        </div>`;
    }

    function tableRow(label, value) {
        return `<tr>
            <td>${esc(label)}</td>
            <td>${esc(value)}</td>
        </tr>`;
    }

    function renderHistory() {
        const query = $("search").value.toLowerCase();

        const filtered = missions.filter(m =>
            [
                idOf(m),
                m.status,
                deploymentOf(m)?.name
            ].join(" ").toLowerCase().includes(query)
        );

        $("metrics").innerHTML =
            metric("Total missions", missions.length) +
            metric("Completed", missions.filter(
                m => m.status === "COMPLETED"
            ).length) +
            metric("Running", missions.filter(
                m => m.status === "RUNNING"
            ).length) +
            metric("Failed / Aborted", missions.filter(
                m => ["FAILED","ABORTED"].includes(m.status)
            ).length);

        $("missionRows").innerHTML = filtered.map(m => {
            const id = idOf(m);

            return `<tr>
                <td>${esc(id)}</td>
                <td>${esc(deploymentOf(m)?.name)}</td>
                <td>${esc(m.status)}</td>
                <td>
                    <a style="color:#D4AF77"
                    href="/geospatial/analytics.html?mission=${encodeURIComponent(id)}">
                    View analytics
                    </a>
                </td>
            </tr>`;
        }).join("") || `
            <tr><td colspan="4">
            No matching mission records.
            </td></tr>`;
    }

    async function renderAnalytics() {
        const token = ++generation;
        const id = $("missionSelect").value;

        if (!id) {
            $("metrics").innerHTML = "";
            $("details").textContent =
                "Select a mission to view its results.";
            return;
        }

        try {
            const archived = missions.find(
                item => idOf(item) === id
            )?.archived;

            const m = await api(
                (archived
                    ? "/api/history/"
                    : "/api/missions/")
                + encodeURIComponent(id)
            );

            if (token !== generation) return;

            const t = m.telemetry ?? {};
            const r = m.report ?? {};
            const drones = Array.isArray(t.drones)
                ? t.drones : [];

            const coverage =
                t.environment?.coverage_percent;

            const batteries = drones
                .map(d => d.battery)
                .filter(v => typeof v === "number"
                    && Number.isFinite(v));

            const average = batteries.length
                ? batteries.reduce((a,b) => a+b,0)
                    / batteries.length
                : null;

            const recovery = t.recovery_history;
            const healing = t.network_healing;

            $("metrics").innerHTML =
                metric("Mission status", m.status) +
                metric("Fleet size",
                    drones.length || "N/A") +
                metric("Coverage",
                    typeof coverage === "number"
                    ? number(coverage) + "%" : "N/A") +
                metric("Average battery",
                    average === null
                    ? "N/A" : number(average) + "%") +
                metric("Recovery events",
                    Array.isArray(recovery)
                    ? recovery.length : "N/A") +
                metric("Healing records",
                    Array.isArray(healing)
                    ? healing.length : "N/A") +
                metric("Minimum separation",
                    typeof r.minimum_separation_m === "number"
                    ? number(r.minimum_separation_m,2) + " m"
                    : "N/A") +
                metric("Completed tasks",
                    r.completed_tasks ?? "N/A");

            const bar = typeof coverage === "number"
                ? `<div class="bar-track">
                    <div class="bar-fill"
                    style="width:${Math.max(0,Math.min(100,coverage))}%">
                    </div>
                   </div>` : "Coverage unavailable";

            $("details").innerHTML = `
                <section class="insight-card">
                    <h2>Exploration Coverage</h2>
                    ${bar}

                    <h2>Mission Performance</h2>

                    <table class="insight-table">
                    ${tableRow("Mission ID", id)}
                    ${tableRow("Deployment",
                        deploymentOf(m)?.name)}
                    ${tableRow("Mission phase",t.phase)}
                    ${tableRow("Observed cells",
                        t.environment?.observed_cell_count)}
                    ${tableRow("Cycles completed",
                        r.cycles_completed)}
                    ${tableRow("Coverage gain (cells)",
                        r.coverage_gain_cells)}
                    ${tableRow("Total distance (m)",
                        number(r.total_distance_m,2))}
                    ${tableRow("Simulation duration (s)",
                        number(r.simulation_duration_s,2))}
                    </table>
                </section>

                <section class="insight-card"
                         style="margin-top:20px">
                    <h2>Fleet Telemetry</h2>
                    <div class="table-wrap">
                    <table class="insight-table">
                    <thead><tr>
                        <th>Drone</th>
                        <th>Role</th>
                        <th>Battery</th>
                        <th>Altitude</th>
                        <th>Failure flag</th>
                    </tr></thead>
                    <tbody>
                    ${drones.map(d => `<tr>
                        <td>${esc(d.drone_id ?? d.id)}</td>
                        <td>${esc(d.role)}</td>
                        <td>${number(d.battery)}%</td>
                        <td>${number(d.altitude)} m</td>
                        <td>${esc(d.failed)}</td>
                    </tr>`).join("")}
                    </tbody>
                    </table>
                    </div>
                </section>`;

            $("status").textContent =
                "Mission data loaded from simulation API.";

        } catch (error) {
            if (token !== generation) return;
            $("metrics").innerHTML = "";
            $("details").textContent = "";
            $("status").textContent = error.message;
        }
    }

    async function load() {
        try {
            $("status").textContent = "Loading mission data...";

            const result = await api("/api/missions");

            const records = Array.isArray(result)
                ? result
                : result.missions;

            if (!Array.isArray(records)) {
                throw new Error("Unexpected mission list format");
            }

            const archived = await api("/api/history");

            const merged = new Map();

            for (const record of archived) {
                if (idOf(record)) {
                    merged.set(idOf(record), record);
                }
            }

            for (const record of records) {
                if (idOf(record)) {
                    merged.set(idOf(record), record);
                }
            }

            missions = Array.from(merged.values());

            $("status").textContent =
                missions.length + " mission records available.";

            if (page === "history") {
                renderHistory();
            } else {
                const select = $("missionSelect");

                const selected = select.value ||
                    new URLSearchParams(location.search)
                    .get("mission");

                select.innerHTML =
                    '<option value="">Select mission</option>';

                for (const m of missions) {
                    const option = document.createElement("option");
                    option.value = idOf(m);
                    option.textContent =
                        idOf(m) + " — " + m.status;
                    select.appendChild(option);
                }

                if (missions.some(m => idOf(m) === selected)) {
                    select.value = selected;
                } else if (missions.length) {
                    select.selectedIndex = 1;
                }

                await renderAnalytics();
            }
        } catch (error) {
            missions = [];
            $("metrics").innerHTML = "";
            if ($("details")) $("details").textContent = "";
            if ($("missionRows")) $("missionRows").innerHTML = "";
            $("status").textContent = error.message;
        }
    }

    $("refreshButton").addEventListener("click",load);

    if (page === "history") {
        $("search").addEventListener("input",renderHistory);
    } else {
        $("missionSelect").addEventListener(
            "change",renderAnalytics
        );
    }

    load();
})();
