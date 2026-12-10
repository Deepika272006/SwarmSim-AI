(() => {
    "use strict";

    async function initialize() {
        const input =
            document.getElementById("token") ||
            document.getElementById("ionToken");

        if (!input) return;

        input.autocomplete = "off";
        input.spellcheck = false;
        input.setAttribute("autocorrect", "off");
        input.setAttribute("autocapitalize", "off");
        input.style.webkitTextSecurity = "disc";

        if (document.getElementById("ssCesiumStatus")) {
            return;
        }

        const status = document.createElement("p");

        status.id = "ssCesiumStatus";

        status.style.cssText = `
            color:#FFD229;
            font-size:12px;
            margin:8px 0;
            overflow-wrap:anywhere;
        `;

        status.textContent =
            "Checking Cesium configuration...";

        input.insertAdjacentElement(
            "afterend", status
        );

        try {
            const response = await fetch(
                "/api/config/cesium",
                {cache:"no-store"}
            );

            if (!response.ok) {
                throw new Error(
                    "Configuration API unavailable"
                );
            }

            const config = await response.json();

            if (
                config.configured &&
                config.access_token
            ) {
                // Preserve a manually entered override.
                if (!input.value.trim()) {
                    input.value = config.access_token;
                }

                if (window.Cesium) {
                    window.Cesium.Ion.defaultAccessToken =
                        input.value.trim();
                }

                input.hidden = true;
                input.style.display = "none";

                status.textContent =
                    "Cesium connected automatically.";

                status.style.color = "#4ADE80";

            } else {
                status.textContent =
                    "Optional token not configured. " +
                    "Satellite imagery remains available.";
            }

        } catch (error) {
            status.textContent =
                "Automatic token loading unavailable. " +
                "Manual entry remains available.";
        }

        input.addEventListener("input", () => {
            status.textContent = input.value.trim()
                ? "Manual token override entered."
                : "No token entered.";
        });
    }

    if (document.readyState === "loading") {
        document.addEventListener(
            "DOMContentLoaded", initialize
        );
    } else {
        initialize();
    }
})();
