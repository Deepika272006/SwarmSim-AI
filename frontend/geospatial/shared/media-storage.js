(() => {
    "use strict";

    const API = "/api/media";

    async function request(url, options = {}) {
        const response = await fetch(url, {
            cache: "no-store",
            ...options
        });

        if (!response.ok) {
            const data = await response.json().catch(() => ({}));

            throw new Error(
                data.detail || `HTTP ${response.status}`
            );
        }

        return response.json();
    }

    function safeId(value) {
        return String(value || "UNKNOWN")
            .replace(/[^A-Za-z0-9_-]/g, "_")
            .slice(0, 100) || "UNKNOWN";
    }

    async function save(blob, context = {}) {
        if (!(blob instanceof Blob) || !blob.size) {
            throw new Error("Empty media file");
        }

        if (blob.size > 50 * 1024 * 1024) {
            throw new Error("File exceeds 50 MB");
        }

        const params = new URLSearchParams({
            mission_id: safeId(context.mission_id),
            drone_id: safeId(context.drone_id),
            camera_type: context.camera_type || "geographical",
            duration: String(context.duration || 0)
        });

        return request(`${API}?${params}`, {
            method: "POST",
            headers: {
                "Content-Type": blob.type.split(";")[0]
            },
            body: blob
        });
    }

    function element(tag, text, className) {
        const el = document.createElement(tag);

        if (text) el.textContent = text;
        if (className) el.className = className;

        return el;
    }

    const MB = bytes =>
        (bytes / 1024 / 1024).toFixed(2);

    function selection(cameraType) {
        return {
            mission_id:
                document.getElementById("mission")?.value,
            drone_id:
                document.getElementById("drone")?.value,
            camera_type: cameraType
        };
    }

    function mount(cameraType) {
        if (document.getElementById("ssPermanentMedia")) {
            return;
        }

        const section = element(
            "section", "", "ss-permanent-media"
        );

        section.id = "ssPermanentMedia";

        section.innerHTML = `
            <div class="ss-media-heading">
                <h2>Permanent Media Gallery</h2>
                <button id="ssMediaRefresh">
                    Refresh gallery
                </button>
            </div>

            <p>
                Captured images and videos stored locally.
                Available after page refresh and server restart.
            </p>

            <div id="ssMediaStorage"></div>
            <progress id="ssMediaProgress"
                value="0" max="100"></progress>

            <p id="ssMediaStatus">Loading media...</p>

            <div id="ssMediaGrid"></div>
        `;

        document.body.append(section);

        const grid =
            document.getElementById("ssMediaGrid");

        const status =
            document.getElementById("ssMediaStatus");

        async function refresh() {
            try {
                const [items, storage] = await Promise.all([
                    request(
                        `${API}?camera_type=${cameraType}`
                    ),
                    request(`${API}/storage`)
                ]);

                document.getElementById(
                    "ssMediaStorage"
                ).textContent =
                    `${storage.items} stored files | ` +
                    `${MB(storage.used_bytes)} MB / ` +
                    `${MB(storage.limit_bytes)} MB`;

                document.getElementById(
                    "ssMediaProgress"
                ).value =
                    100 * storage.used_bytes /
                    storage.limit_bytes;

                grid.replaceChildren();

                for (const item of items) {
                    const video =
                        item.media_type === "video/webm";

                    const card = element(
                        "article", "", "ss-media-card"
                    );

                    const preview = element(
                        video ? "video" : "img"
                    );

                    preview.src = item.url;

                    if (video) {
                        preview.controls = true;
                        preview.preload = "none";
                        preview.playsInline = true;
                    } else {
                        preview.loading = "lazy";
                        preview.alt = "Captured simulation image";
                    }

                    const title = element(
                        "h3",
                        video ? "Recorded video" :
                                "Captured image"
                    );

                    const details = element(
                        "p",
                        `${item.mission_id} | ${item.drone_id}`
                    );

                    const info = element(
                        "p",
                        `${MB(item.size)} MB` +
                        (video ? ` | ${item.duration} s` : "")
                    );

                    const date = element(
                        "small",
                        new Date(item.created_at)
                            .toLocaleString()
                    );

                    const download = element(
                        "a",
                        video ? "Download video" :
                                "Download image",
                        "ss-media-download"
                    );

                    download.href = item.download_url;
                    download.download = "";

                    const remove = element(
                        "button", "Delete permanently"
                    );

                    remove.onclick = async () => {
                        if (!confirm(
                            "Permanently delete this media?"
                        )) return;

                        try {
                            await request(
                                `${API}/${item.id}`,
                                {method: "DELETE"}
                            );

                            await refresh();
                        } catch (error) {
                            status.textContent = error.message;
                        }
                    };

                    card.append(
                        preview, title, details,
                        info, date, download, remove
                    );

                    grid.append(card);
                }

                status.textContent = items.length
                    ? `${items.length} saved media files`
                    : "No permanently saved media yet.";

            } catch (error) {
                status.textContent =
                    "Gallery error: " + error.message;
            }
        }

        document.getElementById(
            "ssMediaRefresh"
        ).onclick = refresh;

        window.addEventListener(
            "swarmsim-media-saved", refresh
        );

        refresh();
    }

    async function persist(blob, context, statusId) {
        const status =
            document.getElementById(statusId);

        try {
            if (status) {
                status.textContent =
                    "Saving to permanent storage...";
            }

            const item = await save(blob, context);

            if (status) {
                status.textContent =
                    "Saved permanently. Available in gallery.";
            }

            window.dispatchEvent(
                new Event("swarmsim-media-saved")
            );

            return item;

        } catch (error) {
            if (status) {
                status.textContent =
                    "Permanent save failed: " +
                    error.message +
                    ". Download from temporary gallery.";
            }

            console.error(error);
            return null;
        }
    }

    window.SwarmMedia = {
        save, persist, mount, selection
    };
})();
