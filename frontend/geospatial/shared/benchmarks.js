(() => {
    const main = document.querySelector(".insights");
    if (!main) return;

    const results = [
        {
            name: "Baseline",
            status: "COMPLETED",
            cells: 3950,
            separation: 5.228,
            duration: 49.721,
            color: "#8998B5"
        },
        {
            name: "Unprotected Failure",
            status: "ABORTED",
            cells: 412,
            separation: 6.845,
            duration: 13.621,
            color: "#E57373"
        },
        {
            name: "Recovery Only",
            status: "COMPLETED",
            cells: 3240,
            separation: 5.000,
            duration: 59.335,
            color: "#769BCF"
        },
        {
            name: "Full SwarmSim AI",
            status: "COMPLETED",
            cells: 3577,
            separation: 6.708,
            duration: 122.199,
            color: "#D4AF77"
        }
    ];

    function chart(title, key, unit) {
        const max = Math.max(
            ...results.map(r => r[key])
        );

        return `
        <section class="insight-card">
            <h2>${title}</h2>

            ${results.map(r => `
                <div style="margin:20px 0">
                    <div style="
                        display:flex;
                        justify-content:space-between;
                        gap:10px;
                        margin-bottom:8px;
                        font-size:13px">
                        <span>${r.name}</span>
                        <strong>${r[key]} ${unit}</strong>
                    </div>

                    <div class="bar-track">
                        <div class="bar-fill"
                        style="
                        width:${r[key]/max*100}%;
                        background:${r.color}">
                        </div>
                    </div>
                </div>
            `).join("")}
        </section>`;
    }

    const section = document.createElement("section");

    section.style.marginTop = "40px";

    section.innerHTML = `
        <div class="ss-eyebrow">
            RESEARCH AND VALIDATION
        </div>

        <h1>Experimental Benchmarks</h1>

        <p>
            Previously recorded lightweight simulation
            experiments.
        </p>

        <div class="metric-grid">

            <div class="insight-card">
                <div class="metric-label">
                    Full system vs unprotected failure
                </div>
                <div class="metric-value">8.68x</div>
                <p>Mapped-cell gain</p>
            </div>

            <div class="insight-card">
                <div class="metric-label">
                    Full system vs recovery only
                </div>
                <div class="metric-value">+10.4%</div>
                <p>Mapped-cell gain</p>
            </div>

            <div class="insight-card">
                <div class="metric-label">
                    Full system minimum separation
                </div>
                <div class="metric-value">6.71 m</div>
                <p>Recorded simulation result</p>
            </div>

            <div class="insight-card">
                <div class="metric-label">
                    Full system safety approvals
                </div>
                <div class="metric-value">420/420</div>
                <p>Recorded safety checks</p>
            </div>

        </div>

        <div class="benchmark-grid">

            ${chart(
                "Exploration Coverage Gain",
                "cells",
                "cells"
            )}

            ${chart(
                "Minimum Drone Separation",
                "separation",
                "m"
            )}

            ${chart(
                "Simulation Duration",
                "duration",
                "s"
            )}

            <section class="insight-card">
                <h2>Mission Outcomes</h2>

                <table class="insight-table">
                    ${results.map(r => `
                        <tr>
                            <td>${r.name}</td>
                            <td style="color:${r.color}">
                                ${r.status}
                            </td>
                        </tr>
                    `).join("")}
                </table>
            </section>

        </div>

        <section class="insight-card"
                 style="margin-top:20px">

            <h2>Experimental Interpretation</h2>

            <p>
                Recovery and communication healing
                enabled continued exploration following
                a simulated drone failure.
            </p>

            <p>
                The full system achieved greater
                coverage gain than recovery alone,
                with additional simulation time.
            </p>

            <p>
                These are individual simulation runs,
                not statistically validated results.
                Experiments have different durations.
                The results do not establish real-world
                flight safety or operational efficiency.
            </p>

            <p>
                Failed drones are not necessarily
                safely landed in these experiments.
            </p>

        </section>
    `;

    main.appendChild(section);
})();
