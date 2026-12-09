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
            ["Drone Cameras","/geospatial/camera/index.html"],
            ["Geographical Camera","/geospatial/camera/geographic.html"],
            ["Visual Intelligence","/geospatial/intelligence.html"]
        ]],
        ["Research", [
            ["Analytics","/geospatial/analytics.html"],
            ["Mission History","/geospatial/history.html"]
        ]]
    ];

    function link(name,url) {
        return `<a href="${url}"
        class="${location.pathname === url ? "active" : ""}">
        ${name}</a>`;
    }

    mount.innerHTML = `
    <nav class="compact-nav">

        <a href="/home" class="compact-brand">
            <img src="/geospatial/shared/swarmsim-logo.svg"
                 width="30" height="30" alt="">
            SWARMSIM <span>AI</span>
        </a>

        <div class="compact-links">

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
            LAUNCH MISSION
        </a>

    </nav>`;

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
