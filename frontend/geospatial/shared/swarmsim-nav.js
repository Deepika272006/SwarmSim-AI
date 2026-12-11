(() => {
    const mount = document.getElementById("ss-navigation");

    if (!mount) return;

    const groups = [
        ["Platform", [
            ["Technology","/geospatial/technology.html"],
            ["Mission Scenarios","/geospatial/scenarios.html"],
            ["Architecture","/geospatial/architecture.html"]
        ]],
        ["Operations", [
            ["Deployment","/deployment-planner"],
            ["Command Center","/command-center"],
            ["Drone Cameras","/geospatial/camera/geographic.html"],
            ["Visual Intelligence","/geospatial/intelligence.html"]
        ]],
        ["Research", [
            ["Analytics","/geospatial/analytics.html"],
            ["Mission History","/geospatial/history.html"]
        ]]
    ];

    function link(name,url) {
        return `<a href="${url}"
        class="${(location.pathname === url || (url === "/home" && location.pathname === "/geospatial/home.html")) ? "active" : ""}"
        ${(location.pathname === url || (url === "/home" && location.pathname === "/geospatial/home.html")) ? 'aria-current="page"' : ""}>
        ${name}</a>`;
    }

    mount.innerHTML = `
    <nav class="compact-nav">

        <a href="/home" class="compact-brand">
            <svg width="34" height="34" viewBox="0 0 34 34" fill="none" stroke="#6fd36f" stroke-width="2"><circle cx="8" cy="9" r="4"/><circle cx="26" cy="9" r="4"/><circle cx="17" cy="25" r="4"/><path d="M11 11l4 10M23 11l-4 10M12 9h10"/></svg><span class="home-brand-text">SwarmSim <b>AI</b><small>Autonomous Drone Swarm Platform</small></span>
        </a>

        <button class="ss-nav-toggle" type="button"
                aria-expanded="false" aria-controls="ss-links">MENU</button>

        <div class="compact-links" id="ss-links">

            ${link("Home","/home")}

            ${groups.map(([name,links]) => `
                <details class="nav-dropdown">
                    <summary class="${
                        links.some(
                            x => x[1] === location.pathname
                        ) ? "active" : ""
                    }">
                        ${name}
                    </summary>

                    <div class="nav-menu">
                        ${links.map(
                            x => link(x[0],x[1])
                        ).join("")}
                    </div>
                </details>
            `).join("")}

            ${link("About","/geospatial/about.html")}

        </div>

        <a class="ss-button compact-launch"
           href="/deployment-planner">
            Launch Mission
        </a>

    </nav>`;

    const navEl = mount.querySelector(".compact-nav");
    const toggle = mount.querySelector(".ss-nav-toggle");
    toggle.addEventListener("click",() => {
        const open = navEl.classList.toggle("ss-open");
        toggle.setAttribute("aria-expanded", String(open));
    });

    const dropdowns = [
        ...mount.querySelectorAll("details")
    ];

    dropdowns.forEach(item => {
        item.addEventListener("toggle",() => {
            if (item.open) {
                dropdowns.forEach(other => {
                    if (other !== item) {
                        other.open = false;
                    }
                });
            }
        });
    });

    document.addEventListener("click",event => {
        if (!mount.contains(event.target)) {
            dropdowns.forEach(d => d.open = false);
        }
    });

    document.addEventListener("keydown",event => {
        if (event.key === "Escape") {
            dropdowns.forEach(d => d.open = false);
        }
    });
})();
